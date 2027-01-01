#!/usr/bin/env python3
"""Extract bounded inline FIT 'data' properties using the DTB structure format."""
import struct
from pathlib import Path
def fit_data(path,node):
 b=Path(path).read_bytes()
 assert len(b)>=40
 magic,total,off_struct,off_strings,off_reserve,version,last_comp,boot,size_strings,size_struct=struct.unpack_from('>10I',b)
 assert magic==0xd00dfeed and 40<=total<=len(b) and off_struct+size_struct<=total and off_strings+size_strings<=total
 end=off_struct+size_struct;strings=b[off_strings:off_strings+size_strings];pos=off_struct;stack=[];found=[]
 def word():
  nonlocal pos
  assert pos+4<=end;v=struct.unpack_from('>I',b,pos)[0];pos+=4;return v
 while pos+4<=end:
  t=word()
  if t==1:
   j=b.index(0,pos,end);stack.append(b[pos:j].decode('ascii'));pos=(j+4)&~3
  elif t==2:
   assert stack;stack.pop()
  elif t==3:
   size=word();ofs=word();assert 0<=ofs<len(strings) and pos+size<=end
   j=strings.index(0,ofs);name=strings[ofs:j].decode('ascii')
   if '/'.join(stack)==node and name=='data':found.append(b[pos:pos+size])
   pos=(pos+size+3)&~3
  elif t==4:continue
  elif t==9:break
  else:raise AssertionError(('invalid FDT token',t))
 assert len(found)==1 and found[0],(node,len(found))
 return found[0]
