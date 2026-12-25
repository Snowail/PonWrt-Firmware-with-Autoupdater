#!/usr/bin/env python3
"""Exercise real patched RPC with isolated Linux data fixtures for both SoCs."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
root=Path(sys.argv[1])
rpc=root/'usr/libexec/rpcd/luci.airoha_npu'
view=root/'www/luci-static/resources/view/airoha_npu/status.js'
acl=json.loads((root/'usr/share/rpcd/acl.d/luci-app-airoha-npu.json').read_text())['luci-app-airoha-npu']
methods={'getStatus','getPpeEntries','getTokenInfo'}
assert 'write' not in acl
assert set(acl['read']['ubus']['luci.airoha_npu'])==methods
source=rpc.read_text()
assert 'devmem' not in source and 'setOverclock' not in source
assert 'setGovernor' not in view.read_text() and 'setMaxFreq' not in view.read_text()
with tempfile.TemporaryDirectory() as directory:
    tmp=Path(directory)
    def write(path,data):
        p=tmp/path.lstrip('/')
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data if isinstance(data,bytes) else data.encode())
        return p
    # Replace only absolute Linux data paths in the fixture copy; the installed
    # script is unmodified, and the same real RPC dispatch and parsers execute.
    for prefix in ['/proc/', '/sys/', '/lib/firmware/']:
        source=source.replace(prefix,str(tmp)+prefix)
    script=write('/rpc',source)
    script.chmod(0o755)
    commands=tmp/'bin'; commands.mkdir()
    for name, text in {
        'devmem':'#!/bin/sh\ntouch "'+str(tmp/'unsafe')+'"\nexit 1\n',
        'dmesg':'#!/bin/sh\necho "reserved mem npu 0x1000..0x2000 (4 KiB) non-reusable test@1000"\n',
        'iw': '#!/bin/sh\nif [ "$1" = dev ] && [ "$#" = 1 ]; then printf "Interface phy0.0-ap0\\n"; else printf "Station aa:bb:cc:dd:ee:ff\\n\\ttx packets: 20\\n\\ttx retries: 5\\n"; fi\n'
    }.items():
        path=write('/bin/'+name,text);path.chmod(0o755)
    env=dict(os.environ,PATH=str(commands)+':'+os.environ['PATH'])
    def call(*args,ok=True):
        result=subprocess.run([script,*args],env=env,input='{"freq_mhz":1600}\n',text=True,capture_output=True)
        assert (result.returncode==0)==ok, (args,result.stderr)
        return json.loads(result.stdout)
    assert set(call('list'))==methods
    for method in ['setGovernor','setMaxFreq','setOverclock','getFrameEngine','evil']:
        assert call('call',method,ok=False)['error']=='Invalid method'
    # Missing sources must produce valid and explicitly unavailable values.
    st=call('call','getStatus'); assert st['soc']=='unknown' and st['ppe_available'] is False
    assert call('call','getPpeEntries')=={'entries':[]}
    assert call('call','getTokenInfo')['token_available'] is False
    # Compatible strings from both SoC families, no direct hardware registers.
    write('/proc/interrupts','1: airoha-npu-wdt\n2: airoha-npu-wdt\n')
    write('/sys/bus/platform/drivers/airoha-npu/1e900000.npu','')
    write('/sys/kernel/debug/clk/npu/clk_rate','500000000\n')
    cpu='/sys/devices/system/cpu/cpufreq/policy0/'
    for name,value in {'scaling_cur_freq':'1200000','scaling_governor':'schedutil','scaling_available_governors':'performance schedutil','scaling_min_freq':'500000','scaling_max_freq':'1400000','scaling_available_frequencies':'500000 1200000 1400000'}.items():
        write(cpu+name,value+'\n')
    (tmp/'sys/devices/system/cpu/cpu0').mkdir()
    line='{:04x} BND IPv4 HNAPT orig=192.0.2.1:1234->203.0.113.1:443 new=192.0.2.2:4444->203.0.113.1:443 eth=00:00:00:00:00:00->aa:bb:cc:dd:ee:ff\n'
    write('/sys/kernel/debug/ppe/entries',''.join(line.format(i) for i in range(101)))
    write('/sys/kernel/debug/ppe/bind',line.format(1))
    write('/sys/kernel/debug/ieee80211/phy0/mt76/token_info','  token_count: 5 / 20\nstatus: inactive\nband 0 npu 12 3 2 1\n')
    for compatible,expected in [('airoha,an7581','en7581'),('airoha,an7583','an7583')]:
        write('/proc/device-tree/compatible',b'fake,board\0'+compatible.encode()+b'\0')
        st=call('call','getStatus')
        assert st['soc']==expected and st['cpu_hw_freq']==1200000 and st['cpu_governor']=='schedutil'
        assert st['npu_loaded'] and st['npu_cores']==2 and st['ppe_available'] and st['offload_total']==101
        pe=call('call','getPpeEntries')['entries']
        assert len(pe)==100 and pe[0]['orig']=='192.0.2.1:1234->203.0.113.1:443',pe[0]
        tk=call('call','getTokenInfo')
        assert tk['token_available'] and not tk['npu_active'] and tk['station_counts'][0]['count']==1,tk
    assert not (tmp/'unsafe').exists()
print('PASS RPC dispatch, ACL, no device-memory invocation, missing data, AN7581/AN7583 status, PPE cap, WiFi fallback')

