#!/usr/bin/env python3
"""Verify canonical board matrix against the exact compiled DTBs.

Use --native-root pointing to the directory with per-SoC native proof dirs.
No firmware build, router access, or network operation.
"""
import argparse, hashlib, json, subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TABLE=ROOT/'overlay/usr/share/ponwrt/board-ports.json'
def fdt(f,node,prop=None,args=()):
    cmd=['fdtget',*args,str(f),node]+([prop] if prop else [])
    return subprocess.check_output(cmd,text=True,stderr=subprocess.DEVNULL).strip()
def load_table():
    matrix=json.loads(TABLE.read_text())
    assert matrix['schema']=='graphite-board-port-capabilities-v1'
    rows=matrix['profiles'];assert len(rows)==19
    assert len({(r['board'],r['variant']) for r in rows})==len(rows)
    for row in rows:
        ports=row['ports'];by={p['device']:p for p in ports}
        assert len(by)==len(ports)
        assert [p['panel_order'] for p in ports]==sorted(p['panel_order'] for p in ports)
        assert row['management_port']=='lan1' and by['lan1']['management'] and not by['lan1']['wan2_candidate']
        assert row['wan2_max']==1 and row['usb_wan2']
        assert not row['aggregation']['supported']
        for p in ports:
            if p['wan2_candidate']:assert not p['management'] and p['medium'] in ('copper','combo')
        expected={(a['device'],b['device']) for a in ports for b in ports if a['domain']==b['domain']=='integrated-dsa' and a!=b and not b['management']}
        assert set((p['source'],p['dest']) for p in row['mirror']['pairs'])==expected
    return rows

def verify_native(rows,root):
    all_profiles={}
    for proof in root.glob('native-*/local-v6-base-proof.json'):
        data=json.loads(proof.read_text());soc=data['soc']
        folder=proof.parent/'ib-check/build_dir/target-aarch64_cortex-a53_musl'/('linux-airoha_'+soc)
        for profile,entry in data['native_profiles'].items():
            assert profile not in all_profiles
            all_profiles[profile]=(soc,entry,folder/entry['dtb_filename'])
    assert set(all_profiles)=={x['profile'] for x in rows}
    for row in rows:
        soc,entry,f=all_profiles[row['profile']]
        assert soc==row['soc'] and entry['dtb_sha256']==row['dtb_sha256']==hashlib.sha256(f.read_bytes()).hexdigest()
        assert fdt(f,'/','compatible',('-t','s')).split()[0]==row['board']
        try:variant=fdt(f,'/','variant',('-t','s'))
        except subprocess.CalledProcessError:variant='standard'
        assert variant==row['variant']
        node='/soc/switch@1fb58000/ports'
        found={}
        for child in fdt(f,node,args=('-l',)).splitlines():
            path=node+'/'+child
            try:label=fdt(f,path,'label',('-t','s'))
            except subprocess.CalledProcessError:continue
            if label.startswith('lan'):found[label]=int(fdt(f,path,'reg',('-t','u')))
        assert found=={p['device']:p['dsa_index'] for p in row['ports'] if p['domain']=='integrated-dsa'},(row['profile'],found)
        # DTS native netdev labels need not name a physical port. Matrix
        # deliberately marks USB aliases rather than asserting copper media.
        dts=subprocess.check_output(['dtc','-q','-I','dtb','-O','dts',str(f)],text=True)
        for p in row['ports']:
            if p['domain']!='integrated-dsa':
                assert f'openwrt,netdev-name = "{p["device"]}";' in dts,(row['profile'],p)
    print('Verified all 19 actual native DTB hashes, exact model/variant, DSA and native netdev labels.')

def main():
    p=argparse.ArgumentParser();p.add_argument('--native-root',type=Path);a=p.parse_args()
    rows=load_table()
    if a.native_root:verify_native(rows,a.native_root)
    print('PASS canonical 19-profile matrix structure and route/mirror constraints')
if __name__=='__main__':main()
