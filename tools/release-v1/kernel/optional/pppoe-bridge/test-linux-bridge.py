#!/usr/bin/env python3
"""Real Linux L2 frame fixture, *unmodified host kernel*, no external network.

Run as: OWNER_NETNS=$(readlink /proc/self/ns/net) unshare -Urn python3 test-linux-bridge.py
Do not run in the host network namespace. This establishes wire-format and
isolation expectations; it does not execute the experimental kernel patch.
"""
import json, os, socket, struct, subprocess, time
from pathlib import Path

def ip(*args):
    subprocess.run(['ip',*args],check=True,stdout=subprocess.DEVNULL)
def run(*a):
    subprocess.run(a,check=True,stdout=subprocess.DEVNULL)
def frame(sid, ipv6, tcp, token):
    """Build complete untagged PPPoE session frame with identical IP tuples."""
    dst=bytes.fromhex('02060708090a');src=bytes.fromhex('020102030405')
    payload=(token.encode()+b'x'*32)[:32]
    if tcp:
        l4=struct.pack('!HHIIBBHHH',1234,4321,100,100,0x50,0x18,4096,0,0)+payload
    else:
        l4=struct.pack('!HHHH',1234,4321,8+len(payload),0)+payload
    proto=6 if tcp else 17
    if ipv6:
        ip=struct.pack('!IHBB',0x60000000,len(l4),proto,64)+bytes.fromhex('20010db8000000000000000000000001')+bytes.fromhex('20010db8000000000000000000000002')
        ppp=0x57
    else:
        ip=struct.pack('!BBHHHBBH4s4s',0x45,0,20+len(l4),0,0,64,proto,0,b'\x0a\x00\x00\x01',b'\x0a\x00\x00\x02')
        ppp=0x21
    return dst+src+struct.pack('!HBBHHH',0x8864,0x11,0,sid,2+len(ip)+len(l4),ppp)+ip+l4

def sock(dev):
    s=socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(3))
    s.bind((dev,0));s.settimeout(0.2)
    # PACKET_AUXDATA if the veth implementation leaves the VLAN in metadata.
    s.setsockopt(263,8,1)
    return s
def recv(s, want, timeout=1.2):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        try:
            b,anc,_,addr=s.recvmsg(2048,128)
        except TimeoutError:
            continue
        if addr[2]==socket.PACKET_OUTGOING:
            continue
        for level,typ,c in anc:
            if level==263 and typ==8 and len(c)>=20:
                st,_,_,_,_,vlan,tpid=struct.unpack('=IIIHHHH',c[:20])
                if st&0x10 and (len(b)>=14 and b[12:14]!=b'\x81\x00'):
                    b=b[:12]+struct.pack('!HH',tpid or 0x8100,vlan)+b[12:]
        if b==want:
            return True
    return False

# Verify only newly unshared netns, not host netns or any real interfaces.
if (os.getuid()!=0 or not os.getenv('OWNER_NETNS') or
        os.readlink('/proc/self/ns/net')==os.environ['OWNER_NETNS']):
    raise SystemExit('isolated rootless network namespace required')
if {x['ifname'] for x in json.loads(subprocess.check_output(['ip','-j','link','show']))}!={'lo'}:
    raise SystemExit('unexpected network interfaces; refuse')
ip('link','set','lo','up')
for n in [0,1]:
    ip('link','add',f'br{n}','type','bridge','stp_state','0','vlan_filtering','0')
    ip('link','add',f'in{n}','type','veth','peer','name',f'a{n}')
    ip('link','add',f'lower{n}','type','veth','peer','name',f'z{n}')
    vid=100+n
    ip('link','add','link',f'lower{n}','name',f'wan{n}','type','vlan','id',str(vid))
    for dev in [f'in{n}',f'wan{n}']:
        ip('link','set',dev,'master',f'br{n}')
    for dev in [f'br{n}',f'in{n}',f'a{n}',f'lower{n}',f'wan{n}',f'z{n}']:
        ip('link','set',dev,'up')

with sock('a0') as a0,sock('a1') as a1,sock('z0') as z0,sock('z1') as z1:
    checked=0
    for v6 in [False,True]:
        for tcp in [False,True]:
            for sid in [42,43]:
                f=frame(sid,v6,tcp,f'{v6}-{tcp}-{sid}')
                tagged=f[:12]+struct.pack('!HH',0x8100,100)+f[12:]
                a0.send(f)
                assert recv(z0,tagged), 'LAN -> service WAN exact bytes'
                assert not recv(z1,tagged,0.2), 'no cross bridge'
                # Swap exact Ethernet MACs for the reverse direction, keeping
                # same IP bytes, SID, TTL/HLIM, packet length and L4 data.
                reverse=f[6:12]+f[:6]+f[12:]
                z0.send(reverse[:12]+struct.pack('!HH',0x8100,100)+reverse[12:])
                assert recv(a0,reverse), 'service WAN -> LAN exact bytes'
                assert not recv(a1,reverse,0.2), 'no cross bridge'
                # Send same MAC/SID/IP through a second bridge and service VID.
                a1.send(f)
                assert recv(z1,f[:12]+struct.pack('!HH',0x8100,101)+f[12:])
                assert not recv(z0,tagged,0.2), 'no stale cross bridge'
                checked+=6
    # PPPoE discovery remains ordinary traffic, preserving SID/code.
    disc=bytes.fromhex('02060708090a020102030405886311a7002a0000')+bytes(40)
    a0.send(disc)
    assert recv(z0,disc[:12]+struct.pack('!HH',0x8100,100)+disc[12:])
    checked+=1
print(f'original Linux bridge packet fixture: {checked} wire/VID/isolation checks passed (not patched path)')
