import socket,struct,sys
host,name,typ,proto,expected,*source=sys.argv[1:]
question=b''.join(bytes([len(x)])+x.encode() for x in name.split('.'))+b'\0'+struct.pack('!HH',int(typ),1)
req=struct.pack('!HHHHHH',0x1288,0x100,1,0,0,0)+question
sock=socket.socket(socket.AF_INET6 if ':' in host else socket.AF_INET,socket.SOCK_STREAM if proto=='tcp' else socket.SOCK_DGRAM)
sock.settimeout(3)
if source:sock.bind(('::' if ':' in host else '0.0.0.0',int(source[0])))
sock.connect((host,53))
if proto=='tcp':
 sock.sendall(struct.pack('!H',len(req))+req)
 z=sock.recv(2);size=struct.unpack('!H',z)[0];buf=b''
 while len(buf)<size:buf+=sock.recv(size-len(buf))
else:sock.send(req);buf=sock.recv(4096)
_,flags,qd,an,*_=struct.unpack_from('!HHHHHH',buf)
assert flags&15==0,(name,flags,buf)
def skip(i):
 while True:
  c=buf[i];i+=1
  if c==0:return i
  if c&0xc0==0xc0:return i+1
  i+=c
i=12
for _ in range(qd):i=skip(i)+4
ips=[]
for _ in range(an):
 i=skip(i);t,cl,ttl,n=struct.unpack_from('!HHIH',buf,i);i+=10
 if t==int(typ):ips.append(socket.inet_ntop(socket.AF_INET if t==1 else socket.AF_INET6,buf[i:i+n]))
 i+=n
assert expected in ips,(host,name,typ,proto,expected,ips)
print('PASS',host,name,typ,proto,ips,flush=True)
