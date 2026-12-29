#!/usr/bin/env python3
"""Stage a narrowly locked signed-index ARM64 formatter closure; never fetch kmods."""
import argparse, hashlib, json, os, shutil, subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(v,msg):
    if not v:raise RuntimeError(msg)
def run(*args):subprocess.run([str(x) for x in args],check=True)
def dump(apk,p):return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
def owns(pkg):
    return {'/'.join(filter(None,[d.get('name'),f['name']])) for d in pkg['paths'] for f in d.get('files',[])}
def check_paths(payload,paths):
    for path,info in paths.items():
        p=payload/path
        if 'link' in info:need(p.is_symlink() and str(p.readlink())==info['link'],'link drift '+path)
        else:need(p.is_file() and not p.is_symlink() and sha(p)==info['sha256'],'native binary drift '+path)
def stage(ib,feed,work,offline=None):
    ib,feed,work=map(Path.resolve,(ib,feed,work));offline=offline.resolve() if offline else None
    need(os.environ.get('PONWRT_PIN',LOCK['ponwrt_pin'])==LOCK['ponwrt_pin'],'PonWrt pin mismatch')
    apk=ib/'staging_dir/host/bin/apk';work.mkdir(parents=True,exist_ok=False);feed.mkdir(parents=True,exist_ok=True)
    keys=work/'keys';keys.mkdir();key=HERE.parent/'light-services/immortalwrt-snapshots.pem'
    need(sha(key)==LOCK['key_sha256'],'official key drift');shutil.copy2(key,keys/key.name)
    def get(url,dest,h,rel):
        if offline:shutil.copy2(offline/rel,dest)
        else:run('curl','-fLsS','--retry','3','--retry-all-errors','--connect-timeout','15','--max-time','180',url,'-o',dest)
        need(sha(dest)==h,'locked official bytes changed '+dest.name)
    indexes={}
    for group,r in LOCK['repositories'].items():
        p=work/(group+'.adb')
        get(r['url']+'/packages.adb',p,r['sha256'],'indexes/'+group+'.adb')
        run(apk,'--keys-dir',keys,'verify',p)
        indexes[group]={x['name']:x for x in dump(apk,p)['packages']}
    # The existing base comes from the independently verified V5 artifact.
    # Native library versions AND archive bytes are exact; no silent upgrades.
    native={};native_pins={};native_paths=set()
    all_new_paths={path for row in LOCK['packages'] for path in row['paths']}
    for p in (ib/'packages').glob('*.apk'):
        d=dump(apk,p);i=d['info'];n=i['name']
        need(n not in native,'duplicate native provider '+n);native[n]=(i,p)
        need(not (owns(d)&all_new_paths),'native path collision '+n)
    for p in feed.glob('*.apk'):
        d=dump(apk,p);need(not (owns(d)&all_new_paths),'staged path collision '+p.name)
        need(d['info']['name'] not in {r['name'] for r in LOCK['packages']},'already staged storage provider '+p.name)
    for row in LOCK['native']:
        n=row['name'];need(n in native,'missing reviewed native dependency '+n)
        i,p=native[n]
        need(all(i.get(k)==row.get(k) for k in ('name','version','arch','depends','provides')) and sha(p)==row['sha256'],'native version/ABI/source drift '+n)
        native_pins[n]=i['version']
    kernel=native['kernel'][0]['version'];kmods={}
    for n in LOCK['expected_kmods']:
        need(n in native,'missing supported native filesystem module '+n)
        i,p=native[n];need('kernel='+kernel in i.get('depends',[]),'filesystem kmod ABI mismatch '+n)
        kmods[n]=i['version']
    providers={};payload=work/'extracted';payload.mkdir()
    for row in LOCK['packages']:
        n=row['name'];v=row['version'];index=indexes[row['repository']].get(n,{})
        fields=('name','version','arch','depends','provides','hashes','file-size')
        need(all(index.get(k)==row[k] for k in fields),'official index row drift '+n)
        p=work/row['filename'];get(LOCK['repositories'][row['repository']]['url']+'/'+p.name,p,row['sha256'],'payloads/'+p.name)
        need(p.stat().st_size==row['file-size'],'provider file size drift '+n)
        d=dump(apk,p);info=d['info']
        need(all(info.get(k)==row[k] for k in ('name','version','arch','depends','provides')),'package metadata drift '+n)
        idx=work/(n+'.adb');run(apk,'mkndx','--allow-untrusted','--output',idx,p)
        entries=dump(apk,idx)['packages'];need(len(entries)==1 and all(entries[0].get(k)==row[k] for k in fields),'official ADB digest drift '+n)
        need(n not in native and not (feed/p.name).exists(),'provider collision '+n)
        need(owns(d)==set(row['paths'])|{'lib/apk/packages/'+n+'.list'},'unexpected payload paths '+n)
        run(apk,'--allow-untrusted','extract','--no-chown','--destination',payload,p)
        check_paths(payload,row['paths']);providers[n]=info
    # Verify full dependency closure of the four added packages. The virtual
    # libncursesw6 is provided by already installed libncurses6, not a new APK.
    all_info={**{n:native[n][0] for n in native_pins},**providers}
    virtual={x.split('=',1)[0]:n for n,i in all_info.items() for x in i.get('provides',[])}
    seen=set()
    def walk(n):
        if n in seen:return
        seen.add(n)
        for dep in all_info[n].get('depends',[]):
            need(dep in all_info or dep in virtual,'unreviewed closure dependency '+dep)
            walk(dep if dep in all_info else virtual[dep])
    for n in providers:walk(n)
    for row in LOCK['packages']:shutil.copy2(work/row['filename'],feed/row['filename'])
    pins={**native_pins,**kmods,**{n:i['version'] for n,i in providers.items()}}
    (work/'pins.txt').write_text(''.join(n+'='+v+'\n' for n,v in sorted(pins.items())))
    (work/'attestation.json').write_text(json.dumps({'schema':1,'kernel_abi':kernel,'pins':pins,'closure':sorted(seen),'compressed_bytes':sum(x['file-size'] for x in LOCK['packages'])},indent=2,sort_keys=True)+'\n')
    print('PASS signed storage format providers, exact native dependency closure, no new kmods; new APK bytes:',sum(x['file-size'] for x in LOCK['packages']))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('ib',type=Path);p.add_argument('feed',type=Path);p.add_argument('work',type=Path);p.add_argument('--offline',type=Path);a=p.parse_args();stage(a.ib,a.feed,a.work,a.offline)
