#!/usr/bin/env python3
"""Actual ARM64 native disk tools on *disposable regular sparse images only*.
Never use /dev or loop nodes. Verify production layout generator's partition
tables and native filesystem magic through the controller's held-FD path.
"""
import argparse,json,os,pathlib,subprocess,tempfile,shutil
p=argparse.ArgumentParser();p.add_argument('rootfs',type=pathlib.Path);p.add_argument('qemu',type=pathlib.Path);p.add_argument('--providers',type=pathlib.Path,required=True);a=p.parse_args()
root,q,providers=map(pathlib.Path.resolve,(a.rootfs,a.qemu,a.providers));repo=pathlib.Path(__file__).resolve().parents[1]
mb=1048576
env=dict(os.environ,LUA_PATH=f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;{root}/usr/lib/lua/?/init.lua;;',LUA_CPATH=f'{root}/usr/lib/lua/?.so;;',LC_ALL='C')
lua=[str(q),'-L',str(root),str(root/'usr/bin/lua5.1')]
def plan(kind,layout):
 code='local J=require("luci.jsonc");local M=require("luci.ponwrt_disks");local r,s=M.layout({bytes=256*1024^2,logical=512},'+json.dumps(kind)+','+json.dumps(layout)+');print(J.stringify({rows=r,input=s}))'
 return json.loads(subprocess.check_output(lua+['-e',code],env=env))
def execute(tool,args,fd,stdin=None,code=0):
 paths={'sfdisk':providers/'usr/sbin/sfdisk','mkfs.exfat':providers/'usr/sbin/mkfs.exfat','mkfs.fat':providers/'usr/sbin/mkfs.fat','mkfs.ext4':root/'usr/sbin/mkfs.ext4'}
 binpath=paths[tool];assert binpath.is_file(),binpath
 command=[str(q),'-L',str(root),'-E','LD_LIBRARY_PATH='+str(providers/'usr/lib')+':'+str(root/'usr/lib'),str(binpath),*args]
 res=subprocess.run(command,input=stdin,pass_fds=(fd,),capture_output=True,env=env,timeout=120)
 assert res.returncode==code,(tool,res.returncode,res.stdout[-1000:],res.stderr[-1000:])
 return res.stdout,res.stderr
with tempfile.TemporaryDirectory(prefix='ponwrt-disk-native-') as td:
 d=pathlib.Path(td)
 for kind,layout in [('gpt','64:ext4,64:exfat,64:fat32'),('dos','64:ext4,64:exfat,64:fat32'),('gpt',''),('dos','')]:
  f=d/(kind+('-empty' if not layout else '-filled')+'.img')
  with f.open('w+b') as fd:
   fd.truncate(256*mb);fd.flush()
   target=f'/proc/{os.getpid()}/fd/{fd.fileno()}'
   # First verify recognized empty-table failure, then use exact production script.
   _,stderr=execute('sfdisk',['--json',target],fd.fileno(),code=1)
   assert b'does not contain a recognized partition table' in stderr
   spec=plan(kind,layout)
   execute('sfdisk',['--lock=nonblock','--wipe','always','--wipe-partitions','always',target],fd.fileno(),spec['input'].encode())
   raw,_=execute('sfdisk',['--json',str(f)],fd.fileno())
   pt=json.loads(raw)['partitiontable'];assert pt['label']==kind
   rows=spec['rows'] or [];parts=pt.get('partitions',[])
   assert len(parts)==len(rows)
   for observed,expected in zip(parts,rows):
    assert observed['start']==expected['start'] and observed['size']==expected['size'],(observed,expected)
    assert observed['type'].lower().lstrip('0')==expected['type'].lower().lstrip('0')
 for fmt,tool,args,offset,signature in [
 ('ext4','mkfs.ext4',['-F','-E','nodiscard,lazy_itable_init=1,lazy_journal_init=1'],1080,b'\x53\xef'),
 ('exfat','mkfs.exfat',['-P','none','-K'],3,b'EXFAT   '),
 ('fat32','mkfs.fat',['-F','32'],82,b'FAT32   ')]:
  f=d/(fmt+'.img')
  with f.open('w+b') as fd:
   fd.truncate(128*mb);fd.flush()
   target=f'/proc/{os.getpid()}/fd/{fd.fileno()}'
   execute(tool,[*args,target],fd.fileno())
   fd.seek(offset);assert fd.read(len(signature))==signature,fmt
 # Formatting an already formatted filesystem must be explicit and functional.
 f=d/'reformat.img'
 with f.open('w+b') as fd:
  fd.truncate(128*mb);fd.flush();target=f'/proc/{os.getpid()}/fd/{fd.fileno()}'
  for tool,args,offset,signature in [('mkfs.ext4',['-F','-E','nodiscard,lazy_itable_init=1,lazy_journal_init=1'],1080,b'\x53\xef'),('mkfs.exfat',['-P','none','-K'],3,b'EXFAT   '),('mkfs.fat',['-F','32'],82,b'FAT32   '),('mkfs.ext4',['-F','-E','nodiscard,lazy_itable_init=1,lazy_journal_init=1'],1080,b'\x53\xef')]:
   stdout,stderr=execute(tool,[*args,target],fd.fileno())
   observed=os.pread(fd.fileno(),len(signature),offset);assert observed==signature,(tool,observed,stdout,stderr)
   # Probe against ambiguity/stale signatures after each rewrite, not just magic.
   if shutil.which('blkid'):
    probed=subprocess.check_output(['blkid','-p','-o','value','-s','TYPE',str(f)],text=True).strip()
    assert probed=={'mkfs.ext4':'ext4','mkfs.exfat':'exfat','mkfs.fat':'vfat'}[tool],(tool,probed)
print('PASS exact ARM64 native sfdisk GPT/DOS extents and empty tables; ext4/exFAT/FAT32 boot signatures via held parent FD on disposable sparse images only')
