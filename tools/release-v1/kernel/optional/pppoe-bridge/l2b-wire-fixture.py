#!/usr/bin/env python3
"""Independent-endpoint L2B learned-key wire fixture; no NIC config or MMIO.

Run one case at a time between two independent isolated external endpoints.
Synthetic locally-administered Ethernet addresses, documentation/benchmark
IP prefixes, bounded unicast test traffic. Do not run on an ISP or home LAN.
"""
import argparse, ipaddress, json, os, socket, struct, subprocess, time
BASE_SRC=bytes.fromhex('0247524c3201')
BASE_DST=bytes.fromhex('0247524c3202')
VARIANTS=('base','sid','vid','pcp','tpid','ethertype','smac','dmac','ipv6','reverse')
ETH_P_PPP_SES=0x8864
def ip_checksum(x):
    if len(x)&1: x+=b'\0'
    s=sum(struct.unpack('!%dH'%(len(x)//2),x))
    while s>>16:s=(s&0xffff)+(s>>16)
    return (~s)&0xffff

def ip_packet(ipv6=False):
    # Identical addresses, ports and payload across independent L2 variations.
    source=ipaddress.ip_address('2001:db8::1' if ipv6 else '198.18.0.1').packed
    dest=ipaddress.ip_address('2001:db8::2' if ipv6 else '198.18.0.2').packed
    payload=b'Graphite isolated L2B key experiment'+bytes(32)
    udp=struct.pack('!HHHH',30001,30002,len(payload)+8,0)+payload
    if ipv6:
        pseudo=source+dest+struct.pack('!I3xB',len(udp),17)
        ip=struct.pack('!IHBB',0x60000000,len(udp),17,64)+source+dest
    else:
        pseudo=source+dest+struct.pack('!BBH',0,17,len(udp))
        ip=struct.pack('!BBHHHBBH',0x45,0,len(udp)+20,0x3442,0,64,17,0)+source+dest
        ip=ip[:10]+struct.pack('!H',ip_checksum(ip))+ip[12:]
    checksum=ip_checksum(pseudo+udp) or 0xffff
    udp=udp[:6]+struct.pack('!H',checksum)+udp[8:]
    return ip+udp

def frame(variant,base_vid,egress_vid=None):
    src,dst=BASE_SRC,BASE_DST
    sid,vid,pcp,tpid=0x303,base_vid,0,0x8100
    ipv6=variant=='ipv6'
    proto=ETH_P_PPP_SES
    if variant=='sid':sid+=1
    elif variant=='vid':vid=base_vid+1
    elif variant=='pcp':pcp=1
    elif variant=='tpid':tpid=0x88a8
    elif variant=='smac':src=src[:-1]+b'\x03'
    elif variant=='dmac':dst=dst[:-1]+b'\x04'
    elif variant=='reverse':src,dst=dst,src
    if variant=='ethertype':
        proto=0x0800; payload=ip_packet()
    else:
        payload=ip_packet(ipv6)
        payload=struct.pack('!BBHHH',0x11,0,sid,len(payload)+2,0x57 if ipv6 else 0x21)+payload
    # receiver may expect a specifically preconfigured egress VLAN transform.
    if egress_vid is not None:vid=egress_vid
    if vid:
        return dst+src+struct.pack('!HHH',tpid,vid|(pcp<<13),proto)+payload
    return dst+src+struct.pack('!H',proto)+payload

def selftest():
    f=frame('base',100)
    assert len(f)>60
    # Byte changes limited to intended fields. Same IP bytes for all but IPv6.
    for variant,allowed in [('sid',{20,21}),('vid',{14,15}),('pcp',{14,15}),
                            ('tpid',{12,13}),('smac',set(range(6,12))),
                            ('dmac',set(range(6))),('reverse',set(range(12)))]:
        g=frame(variant,100)
        diff={i for i,(a,b) in enumerate(zip(f,g)) if a!=b}
        assert len(f)==len(g) and diff and diff<=allowed,(variant,diff)
    assert frame('ethertype',100)[18:]==f[26:]
    # The VLAN transform must not change PPPoE bytes.
    assert frame('base',100,egress_vid=0)[14:]==f[18:]
    assert frame('base',100,egress_vid=101)[18:]==f[18:]
    assert frame('ipv6',100)[24:26]==b'\x00\x57'
    print('L2B fixture independent-field encodings validated')
def net_guard(iface):
    addr=json.loads(subprocess.check_output(['ip','-j','address','show','dev',iface]))
    if len(addr)!=1 or addr[0].get('link_type')!='ether':
        raise SystemExit('dedicated Ethernet interface required')
    for a in addr[0].get('addr_info',[]):
        if a.get('scope')!='link':
            raise SystemExit('refusing interface with non-link address; use isolated dedicated test NIC')
    for af in ('-4','-6'):
        rs=json.loads(subprocess.check_output(['ip',af,'-j','route','show','table','all','default']))
        if any(r.get('dev')==iface for r in rs):
            raise SystemExit('refusing default-routing NIC')
def capture_wire(s):
    b,anc,_,addr=s.recvmsg(2048,128)
    if addr[2]==socket.PACKET_OUTGOING:return b''
    # VLAN RX offload can leave the tag in cmsg rather than frame data.
    for level,typ,c in anc:
        if level==263 and typ==8 and len(c)>=20:
            status,_,_,_,_,tag,tpid=struct.unpack('=IIIHHHH',c[:20])
            if status&0x10 and b[12:14] not in (b'\x81\x00',b'\x88\xa8'):
                b=b[:12]+struct.pack('!HH',tpid or 0x8100,tag)+b[12:]
    return b
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['selftest','send','receive'])
    p.add_argument('--interface')
    p.add_argument('--variant',choices=VARIANTS,default='base')
    p.add_argument('--base-vid',type=int,default=100)
    p.add_argument('--egress-vid',type=int)
    p.add_argument('--count',type=int,default=64)
    p.add_argument('--interval-ms',type=float,default=5)
    p.add_argument('--timeout',type=float,default=10)
    p.add_argument('--confirm-isolated',action='store_true')
    a=p.parse_args()
    if a.action=='selftest':selftest();return
    if not a.confirm_isolated or not a.interface:
        p.error('dedicated independent endpoint and --confirm-isolated required')
    if not 0<=a.base_vid<4094 or not 0<=a.count<=2048 or a.count==0 or not 2<=a.interval_ms<=1000 or not 0<a.timeout<=120 or a.count*a.interval_ms>120000:
        p.error('bounded unicast workload required')
    if a.egress_vid is not None and not 0<=a.egress_vid<=4094:p.error('bad expected VID')
    if a.base_vid==0 and a.variant in ('pcp','tpid'):p.error('tagged case requires nonzero VID')
    net_guard(a.interface)
    expected=frame(a.variant,a.base_vid,a.egress_vid if a.action=='receive' else None)
    with socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(3)) as s:
        s.bind((a.interface,0))
        if a.action=='send':
            for _ in range(a.count):
                if s.send(expected)!=len(expected):raise OSError('short raw frame write')
                time.sleep(a.interval_ms/1000)
            print(json.dumps({'variant':a.variant,'tx':a.count,'frame_hex':expected.hex()},sort_keys=True))
        else:
            # Temporary socket membership only; no persistent NIC setting.
            mreq=struct.pack('IHH8s',socket.if_nametoindex(a.interface),1,0,b'\0'*8)
            s.setsockopt(263,1,mreq)  # PACKET_ADD_MEMBERSHIP/PACKET_MR_PROMISC
            s.setsockopt(263,8,1)    # PACKET_AUXDATA
            s.settimeout(min(0.25,a.timeout))
            until=time.monotonic()+a.timeout
            matched,unexpected=0,0
            first=[]
            while time.monotonic()<until:
                try:b=capture_wire(s)
                except TimeoutError:continue
                if not b or b[:5]!=BASE_DST[:5] or b[6:11]!=BASE_SRC[:5]:
                    continue
                if b==expected:matched+=1
                else:
                    unexpected+=1
                    if len(first)<4:first.append(b.hex())
            print(json.dumps({'variant':a.variant,'matched':matched,'unexpected_lab':unexpected,
                              'expected':a.count,'first_unexpected':first,'frame_hex':expected.hex()},sort_keys=True))
            if matched!=a.count or unexpected:raise SystemExit(1)
if __name__=='__main__':main()
