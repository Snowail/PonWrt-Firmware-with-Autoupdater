#!/usr/bin/env python3
"""Execute the actual web package helper with isolated fixture APK/JSHN/locks.
No real transaction, network, package database or host keys are touched.
"""
import pathlib,subprocess,tempfile,os,json
repo=pathlib.Path(__file__).resolve().parents[1]
source=(repo/'overlay/usr/libexec/package-manager-call').read_text()
with tempfile.TemporaryDirectory() as td:
 t=pathlib.Path(td);fake=t/'apk';calls=t/'calls'; upload=t/'upload.apk'; upload.write_text('signed archive fixture')
 fake.write_text("""#!/bin/sh
printf '%s\n' "$*" >>"$CALLS"
case "$*" in
  *query*) echo '[]';;
  info) [ "${LOCK_ACTIVE:-0}" = 1 ] && echo ponwrt-firmware-lock;;
  verify*) [ "${BAD_SIG:-0}" = 0 ] || exit 1;;
  *--simulate*)
    if [ "${PLAN_ERR:-0}" = 1 ]; then echo 'solver failure'; exit 1; fi
    printf '%s\n' "${PLAN:-'(1/1) Installing example (1.0-r1)'}"
    ;;
  *) echo 'committed fixture';;
esac
""");fake.chmod(0o755)
 j=t/'jshn.sh';j.write_text("""json_init(){ code=0;stdout=;stderr=; }
json_add_int(){ code=$2; }
json_add_string(){ case "$1" in stdout) stdout=$2;;stderr)stderr=$2;;esac; }
json_dump(){ printf '%s\t%s\t%s\n' "$code" "$stdout" "$stderr"; }
""")
 retired=t/'retired-ui-packages.txt';retired.write_text('luci-app-retired-only\n');retired.chmod(0o644)
 lock_names=t/'firmware-lock.names';lock_json=t/'firmware-lock.json'
 fn=t/'helper';fn.write_text(source.replace('/rom/usr/share/ponwrt/firmware-lock.names',str(lock_names)).replace('/rom/usr/share/ponwrt/firmware-lock.json',str(lock_json)).replace('/rom/usr/share/ponwrt/retired-ui-packages.txt',str(retired)).replace('$3==0',f'$3=={os.getuid()}').replace('/usr/share/libubox/jshn.sh',str(j)).replace('/usr/bin/apk',str(fake)).replace('/var/lock/ponwrt-package-manager.lock',str(t/'lock')).replace('/tmp/ponwrt-pkg.',str(t/'private.')).replace('/tmp/upload.apk',str(upload)))
 fn.chmod(0o755)
 def run(*argv,plan=None,bad_sig=False,plan_err=False,lock_active=False):
  calls.write_text('')
  env={**os.environ,'CALLS':str(calls),'BAD_SIG':str(int(bad_sig)),'PLAN_ERR':str(int(plan_err)),'LOCK_ACTIVE':str(int(lock_active))}
  if plan is not None:env['PLAN']=plan
  p=subprocess.run(['sh',str(fn),*argv],env=env,check=True,text=True,capture_output=True)
  log=calls.read_text().strip().splitlines();out=p.stdout.strip()
  return int(out.split('\t',1)[0]) if not out.startswith(('[','{')) else out,log
 for argv in [('upgrade',),('remove','kernel'),('remove','ponwrt-ui-system'),('remove','ponwrt-tv'),('remove','luci-base'),('install','luci-theme-argon'),('install','foo','--allow-untrusted'),('install','--force-overwrite','foo'),('remove','--force-removal-of-dependent-packages','foo'),('install','https://example.invalid/x.apk'),('remove','../../etc'),('install','--root=/tmp','a'),('update','--allow-untrusted')]:
  c,a=run(*argv);assert c!=0 and not a, (argv,c,a)
 c,a=run('install','luci-app-retired-only');assert c!=0 and not a
 c,a=run('install','luci-app-retired-only-extra',plan='(1/1) Installing luci-app-retired-only-extra (1-r1)');assert c==0 and len(a)==2
 c,a=run('install','luci-app-third-party',plan='(1/1) Installing luci-app-third-party (1-r1)');assert c==0 and len(a)==2
 c,a=run('install','luci-app-third-party',plan='(1/2) Installing luci-app-third-party (1-r1)\n(2/2) Purging luci-mod-system (1-r1)');assert c!=0 and len(a)==1
 for plan in ['(1/1) Upgrading libc (1.0 -> 1.1)','(1/2) Installing example (1.0)\n(2/2) Purging luci-base (1.0)','(1/1) UnrecognizedAction test (1.0)']:
  c,a=run('install','example',plan=plan);assert c!=0 and len(a)==1 and '--simulate' in a[0]
 plan='( 1/10) Upgrading libc (1 -> 2)'+'\n'+'\n'.join(f'({" " if n<10 else ""}{n}/10) Installing optional{n} (1)' for n in range(2,11))
 c,a=run('install','example',plan=plan);assert c!=0 and len(a)==1
 c,a=run('install','example',plan_err=True);assert c!=0 and len(a)==1
 c,a=run('install','example=1.0-r1');assert c==0 and len(a)==2 and a[-1].endswith('add -- example=1.0-r1') and '--simulate' not in a[-1]
 c,a=run('remove','--autoremove','example',plan='(1/1) Purging example (1.0-r1)');assert c==0 and len(a)==2 and a[-1].endswith('del -- example')
 c,a=run('update');assert c==0 and a==['--no-progress --pretty-print=no update']
 c,a=run('install',str(upload),bad_sig=True);assert c!=0 and len(a)==1 and a[0].startswith('verify ')
 c,a=run('install',str(upload));assert c==0 and len(a)==3 and a[0].startswith('verify ') and '/private.' in a[-1]
 c,a=run('list-installed');assert c=='[]' and len(a)==1 and 'query' in a[0]
 lock_names.write_text('fixture-owned\nponwrt-firmware-lock\n');lock_names.chmod(0o644)
 lock_json.write_text(json.dumps({'schema':1,'lock':'ponwrt-firmware-lock','packages':[{'name':'fixture-owned'}]}));lock_json.chmod(0o644)
 c,a=run('list-lock',lock_active=True);assert json.loads(c)['packages'][0]['name']=='fixture-owned'
 c,a=run('list-lock');assert json.loads(c)['packages']==[]
 c,a=run('remove','fixture-owned',lock_active=True);assert c!=0 and a==['info']
 c,a=run('upgrade','fixture-owned',lock_active=True);assert c!=0 and a==['info']
 c,a=run('install','optional',plan='(1/1) Upgrading fixture-owned (1 -> 2)',lock_active=True);assert c!=0 and len(a)==2
 c,a=run('install','optional',plan='(1/1) Installing optional (1)',lock_active=True);assert c==0 and len(a)==3
 c,a=run('install','fixture-owned',plan='(1/1) Installing fixture-owned (1)');assert c==0 and len(a)==3
 print('PASS generated immutable manifest scope, exact web action and implicit solver guard; inactive lock releases non-core name')
 print('PASS package helper rejects direct/implicit protected packages, unsafe flags, unexpected solver plan, bulk upgrade, URL, read-only query, unsigned upload; exact fixture transaction args and signed upload verified.')
