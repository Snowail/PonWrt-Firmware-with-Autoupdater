#!/usr/bin/env python3
"""Read-only native r4 -> r5 MD lab source preflight, not build authorization."""
import argparse, hashlib, json, pathlib, re, shutil, subprocess, tempfile
P=pathlib.Path
HOME=P.home()/'ponwrt'
REPO=HOME/'graphite-next-local'
NATIVE=HOME/'v08-kernel-953-skyhigh/src'
OLD=HOME/'v1-native-kernel-prep/native-a3b2f066d88df1c36e398c60d4e8ea3d380c5c73-an7581'
K=NATIVE/'build_dir/target-aarch64_cortex-a53_musl/linux-airoha_an7581/linux-6.18.67'
BASE='c2dec6dfb81255ba739eec13f186573318316fb8'
PON='2f248394e62648800ef8d03ded623eb6d6059597'
PREF='tools/release-v1/kernel/optional/'
PATCHES=[('999-z20-qdma-g2-observe.patch',PREF+'qdma-g2-observe.patch'),
('999-z21-qdma-g2-activation-lab.patch',PREF+'qdma-g2-activation-lab.patch'),
('999-z22-qdma-g2-pon-owner-lab.patch',PREF+'qdma-g2-pon-owner-lab.patch')]
def sha(p):
 with P(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def cmd(*args,**kw):return subprocess.check_output(list(map(str,args)),**kw)
def git(repo,*args):return cmd('git','-C',repo,*args,text=True).strip()
def file(rev,rel):return cmd('git','-C',REPO,'show',rev+':'+rel)
def main():
 a=argparse.ArgumentParser();a.add_argument('rev');a.add_argument('--dual',action='append',default=[],help='explicit FILE=repo-relative PATCH; ordered after QDMA if jointly applicable')
 x=a.parse_args();rev=x.rev
 assert re.fullmatch('[0-9a-f]{40}',rev) and git(REPO,'rev-parse',rev+'^{commit}')==rev
 assert git(NATIVE,'rev-parse','HEAD')==BASE and git(NATIVE/'feeds/pon_drivers','rev-parse','HEAD')==PON
 lock=json.loads((REPO/'tools/release-v1/assembly/approved-r4.json').read_text())['an7581']
 proof=json.loads((OLD/'local-v6-base-proof.json').read_text())
 assert sha(OLD/'local-v6-base-proof.json')==lock['proof']
 assert sha(OLD/'imagebuilder.tar.zst')==lock['ib']
 subprocess.run(['sha256sum','--quiet','-c','sha256sums'],cwd=OLD,check=True)
 assert sha(K/'arch/arm64/boot/Image')==lock['kernel']
 assert sha(K/'.config')==proof['config_sha256']
 assert (NATIVE/'staging_dir/target-aarch64_cortex-a53_musl/kernel.version').read_text().strip()==lock['abi']
 assert 'LINUX_RELEASE?=4\n' in (NATIVE/'include/kernel-version.mk').read_text()
 assert 'CONFIG_TARGET_airoha_an7581=y\n' in (NATIVE/'.config').read_text()
 assert not any((NATIVE/'bin').rglob('*sysupgrade*'))
 assert len(list((NATIVE/'bin').rglob('kmod-*.apk')))==139
 patches=PATCHES.copy()
 for s in x.dual:
  n,rel=s.split('=',1);assert re.fullmatch(r'999-z[2-9][0-9][-a-zA-Z0-9.]+\.patch',n) and n>PATCHES[-1][0]
  assert rel.startswith('tools/release-v1/kernel/') and rel.endswith('.patch') and '..' not in P(rel).parts
  patches.append((n,rel))
 assert [n for n,_ in patches]==sorted(set(n for n,_ in patches))
 paths=set(); blobs=[]
 for n,rel in patches:
  assert not (NATIVE/'target/linux/airoha/patches-6.18'/n).exists(),n
  b=file(rev,rel);blobs.append((n,rel,b))
  for m in re.finditer(rb'^(?:--- a/|\+\+\+ b/)([^\t\n ]+)',b,re.M):
   path=P(m[1].decode());assert not path.is_absolute() and '..' not in path.parts
   paths.add(path)
 assert len(paths)>=5
 # Temporary tiny exact copy of affected r4 kernel source, with strict patch application.
 with tempfile.TemporaryDirectory(prefix='graphite-r5-preflight-') as t:
  t=P(t)
  for path in paths:
   src=K/path;dst=t/path
   if src.is_file():dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
  for n,rel,b in blobs:
   subprocess.run(['patch','--batch','--forward','--fuzz=0','-p1'],cwd=t,input=b,check=True,stdout=subprocess.DEVNULL)
   print(n,hashlib.sha256(b).hexdigest(),rel)
 # Real board-only DTS, never the shared common dtsi.
 dts=NATIVE/'target/linux/airoha/dts/an7581-nokia_xg-040g-md-ubi.dts'
 assert '"nokia,xg-040g-md-ubi"' in dts.read_text() and 'graphite,lab-qdma' not in dts.read_text()
 assert 'eth: ethernet@1fb50000' in (dts.parent/'an7581.dtsi').read_text()
 assert not any('graphite,lab-qdma' in p.read_text() for p in dts.parent.glob('*.dts*'))
 print('PASS strict layered patch application, r4 immutable proof, source and native ABI; no build or native tree mutation')
 if not x.dual:print('NOTICE: dual fence not supplied; this is not final combined preflight')
if __name__=='__main__':main()
