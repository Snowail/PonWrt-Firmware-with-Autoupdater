#!/usr/bin/env python3
"""Decode bounded PonWrt pre-write checkpoints OFFLINE. Never opens device nodes."""
import argparse, os, stat
from pathlib import Path

N=262144; CAP=380928; MAX=3*1024*1024+1024
FACTORY={
 'fiberhome_an4475-g2':2097152,'fiberhome_hg5382a':1048576,
 'gemtek_xg2010g':2097152,'unionman_ung00a':2359296,
 'znxt_zn504xg-d':2359296,'znxt_zn515xg-d':2359296}
for base in ('fiberhome_hg5385f-ct','fiberhome_hg5585f-ct','fiberhome_hg5585f-cu'):
    FACTORY[base]=FACTORY[base+'-usb-sfp']=1048576
PAIR={p:N for p in ('nokia_xg-040g-md-ubi','nokia_xg-040g-md-ubi-usb-sfp','nokia_xg-040g-tf-ubi','nokia_xg-040g-mf-ubi','nokia_xg-040g-mf')}
PAIR.update({p:380928 for p in ('fiberhome_hg5380a-ubi','fiberhome_hg5580a-ubi')})
def read_checkpoint(p):
    if not getattr(os,'O_PATH',0) or not Path('/proc/self/fd').is_dir():
        raise SystemExit('Use Linux or WSL2, on a local private filesystem.')
    fd=os.open(p,os.O_PATH|os.O_NOFOLLOW)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size>MAX: raise ValueError('not a bounded regular checkpoint file')
        with open('/proc/self/fd/'+str(fd),'rb') as f:b=f.read(MAX+1)
    finally:os.close(fd)
    header,sep,data=b.partition(b'\n\n')
    if not sep or len(header)>512: raise ValueError('header')
    lines=header.decode('ascii').splitlines()
    meta={}
    for line in lines[1:]:
        if line=='(-1=absent,0=empty)':continue
        k,eq,v=line.partition('=')
        if not eq or k in meta:raise ValueError('header')
        meta[k]=v
    if lines[0]=='PONWRT-MODEL-RAW-V1':
        profile=meta.get('profile');storage=meta.get('storage')
        if profile in FACTORY: names=['factory'];size=FACTORY[profile]
        elif profile in PAIR: names=['bosa','ri'];size=PAIR[profile]
        else:raise ValueError('profile')
        if storage!=('mtd' if profile=='nokia_xg-040g-mf' else 'ubi'):raise ValueError('storage')
        if set(meta)!={'profile','storage'}|{k+'_bytes' for k in names}:raise ValueError('header')
        sizes=[(k,int(meta[k+'_bytes'])) for k in names]
        allowed={size} if storage=='mtd' else {-1,0,size,*(((size+leb-1)//leb)*leb for leb in (126976,122880))}
        if any(n not in allowed for _,n in sizes) or len(data)!=sum(max(n,0) for _,n in sizes):raise ValueError('data length')
        pos=0;result={}
        for k,n in sizes:
            result[k]=None if n<0 else data[pos:pos+n];pos+=max(n,0)
        return result
    if meta.get('profile')!='nokia_xg-040g-md-ubi':raise ValueError('profile')
    if lines[0]=='PONWRT-PREWRITE-V1':
        k=meta['target'];other=meta['companion']
        if {k,other}!={'bosa','ri'}:raise ValueError('targets')
        n=int(meta['before_bytes']);present=meta.get('before_present')
        if n not in (0,N,CAP) or int(meta['companion_bytes']) not in (N,CAP) or present not in ('yes','no',None) or (present=='no' and n):raise ValueError('length')
        # Older zero-length checkpoints did not distinguish absence from an empty volume.
        sizes=[(k, -1 if present=='no' or (present is None and n==0) else n),(other,int(meta['companion_bytes']))]
    elif lines[0]=='PONWRT-RAW-BEFORE-V1':sizes=[(k,int(meta[k+'_bytes'])) for k in ('bosa','ri')]
    else:raise ValueError('format')
    if any(n not in (-1,0,N,CAP) for _,n in sizes) or len(data)!=sum(max(n,0) for _,n in sizes):raise ValueError('data length')
    pos=0;result={}
    for k,n in sizes:
        result[k]=None if n<0 else data[pos:pos+n];pos+=max(n,0)
    return result
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('checkpoint',type=Path);ap.add_argument('new_directory',type=Path);a=ap.parse_args()
    files=read_checkpoint(a.checkpoint);os.umask(0o077);a.new_directory.mkdir(mode=0o700)
    for k,data in files.items():
        if data is None:print(k,'absent / no recoverable bytes');continue
        with (a.new_directory/(k.upper()+'.bin')).open('xb') as f:f.write(data)
        print(k,len(data),'bytes')
if __name__=='__main__':main()
