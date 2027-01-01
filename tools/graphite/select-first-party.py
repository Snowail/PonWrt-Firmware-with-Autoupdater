#!/usr/bin/env python3
"""Explicit package retirement and unique APK ownership for the integrated UI.
No alias provides, no bulk luci-* removal, no unsatisfied native dependency."""
from pathlib import Path
import argparse,re,json,hashlib
DUAL_RETIRED={'luci-theme-argon','luci-theme-aurora','luci-i18n-argon-config-zh-cn','ponwrt-ui-hardware'}
RETIRED_META={'luci','luci-light','luci-mod-admin-full','luci-theme-argon','luci-theme-aurora','luci-i18n-argon-config-zh-cn','luci-app-airoha-npu'}
def read_names(d,name):
    p=d/name
    return p.read_text().split() if p.exists() else []
def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['retire','select','verify']);p.add_argument('files',type=Path);p.add_argument('dirs',type=Path,nargs='+');p.add_argument('--packages');p.add_argument('--dual',action='store_true');a=p.parse_args()
    retired=set(DUAL_RETIRED if a.dual else RETIRED_META)
    for d in a.dirs:
        old=read_names(d,'removed.txt')
        assert all(re.fullmatch(r'[a-z0-9][a-z0-9+.-]*',n) for n in old)
        retired.update(old)
    if a.mode=='retire':
        target=a.files/'usr/share/ponwrt/retired-ui-packages.txt';target.parent.mkdir(parents=True,exist_ok=True);target.write_text(''.join(n+'\n' for n in sorted(retired)));return
    actual=set((a.files/'usr/share/ponwrt/retired-ui-packages.txt').read_text().split())
    assert actual==retired,'retired app inventory changed after package generation'
    pins=set()
    ownership={}
    for d in a.dirs:
        assert (d/'pin.txt').is_file() and (d/'owned.txt').is_file() and read_names(d,'owned.txt'),d
        for pin in read_names(d,'pin.txt'):
            assert re.fullmatch(r'ponwrt-ui(?:-[a-z]+)?=[0-9][a-z0-9~.+-]*',pin),pin
            pins.add(pin)
        for rel in read_names(d,'owned.txt'):
            assert rel and not rel.startswith('/') and '..' not in Path(rel).parts
            if rel in ownership:raise ValueError(f'Duplicate integrated package path: {rel} ({d}, {ownership[rel]})')
            ownership[rel]=str(d)
    expected={'ponwrt-ui','ponwrt-ui-hardware','ponwrt-ui-network','ponwrt-ui-services','ponwrt-ui-system'}
    if a.dual:expected.remove("ponwrt-ui-hardware")
    assert {x.split('=',1)[0] for x in pins}==expected,pins
    if a.mode=='select':
        assert a.packages is not None
        selected=[x for x in a.packages.split() if x.lstrip('-').split('=',1)[0] not in retired]
        if a.dual:
            assert all(not read_names(d,'removed.txt') for d in a.dirs),'native provider unexpectedly retired'
            retained={}
            for d in a.dirs:
                for pin in read_names(d,'retained.txt'):
                    n,ver=pin.split('=',1)
                    assert n not in retained or retained[n]==ver,(n,ver)
                    retained[n]=ver
            assert not set(retained)&retired
            selected=[x for x in selected if x.lstrip('-').split('=',1)[0] not in retained]
            selected.extend(f'{n}={v}' for n,v in sorted(retained.items()))
        selected += ['-'+x for x in sorted(retired)]+sorted(pins)
        print(' '.join(selected));return
    assert a.mode=='verify'
    print('PASS unique first-party payload ownership across all',len(expected),'modules;',len(ownership),'files;',len(retired),'retired old UI names')
if __name__=='__main__':main()
