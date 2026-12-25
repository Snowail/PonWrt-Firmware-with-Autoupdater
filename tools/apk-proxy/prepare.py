"""Create the small userspace APK-only patch from exact locked PonWrt source."""
import difflib
from pathlib import Path
import re
import sys

repo, upstream = map(Path, sys.argv[1:])
pkg = upstream / "package/system/apk"
recipe = pkg / "Makefile"
text = recipe.read_text()
assert re.search(r"^PKG_RELEASE:=5$", text, re.M)
assert "PKG_SOURCE_VERSION:=b5a31c0d865342ad80be10d68f1bb3d3ad9b0866" in text
text = text.replace("PKG_RELEASE:=5", "PKG_RELEASE:=6")
text = text.replace("DEPENDS:=+zlib +libuclient", "DEPENDS:=+zlib +libuclient +curl")
recipe.write_text(text)
p = (pkg / "patches/0101-io-add-support-for-libuclient-io_url.patch").read_text()
a = p.index("+++ b/src/io_url_libuclient.c\n")
b = p.index("--- /dev/null", a)
old = "".join(l[1:]+"\n" for l in p[a:b].splitlines()[2:] if l.startswith("+"))
assert "static int uclient_http_error" in old and "apk_io_url_istream" in old
new = old.replace('#include "apk_io.h"', '#include "apk_io.h"\n#include "apk_print.h"')
marker = "static void uclient_get_meta"
new = new.replace(marker, (repo / "tools/apk-proxy/backend.inc").read_text() + "\n" + marker)
marker = "\tstruct apk_uclient_istream *fis;\n\n\tfis = calloc"
assert marker in new
new = new.replace(marker, '''\tstruct apk_uclient_istream *fis;
\tchar proxy[1024] = {0};
\tint configured = ponwrt_read_proxy(proxy);
\tif (configured < 0 && ponwrt_proxy_out)
\t\tapk_warn(ponwrt_proxy_out, "Invalid shared download proxy configuration; using direct transport");
\tif (configured > 0) {
\t\tint fd = ponwrt_proxy_download(url, proxy);
\t\tmemset(proxy, 0, sizeof proxy);
\t\tif (fd < 0) return ERR_PTR(fd);
\t\treturn apk_istream_from_fd(fd);
\t}

\tfis = calloc''')
new = new.replace("\tatexit(uclient_stream_exit);","\tponwrt_proxy_out = out;\n\tatexit(uclient_stream_exit);")
new = new.replace("\tuclient_stream_set_timeout(seconds);","\tponwrt_proxy_timeout = seconds;\n\tuclient_stream_set_timeout(seconds);")
assert "ponwrt_proxy_download(url, proxy)" in new
patch = "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                    "a/src/io_url_libuclient.c", "b/src/io_url_libuclient.c"))
(pkg / "patches/9999-ponwrt-shared-proxy.patch").write_text(patch)
