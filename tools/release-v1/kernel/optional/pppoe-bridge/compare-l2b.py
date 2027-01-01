#!/usr/bin/env python3
"""Compare native L2B raw snapshots without guessing unknown words."""
import argparse,re,json
from pathlib import Path
def parse(path):
    text=Path(path).read_text()
    h=re.search(r'^schema: graphite-l2b-learned-v1 soc=([0-9a-f]+) words=(\d+) initialized=(\d+)$',text,re.M)
    if not h or h[3]!='1':raise ValueError(f'{path}: no initialized observer evidence')
    soc=h[1];nw=int(h[2])
    tail=re.search(r'^observed=(\d+) unstable=(\d+) read_failures=(\d+)$',text,re.M)
    if not tail:raise ValueError(f'{path}: truncated observation')
    entries={}
    for line in text.splitlines():
        if not line.startswith('slot='):continue
        m=dict(token.split('=',1) for token in line.split() if '=' in token)
        words=m.pop('raw_words').split(',')
        if len(words)!=nw or any(not re.fullmatch('[0-9a-f]{8}',x) for x in words):
            raise ValueError(f'{path}: malformed raw entry')
        m['raw_words']=words;entries[m['slot']]=m
    if len(entries)!=int(tail[1]):raise ValueError(f'{path}: count mismatch')
    return soc,entries,int(tail[2]),int(tail[3])
def relevant(m):
    prefix='0247524c32'
    if m.get('layout')=='an7581-candidate':
        return m.get('smac_raw','').startswith(prefix) and m.get('dmac_raw','').startswith(prefix)
    return True
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('before');p.add_argument('after');a=p.parse_args()
    sa,ea,ua,fa=parse(a.before);sb,eb,ub,fb=parse(a.after)
    if sa!=sb:raise SystemExit('different SoC snapshots')
    changed=[]
    for idx in sorted(ea.keys()|eb.keys()):
        old,new=ea.get(idx),eb.get(idx)
        if not ((old and relevant(old)) or (new and relevant(new))):continue
        if old==new:continue
        diffs=None
        if old and new:
            diffs={str(i):[x,y] for i,(x,y) in enumerate(zip(old['raw_words'],new['raw_words'])) if x!=y}
        changed.append({'slot':idx,'before':old,'after':new,'raw_word_changes':diffs})
    print(json.dumps({'soc':sa,'before_unstable':ua,'after_unstable':ub,
                      'before_read_failures':fa,'after_read_failures':fb,
                      'before_observed':len(ea),'after_observed':len(eb),
                      'changed':changed,'note':'Observed raw words are not proof of silicon bound key comparison.'},indent=2))
if __name__=='__main__':main()
