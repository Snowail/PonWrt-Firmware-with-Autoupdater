#!/usr/bin/env bash
# Disposable EC key and git remotes; test the exact production staging and atomic
# push helper without using remote credentials, deployment secrets or firmware Release.
set -Eeuo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
: "${APK:?}"
D=$(mktemp -d)
trap 'if [[ -n "${pid:-}" ]]; then kill "$pid" 2>/dev/null || :;wait "$pid" 2>/dev/null || :;fi; rm -rf -- "$D"' EXIT
umask 077; cd "$D"
cp "$repo/lucky-feed.json" old-config.json
cp "$repo/sources.lock.json" old-lock.json
mkdir -p incoming payload/usr/share feed keys
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out test-key.pem
openssl pkey -in test-key.pem -pubout -out keys/lucky.pem
arch=$(jq -er .arch old-config.json)
mk() {
  local n=$1 v=$2 a=$3 payload=$4 out=$5
  printf '%s\n' "$payload" > fixture
  mkdir -p "$D/payload/usr/share/$n"
  cp fixture "$D/payload/usr/share/$n/version"
  "$APK" mkpkg -I "name:$n" -I "version:$v" -I "arch:$a" -F "$D/payload" -o "$out/$n-$v.apk"
}
mk lucky "$(jq -r '.core+"-r"+(.package_release|tostring)' old-config.json)" "$arch" "old core" incoming
mk luci-app-lucky "$(jq -r .luci old-config.json)" noarch "old LuCI" incoming
mk luci-i18n-lucky-zh-cn 1.0-r1 noarch "old translation" incoming
bash "$repo/tools/lucky/publish.sh" "$D/feed" "$D/incoming" "$D/old-config.json" "$D/test-key.pem" "$D/keys/lucky.pem"
cp "$D/feed/$arch/packages.adb" old-index.adb
# Generate an independently reviewed stable-core bump; LuCI remains identical.
python3 - "$repo" <<'PY'
import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1]+"/tools/lucky")
from daily import plan_update
c=json.load(open("old-config.json")); l=json.load(open("old-lock.json"))
old={k:c[k] for k in ("core","source_release","luci")}
old.update(core_tree="1"*40,luci_tree="2"*40)
new=old.copy();new.update(core=c["core"].rsplit(".",1)[0]+"."+str(int(c["core"].rsplit(".",1)[1])+1),source_release=1,core_tree="3"*40)
p=plan_update(c,l,old,new,dict(core=new["core"],digest="a"*64,size=1,url="fixture"),"4"*40)
Path("plan.json").write_text(json.dumps(p))
PY
cp old-config.json new-config.json; cp old-lock.json new-lock.json
python3 "$repo/tools/lucky/daily.py" apply --config new-config.json --lock new-lock.json --plan plan.json
mkdir build
mk lucky "$(jq -r '.core+"-r"+(.package_release|tostring)' new-config.json)" "$arch" "new core" build
# New compilation has same LuCI version but intentionally DIFFERENT metadata;
# unchanged components must use existing signed files, not collide.
mk luci-app-lucky "$(jq -r .luci old-config.json)" noarch "different/rebuilt LuCI" build
mk luci-i18n-lucky-zh-cn 2.0-r1 noarch "different/rebuilt translation" build
python3 "$repo/tools/lucky/retain-unchanged.py" old-config.json old-lock.json plan.json build feed keys/lucky.pem selected
cmp "selected/luci-app-lucky-$(jq -r .luci old-config.json).apk" "feed/$arch/luci-app-lucky-$(jq -r .luci old-config.json).apk"
cmp "selected/luci-i18n-lucky-zh-cn-1.0-r1.apk" "feed/$arch/luci-i18n-lucky-zh-cn-1.0-r1.apk"
test ! -f selected/luci-i18n-lucky-zh-cn-2.0-r1.apk

bash "$repo/tools/lucky/test-candidate.sh" new-config.json selected
# Also test LuCI-only advancement: keep existing signed core, stage new UI
# and translation. This is deliberately separate from the core-only plan.
python3 - "$repo" <<'PY_LUCI'
import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1]+"/tools/lucky")
from daily import plan_update
c=json.load(open("old-config.json"));l=json.load(open("old-lock.json"))
old={k:c[k] for k in ("core","source_release","luci")}
old.update(core_tree="1"*40,luci_tree="2"*40)
new=old.copy();new.update(luci=c["luci"].rsplit("-r",1)[0]+"-r"+str(int(c["luci"].rsplit("-r",1)[1])+1),luci_tree="5"*40)
p=plan_update(c,l,old,new,dict(core=c["core"],digest=c["arm64_tar_sha256"],size=1,url="fixture"),"6"*40)
Path("plan-luci.json").write_text(json.dumps(p))
PY_LUCI
cp old-config.json luci-config.json;cp old-lock.json luci-lock.json
python3 "$repo/tools/lucky/daily.py" apply --config luci-config.json --lock luci-lock.json --plan plan-luci.json
mkdir build-luci
mk lucky "$(jq -r '.core+"-r"+(.package_release|tostring)' old-config.json)" "$arch" "different rebuilt core" build-luci
mk luci-app-lucky "$(jq -r .luci luci-config.json)" noarch "new LuCI" build-luci
mk luci-i18n-lucky-zh-cn 2.0-r1 noarch "new translation" build-luci
python3 "$repo/tools/lucky/retain-unchanged.py" old-config.json old-lock.json plan-luci.json build-luci feed keys/lucky.pem selected-luci
cmp "selected-luci/lucky-$(jq -r '.core+"-r"+(.package_release|tostring)' old-config.json).apk" "feed/$arch/lucky-$(jq -r '.core+"-r"+(.package_release|tostring)' old-config.json).apk"
test -f "selected-luci/luci-app-lucky-$(jq -r .luci luci-config.json).apk"
test -f selected-luci/luci-i18n-lucky-zh-cn-2.0-r1.apk
bash "$repo/tools/lucky/test-candidate.sh" luci-config.json selected-luci

# Prepare isolated local git repositories like production: base config on
# main, original signed index on feed branch, separate feed git object store.
git init -q --bare "$D/remote.git"
git init -q -b main "$D/main"
git -C main config user.name test; git -C main config user.email test@example.invalid
cp old-config.json main/lucky-feed.json;cp old-lock.json main/sources.lock.json
git -C main add .;git -C main commit -qm baseline
old_main=$(git -C main rev-parse HEAD)
git -C main remote add origin "$D/remote.git";git -C main push -q origin HEAD:refs/heads/main
git init -q -b lucky-apk-v1 feed
git -C feed config user.name test;git -C feed config user.email test@example.invalid
git -C feed add .;git -C feed commit -qm baseline
old_feed=$(git -C feed rev-parse HEAD)
git -C feed remote add origin "$D/remote.git";git -C feed push -q origin HEAD:refs/heads/lucky-apk-v1
bash "$repo/tools/lucky/publish.sh" "$D/feed" "$D/selected" "$D/new-config.json" "$D/test-key.pem" "$D/keys/lucky.pem"
git -C feed add .;git -C feed commit -qm bump
cp new-config.json main/lucky-feed.json;cp new-lock.json main/sources.lock.json
git -C main add .;git -C main commit -qm bump
new_main=$(git -C main rev-parse HEAD);new_feed=$(git -C feed rev-parse HEAD)
source "$repo/tools/lucky/atomic-refs.sh"
# Explicit stale expected ref must refuse both updates.
if push_lucky_refs "$D/main" "$D/feed" "$(printf %040d 0)" "$old_feed"; then exit 1;fi
test "$(git --git-dir=remote.git rev-parse refs/heads/main)" = "$old_main"
test "$(git --git-dir=remote.git rev-parse refs/heads/lucky-apk-v1)" = "$old_feed"
push_lucky_refs "$D/main" "$D/feed" "$old_main" "$old_feed"
test "$(git --git-dir=remote.git rev-parse refs/heads/main)" = "$new_main"
test "$(git --git-dir=remote.git rev-parse refs/heads/lucky-apk-v1)" = "$new_feed"

python3 -u - <<'PY' >http.log 2>&1 &
import http.server,os
os.chdir("feed")
s=http.server.ThreadingHTTPServer(("127.0.0.1",0),http.server.SimpleHTTPRequestHandler)
open("../port","w").write(str(s.server_port));s.serve_forever()
PY
pid=$!
for i in {1..50};do [[ -s port ]] && break;sleep .1;done
url="http://127.0.0.1:$(cat port)/$arch/packages.adb"
bash "$repo/tools/lucky/verify-http.sh" "$url" "$D/keys/lucky.pem" "$D/new-config.json"

# Roll back just the index/configs as new commits, retaining new APK binaries.
cp old-index.adb "feed/$arch/packages.adb"
(cd "feed/$arch";sha256sum packages.adb *.apk ponwrt-lucky-v1.pem > sha256sums)
git -C feed add .;git -C feed commit -qm rollback
cp old-config.json main/lucky-feed.json;cp old-lock.json main/sources.lock.json
git -C main add .;git -C main commit -qm rollback
push_lucky_refs "$D/main" "$D/feed" "$new_main" "$new_feed"
cmp old-index.adb "feed/$arch/packages.adb"
test -f "feed/$arch/lucky-$(jq -r '.core+"-r"+(.package_release|tostring)' new-config.json).apk"
git --git-dir=remote.git show refs/heads/main:lucky-feed.json | cmp old-config.json -
git --git-dir=remote.git show "refs/heads/lucky-apk-v1:$arch/packages.adb" | cmp old-index.adb -
bash "$repo/tools/lucky/verify-http.sh" "$url" "$D/keys/lucky.pem" "$D/old-config.json"
echo 'PASS daily stable change, immutable unchanged APK retention, atomic dual-ref update, stale-ref refusal, signed HTTP update and previous-index rollback.'
