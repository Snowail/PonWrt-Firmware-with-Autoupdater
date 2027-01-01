#!/usr/bin/env python3
"""Read-only signed-index solver proof for local first-party modules, no system install.
Supply fixture repo with the core/network/services package archives and IB deps.
"""
import argparse,json,os,pathlib,shutil,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('--apk',required=True,type=pathlib.Path);p.add_argument('--repo',required=True,type=pathlib.Path);p.add_argument('--module',required=True,type=pathlib.Path);p.add_argument('--network-module',required=True,type=pathlib.Path);p.add_argument('--manifest',required=True,type=pathlib.Path);p.add_argument('--service-removed',required=True,type=pathlib.Path);p.add_argument('--network-removed',required=True,type=pathlib.Path);a=p.parse_args()
apk=str(a.apk.resolve());manifest=[line.split(' - ',1) for line in a.manifest.read_text().splitlines() if ' - ' in line]
retired={'luci-theme-argon','luci-theme-aurora','luci-i18n-argon-config-zh-cn'}
retained={'luci-mod-system','luci-mod-status','luci-app-package-manager','luci-i18n-package-manager-zh-cn','luci-app-ponwrt-update'}
retired.update(a.service_removed.read_text().splitlines());retired.update(a.network_removed.read_text().splitlines())
def calls(*args,ok=True):
 q=subprocess.run([str(x) for x in args],capture_output=True,text=True)
 if ok:assert q.returncode==0,(args[1:4],q.stdout[-4000:],q.stderr[-4000:])
 return q
with tempfile.TemporaryDirectory() as td:
 d=pathlib.Path(td);repo=d/'repo';repo.mkdir();keys=d/'keys';keys.mkdir();key=d/'ephemeral.pem';root=d/'root';root.mkdir()
 for path in ('etc/apk/keys','lib/apk/db','var/cache/apk'):(root/path).mkdir(parents=True)
 (root/'etc/apk/world').touch();(root/'lib/apk/db/installed').touch()
 calls('openssl','genpkey','-algorithm','EC','-pkeyopt','ec_paramgen_curve:prime256v1','-out',key);calls('openssl','pkey','-in',key,'-pubout','-out',keys/'fixture.pem')
 for f in a.repo.glob('*.apk'):shutil.copyfile(f,repo/f.name)
 for f in [a.module,a.network_module]:
  shutil.copyfile(f,repo/f.name)
  calls(apk,'adbsign','--sign-key',key,repo/f.name)
 calls(apk,'mkndx','--allow-untrusted','--sign-key',key,'-o',repo/'packages.adb',*sorted(repo.glob('*.apk')))
 calls(apk,'--keys-dir',keys,'verify',repo/'packages.adb')
 repofile=d/'repositories';repofile.write_text(str(repo/'packages.adb')+'\n');arch=d/'arch';arch.write_text('aarch64_cortex-a53\n')
 common=[apk,'--root',root,'--keys-dir',keys,'--repositories-file',repofile,'--repository',repo/'packages.adb','--arch','aarch64_cortex-a53','--network=no','--simulate','--no-progress','--pretty-print=no']
 requested=[n+'='+v for n,v in manifest if n not in retired]
 # Verify a full requested previous image except explicitly migrated owners; actual
 # final aggregate signer re-runs this with the real core package and all feeds.
 cmd=common+['add','--initdb',*requested,'ponwrt-ui','ponwrt-ui-system=3.2.0-r11','ponwrt-ui-services','ponwrt-ui-network']
 out=calls(*cmd,ok=False)
 if out.returncode:
  print('Full previous manifest dry-run blocked by unavailable/changed fixture dependencies (not assumed pass):\n'+out.stderr[-3000:])
  # Focused exact owner/dependency closure is still meaningful.
  out=calls(*common,'add','--initdb','ponwrt-ui','ponwrt-ui-system=3.2.0-r11','ponwrt-ui-services','ponwrt-ui-network')
  scope='focused four-module closure'
 else:scope='full previous manifest modulo retired owners'
 import re
 names={m[1] for line in out.stdout.splitlines() if (m:=re.match(r'^\( *\d+/\d+\) Installing ([\w.+-]+) ',line))}
 assert {'ponwrt-ui','ponwrt-ui-system','ponwrt-ui-services','ponwrt-ui-network'}<=names and not (names&retired), sorted(names&retired)
 assert {'luci-base','luci-mod-status','curl','jsonfilter','ca-bundle','flock'}<=names

 assert retained <= names, sorted(retained-names)
 assert not retired & retained, sorted(retired & retained)
 print('PASS signed local index,',scope,len(names),'package plan, V4 native owners retained, no retired owners. Fixture core archive is not the final aggregate build.')
