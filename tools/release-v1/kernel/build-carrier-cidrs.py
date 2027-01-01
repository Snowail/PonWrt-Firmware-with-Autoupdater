#!/usr/bin/env python3
"""Produce exclusive carrier CIDRs; overlapping/unknown destination ranges fall back."""
import ipaddress as ip
import sys
from pathlib import Path
src,dst=map(Path,sys.argv[1:])
names={'mobile':'cmcc','unicom':'unicom','telecom':'chinanet'}
events={}
for name,file in names.items():
 for net in ip.collapse_addresses(ip.IPv4Network(s.strip()) for s in (src/(file+'.txt')).read_text().splitlines() if s.strip()):
  a,b=int(net.network_address),int(net.broadcast_address)+1
  events.setdefault(a,[]).append((name,1));events.setdefault(b,[]).append((name,-1))
out={k:[] for k in names};active={k:0 for k in names};last=0
for pos,changes in sorted(events.items()):
 known=[n for n,v in active.items() if v]
 if pos>last and len(known)==1:
  out[known[0]]+=list(ip.summarize_address_range(ip.IPv4Address(last),ip.IPv4Address(pos-1)))
 for n,delta in changes:active[n]+=delta
 last=pos
for n,v in out.items():
 (dst/(n+'.cidr')).write_text('\n'.join(map(str,ip.collapse_addresses(v)))+'\n')
 print(n,len(v))
