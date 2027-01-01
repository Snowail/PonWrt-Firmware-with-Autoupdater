#!/usr/bin/env python3
import socket, struct, subprocess, time
import sys
BIN=sys.argv[1]
def packet(dst,src,vid,tag,code=7):
    payload=struct.pack('!HH',0x0103,len(tag))+tag
    return dst+src+struct.pack('!HHH',0x8100,vid,0x8863)+struct.pack('!BBHH',0x11,code,0,len(payload))+payload+b'\0'*18
def probe(vid,valid,answers=True):
    with socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(3)) as s:
        s.bind(('sender0',0));s.settimeout(.1);s.setsockopt(263,8,1)
        p=subprocess.Popen([BIN,str(vid)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        seen=0;deadline=time.monotonic()+2
        while time.monotonic()<deadline and p.poll() is None:
            try:
                b,anc,flags,addr=s.recvmsg(2048,256)
                for lev,typ,data in anc:
                    if lev==263 and typ==8:
                        status,_,_,_,_,tci,tpid=struct.unpack('IIIHHHH',data[:20])
                        if status&16 and b[12:14]!=b'\x81\x00':b=b[:12]+struct.pack('!HH',tpid or 0x8100,tci)+b[12:]
            except TimeoutError:continue
            if b[12:14]!=b'\x81\x00' or b[16:18]!=b'\x88\x63' or b[19]!=9:continue
            seen+=1
            assert int.from_bytes(b[14:16],'big')&4095==vid
            tag=b[32:40]
            assert b[24:28]==b'\x01\x01\x00\x00' and b[28:32]==b'\x01\x03\x00\x08'
            if answers:
                src=b'\x02\x11\x22\x33\x44\x55';dst=b[6:12]
                s.send(packet(dst,src,vid,tag[::-1]))
                s.send(packet(dst,src,vid+1,tag))
                s.send(packet(dst,src,vid,tag,code=0x65))
                if valid:s.send(packet(dst,src,vid,tag))
        out,err=p.communicate(timeout=3)
        assert not out and not err,(out,err)
        assert seen==1,(vid,seen)
        assert p.returncode==(0 if valid else 1),(vid,p.returncode)
probe(81,True)
probe(82,False)
probe(83,False,False)
subprocess.run(['ip','link','add','link','pon0','name','vlan87','type','vlan','id','87'],check=True)
assert subprocess.run([BIN,'87']).returncode==3
subprocess.run(['ip','link','add','brprobe','type','bridge'],check=True)
subprocess.run(['ip','link','set','pon0','master','brprobe'],check=True)
assert subprocess.run([BIN,'88']).returncode==3
subprocess.run(['ip','link','set','pon0','nomaster'],check=True)
assert subprocess.run([BIN,'0']).returncode==2
assert subprocess.run([BIN,'4095']).returncode==2
assert subprocess.run([BIN,'1;sh']).returncode==2
print('PASS one PADI, matching PADO, wrong VID/HostUniq/code and no-response negative controls, active VLAN skip, no stdout, VID validation')
