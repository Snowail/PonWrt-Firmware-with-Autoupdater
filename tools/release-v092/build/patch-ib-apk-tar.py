#!/usr/bin/env python3
"""Patch only exact native ImageBuilder's broken repeated GNU tar deletion.
Original signed IB remains immutable. Source fixture proof is local provenance.
"""
from pathlib import Path
import difflib,hashlib,sys,shutil
base,ib,derived,log=map(Path,sys.argv[1:]);rel='include/rootfs.mk';original=base/'ib-check'/rel;target=ib/rel;assert original.is_file() and target.is_file() and original.read_bytes()==target.read_bytes()
old=target.read_text();needle='\t\t\t[ -n "$(CONFIG_USE_APK)" ] && $(STAGING_DIR_HOST)/bin/tar --delete -f ./lib/apk/db/scripts.tar $$(basename $$script); \\\n';assert old.count(needle)==1
n=old.replace(needle,'',1)
anchor='\t\t[ -n "$(CONFIG_USE_APK)" ] && $(STAGING_DIR_HOST)/bin/libdeflate-gzip -f -12 -n -S ".gz" ./lib/apk/db/scripts.tar; \\\n';assert n.count(anchor)==1
new='\t\tif [ -n "$(CONFIG_USE_APK)" ]; then \\\n\t\t\tpython3 "$(TOPDIR)/scripts/ponwrt-apk-postinstall-filter.py" ./lib/apk/db/scripts.tar $$IPKG_POSTINST_PATH || exit 1; \\\n\t\t\t$(STAGING_DIR_HOST)/bin/libdeflate-gzip -f -12 -n -S ".gz" ./lib/apk/db/scripts.tar || exit 1; \\\n\t\tfi; \\\n';n=n.replace(anchor,new,1)
helper=ib/'scripts/ponwrt-apk-postinstall-filter.py';assert not helper.exists();shutil.copyfile(derived/'tools/apk-postinstall-filter.py',helper);helper.chmod(0o644)
target.write_text(n);assert not log.exists();log.write_text('Exact reviewed original native rootfs.mk sha256: '+hashlib.sha256(original.read_bytes()).hexdigest()+'\nPatched rootfs.mk sha256: '+hashlib.sha256(target.read_bytes()).hexdigest()+'\nRaw record filter SHA256: '+hashlib.sha256(helper.read_bytes()).hexdigest()+'\n'+''.join(difflib.unified_diff(old.splitlines(True),n.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel)))
print('PASS exact native rootfs recipe local packaging fix only; archive input/other scripts unchanged')
