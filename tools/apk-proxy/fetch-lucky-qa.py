#!/usr/bin/env python3
"""Obtain the optional Lucky QA fixture from its real signed HTTPS feed.
The runner's host APK wget occasionally truncates raw GitHub downloads.
Use curl's bounded retries for transport only. Keep the signed source,
exact allowlist, package signatures, signed-index identity/size/ADB hashes;
target APK's actual HTTPS/proxy/fetch behavior is still tested separately.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

NAMES = {'lucky', 'luci-app-lucky', 'luci-i18n-lucky-zh-cn'}

def run(*args):
    subprocess.run(list(map(str,args)),check=True)

def dump(apk,p):
    return json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))

def require(ok,reason):
    if not ok: raise RuntimeError(reason)

def fetch(apk,config,key,out):
    cfg=json.loads(config.read_text());base=cfg['base_url']
    require(base=='https://raw.githubusercontent.com/Snowail/PonWrt-Firmware-with-Autoupdater/lucky-apk-v1/aarch64_cortex-a53','unapproved Lucky QA feed')
    require(key.is_file() and not key.is_symlink(),'missing actual image Lucky public key')
    out.mkdir(parents=True,exist_ok=True)
    require(not list(out.iterdir()),'Lucky QA output must be empty')
    with tempfile.TemporaryDirectory(prefix='lucky-qa-',dir=out.parent) as td:
        temp=Path(td);keys=temp/'keys';keys.mkdir();shutil.copyfile(key,keys/'ponwrt-lucky-v1.pem')
        def download(name):
            p=temp/name
            run('curl','-fLsS','--retry','6','--retry-all-errors','--connect-timeout','15','--max-time','180',base+'/'+name,'-o',p)
            return p
        index=download('packages.adb');run(apk,'--keys-dir',keys,'verify',index)
        rows=dump(apk,index)['packages']
        require(len(rows)==3 and {r['name'] for r in rows}==NAMES,'Lucky QA feed allowlist mismatch')
        apks=[]
        for row in rows:
            name,version,arch=row['name'],row['version'],row['arch']
            require(re.fullmatch(r'[0-9A-Za-z.~+-]+',version) and arch in ('aarch64_cortex-a53','noarch'),'unexpected signed Lucky version/architecture')
            p=download(f'{name}-{version}.apk');run(apk,'--keys-dir',keys,'verify',p)
            info=dump(apk,p)['info']
            require((info['name'],info['version'],info['arch'])==(name,version,arch) and p.stat().st_size==row['file-size'],'Lucky QA package identity or size mismatch '+name)
            probe=temp/(name+'.probe.adb');run(apk,'--keys-dir',keys,'mkndx','--output',probe,p)
            entries=dump(apk,probe)['packages'];require(len(entries)==1 and entries[0]['hashes']==row['hashes'],'Lucky QA package/index ADB mismatch '+name)
            apks.append(p)
        for p in apks+[index]:shutil.copyfile(p,out/p.name)
    print('PASS live official Lucky signed index and all three signed APKs, exact ADB hashes and sizes via HTTPS')

if __name__=='__main__':
    fetch(*map(Path,sys.argv[1:]))
