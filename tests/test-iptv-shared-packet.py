# Offline Linux namespace test (requires CONFIG_NF_TABLES_BRIDGE and root).
# Generate the two files using test-iptv-shared-access.lua:
#   lua tests/test-iptv-shared-access.lua package/ponwrt-iptv-ui/root/usr/lib/lua/luci/ponwrt_iptv_plan.lua /tmp/shared-dedicated.nft /tmp/shared-trunk.nft
#   sudo unshare -n python3 tests/test-iptv-shared-packet.py /tmp/shared-dedicated.nft dedicated
#   sudo unshare -n python3 tests/test-iptv-shared-packet.py /tmp/shared-trunk.nft trunk
# The script refuses to operate unless the namespace contains only loopback.
import os, subprocess, socket, struct, time, select, ipaddress, sys, fcntl
nft,mode=sys.argv[1:]
# Refuse to alter any namespace that contains a real or pre-existing interface.
import json
assert mode in ('dedicated','trunk')
assert [x['ifname'] for x in json.loads(subprocess.check_output(['ip','-j','link']))]==['lo'], 'run only inside fresh unshare -n namespace'
def run(*args):
 subprocess.run(args,check=True,stdout=subprocess.DEVNULL)
def checksum(data):
 if len(data)%2:data+=b'\0'
 x=sum(struct.unpack('!%dH'%(len(data)//2),data))
 while x>>16:x=(x&0xffff)+(x>>16)
 return ~x&0xffff
def ip4(a):return socket.inet_aton(a)
def ip6(a):return socket.inet_pton(socket.AF_INET6,a)
def udp4(src,dst,payload,port=12345):
 udp=struct.pack('!HHHH',55555,port,8+len(payload),0)+payload
 ip=struct.pack('!BBHHHBBH4s4s',0x45,0,20+len(udp),17,0,1,17,0,ip4(src),ip4(dst))
 ip=ip[:10]+struct.pack('!H',checksum(ip))+ip[12:]
 return ip+udp
def udp6(src,dst,payload,port=12345):
 udp=struct.pack('!HHHH',55555,port,8+len(payload),0)+payload
 pseudo=ip6(src)+ip6(dst)+struct.pack('!I3xB',len(udp),17)
 udp=udp[:6]+struct.pack('!H',checksum(pseudo+udp) or 0xffff)+udp[8:]
 return struct.pack('!IHBB16s16s',0x60000000,len(udp),17,1,ip6(src),ip6(dst))+udp
def mac(dev):return fcntl.ioctl(socket.socket(socket.AF_INET,socket.SOCK_DGRAM),0x8927,struct.pack('256s',dev.encode()))[18:24]
def packet(dev):
 s=socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(3));s.bind((dev,0));s.setblocking(False);return s
def drain(s):
 while True:
  try:s.recv(65535)
  except BlockingIOError:return
def checkrecv(s,needle,timeout=.4):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  if select.select([s],[],[],max(0,end-time.monotonic()))[0]:
   p=s.recv(65535)
   if needle in p:return True
 return False
run('ip','link','set','lo','up')
run('ip','link','add','br-iptv','type','bridge','mcast_snooping','1' if mode=='trunk' else '0','mcast_querier','1' if mode=='trunk' else '0')
wire='ct-iptv-lan' if mode=='trunk' else 'lan1'
ports=['ct-iptv-svc','ct-iptv-mc',wire]
igport='ct-iptv-svc' if mode=='trunk' else 'ct-iptv-igmp'
if mode=='dedicated':ports.extend(['lan2',igport])
peers={}
for n,p in enumerate(ports):
 peer='p%d'%n
 run('ip','link','add',p,'type','veth','peer','name',peer)
 run('ip','link','set',p,'master','br-iptv');run('ip','link','set',p,'up');run('ip','link','set',peer,'up');peers[p]=peer
run('ip','link','set','br-iptv','up')
run('ip','addr','add','10.99.0.2/24','dev','br-iptv')
run('ip','addr','add','fe80::1234/64','dev','br-iptv','nodad')
run('nft','-f',nft)
if mode=='trunk':
 for grp in ['239.1.2.3','ff3e::1234']:
  run('bridge','mdb','add','dev','br-iptv','port',wire,'grp',grp,'permanent')
socks={k:packet(v) for k,v in peers.items()}
def inject(iface,family,src,dst,token,dstmac=None):
 peer=peers[iface]
 if family==4:
  dstmac=dstmac or b'\x01\x00\x5e'+bytes([int(dst.split('.')[1])&127])+bytes(map(int,dst.split('.')[2:]))
  frame=dstmac+mac(peer)+b'\x08\x00'+udp4(src,dst,token)
 else:
  dstmac=dstmac or b'\x33\x33'+ip6(dst)[-4:]
  frame=dstmac+mac(peer)+b'\x86\xdd'+udp6(src,dst,token)
 socks[iface].send(frame)
a=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);a.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);a.bind(('',12345));a.setsockopt(socket.IPPROTO_IP,socket.IP_ADD_MEMBERSHIP,ip4('239.1.2.3')+ip4('10.99.0.2'));a.setblocking(False)
b=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM);b.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1);b.bind(('::',12345));b.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_JOIN_GROUP,ip6('ff3e::1234')+struct.pack('@I',socket.if_nametoindex('br-iptv')));b.setblocking(False)
for fam,sock,src,dst in [(4,a,'10.99.0.3','239.1.2.3'),(6,b,'fe80::42','ff3e::1234')]:
 tok=b'operator-multicast-%d'%fam;inject('ct-iptv-mc',fam,src,dst,tok)
 assert checkrecv(sock,tok),('relay cannot receive operator multicast',fam)
 assert checkrecv(socks[wire],tok),('STB cannot receive same multicast',fam)
 tok=b'stb-multicast-%d'%fam;inject(wire,fam,src,dst,tok)
 assert not checkrecv(sock,tok),('untrusted STB multicast leaked to relay',fam)
 tok=b'unicast-%d'%fam;inject('ct-iptv-svc',fam,src,'10.99.0.2' if fam==4 else 'fe80::1234',tok,dstmac=mac('br-iptv'))
 assert not checkrecv(sock,tok),('unicast service leaked to relay',fam)
# Local IGMP join generated as an actual kernel packet must only exit selected membership VLAN.
for v in socks.values():drain(v)
c=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);c.setsockopt(socket.IPPROTO_IP,socket.IP_ADD_MEMBERSHIP,ip4('239.19.37.42')+ip4('10.99.0.2'))
report=ip4('239.19.37.42')
assert checkrecv(socks[igport],report,1.5),'membership did not reach designated upstream'
for p,sock in socks.items():
 if p!=igport:assert not checkrecv(sock,report,.2),('membership leaked to nonselected port',p)
for v in socks.values():drain(v)
c6=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM);c6.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_JOIN_GROUP,ip6('ff3e::29:37')+struct.pack('@I',socket.if_nametoindex('br-iptv')))
report=ip6('ff3e::29:37')
assert checkrecv(socks[igport],report,1.5),'MLD membership did not reach designated upstream'
for p,sock in socks.items():
 if p!=igport:assert not checkrecv(sock,report,.2),('MLD leaked to nonselected port',p)
print('PASS packet relay and IGMP/MLD membership',mode)
