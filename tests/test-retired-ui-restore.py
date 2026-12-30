#!/usr/bin/env python3
"""Run a retired-only optional restore queue in a temporary file fixture."""
import tempfile,subprocess,json,os,pathlib
repo=pathlib.Path(__file__).resolve().parents[1];src=(repo/'overlay/usr/libexec/ponwrt-package-restore').read_text()
with tempfile.TemporaryDirectory() as d:
 root=pathlib.Path(d);rom=root/'rom';version=rom/'etc/ponwrt-version';queue=root/'queue';calls=root/'calls';retire=rom/'usr/share/ponwrt/retired-ui-packages.txt'
 retire.parent.mkdir(parents=True);version.parent.mkdir(parents=True)
 retire.write_text('luci-app-fixture-old\nluci-mod-system\n');retire.chmod(0o644)
 version.write_text('device=fixture\nbuilt=20990101-000002\ncommit='+'b'*40+'\n')
 base='schema=1\ndevice=fixture\nsource_built=20990101-000001\nsource_commit='+'a'*40+'\ntarget_built=20990101-000002\ntarget_commit='+'b'*40+'\nphase=waiting\nreason=upgrade\n'
 apk=root/'apk';apk.write_text('#!/bin/sh\necho "unexpected apk" >> '+str(calls)+'\nexit 9\n');apk.chmod(0o755)
 # Replace only fixed environment paths and host fixture ownership gate
 # (real ARM64 packaged files are asserted as uid 0 by package.py).
 code=src.replace('ROM=/rom','ROM='+str(rom)).replace('QUEUE=/etc/ponwrt-package-restore.state','QUEUE='+str(queue)).replace('LOCK=/var/lock/ponwrt-package-restore.lock','LOCK='+str(root/'lock')).replace('APK=/usr/bin/apk','APK='+str(apk)).replace('$3==0',f'$3=={os.getuid()}')
 helper=root/'helper';helper.write_text(code)
 def setq(rows):queue.write_text(base+rows);queue.chmod(0o600)
 def run(arg):
  p=subprocess.run(['sh',str(helper),arg],capture_output=True,text=True,check=True)
  return json.loads(p.stdout) if arg=='status' else None
 setq('P luci-app-fixture-old\nM luci-mod-system\nM unrelated-pinned\n')
 run('boot');s=run('status')
 assert s['phase']=='complete' and s['retired']==['luci-app-fixture-old','luci-mod-system'] and s['manual']==['unrelated-pinned'] and not s['retryable'] and not calls.exists(),s
 # Exact match, no broad prefix skip. A symlinked or wrong-mode list is not trusted.
 setq('M luci-app-fixture-old-extra\n')
 run('boot');assert run('status')['retired']==[]
 retire.chmod(0o666);setq('M luci-app-fixture-old\n');run('boot');assert run('status')['retired']==[] and not calls.exists()
 # V4 restores native LuCI owner packages; current ROM's named file
 # ownership and installed inventory proves the root is already satisfied.
 retire.write_text('luci-app-fixture-old\n');retire.chmod(0o644)
 native=rom/'lib/apk/packages/luci-mod-system.list';native.parent.mkdir(parents=True)
 native.write_text('/www/luci-static/resources/view/system/system.js\n');native.chmod(0o644)
 apk.write_text('#!/bin/sh\nif [ "$1" = info ]; then echo luci-mod-system; exit 0; fi\necho unexpected >> '+str(calls)+'\nexit 9\n')
 setq('P luci-mod-system\nP luci-app-fixture-old\n');run('boot');s=run('status')
 assert s['phase']=='complete' and s['restored']==['luci-mod-system'] and s['retired']==['luci-app-fixture-old'] and not calls.exists(),s
 # Generated lock names are exact: a newly shipped firmware provider is
 # satisfied by target ROM and actual installed list without a repository call.
 manifest=rom/'usr/share/ponwrt/firmware-lock.names'
 manifest.write_text('fixture-fw-owner\nponwrt-firmware-lock\n');manifest.chmod(0o644)
 fw=rom/'lib/apk/packages/fixture-fw-owner.list';fw.write_text('/usr/bin/fixture-owned\n');fw.chmod(0o644)
 apk.write_text('#!/bin/sh\nif [ "$1" = info ]; then echo fixture-fw-owner; exit 0; fi\necho unexpected >> '+str(calls)+'\nexit 9\n')
 setq('P fixture-fw-owner\nM unrelated-pinned\n');run('boot');s=run('status')
 assert s['phase']=='complete' and s['restored']==['fixture-fw-owner'] and s['manual']==['unrelated-pinned'] and not calls.exists(),s
 # If a locked user-selected provider is unexpectedly absent, report manual
 # rather than attempting a stale reinstall (normal generated image has it).
 apk.write_text('#!/bin/sh\nif [ "$1" = info ]; then echo unrelated-installed; exit 0; fi\necho unexpected >> '+str(calls)+'\nexit 9\n')
 setq('P fixture-fw-owner\nP ponwrt-firmware-lock\nM unrelated-pinned\n');run('boot');s=run('status')
 assert s['phase']=='complete' and sorted(s['manual'])==['fixture-fw-owner','ponwrt-firmware-lock','unrelated-pinned'] and not calls.exists(),s
 print('PASS lock-aware optional restoration of newly built-in packages; no stale lock reinstall or repository requests')
 print('PASS target-bound optional restore: retired direct/pinned roots skipped without APK requests, manually constrained unrelated roots preserved, exact list only, reject unsafe list mode.')
