#!/usr/bin/env python3
"""Read-only default. Explicit --prepare creates derived *source only*.
It cannot execute a build; generated runner needs a separate approval gate."""
import argparse,ast,hashlib,importlib.util,json,os,re,shlex,subprocess,difflib
from pathlib import Path
here=Path(__file__).resolve().parent;repo=here.parents[2];home=Path.home()/'ponwrt'
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(Path(p).read_text())
def run(*a,**kw):return subprocess.run(list(map(str,a)),check=True,**kw)
def git(*a):return subprocess.check_output(['git','-C',str(repo),*a],text=True).strip()
def show(rev,rel):return subprocess.check_output(['git','-C',str(repo),'show',rev+':'+rel])
p=argparse.ArgumentParser();p.add_argument('--soc',choices=['an7581','an7583'],default='an7581');p.add_argument('--device',default='nokia_xg-040g-md-ubi');p.add_argument('--source-rev',required=True);p.add_argument('--prepare',type=Path);p.add_argument('--native-component-bundle',type=Path,required=True);p.add_argument('--native-component-bundle-sha',required=True)
a=p.parse_args();ref=a.source_rev;assert re.fullmatch('[0-9a-f]{40}',ref) and git('rev-parse','HEAD')==ref and not git('status','--porcelain','--untracked-files=all')
base=home/f'v1-native-kernel-prep/native-a3b2f066d88df1c36e398c60d4e8ea3d380c5c73-{a.soc}'
approved=read(here/'approved-r4.json')[a.soc];ib=base/'ib-check'
run('python3','-B',here/'verify-native-r4.py',base,'--soc',a.soc,'--device',a.device)
run('python3','-B',repo/'tools/dae-kernel/prove-kernel.py','--verify-base',base,a.soc,'c2dec6dfb81255ba739eec13f186573318316fb8',repo/'tools/dae-kernel/config.fragment')
oldnative=home/'v09-local-build-640c9c24e2f7482f3df78ca7a3afcb82d4fe88b0/old-native'
run('python3','-B',here/'rebind-native-locks.py',repo,base,oldnative)
run('python3','-B',repo/'tools/release-v1/native-components/provenance.py','stage',base,ib,ib/'packages',base/'native-components-readonly.json',a.soc,'--bundle',a.native_component_bundle,'--bundle-sha',a.native_component_bundle_sha,'--check-only')
# Validate the exact required package roots without running a solver/install.
s=importlib.util.spec_from_file_location('resolver',repo/'tools/imagebuilder-packages.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
selected=set((base/'packages.txt').read_text().split());available=set(m.resolve(selected,(ib/'.packageinfo').read_text(),[x.name for x in (ib/'packages').iterdir()]))
external={x['name'] for x in read(repo/'tools/iptv/inputs.json')['packages']};light={x['name'] for x in read(repo/'tools/light-services/inputs.json')['packages']}
required=set((repo/'public-packages.txt').read_text().split())|{'luci-app-ponwrt-update'}
assert required-external-light<=available,required-external-light-available
need={'tc-tiny','r8152-firmware','kmod-usb-net-rtl8152','kmod-usb-net-asix','kmod-usb-net-asix-ax88179'}
assert need<=available,need-available
# Prior *public vendor* payloads are eligible only when original locked
# source/indices/versions/signature bytes match. Native archive locks are
# separately rebound in derived source; never alter vendor signature keys.
prior=home/'v094-matrix-fixed-281c764173b7cc0ff4025192af91da195b70dbca/an7581/nokia_xg-040g-md-ubi'
prev='281c764173b7cc0ff4025192af91da195b70dbca'
for group in ('dae-preinstall','light-services','smartdns-preinstall','fileshare','storage-format','iptv'):
 rel=f'tools/{group}/inputs.json';assert (repo/rel).read_bytes()==show(prev,rel),(rel,'external lock changed; refresh reviewed cache independently')
for rel in ('sources.lock.json','lucky-feed.json','version.json','tools/dae-kernel/config.fragment'):
 old=show(prev,rel);actual=(repo/rel).read_bytes()
 if rel=='lucky-feed.json':
  before=json.loads(old);after=json.loads(actual)
  assert before.pop('base_url')=='https://raw.githubusercontent.com/Snowail/PonWrt-Firmware-with-Autoupdater/lucky-apk-v1/aarch64_cortex-a53'
  assert after.pop('base_url')=='https://raw.githubusercontent.com/Snowail/PonWrt-Graphite/lucky-apk-v1/aarch64_cortex-a53'
  assert before==after
 else:assert actual==old,(rel,'changed immutable baseline requires review')
cache=prior/'input-cache';cacheproof=read(prior/'logs/locked-offline-inputs.json')
for group,rel,h,src in cacheproof:
 path=cache/group/rel; assert path.is_file() and sha(path)==h and path.resolve()==Path(src).resolve()
iptv=prior/'local-home/imagebuilder-work/proxy-userspace/iptv/payload'
for x in read(repo/'tools/iptv/inputs.json')['packages']:
 f=iptv/(x['name']+'-'+x['version']+'.apk');assert f.is_file() and sha(f)==x['sha256']
 apk=ib/'staging_dir/host/bin/apk'
 # Direct verification in stage happens again; same key identity is checked
 # against source lock there. For preflight use previous immutable stage keys.
 run(apk,'--keys-dir',iptv.parent/'keys','verify',f,stdout=subprocess.DEVNULL)
# Latest overlay source existence, including exact manual/automatic wizard path.
for rel in ['usr/libexec/ponwrt-multiwan-engine','usr/lib/lua/luci/ponwrt_multiwan.lua','usr/lib/lua/luci/ponwrt_mwan_ethernet_ppe.lua','usr/lib/lua/luci/ponwrt_mwan_ethernet_runtime.lua','usr/libexec/rpcd/ponwrt.local','usr/libexec/rpcd/ponwrt.mirror','www/luci-static/resources/view/ponwrt/basic/system/usb.js','www/cgi-bin/graphite-install-proof','usr/sbin/ponwrt-migration-receipt','usr/libexec/ponwrt-migration-handoff','usr/libexec/ponwrt-durable-handoff','usr/libexec/ponwrt-provisioning-guard','etc/init.d/ponwrt-migration','lib/upgrade/ponwrt-provisioning-guard.sh','www/luci-static/resources/view/system/ponwrt-setup.js']:
 assert (repo/'overlay'/rel).is_file(),rel
# Prove every local adapter anchor on the actual clean source even in read-only mode.
for n in ast.walk(ast.parse(Path(__file__).read_text())):
 if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='patch':
  rel=ast.literal_eval(n.args[0]);content=(repo/rel).read_text()
  for pair in n.args[1].elts:
   needle=ast.literal_eval(pair.elts[0]);assert content.count(needle)==1,(rel,needle)
assert sha(home/'rtp2httpd-qa/candidate-dualstack-r2/build/rtp2httpd')=='67350034f7f3143dee2a66529e48be3bf40cd57f556f105d644db1192ea9beda'
assert sha(home/'rtp2httpd-qa/candidate-dualstack-r2/src/LICENSE')=='32b1062f7da84967e7019d01ab805935caa7ab7321a7ced0e30ebe75e5df1670'
label=(repo/'GRAPHITE_VERSION').read_text().strip()
print('PASS source',ref,'device',a.soc+'/'+a.device,'native',approved['abi'],'selected',len(available),'reviewed cache',len(cacheproof),'version',label)
if not a.prepare:
 print('CHECK ONLY: no files/directories installed, no image built. Preparation requires final reviewed 1.0.0 source.')
 raise SystemExit(0)
assert label=='1.0.0', 'The final source must explicitly carry the 1.0.0 label before preparation'
b=a.prepare.resolve();assert b.is_relative_to(home) and not b.exists()
b.mkdir(mode=0o700);(b/'logs').mkdir();r=b/'derived';r.mkdir();(b/'local-home').mkdir()
with subprocess.Popen(['git','-C',str(repo),'archive',ref],stdout=subprocess.PIPE) as g:
 run('tar','-xf','-','-C',r,stdin=g.stdout);assert g.wait()==0
assert not any(x.is_symlink() for x in r.rglob('*'))
run('python3','-B',here/'rebind-native-locks.py',r,base,oldnative,'--apply','--report',b/'logs/native-lock-rebind.json')
# Anchor edits are exact, single-context-only; no broad regex guard removal.
changes=[]
def patch(rel,pairs):
 f=r/rel;old=f.read_text();new=old
 for x,y in pairs:
  assert new.count(x)==1,(rel,x)
  new=new.replace(x,y,1)
 f.write_text(new)
 changes.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel))
def cp(rel,src):
 import shutil
 shutil.copyfile(src,r/rel)
for f in ('apk-postinstall-filter.py','patch-ib-apk-tar.py'):
 cp('tools/'+f,repo/'tools/release-v092/build'/f)
patch('tools/assemble-image.sh',[
 ('tar --zstd -xf "$BASE_DIR/imagebuilder.tar.zst" -C "$WORK_DIR/ib" --strip-components=1',
  'tar --zstd -xf "$BASE_DIR/imagebuilder.tar.zst" -C "$WORK_DIR/ib" --strip-components=1\npython3 -B "$REPO_DIR/tools/release-v1/assembly/verify-native-r4.py" "$BASE_DIR" --soc "$PONWRT_SOC" --device "$PONWRT_DEVICE" --ib "$WORK_DIR/ib"\npython3 "$REPO_DIR/tools/patch-ib-apk-tar.py" "$BASE_DIR" "$WORK_DIR/ib" "$REPO_DIR" "$(dirname "$(dirname "$WORK_DIR")")/logs/ib-apk-postinstall-fix.diff"'),
 ('python3 "$REPO_DIR/tools/ksmbd-kernel/verify-reviewed.py" "$BASE_DIR" "$REPO_DIR/tools/ksmbd-kernel/reviewed-base.json"',
  '[[ "${PONWRT_LOCAL_R4_PROOF:-}" == '+approved['proof']+' ]]\n    python3 -B "$REPO_DIR/tools/release-v1/assembly/verify-native-r4.py" "$BASE_DIR" --soc "$PONWRT_SOC" --device "$PONWRT_DEVICE" --ib "$WORK_DIR/ib"'),
 ('"${GITHUB_REF:-}" == refs/heads/ponwrt-v55-graphite-test && "$PONWRT_DEVICE" == nokia_xg-040g-md-ubi && "$PONWRT_SOC" == an7581',
  '"${PONWRT_LOCAL_EXACT_SOURCE:-}" == '+ref+' && "$PONWRT_DEVICE" == '+a.device+' && "$PONWRT_SOC" == '+a.soc),
 ('python3 "$REPO_DIR/tools/smartdns-preinstall/stage.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$feed" "$module_root/smartdns"\n',
  'python3 "$REPO_DIR/tools/smartdns-preinstall/stage.py" "$WORK_DIR/ib/staging_dir/host/bin/apk" "$WORK_DIR/ib/packages" "$WORK_DIR/source/files" "$feed" "$module_root/smartdns" --offline '+shlex.quote(str(cache/'smartdns-preinstall'))+'\n'),
 ('python3 "$REPO_DIR/tools/fileshare/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/fileshare" --smb\n',
  'python3 "$REPO_DIR/tools/fileshare/stage.py" "$WORK_DIR/ib" "$WORK_DIR/source/files" "$feed" "$module_root/fileshare" --smb --offline '+shlex.quote(str(cache/'fileshare'))+'\n'),
 ('python3 "$REPO_DIR/tools/storage-format/stage.py" "$WORK_DIR/ib" "$feed" "$module_root/storage-format"\n',
  'python3 "$REPO_DIR/tools/storage-format/stage.py" "$WORK_DIR/ib" "$feed" "$module_root/storage-format" --offline '+shlex.quote(str(cache/'storage-format'))+'\n')])
patch('tools/imagebuilder-packages.py',[('assert (os.environ.get("GITHUB_REF")=="refs/heads/lucky-iptv-dae-test" or',
  'assert ((os.environ.get("PONWRT_LOCAL_EXACT_SOURCE")=="'+ref+'" and os.environ.get("PONWRT_DAE_KERNEL_TEST")=="1" and os.environ.get("PONWRT_SOC")=="'+a.soc+'" and os.environ.get("PONWRT_DEVICE")=="'+a.device+'") or os.environ.get("GITHUB_REF")=="refs/heads/lucky-iptv-dae-test" or')])
patch('tools/iptv/install.sh',[
 ('    case "${GITHUB_REF:-}" in','    if [[ "${PONWRT_LOCAL_EXACT_SOURCE:-}" == '+ref+' ]]; then\n        [[ "${PONWRT_DAE_KERNEL_TEST:-0}" == 1 && "${PONWRT_DUAL_UI:-0}" == 1 && "${PONWRT_SOC:-}" == '+a.soc+' && "${PONWRT_DEVICE:-}" == '+a.device+' ]]\n        return\n    fi\n    case "${GITHUB_REF:-}" in'),
 ('curl -fsSL --retry 5 --retry-all-errors "$base/$section/${f##*/}" -o "$f"','cp '+shlex.quote(str(iptv))+'/"${f##*/}" "$f"')])
patch('tools/apk-proxy/install-packages.sh',[
 ('python3 "$repo/tools/dae-preinstall/stage.py" "$apk" "$ib/packages" "$files" "$stage/feed" "$stage/dae"\n','python3 "$repo/tools/dae-preinstall/stage.py" "$apk" "$ib/packages" "$files" "$stage/feed" "$stage/dae" --offline '+shlex.quote(str(cache/'dae'))+'\n'),
 ('python3 "$repo/tools/light-services/stage.py" "$apk" "$ib/packages" "$files" "$stage/feed" "$stage/light"\n','python3 "$repo/tools/light-services/stage.py" "$apk" "$ib/packages" "$files" "$stage/feed" "$stage/light" --offline '+shlex.quote(str(cache/'light-services'))+'\n')])
patch('tools/apk-proxy/qa-production.sh',[
 ('source_sha=os.environ["GITHUB_SHA"],\n         run_id=os.environ["GITHUB_RUN_ID"],run_attempt=os.environ["GITHUB_RUN_ATTEMPT"],','source_sha=os.environ["PONWRT_LOCAL_EXACT_SOURCE"],\n         run_id=None,run_attempt=None,qa_environment="wsl-local-isolated-not-hosted",')])
patch('tests/test_iptv_ui.py',[
 ('        env.pop("PONWRT_LOCAL_EXACT_SOURCE",None)',
  '        local_source=env.pop("PONWRT_LOCAL_EXACT_SOURCE",None)\n'
  '        self.assertEqual(local_source,"'+ref+'")\n'
  '        local_env=dict(env,GITHUB_REF="",PONWRT_LOCAL_EXACT_SOURCE=local_source)\n'
  '        self.assertEqual(subprocess.run(command,env=local_env).returncode,0)\n'
  '        for key,val in (("PONWRT_LOCAL_EXACT_SOURCE","wrong"),("PONWRT_LUCKY_IPTV_TEST","0"),("PONWRT_DAE_KERNEL_TEST","0"),("PONWRT_DUAL_UI","0"),("PONWRT_SOC","an7583"),("PONWRT_DEVICE","nokia_xg-040g-mf-ubi")):\n'
  '            self.assertNotEqual(subprocess.run(command,env=dict(local_env,**{key:val})).returncode,0)')
])
(b/'logs/derived-source.diff').write_text(''.join(changes))
# Bind derived tree bytes and modes, not merely file names. No generated
# artifact can be flashed or published by this script.
manifest={str(x.relative_to(r)):{'sha256':sha(x),'mode':x.stat().st_mode&0o777} for x in sorted(r.rglob('*')) if x.is_file()}
(b/'logs/derived-source.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
# Separate executable is generated; never invoked by this program.
qa=home/'v6-xgpon/local-assembly/qa';path=home/'v55-local-70a07cd/revision-f6704e0/bin'
runner=f'''#!/bin/bash
set -euo pipefail
[[ $(id -u) != 0 ]]
[[ "${{PONWRT_LOCAL_BUILD_APPROVED_SHA:-}}" == {ref} ]]
[[ "${{PONWRT_LOCAL_SINGLE_PROFILE_APPROVED:-}}" == {a.soc}/{a.device} ]]
b={shlex.quote(str(b))}; r="$b/derived"; q={shlex.quote(str(qa))}
[[ ! -e "$b/local-home/imagebuilder-work" && ! -e "$b/local-home/out" ]]
exec > "$b/logs/assembly.log" 2>&1
trap 'rc=$?;echo "$rc" > "$b/logs/assembly.exit";exit "$rc"' EXIT
[[ $(git -C {shlex.quote(str(repo))} rev-parse HEAD) == {ref} ]]
[[ -z $(git -C {shlex.quote(str(repo))} status --porcelain --untracked-files=all) ]]
python3 -B - "$r" "$b/logs/derived-source.json" <<'PYCHECK'
import hashlib,json,sys
from pathlib import Path
r=Path(sys.argv[1]);expected=json.loads(Path(sys.argv[2]).read_text())
assert not any(x.is_symlink() for x in r.rglob('*'))
actual={{str(x.relative_to(r)):{{'sha256':hashlib.file_digest(x.open('rb'),'sha256').hexdigest(),'mode':x.stat().st_mode&0o777}} for x in r.rglob('*') if x.is_file()}}
assert actual==expected
PYCHECK
export PATH={shlex.quote(str(path))}:$q/bin:{shlex.quote(str(home/'v6-xgpon/local-deps/bin'))}:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PYTHONDONTWRITEBYTECODE=1
export PONWRT_LOCAL_EXACT_SOURCE={ref} PONWRT_LOCAL_R4_PROOF={approved['proof']}
export PONWRT_NATIVE_COMPONENT_BUNDLE={shlex.quote(str(a.native_component_bundle.resolve()))}
export PONWRT_NATIVE_COMPONENT_BUNDLE_SHA256={a.native_component_bundle_sha}

export PONWRT_SOC={a.soc} PONWRT_DEVICE={a.device}
export PONWRT_PIN=c2dec6dfb81255ba739eec13f186573318316fb8 UPSTREAM_TIME=2026-12-22T12:32:36Z
export BASE_DIR={shlex.quote(str(base))} WORK_DIR="$b/local-home/imagebuilder-work" OUT_DIR="$b/local-home/out"
export PONWRT_REUSE_LUCKY_BASE=1 PONWRT_APK_PROXY_ASSEMBLY=1 PONWRT_LUCKY_IPTV_TEST=1 PONWRT_DAE_KERNEL_TEST=1 PONWRT_DUAL_UI=1 PROXY_PACKAGES=-
export PONWRT_DOONA_CACHE={shlex.quote(str(home/'v56-doona-qa'))}
export PONWRT_RTP2HTTPD_BINARY={shlex.quote(str(home/'rtp2httpd-qa/candidate-dualstack-r2/build/rtp2httpd'))}
export PONWRT_RTP2HTTPD_LICENSE={shlex.quote(str(home/'rtp2httpd-qa/candidate-dualstack-r2/src/LICENSE'))}
export LUCKY_APK_PUBLIC_KEY="$(cat "$q/public-key/ponwrt-lucky-v1.pem")"
export HOME="$b/local-home" XDG_CACHE_HOME="$b/local-home/cache" XDG_CONFIG_HOME="$b/local-home/config"
export PONWRT_WEB_QA_PYTHON="$q/bin/python" PONWRT_LIVE_BROWSER=1 CHROMIUM="$q/bin/chromium"
export GIT_TERMINAL_PROMPT=0
unset GH_TOKEN GITHUB_TOKEN GITHUB_REF GITHUB_ACTIONS GITHUB_SHA GITHUB_RUN_ID GITHUB_RUN_ATTEMPT RUNNER_ENVIRONMENT
cd "$r"
# Source-level regressions must pass before any image generation.
node tests/test-first-setup-ui.js
python3 -B tests/test-migration-handoff.py
python3 -B tests/test-migration-receipt-writer.py
python3 -B tests/test-durable-handoff.py
python3 -B -m unittest discover -s tests -p 'test_*.py'
bash tools/assemble-image.sh
rootfs=$(cat "$WORK_DIR/test-rootfs-path")
python3 -B tools/release-v1/assembly/verify-installed-v1.py "$BASE_DIR" "$WORK_DIR/ib" "$rootfs" "$OUT_DIR" "$PONWRT_LOCAL_R4_PROOF"
# Separate local test metadata; never advertise a public download URL.
python3 -B - "$OUT_DIR" <<'PYTEST'
import hashlib,json,sys
from pathlib import Path
p=Path(sys.argv[1]); old=p/'version.json';v=json.loads(old.read_text());v.pop('download_url',None);v['notes']='Graphite 1.0.0 isolated local test only';v['version']='graphite-1.0.0-'+v['device']+'-'+v['built']+'-local-test';(p/'test-version.json').write_text(json.dumps(v,indent=2)+'\\n');old.unlink()
s=p/'sha256sums';text=''.join(x+'\\n' for x in s.read_text().splitlines() if not x.endswith('  version.json'));s.write_text(text+'%s  test-version.json\\n'%hashlib.sha256((p/'test-version.json').read_bytes()).hexdigest())
PYTEST
echo 'ASSEMBLED LOCAL SINGLE PROFILE; independent runtime QA and physical authorization still required'
'''
(b/'run-assemble.sh').write_text(runner);(b/'run-assemble.sh').chmod(0o700)
run('bash','-n',b/'run-assemble.sh',r/'tools/assemble-image.sh')
print('PREPARED ONLY',b,'No firmware built. Runner requires separately approved exact source/profile.')
