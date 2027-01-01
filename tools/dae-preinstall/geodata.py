"""Package immutable MetaCubeX release files instead of independent upstream v2ray defaults."""
import json, hashlib, os, shutil, subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'inputs.json').read_text())['metacubex_geodata']
NOTICE="""Unmodified MetaCubeX/meta-rules-dat release assets.
Release commit {commit}; published {date}.
Source and build recipe: https://github.com/MetaCubeX/meta-rules-dat/tree/{source}
GPL-3.0: https://github.com/MetaCubeX/meta-rules-dat/blob/{source}/LICENSE
GeoIP data relayed from https://github.com/Loyalsoldier/geoip (CC-BY-SA-4.0 and GPL-3.0).
This product includes GeoLite2 data created by MaxMind, available from https://www.maxmind.com.
GeoSite inputs: https://github.com/v2fly/domain-list-community (MIT);
https://github.com/felixonmars/dnsmasq-china-list (WTFPL-2);
https://github.com/crazy-max/WindowsSpyBlocker (MIT);
https://github.com/XIU2/TrackersListCollection (GPL-3.0);
https://github.com/gfwlist/gfwlist and https://github.com/xishang0128/rules.
The data files are independently distributed and remain unmodified.
"""
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify_asset(p,row):
    if not p.is_file() or p.is_symlink() or p.stat().st_size!=row['size'] or sha(p)!=row['sha256']:
        raise RuntimeError('MetaCubeX asset mismatch '+row['name'])
def stage_asset(apk,name,out,work,offline=None):
    row=LOCK['assets'][name]; filename=row['name']
    payload=work/(name+'-metacubex');dest=payload/'usr/share/v2ray'/filename
    dest.parent.mkdir(parents=True)
    url='https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/'+LOCK['release_commit']+'/'+filename
    if offline:shutil.copyfile(offline/filename,dest)
    else: subprocess.run(['curl','--disable','--proto','=https','--proto-redir','=https','--max-redirs','4','-fLsS','--retry','3','--max-time','180',url,'-o',dest],check=True)
    verify_asset(dest,row);dest.chmod(0o644)
    license_path=payload/'usr/share/licenses'/name/'NOTICE';license_path.parent.mkdir(parents=True)
    license_path.write_text(NOTICE.format(commit=LOCK['release_commit'],source=LOCK['source_commit'],date=LOCK['release_date']))
    for lic,h in LOCK['license_sha256'].items():
        src=HERE/'geodata-licenses'/lic
        if sha(src)!=h:raise RuntimeError('license source mismatch '+lic)
        shutil.copyfile(src,license_path.parent/lic)
        (license_path.parent/lic).chmod(0o644)
    metadata=payload/'usr/share/ponwrt/geodata'/filename.replace('.dat','.json');metadata.parent.mkdir(parents=True)
    metadata.write_text(json.dumps({'source':'MetaCubeX','date':LOCK['release_epoch'],'sha256':row['sha256'],'size':row['size']},sort_keys=True)+'\n')
    for f in (license_path,metadata):f.chmod(0o644)
    for f in (dest,license_path,metadata):os.utime(f,(LOCK['release_epoch'],)*2)
    archive=out/(name+'-'+LOCK['version']+'.apk')
    if archive.exists():raise RuntimeError('duplicate MetaCubeX package')
    host=Path(apk).resolve().parent.parent
    args=[host/'bin/fakeroot','--',apk,'mkpkg','-I','name:'+name,'-I','version:'+LOCK['version'],'-I','arch:noarch','-I','depends:libc','-I','license:'+row['license'],'-I','origin:metacubex-meta-rules-dat','-I','url:'+LOCK['repository'],'-I','description:MetaCubeX full '+filename+' (DAE-compatible)','-F',payload,'-o',archive]
    subprocess.run([str(x) for x in args],check=True,env={**os.environ,'STAGING_DIR_HOST':str(host)})
    return {'version':LOCK['version'],'source':'pinned-metacubex','archive_sha256':sha(archive)}
