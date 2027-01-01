#!/usr/bin/env python3
"""Optional CI gate for real kernel partition ioctls on a freshly allocated
disposable loop. NEVER run on a self-hosted runner or any user device.
Production USB proof deliberately refuses loop devices; this gate covers the
native command/held-FD/ioctl boundary, not physical USB hotplug.
"""
import argparse,json,os,pathlib,re,stat,subprocess,tempfile,time
p=argparse.ArgumentParser();p.add_argument('rootfs',type=pathlib.Path);p.add_argument('qemu',type=pathlib.Path);p.add_argument('--isolated-runner',action='store_true');a=p.parse_args()
assert a.isolated_runner and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','requires explicit ephemeral GitHub-hosted runner'
assert os.geteuid()==0,'run as root on ephemeral CI only'
root,q=map(pathlib.Path.resolve,(a.rootfs,a.qemu))
mb=1048576
env=dict(os.environ,LC_ALL='C')
def sh(*argv):return subprocess.check_output(argv,env=env,text=True).strip()
def run(tool,args,fd,stdin=None):
 cmd=[str(q),'-L',str(root),'-E','LD_LIBRARY_PATH='+str(root/'usr/lib'),str(root/'usr/sbin'/tool),*args]
 r=subprocess.run(cmd,input=stdin,pass_fds=(fd,),capture_output=True,env=env,timeout=120)
 assert r.returncode==0,(tool,r.returncode,r.stdout[-1000:],r.stderr[-1000:])
 return r.stdout
def dev_id(p):
 info=p.stat();assert stat.S_ISBLK(info.st_mode),p
 return f'{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}'
def unmounted(ids):
 for l in pathlib.Path('/proc/self/mountinfo').read_text().splitlines():
  assert l.split()[2] not in ids,'disposable test loop unexpectedly mounted'
 for l in pathlib.Path('/proc/swaps').read_text().splitlines()[1:]:
  node=pathlib.Path(l.split()[0])
  if node.exists() and stat.S_ISBLK(node.stat().st_mode):assert dev_id(node) not in ids,'disposable loop used for swap'
with tempfile.TemporaryDirectory(prefix='ponwrt-ci-disposable-') as td:
 image=pathlib.Path(td)/'loop.img';image.touch();image.chmod(0o600)
 with image.open('r+b') as f:f.truncate(512*mb)
 assert stat.S_ISREG(image.stat().st_mode)
 loop=None
 def associated():
  return loop is not None and re.fullmatch('/dev/loop[0-9]+',str(loop)) and pathlib.Path(sh('losetup','--list','--noheadings','--output','BACK-FILE',str(loop))).resolve()==image.resolve()
 try:
  loop=pathlib.Path(sh('losetup','--find','--show','--partscan','--nooverlap',str(image)))
  assert associated(),'allocated loop is not backed by only the disposable fixture'
  unmounted({dev_id(loop)})
  diskname=loop.name
  sys=pathlib.Path('/sys/class/block')/diskname
  assert (sys/'loop'/'backing_file').read_text().strip()==str(image),'sysfs backing file mismatch'
  fd=os.open(loop,os.O_RDWR|os.O_NONBLOCK)
  try:
   assert associated() and stat.S_ISBLK(os.fstat(fd).st_mode)
   fdpath=f'/proc/{os.getpid()}/fd/{fd}'
   if pathlib.Path(fdpath).stat().st_rdev!=loop.stat().st_rdev:raise AssertionError('held descriptor identity mismatch')
   # Identical production geometry and native safety flags, not --no-reread/force.
   plan=('label: gpt\nunit: sectors\n\n'+''.join(
       f'start={2048+i*131072},size=131072,type={typ}\n'
       for i,typ in enumerate(['0FC63DAF-8483-4772-8E79-3D69D8477DE4','EBD0A0A2-B9E5-4433-87C0-68B6B72699C7','EBD0A0A2-B9E5-4433-87C0-68B6B72699C7']))).encode()
   run('sfdisk',['--lock=nonblock','--wipe','always','--wipe-partitions','always',fdpath],fd,plan)
   table=json.loads(run('sfdisk',['--json',fdpath],fd))['partitiontable']
   assert table['label']=='gpt' and len(table['partitions'])==3
   for i,r in enumerate(table['partitions']):assert r['start']==2048+i*131072 and r['size']==131072
  finally:os.close(fd)
  # Kernel BLKRRPART must really have produced the three block partitions.
  ids={dev_id(loop)};parts=[]
  for i in (1,2,3):
   part=pathlib.Path(f'{loop}p{i}');sp=pathlib.Path('/sys/class/block')/part.name
   for _ in range(50):
    if sp.exists():break
    time.sleep(.1)
   assert sp.exists() and sp.resolve().parent==sys.resolve(),f'kernel did not expose {part.name}'
   assert int((sp/'start').read_text())==2048+(i-1)*131072 and int((sp/'size').read_text())==131072
   expected=(sp/'dev').read_text().strip()
   for _ in range(50):
    if part.exists():break
    time.sleep(.1)
   if not part.exists():
    # No udev? Use a private temporary node for the exact freshly allocated
    # partition major/minor, never an existing /dev node.
    part=pathlib.Path(td)/f'part{i}'
    major,minor=map(int,expected.split(':'));os.mknod(part,stat.S_IFBLK|0o600,os.makedev(major,minor))
   assert dev_id(part)==expected
   ids.add(expected);parts.append(part)
  unmounted(ids)
  for part,tool,args,offset,signature in zip(parts,['mkfs.ext4','mkfs.exfat','mkfs.fat'],
    [['-F','-E','nodiscard,lazy_itable_init=1,lazy_journal_init=1'],['-P','none','-K'],['-F','32']],
    [1080,3,82],[b'\x53\xef',b'EXFAT   ',b'FAT32   ']):
   assert associated() and dev_id(part) in ids;unmounted(ids)
   fd=os.open(part,os.O_RDWR|os.O_NONBLOCK)
   try:
    target=f'/proc/{os.getpid()}/fd/{fd}'
    assert pathlib.Path(target).stat().st_rdev==part.stat().st_rdev
    run(tool,[*args,target],fd)
    assert os.pread(fd,len(signature),offset)==signature,tool
   finally:os.close(fd)
  print('PASS physical kernel loop BLKRRPART/partition geometry and actual native ext4/exFAT/FAT32 held-FD block writes, disposable CI only; no claim of physical USB test')
 finally:
  if associated():sh('losetup','-d',str(loop))
