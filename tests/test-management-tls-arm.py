#!/usr/bin/env python3
"""Disposable, isolated ARM64 userland fixture. No access to a target router."""
import argparse,os,shutil,socket,subprocess,tempfile
from pathlib import Path
def port():
 with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def main():
 p=argparse.ArgumentParser();p.add_argument('rootfs',type=Path);p.add_argument('qemu',type=Path);p.add_argument('--fast-crypto',action='store_true');a=p.parse_args()
 r=a.rootfs.resolve();q=a.qemu.resolve()
 with tempfile.TemporaryDirectory(prefix='tls-fixture-')as td:
  t=Path(td);old=os.umask(0o077)
  try:
   for d in ('etc/config','var/run','uci-save','doc'):(t/d).mkdir(parents=True)
   shutil.copyfile(r/'etc/config/uhttpd',t/'etc/config/uhttpd')
   (t/'etc/config/system').write_text("config system\n option hostname router\n")
   (t/'etc/config/dhcp').write_text("config dnsmasq\n option domain lan\n option local /lan/\n option expandhosts 1\n")
   (t/'etc/config/network').write_text("config device 'br'\n option type bridge\n option name br-lan\n list ports lan1\n list ports lan2\nconfig interface lan\n option device br-lan\n option proto static\nconfig interface wan\n option device pon0.81\n option proto pppoe\n")
   (t/'etc/config/firewall').write_text("config zone\n option name lan\n list network lan\nconfig zone\n option name wan\n list network wan\n list network wan6\n")
   (t/'doc/index.html').write_text('fixture only');(t/'doc').chmod(0o755);(t/'doc/index.html').chmod(0o644)
   if a.fast_crypto:
    native=subprocess.check_output([q,'-L',r,r/'usr/bin/openssl','version']).splitlines()[0]
    host=subprocess.check_output(['/usr/bin/openssl','version']).splitlines()[0]
    assert host==native, (host,native)
   tls_port, http_port=port(),port()
   while tls_port==http_port:http_port=port()
   env={**os.environ,'TLS_ROOTFS':str(r),'TLS_QEMU':str(q),'TLS_FIXTURE':td,'TLS_FAST_CRYPTO':'1' if a.fast_crypto else '0','TLS_PORT':str(tls_port),'TLS_HTTP_PORT':str(http_port),'LUA_PATH':str(Path(__file__).resolve().parents[1]/'overlay/usr/lib/lua/?.lua')+';'+str(r/'usr/lib/lua/?.lua')+';'+str(r/'usr/lib/lua/?/init.lua')+';;','LUA_CPATH':str(r/'usr/lib/lua/?.so')+';;'}
   subprocess.run([q,'-L',r,r/'usr/bin/lua5.1','tests/test-management-tls-arm.lua'],check=True,env=env,timeout=600)
  finally:
   pid=t/'uhttpd.pid'
   if pid.is_file():
    try:os.kill(int(pid.read_text().strip()),15)
    except (ProcessLookupError,ValueError):pass
   os.umask(old)
if __name__=='__main__':main()
