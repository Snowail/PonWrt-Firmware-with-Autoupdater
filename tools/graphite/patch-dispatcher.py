#!/usr/bin/env python3
"""Preserve native JSON and legacy Lua menu discovery for Professional mode.
An invalid installed legacy controller must not prevent the management UI from
loading. Native ACL, CSRF, auth plugins and explicit route execution remain unchanged.
The optional root management alias canonicalizes before every native auth check.
"""
import hashlib,sys
from pathlib import Path
p=Path(sys.argv[1]);src=p.read_bytes()
PIN='52d939f81d825b087c8cddab6c86515c6b1130adfa36bccda5bae127f69e5c17'
old=b"let files = glob('/usr/share/luci/menu.d/*.json', '/usr/lib/lua/luci/controller/*.lua', '/usr/lib/lua/luci/controller/*/*.lua');"
assert hashlib.sha256(src).hexdigest()==PIN and src.count(old)==1,'unreviewed native dispatcher drift'
legacy=b"\t\telse if (load_luabridge(true))\n\t\t\tdata = runtime.call('luci.dispatcher', 'process_lua_controller', file);"
guarded=br'''		else if (load_luabridge(true)) {
			try {
				data = runtime.call('luci.dispatcher', 'process_lua_controller', file);
			}
			catch {
				warn("Lua controller could not be loaded: " + basename(file) + "\n");
			}
		}'''
assert src.count(legacy)==1
dst=src.replace(legacy,guarded,1)
assert dst.replace(guarded,legacy,1)==src
# No new auth provider or independent rpcd principal. Root's existing password,
# native session login, auth challenge plugins and recovery name all survive.
imp=b"import { open, readfile, stat, glob, lsdir, unlink, basename } from 'fs';"
imp_new=b"import { open, readfile, stat, lstat, glob, lsdir, unlink, basename } from 'fs';"
anchor=b"function session_setup(user, pass, path) {"
helper=br'''// A management name is only an optional alias for the native root login.
// Fall back to the original native login flow; never map a colliding or unsafe name.
function ponwrt_login_alias_value() {
	try {
		let path = '/etc/config/ponwrt_account';
		let before = lstat(path);
		if (before?.type != 'file' || before.uid != 0 || before.gid != 0 || before.mode != 384 ||
		    before.nlink != 1 || before.size > 160)
			return null;
		let raw = readfile(path, 161);
		let after = lstat(path);
		if (type(raw) != 'string' || length(raw) != before.size ||
		    after?.type != 'file' || after.uid != 0 || after.gid != 0 || after.mode != 384 || after.nlink != 1 ||
		    after.inode != before.inode || after.size != before.size ||
		    after.mtime != before.mtime || after.ctime != before.ctime)
			return null;
		let alias = match(raw, /^config account 'main'\n\toption alias '([a-z][a-z0-9_-]{2,31})'\n$/)?.[1];
		if (!alias || alias == 'root')
			return null;
		let ps = lstat('/etc/passwd');
		if (ps?.type != 'file' || ps.uid != 0 || ps.gid != 0 || ps.nlink != 1 ||
		    ps.perm.group_write || ps.perm.other_write || ps.size > 65536)
			return null;
		let passwd = readfile('/etc/passwd', 65537);
		if (!length(passwd) || length(passwd) != ps.size)
			return null;
		let root_count = 0;
		for (let line in split(passwd, '\n')) {
			if (!length(line)) continue;
			let m = match(line, /^([^:]+):[^:]*:([0-9]+):/);
			if (!m || m[1] == alias)
				return null;
			if (m[1] == 'root') {
				if (+m[2] != 0) return null;
				root_count++;
			}
		}
		if (root_count != 1)
			return null;
		let count = 0, shadow_root = false, collision = false;
		uci.foreach('rpcd', 'login', s => {
			if (s.username == alias) collision = true;
			if (s.username == 'root') {
				count++;
				shadow_root = s.password == '$p$root';
			}
		});
		if (collision || count != 1 || !shadow_root)
			return null;
		return alias;
	}
	catch (e) { return null; }
}
function ponwrt_login_canonical(user) {
	let alias = ponwrt_login_alias_value();
	return alias && type(user) == 'string' && user == alias ? 'root' : user;
}

'''
check=b"let auth_check = get_challenges(http, user ?? 'root');"
check_new=b"user = ponwrt_login_canonical(user);\n\t\t\t\t"+check
assert dst.count(imp)==1 and dst.count(anchor)==1 and dst.count(check)==1
alias_dst=dst.replace(imp,imp_new,1).replace(anchor,helper+anchor,1).replace(check,check_new,1)
assert alias_dst.replace(imp_new,imp,1).replace(helper+anchor,anchor,1).replace(check_new,check,1)==dst
p.write_bytes(alias_dst);p.chmod(0o644)
print('PASS pinned native dispatcher: native JSON/Lua discovery, per-controller error isolation and collision-checked canonical root alias; original auth/2FA/ACL/session/CSRF execution preserved')
