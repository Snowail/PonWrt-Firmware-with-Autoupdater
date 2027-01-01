#!/usr/bin/env python3
"""Extract the final sysupgrade image and exercise public LuCI assets via actual uhttpd."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time


def filesystem_offset(image):
    """Read the FIT filesystem node, not an arbitrary squashfs magic match."""
    with image.open('rb') as stream:
        hdr = stream.read(40)
        magic, size, struct_off, strings_off, _, _, _, _, strings_size, struct_size = struct.unpack('>10I',hdr)
        assert magic == 0xd00dfeed and 40 <= size <= min(image.stat().st_size, 1024*1024)
        stream.seek(0); data=stream.read(size)
        assert struct_off+struct_size<=size and strings_off+strings_size<=size
        i=struct_off; stack=[]; nodes={}
        def cstring(off, limit):
            end=data.index(0, off, limit); return data[off:end].decode('ascii'), end+1
        while i<struct_off+struct_size:
            token,=struct.unpack_from('>I',data,i); i+=4
            if token==1:
                key,end=cstring(i,struct_off+struct_size); stack.append(key); i=(end+3)&~3
            elif token==2: stack.pop()
            elif token==3:
                count,off=struct.unpack_from('>II',data,i); i+=8
                assert i+count<=struct_off+struct_size and off<strings_size
                key,_=cstring(strings_off+off,strings_off+strings_size)
                nodes.setdefault(tuple(stack),{})[key]=data[i:i+count];i=(i+count+3)&~3
            elif token==4: continue
            elif token==9: break
            else: raise ValueError(f'Invalid FIT token {token}')
        fs,=[v for k,v in nodes.items() if len(k)==3 and k[:2]==('', 'images') and v.get('type')==b'filesystem\0']
        assert fs['compression']==b'none\0' and fs['arch']==b'arm64\0'
        assert len(fs['data-size'])==4
        count,=struct.unpack('>I',fs['data-size'])
        if 'data-position' in fs:
            offset,=struct.unpack('>I',fs['data-position'])
        else:
            offset=(size+3)&~3; offset+=struct.unpack('>I',fs['data-offset'])[0]
        assert offset>=size and count>96 and offset+count<=image.stat().st_size
        stream.seek(offset); assert stream.read(4)==b'hsqs'
        return offset


def extract_image(image, work, root):
    offset=0
    if image.suffix=='.itb': offset=filesystem_offset(image)
    elif image.suffix=='.bin':
        with tarfile.open(image,'r:*') as tf:
            member,=[m for m in tf.getmembers() if m.isfile() and Path(m.name).name=='root']
            squash=work/'root.squashfs'
            with tf.extractfile(member) as src,squash.open('wb') as dst: shutil.copyfileobj(src,dst)
        image=squash
        with image.open('rb') as stream: assert stream.read(4)==b'hsqs'
    else: raise ValueError('Unknown sysupgrade image format')
    subprocess.run(['unsquashfs','-processors','2','-no-progress','-no-xattrs','-o',str(offset),'-d',str(root),str(image)],check=True,stdout=subprocess.DEVNULL)


def check_resource(root, name, exact=False):
    p=root/name; s=p.lstat()
    assert stat.S_ISREG(s.st_mode) and s.st_uid==0 and s.st_gid==0,(name,s)
    assert s.st_mode & stat.S_IROTH,(name,oct(stat.S_IMODE(s.st_mode)))
    assert not (s.st_mode & (stat.S_IWGRP|stat.S_IWOTH)),name
    if exact: assert stat.S_IMODE(s.st_mode)==0o644,(name,oct(stat.S_IMODE(s.st_mode)))
    for parent in p.parents:
        assert parent.is_dir() and not parent.is_symlink(),parent
        assert parent.stat().st_mode & stat.S_IXOTH,parent
        if parent==root: break
    return p


def http_get(port,path):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
    try:
        conn.request('GET',path); reply=conn.getresponse(); return reply.status,reply.read()
    finally: conn.close()


def main(out,assembly=None):
    assert os.geteuid()==0,'Run as root in an isolated network namespace'
    out=Path(out).resolve(); capsule=json.loads((out/'version.json').read_text()); cache=json.loads((out/'luci-resource-version.json').read_text()); generation=cache['generation']; assert re.fullmatch(r'pon-[0-9a-f]{16}',generation)
    image=out/capsule['file']; assert image.is_file() and image.parent==out
    with image.open('rb') as stream: assert hashlib.file_digest(stream,'sha256').hexdigest()==capsule['sha256']
    subprocess.run(['ip','link','set','lo','up'],check=True)
    with tempfile.TemporaryDirectory(prefix='ponwrt-web-image-') as td:
        work=Path(td);root=work/'root'
        extract_image(image,work,root)
        manifest,=out.glob('*.manifest')
        first_party='ponwrt-ui - ' in manifest.read_text()
        dual='ponwrt-ui - 3.2.0-r11' in manifest.read_text()
        if first_party:
            assert assembly, 'Missing first-party assembly attestation path'
            assembly=Path(assembly);module=assembly/'first-party'
            verifier='verify-dual.py' if dual else 'verify-first-party.py'
            dirs=[str(module/n) for n in ('core','network','services','system')]
            if not dual:dirs.append(str(assembly/'proxy-userspace/npu'))
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'graphite'/verifier),str(root),str(manifest),str(assembly/'source/files'),*dirs,'--final-image'],check=True)
        header=check_resource(root,'usr/share/ucode/luci/template/header.ut',exact=True)
        assert f'luci.js?v={generation}-{{{{ pkgs_update_time }}}}' in header.read_text()
        names=['www/luci-static/resources/luci.js','www/luci-static/resources/view/network/interfaces.js','www/luci-static/resources/view/system/flash.js','www/luci-static/resources/view/package-manager.js','www/luci-static/resources/view/airoha_npu/status.js']
        # The new IPTV package's public assets are bound via source locks;
        # overlay-backed DAE/local services/game UI via exact byte cache entries.
        names += ['www/luci-static/resources/view/iptv/config.js','www/luci-static/resources/view/iptv/channels.js',
                  'www/luci-static/resources/view/network/gameblock.js',
                  'www/luci-static/resources/view/system/system.js','www/luci-static/resources/ponwrt/ntp.js',
                  'www/luci-static/resources/view/p910nd.js','www/luci-static/resources/view/ponwrt/wol.js',
                  'www/luci-static/resources/view/system/ponwrt-usb.js',
                  'www/luci-static/resources/view/dae/main.js','www/luci-static/resources/daeuniverse/service.js',
                  'www/luci-static/resources/view/ddns/overview.js','www/luci-static/resources/view/natmap.js','www/luci-static/resources/view/xfrpc.js',
                  'www/luci-static/resources/view/zerotier/config.js','www/luci-static/resources/view/zerotier/interface.js']
        if dual: names.append('www/luci-static/resources/view/ponwrt/tv-client.js')
        for removed in ('www/luci-static/resources/view/iptv/player.js','www/luci-static/resources/iptv/mpegts-1.8.0.js','www/luci-static/resources/iptv/mpegts-LICENSE'):
            assert not (root/removed).exists(), removed
        for name in set(names)|{x for x in cache['files'] if x.startswith('www/luci-static/')}:
            p=check_resource(root,name,exact=name != names[0])
            if name in cache['files']: assert hashlib.sha256(p.read_bytes()).hexdigest()==cache['files'][name],name
        for name in ('tmp','dev'): (root/name).mkdir(exist_ok=True)
        for name,minor in (('null',3),('urandom',9)):
            p=root/'dev'/name
            if not p.exists(): os.mknod(p,0o20666,os.makedev(1,minor))
        assert (root/'usr/sbin/uhttpd').is_file()
        with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
        command=['chroot',str(root),'/usr/sbin/uhttpd','-f','-h','/www','-p',f'127.0.0.1:{port}']
        with (work/'uhttpd.log').open('wb') as log:
            proc=subprocess.Popen(command,stdout=log,stderr=log)
            try:
                for attempt in range(100):
                    if proc.poll() is not None: raise RuntimeError('uhttpd exited before serving')
                    try:
                        with socket.create_connection(('127.0.0.1',port),0.2): break
                    except OSError: time.sleep(0.05)
                else: raise RuntimeError('uhttpd listener never became ready')
                # LuCI's real loader appends this query string to all class URLs.
                timestamp=int((root/'lib/apk/db/installed').stat().st_mtime)
                query=f'?v={generation}-{timestamp}'
                for name in names:
                    path='/'+name.removeprefix('www/')
                    for suffix in ('',query):
                        status,body=http_get(port,path+suffix)
                        assert status==200 and body==(root/name).read_bytes(),(path,suffix,status)
                    print('HTTP 200',path+query)
                # Prove the gate detects precisely the incident, and do not
                # touch the original image or Image Builder's rootfs.
                path='/luci-static/resources/view/system/flash.js'+query
                flash=root/names[2]; flash.chmod(0o600)
                status,_=http_get(port,path); assert status==403,status
                flash.chmod(0o644)
                status,body=http_get(port,path); assert status==200 and body==flash.read_bytes(),status
                print('PASS uhttpd 0600 negative control -> 403, restored 0644 -> 200')
                print(f'PASS actual firmware ARM64 uhttpd static resources 200: {generation}')
            finally:
                proc.terminate()
                try: proc.wait(timeout=5)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()

        if first_party:
            from importlib.util import spec_from_file_location, module_from_spec
            live=spec_from_file_location('live_graphite',Path(__file__).with_name('live-graphite.py'))
            mod=module_from_spec(live);live.loader.exec_module(mod);mod.check(root,work,out)
        from importlib.util import spec_from_file_location, module_from_spec
        spec=spec_from_file_location('defaults_test',Path(__file__).with_name('test-defaults-arm.py'))
        defaults=module_from_spec(spec);spec.loader.exec_module(defaults)
        defaults.test(root,Path(__file__).resolve().parents[1]/'uci-defaults')

if __name__=='__main__': main(*sys.argv[1:])
