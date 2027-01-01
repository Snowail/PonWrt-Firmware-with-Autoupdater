#!/usr/bin/env python3
"""Strict native FIT node extraction; no magic scanning or untrusted paths."""
import hashlib,gzip,lzma,struct,tarfile,tempfile,shutil
from pathlib import Path

def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def fit_parts(blob):
 magic,size,so,st,_,_,_,_,ss,sz=struct.unpack_from('>10I',blob)
 assert magic==0xd00dfeed and 40<=size<=len(blob) and so+sz<=size and st+ss<=size
 i=so;stack=[];nodes={}
 def cs(pos,limit):
  end=blob.index(0,pos,limit);return blob[pos:end].decode('ascii'),end+1
 while i<so+sz:
  t,=struct.unpack_from('>I',blob,i);i+=4
  if t==1:
   key,end=cs(i,so+sz);stack.append(key);i=(end+3)&~3
  elif t==2:stack.pop()
  elif t==3:
   count,off=struct.unpack_from('>II',blob,i);i+=8;assert i+count<=so+sz and off<ss
   key,_=cs(st+off,st+ss);n=nodes.setdefault(tuple(stack),{});assert key not in n;n[key]=blob[i:i+count];i=(i+count+3)&~3
  elif t==4:continue
  elif t==9:break
  else:raise ValueError(t)
 def one(typ):
  n,=[v for k,v in nodes.items() if len(k)==3 and k[:2]==('','images') and v.get('type')==typ]
  assert n['arch']==b'arm64\0'
  if 'data' in n:
   assert 'data-position' not in n and 'data-size' not in n
   value=n['data']
  else:
   length,=struct.unpack('>I',n['data-size'])
   if 'data-position' in n:off,=struct.unpack('>I',n['data-position'])
   else:off=((size+3)&~3)+struct.unpack('>I',n['data-offset'])[0]
   assert off>=size and 0<length<=len(blob)-off;value=blob[off:off+length]
  return n['compression'],value
 ct,k=one(b'kernel\0');dtc,dt=one(b'flat_dt\0');assert dtc==b'none\0' and dt[:4]==b'\xd0\x0d\xfe\xed'
 if ct==b'gzip\0':raw=gzip.decompress(k)
 else:
  assert ct==b'lzma\0';d=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE);raw=d.decompress(k,max_length=128*1024*1024);assert d.eof
 assert 64<=len(raw)<128*1024*1024 and raw[56:60]==b'ARM\x64'
 return ct,k,dt,raw

def image_kernel(image):
 image=Path(image)
 if image.suffix=='.itb':return image.read_bytes()
 assert image.suffix=='.bin'
 with tarfile.open(image,'r:*') as f:
  m,=[m for m in f.getmembers() if m.isfile() and Path(m.name).name=='kernel']
  assert 0<m.size<=8*1024*1024
  return f.extractfile(m).read()

def squash_source(image,work,offset_reader):
 image=Path(image)
 if image.suffix=='.itb':return image,offset_reader(image)
 assert image.suffix=='.bin'
 dst=Path(work)/'root.squashfs'
 with tarfile.open(image,'r:*') as f:
  m,=[m for m in f.getmembers() if m.isfile() and Path(m.name).name=='root']
  assert 96<m.size<=96*1024*1024
  with f.extractfile(m) as a,dst.open('xb') as b:shutil.copyfileobj(a,b)
 with dst.open('rb') as f:assert f.read(4)==b'hsqs'
 return dst,0

def verify_stock_factory_rootfs(sysupgrade,factory):
 """Nokia stock MF native UBI rootfs image must contain exact TAR SquashFS.
 Parse headers/volume table, no device I/O; factory pair is not raw rootfs_1.
 """
 import zlib
 factory=Path(factory);raw=factory.read_bytes();peb=128*1024
 assert len(raw)>2*peb and len(raw)%peb==0
 def crc(x):return zlib.crc32(x)^0xffffffff
 volumes={};offsets=set();seqs=set();layout=0x7fffffff-4096;empty_pebs=[]
 for i in range(0,len(raw),peb):
  block=raw[i:i+peb];ec=block[:64]
  if block==b'\xff'*peb:continue
  assert ec[:4]==b'UBI#' and ec[4]==1 and crc(ec[:60])==struct.unpack_from('>I',ec,60)[0],i
  vid,data,seq=struct.unpack_from('>III',ec,16);assert 64<=vid<data<=peb-64 and vid%512==data%512==0;offsets.add((vid,data));seqs.add(seq)
  vh=block[vid:vid+64]
  # Stock recipe UBINIZE_OPTS=-E 5 appends exactly five erased-only
  # reserved eraseblocks with valid EC but no VID or volume data.
  if vh==bytes([255])*64:
   assert block[64:]==bytes([255])*(peb-64);empty_pebs.append(i//peb);continue
  assert vh[:4]==b'UBI!' and vh[4]==1 and vh[5] in (1,2) and crc(vh[:60])==struct.unpack_from('>I',vh,60)[0],i
  vol,ln=struct.unpack_from('>II',vh,8);size,used,pad,dcrc=struct.unpack_from('>IIII',vh,20);assert pad<peb-data
  payload=block[data:peb-pad]
  if vh[5]==2:
   assert 0<size<=len(payload) and 0<=ln<used and crc(payload[:size])==dcrc;payload=payload[:size]
  r=volumes.setdefault(vol,{});assert ln not in r;r[ln]=payload
 assert empty_pebs==list(range(len(raw)//peb-5,len(raw)//peb)),empty_pebs
 assert len(offsets)==1 and len(seqs)==1 and set(volumes[layout])=={0,1}
 table1=volumes[layout][0][:128*172];table2=volumes[layout][1][:128*172];assert table1==table2 and len(table1)==128*172
 names={}
 for n in range(128):
  r=table1[n*172:(n+1)*172];assert crc(r[:168])==struct.unpack_from('>I',r,168)[0],n
  reserved,alignment,pad=struct.unpack_from('>III',r);nl=struct.unpack_from('>H',r,14)[0]
  if reserved==0:assert nl==0;continue
  assert 0<nl<=127 and r[16+nl]==0 and r[12] in (1,2);name=r[16:16+nl].decode('ascii');assert name not in names;names[name]=n
 assert 'rootfs' in names and set(names)<= {'rootfs','rootfs_data'},names
 assert set(volumes)<={layout,*names.values()},set(volumes)
 rv=volumes[names['rootfs']];assert set(rv)==set(range(len(rv)))
 data=b''.join(rv[i] for i in range(len(rv)))
 with tarfile.open(sysupgrade,'r:*') as f:
  m,=[x for x in f.getmembers() if x.isfile() and Path(x.name).name=='root'];sq=f.extractfile(m).read()
 assert sq[:4]==data[:4]==b'hsqs'
 used=struct.unpack_from('<Q',sq,40)[0];assert 96<=used<=len(sq) and used==struct.unpack_from('<Q',data,40)[0] and len(sq)-used<4096
 assert data[:used]==sq[:used] and not any(sq[used:]) and all(v==255 for v in data[used:]),'factory UBI rootfs differs from exact used stock TAR SquashFS or native padding'
 # Native TAR pads the filesystem to alignment with zeros; ubinize stores
 # the identical meaningful SquashFS span and leaves its padding erased.
 return {'factory_rootfs_sha256':sha(factory),'stock_tar_root_sha256':hashlib.sha256(sq).hexdigest(),'exact_squashfs_used_sha256':hashlib.sha256(sq[:used]).hexdigest(),'squashfs_used_bytes':used,'rootfs_bytes':len(sq),'tar_zero_padding_bytes':len(sq)-used,'ubi_erased_padding_bytes':len(data)-used,'factory_volume_names':sorted(names),'eraseblock_bytes':peb,'trailing_erased_ec_only_pebs':len(empty_pebs),'layout_copies_crc_verified':True,'exact_root_squashfs_prefix_and_ff_padding':True}
