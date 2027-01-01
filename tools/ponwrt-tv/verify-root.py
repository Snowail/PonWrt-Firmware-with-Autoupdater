#!/usr/bin/env python3
"""Verify exact V5 package payload/owner/mode and no private/default runtime state."""
import argparse,hashlib,importlib.util,json,pathlib,shutil,stat,subprocess,tarfile,tempfile


def verify_image(image,root,owned):
 # ImageBuilder uses fakeroot. Outside that process, the unpacked host files
 # are owned by the build account; the final SquashFS inodes record the real
 # target UID/GID. Never infer target ownership from host stat().
 spec=importlib.util.spec_from_file_location('web_image',pathlib.Path(__file__).resolve().parents[1]/'apk-proxy/test-web-image.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 with tempfile.TemporaryDirectory(prefix='ponwrt-tv-root-verify-') as td:
  if image.suffix=='.itb':
   offset=mod.filesystem_offset(image)
  elif image.suffix=='.bin':
   with tarfile.open(image,'r:*') as tf:
    member,=[m for m in tf.getmembers() if m.isfile() and pathlib.Path(m.name).name=='root']
    image=pathlib.Path(td)/'root.squashfs'
    with tf.extractfile(member) as src,image.open('wb') as dst:shutil.copyfileobj(src,dst)
   with image.open('rb') as stream:assert stream.read(4)==b'hsqs'
   offset=0
  else:raise ValueError(f'Unknown sysupgrade image format: {image}')
  options=['unsquashfs','-processors','2','-o',str(offset),'-no-wildcards']
  listing=subprocess.check_output([*options,'-lln',str(image)],text=True)
  rows={};prefix='squashfs-root/'
  for line in listing.splitlines():
   # Exact numeric listing: filemode UID/GID size date time path. Paths
   # which are symlinks have an additional " -> target" suffix.
   fields=line.split(None,5)
   if len(fields)!=6 or not fields[5].startswith(prefix):continue
   name=fields[5][len(prefix):];name=name.split(' -> ',1)[0] if fields[0].startswith('l') else name
   assert name not in rows,('duplicate final filesystem path',name)
   rows[name]=fields[:2]
  for rel,e in owned.items():
   expected=stat.filemode(stat.S_IFREG|int(e['mode'],8))
   assert rows.get(rel)==[expected,'0/0'],('final image file type/mode/UID/GID',rel,rows.get(rel),expected,'0/0')
  # Only extract the already verified regular files and APK database, once.
  # The extraction is for byte hashes; numeric owner/mode proof above comes
  # directly from the target SquashFS, not from unpacked host filesystem.
  dbrel='lib/apk/db/installed'
  assert rows.get(dbrel,[''])[0].startswith('-'),'final image APK database not regular'
  extracted=pathlib.Path(td)/'verified-files'
  subprocess.run([*options,'-no-xattrs','-no-progress','-d',str(extracted),str(image),*sorted(owned),dbrel],check=True,stdout=subprocess.DEVNULL)
  for rel,e in owned.items():
   p=extracted/rel;assert p.is_file() and not p.is_symlink(),('final image extract',rel)
   assert hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256'],('final image SHA256',rel)
  # Bind the existing build-root owner/provider checks to the actual image.
  p=extracted/dbrel
  assert p.is_file() and not p.is_symlink() and p.read_bytes()==(root/dbrel).read_bytes(),'final image APK database differs from verified build root'
  assert not any(p=='etc/ponwrt-tv' or p.startswith('etc/ponwrt-tv/') for p in rows),'final image contains private TV state'
  assert not any(p.startswith('etc/rc.d/') and p.endswith('ponwrt-tv') for p in rows),'final image TV startup link'
  assert not any(p.startswith('www/cgi-bin/') and p.split('/')[2].startswith('tv-api') for p in rows),'final image TV API exposed in management docroot'


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 for arg in ('root','manifest','work'):parser.add_argument(arg,type=pathlib.Path)
 parser.add_argument('--image',required=True,type=pathlib.Path,help='Actual final sysupgrade FIT/tar image (numeric SquashFS ownership proof)')
 args=parser.parse_args();root,manifest,work=args.root,args.manifest,args.work
 version=json.loads((manifest.parent/'version.json').read_text())
 name=version['file'];assert pathlib.Path(name).name==name,'final image metadata is not a basename'
 image=args.image.resolve()
 assert image==(manifest.parent/name).resolve() and image.parent==manifest.parent.resolve(),'final image path does not match artifact metadata'
 with image.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==version['sha256'],'final image SHA256 does not match artifact metadata'
 att=json.loads((work/'attestation.json').read_text())
 entries={}
 for l in manifest.read_text().splitlines():
  if not l.strip():continue
  n,v=l.split(' - ',1);assert n not in entries;entries[n]=v
 assert att['name']=='ponwrt-tv' and att['version']=='0.1.0-r13'
 db=(root/'lib/apk/db/installed').read_text();owner={};vers={}
 for block in db.split('\n\n'):
  pkg=next((l[2:] for l in block.splitlines() if l.startswith('P:')),None)
  if not pkg:continue
  vers[pkg]=next(l[2:] for l in block.splitlines() if l.startswith('V:'))
  folder=''
  for line in block.splitlines():
   if line.startswith('F:'):folder=line[2:].strip('/')
   if line.startswith('R:'):
    path=folder+'/'+line[2:];assert path not in owner,(path,pkg,owner.get(path));owner[path]=pkg
 assert vers['ponwrt-tv']==entries['ponwrt-tv']=='0.1.0-r13'
 for name,v in att['providers'].items():assert vers[v['name']]==entries[v['name']]==v['version'],(name,v)
 for rel,e in att['owned'].items():
  p=root/rel
  assert p.is_file() and not p.is_symlink() and owner.get(rel)=='ponwrt-tv',(rel,owner.get(rel))
  assert hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256'],rel
  assert stat.S_IMODE(p.stat().st_mode)==int(e['mode'],8),(rel,oct(stat.S_IMODE(p.stat().st_mode)),e['mode'])
 assert {p for p,o in owner.items() if o=='ponwrt-tv'}==set(att['owned'])
 cfg=(root/'etc/config/ponwrt_tv').read_text()
 assert "option enabled '0'" in cfg and "option access 'lan'" in cfg and "option hostname 'tv.router.lan'" in cfg
 assert not (root/'etc/ponwrt-tv').exists()
 assert not (root/'usr/bin/ponwrt-tv-key').exists()
 assert 'id="login-dialog"' not in (root/'usr/share/ponwrt-tv/www/index.html').read_text()
 # /var/run may be a target absolute symlink; never follow it into host /tmp.
 assert not any((root/'etc/rc.d').glob('*ponwrt-tv'))
 menu=json.loads((root/'usr/share/luci/menu.d/ponwrt-tv-client.json').read_text())
 assert set(menu)=={'admin/ponwrt/basic/services/iptv/client','admin/network/iptv/client'}
 assert all(m['title']=='客户端' and m['depends']['acl']==['luci-app-ponwrt-tv'] for m in menu.values())
 acl=json.loads((root/'usr/share/rpcd/acl.d/luci-app-ponwrt-tv.json').read_text())['luci-app-ponwrt-tv']
 assert acl['read']=={'ubus':{'ponwrt.tv':['status']}}
 assert set(acl['write']['ubus']['ponwrt.tv'])=={'enable','disable','ott_preview','ott_commit','ott_clear'}
 assert (root/'usr/libexec/ponwrt-tls-control').is_file()
 assert not list((root/'www/cgi-bin').glob('*tv-api*'))
 verify_image(image,root,att['owned'])
 print('PASS installed exact PonWrt TV package files/modes/owner and actual final SquashFS UID/GID=0/0, ACL/client routes, independent service docroot and default OFF/no credential/no rc symlink')


if __name__=='__main__':main()
