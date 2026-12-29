#!/usr/bin/env python3
"""Verify ImmortalWrt A53 signed repository and exact APK metadata before staging."""
import argparse,json,hashlib,sys,shutil,subprocess,os
from pathlib import Path
import harden
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(ok,m):
    if not ok:raise RuntimeError(m)
def run(*args):subprocess.run([str(x) for x in args],check=True)
def dump(apk,p):return json.loads(subprocess.check_output([apk,'adbdump','--format','json',str(p)]))
def stage(apk,base,files,out,work,offline=None):
    check(os.environ.get('PONWRT_PIN',LOCK['pin'])==LOCK['pin'],'unsupported ABI pin')
    for p in (work,out):p.mkdir(parents=True,exist_ok=True)
    kd=work/'keys';kd.mkdir(exist_ok=True)
    key=HERE/'immortalwrt-snapshots.pem';check(sha(key)==LOCK['public_key_sha256'],'key mismatch');shutil.copyfile(key,kd/key.name)
    def obtain(url,dest,h,local):
        if offline:shutil.copyfile(offline/local,dest)
        else:run('curl','-fLsS','--retry','3','--retry-all-errors','--connect-timeout','15','--max-time','180',url,'-o',dest)
        check(sha(dest)==h,'download hash mismatch '+str(dest))
    indexes={}
    for group,r in LOCK['repositories'].items():
        p=work/(group+'.adb');obtain(r['url']+'/packages.adb',p,r['index_sha256'],'imm-'+group+'.adb')
        run(apk,'--keys-dir',kd,'verify',p)
        indexes[group]={x['name']:x for x in dump(apk,p)['packages']}
    old={}
    for p in sorted(base.glob('*.apk')):
        i=dump(apk,p)['info'];old[i['name']]=i
    for n in ('kernel','libc','libopenssl3','libjson-c5','zlib','curl','resolveip','ucode-mod-math','luci-base'):
        check(n in old,'missing matching base dependency '+n)
    check('ip-full' in old or 'ip-tiny' in old,'missing matching IP utility')
    payload=work/'payload';payload.mkdir(exist_ok=True)
    pins={}
    for row in LOCK['packages']:
        group=row['repository'];n=row['name'];i=indexes[group].get(n,{})
        check((i.get('version'),i.get('arch'),i.get('hashes'),i.get('file-size'))==(row['version'],row['arch'],row['index_hash'],row['size']),'index package identity mismatch '+n)
        p=work/row['file'];obtain(LOCK['repositories'][group]['url']+'/'+row['file'],p,row['sha256'],row['file'])
        check(p.stat().st_size==row['size'],'package size mismatch '+n)
        a=dump(apk,p)['info']
        check((a['name'],a['version'],a['arch'],a.get('depends',[]))==(n,row['version'],row['arch'],row['depends']),'metadata mismatch '+n)
        probe=work/(n+'.adb');run(apk,'mkndx','--allow-untrusted','--output',probe,p)
        v=dump(apk,probe)['packages']
        check(len(v)==1 and v[0]['hashes']==row['index_hash'],'ADB digest mismatch '+n)
        # Do not replace any existing system library. Exactly matching
        # version may be reused from the checksum-verified local builder.
        if n in ('lldpd','libcap'):
            check(n not in old,'unexpected LLDP existing base replacement '+n)
        if n.startswith('libevent') and n in old:
            check(old[n]['version']==row['version'] and old[n]['arch']==row['arch'],'existing libevent ABI version mismatch '+n)
        else:
            check(not (out/p.name).exists(),'ambiguous package '+n)
            shutil.copyfile(p,out/p.name)
        # Static extraction after signed-index digest and full SHA checks.
        run(apk,'--allow-untrusted','extract','--no-chown','--destination',payload,p)
        pins[n]=row['version']
    for rel,h in LOCK['lldp_binary_sha256'].items():
        p=payload/rel;check(p.is_file() and not p.is_symlink() and sha(p)==h,'official LLDP runtime mismatch '+rel)
    for rel,target in LOCK['lldp_runtime_symlinks'].items():
        p=payload/rel;check(p.is_symlink() and str(p.readlink())==target,'official LLDP runtime symlink mismatch '+rel)
    hardened=work/'hardened';harden.make(payload,hardened)
    for rel,h in LOCK['hardened_payload_sha256'].items():
        p=hardened/rel;check(sha(p)==h,'hardened payload changed '+rel)
        dst=files/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dst);dst.chmod(p.stat().st_mode&0o777)
    for rel,h in LOCK['public_payload_sha256'].items():
        p=payload/rel;check(not p.is_symlink() and sha(p)==h,'public UI mismatch '+rel)
        dst=files/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dst);dst.chmod(0o644)
    (work/'pins.txt').write_text(''.join(n+'='+v+'\n' for n,v in sorted(pins.items())))
    print('PASS signed A53 indexes, exact APKs, neutral configs, bounded service changes, no old library replacements')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('apk');p.add_argument('base',type=Path);p.add_argument('files',type=Path);p.add_argument('out',type=Path);p.add_argument('work',type=Path);p.add_argument('--offline',type=Path);a=p.parse_args()
    stage(a.apk,a.base,a.files,a.out,a.work,a.offline)
