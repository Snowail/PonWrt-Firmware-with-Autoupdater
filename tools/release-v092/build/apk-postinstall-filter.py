#!/usr/bin/env python3
"""Preserve native apk script tar records verbatim, dropping only executed
post-install entries. GNU tar 1.35 --delete corrupts this specific native
archive on some profile sizes, including repeated and one-shot deletion.
"""
import hashlib,io,os,re,stat,sys,tarfile,tempfile
from pathlib import Path

def inspect(data):
 rows=[];seen=set();cursor=0
 with tarfile.open(fileobj=io.BytesIO(data),mode='r:') as archive:
  for m in archive.getmembers():
   assert m.isfile() and m.name==Path(m.name).name and m.name not in seen and re.fullmatch(r'[^/\x00]+\.X1[0-9a-f]{40}\.[a-z-]+',m.name),m.name
   assert m.offset==cursor and m.offset_data>=m.offset+512 and (m.offset_data-m.offset)%512==0 and 0<=m.size<=1024*1024,m.name
   cursor=m.offset_data+((m.size+511)//512)*512;assert cursor<=len(data),m.name
   raw=data[m.offset:cursor];body=archive.extractfile(m).read();assert body==data[m.offset_data:m.offset_data+m.size]
   assert m.uid==0 and m.gid==0 and m.mode==0o755 and m.mtime==0,m.name
   rows.append((m.name,raw,body));seen.add(m.name)
 assert rows and len(data)-cursor>=1024 and data[cursor:]==bytes(len(data)-cursor),'nonzero or missing tar terminator'
 return rows

def filter_archive(data,executed):
 original=inspect(data);post={n:body for n,_,body in original if n.endswith('.post-install')}
 assert post==executed and post,'executed list/body differs from native archived post-install scripts'
 keep=[x for x in original if not x[0].endswith('.post-install')]
 result=b''.join(x[1] for x in keep)+bytes(1024)
 assert inspect(result)==keep,'retained records changed or duplicated'
 return result,len(original),len(post),len(keep)

def main():
 archive=Path(sys.argv[1]);assert archive.name=='scripts.tar' and archive.is_file() and not archive.is_symlink()
 st=archive.stat();files=list(map(Path,sys.argv[2:]));assert files and all(x.parent.resolve()==archive.parent.resolve() and x.is_file() and not x.is_symlink() and x.name.endswith('.post-install') for x in files)
 executed={x.name:x.read_bytes() for x in files};assert len(executed)==len(files)
 before=archive.read_bytes();assert 0<len(before)<=64*1024*1024
 result,n,removed,kept=filter_archive(before,executed)
 fd,tmp=tempfile.mkstemp(prefix='.ponwrt-apk-scripts-',dir=archive.parent)
 try:
  with os.fdopen(fd,'wb') as f:
   f.write(result);f.flush();os.fsync(f.fileno());os.fchmod(f.fileno(),stat.S_IMODE(st.st_mode))
  nst=os.stat(tmp);assert nst.st_uid==st.st_uid and nst.st_gid==st.st_gid,'archive ownership differs'
  os.utime(tmp,ns=(st.st_atime_ns,st.st_mtime_ns));os.replace(tmp,archive)
 finally:
  if os.path.lexists(tmp):os.unlink(tmp)
 assert archive.read_bytes()==result
 h=lambda x:hashlib.sha256(x).hexdigest()
 print(f'PASS native APK script tar exact raw retained records: original={n}, executed post-install={removed}, retained={kept}; before={h(before)} after={h(result)}')
if __name__=='__main__':main()
