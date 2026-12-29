#!/usr/bin/env python3
"""Exact native uhttpd init owner guard. No keys are generated at assembly."""
import hashlib,json,subprocess,sys
from pathlib import Path
LOCK={
 'uhttpd':{'version':'2026.11.05~93b05e0b-r2','archive_sha256':'fcd74ec28d093a395a38433fbe79657040e9dfd7833d64da6588e68b46ea08a2'},
 'libustream-openssl20201210':{'version':'2026.03.01~99f1c0db-r1','archive_sha256':'ff69998fc72470d58c19b07600c7281b4066b5da5e3e8e9fbf39584960cdb893'}
}
REL='etc/init.d/uhttpd'
SRC='73acd8fda1e177cabb76276acee511aa076c4a2febcbb012e4e19ad4a81dc85c'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ck(v,why):
 if not v:raise RuntimeError(why)
def patch(s):
 a='\tconfig_get https "$cfg" listen_https\n\tconfig_get UHTTPD_KEY'
 b='''\tconfig_get https "$cfg" listen_https
\t# A PonWrt-owned certificate MUST have the verified independent LAN-only
\t# input guard before opening any HTTPS socket. Missing private keys must
\t# never trigger uhttpd's generic self-signed fallback for this owner.
\tlocal ponwrt_tls_owner
\tconfig_get ponwrt_tls_owner "$cfg" ponwrt_tls_owner
\tif [ "$ponwrt_tls_owner" = v1 ]; then
\t\t[ -x /usr/libexec/ponwrt-tls-control ] &&
\t\t\t/usr/libexec/ponwrt-tls-control start-check || https=""
\tfi
\tconfig_get UHTTPD_KEY'''
 ck(s.count(a)==1,'native TLS listener anchor drift');s=s.replace(a,b,1)
 a='\t\t\tconfig_foreach generate_keys cert\n'
 b='\t\t\t# Never synthesize replacement self-signed keys for managed ownership.\n\t\t\t[ "$ponwrt_tls_owner" = v1 ] || config_foreach generate_keys cert\n'
 ck(s.count(a)==1,'native generic key generation anchor drift');s=s.replace(a,b,1)
 a='\t\t[ -f "$UHTTPD_CERT" -a -f "$UHTTPD_KEY" ] && {\n'
 b='\t\t[ -f "$UHTTPD_CERT" -a -f "$UHTTPD_KEY" ] && { [ "$ponwrt_tls_owner" != v1 ] || [ -s "$UHTTPD_CERT" -a -s "$UHTTPD_KEY" ]; } && {\n'
 ck(s.count(a)==1,'native key existence anchor drift');s=s.replace(a,b,1)
 a='\t\tappend_bool "$cfg" redirect_https "-q" 0\n'
 b='''\t\tif [ "$ponwrt_tls_owner" != v1 ]; then
\t\t\tappend_bool "$cfg" redirect_https "-q" 0
\t\telse
\t\t\tlocal want_redirect
\t\t\tconfig_get_bool want_redirect "$cfg" redirect_https 0
\t\t\tif [ "$want_redirect" = 1 ] &&
\t\t\t\t/usr/libexec/ponwrt-tls-control redirect-check; then
\t\t\t\tprocd_append_param command -q
\t\t\tfi
\t\tfi
'''
 ck(s.count(a)==1,'native redirect anchor drift');return s.replace(a,b,1)
def stage(ib,files,work):
 ib,files,work=map(Path.resolve,(ib,files,work));work.mkdir(parents=True,exist_ok=False)
 apk=ib/'staging_dir/host/bin/apk';native={}
 for n,x in LOCK.items():
  p=ib/'packages'/(n+'-'+x['version']+'.apk');ck(p.is_file()and not p.is_symlink()and sha(p)==x['archive_sha256'],'native TLS APK drift '+n)
  meta=json.loads(subprocess.check_output([str(apk),'adbdump','--format','json',str(p)]))
  ck(meta['info']['name']==n and meta['info']['version']==x['version'],'native TLS identity drift '+n)
  native[n]={**x,'source':'native-ib'}
  if n=='uhttpd':
   root=work/'native';root.mkdir()
   subprocess.run([str(apk),'--allow-untrusted','extract','--no-chown','--destination',str(root),str(p)],check=True)
 src=root/REL;ck(src.is_file()and not src.is_symlink()and sha(src)==SRC,'native init source drift')
 d=files/REL;ck(not d.exists(),'existing overlay conflicts with native guard');d.parent.mkdir(parents=True,exist_ok=True)
 d.write_text(patch(src.read_text()));d.chmod(0o755);subprocess.run(['sh','-n',str(d)],check=True)
 overrides={REL:{'owner':'uhttpd','source_sha256':SRC,'sha256':sha(d),'mode':'0755'}}
 (work/'pins.txt').write_text(''.join(n+'='+s['version']+'\n'for n,s in sorted(native.items())))
 (work/'native-overrides.json').write_text(json.dumps(overrides,indent=2)+'\n')
 (work/'attestation.json').write_text(json.dumps({'schema':1,'native_packages':native,'native_overrides':overrides},indent=2)+'\n')
 print('PASS exact owned native uhttpd and SSL stack; guarded start/reload, no private certificate payload')
if __name__=='__main__':stage(*map(Path,sys.argv[1:]))
