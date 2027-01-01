#!/usr/bin/env python3
"""Real target nixio POSIX locks in a disposable host directory."""
import argparse,os,pathlib,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('--rootfs',type=pathlib.Path,required=True);p.add_argument('--qemu',default='/usr/bin/qemu-aarch64-static');a=p.parse_args()
R=pathlib.Path(__file__).resolve().parents[1]
lua=[a.qemu,'-L',str(a.rootfs),str(a.rootfs/'usr/bin/lua5.1')]
env=dict(os.environ,LUA_PATH=str(a.rootfs/'usr/lib/lua/?.lua')+';'+str(a.rootfs/'usr/lib/lua/?/init.lua')+';;',
 LUA_CPATH=str(a.rootfs/'usr/lib/lua/?.so')+';;')
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);core=d/'core.lock';mirror=d/'mirror';mirror.mkdir(mode=0o700)
 lock=mirror/'lock';state=mirror/'state'
 source=(R/'overlay/usr/libexec/ponwrt-wired-lock.lua').read_text()
 source=source.replace('/var/lock/ponwrt-multiwan.lock',str(core)).replace('/tmp/ponwrt-mirror',str(mirror)).replace('uid==0','uid=='+str(os.getuid()))
 source=source.replace('/usr/libexec/rpcd/ponwrt.local private wired_apply','printf OK').replace('/usr/libexec/rpcd/ponwrt.local private usb_apply','printf USB').replace('/usr/libexec/rpcd/ponwrt.local private draft','printf DRAFT')
 script=d/'wrapper.lua';script.write_text(source)
 def run(action='wired_apply'):return subprocess.run(lua+[str(script),action],env=env,text=True,capture_output=True,check=True).stdout
 assert run()=='OK' and run('usb_apply')=='USB' and run('draft')=='DRAFT'
 for path,expected in ((core,'多线路管理正在更新'),(lock,'端口镜像正在更新')):
  holder=d/'hold.lua'
  holder.write_text("local nx=require'nixio';local f=nx.open(arg[1],'a','600');assert(f:lock('tlock',0));print('locked');io.flush();io.read()")
  proc=subprocess.Popen(lua+[str(holder),str(path)],env=env,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  try:
   assert proc.stdout.readline().strip()=='locked'
   assert expected in run()
   if path==core:assert expected in run('usb_apply') and expected in run('draft')
   if path==lock:assert run('usb_apply')=='USB' and run('draft')=='DRAFT'
  finally:
   proc.stdin.write('\n');proc.stdin.flush();proc.wait(timeout=10)
  assert run()=='OK'
 state.write_text('{}');state.chmod(0o644)
 assert '端口镜像配置不可用' in run()
 state.unlink();state.symlink_to(core)
 assert '端口镜像配置不可用' in run()
 print('PASS ARM64 nixio core/mirror lock contention, no deadlock, release on exit, unsafe state rejection')
