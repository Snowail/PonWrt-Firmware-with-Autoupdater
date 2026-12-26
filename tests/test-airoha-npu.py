#!/usr/bin/env python3
"""Real RPC dispatch, isolated sysfs/proc, read-only register mocks; never access hardware."""
import fcntl, json, os, subprocess, sys, tempfile
from pathlib import Path
root=Path(sys.argv[1])
rpc=root/'usr/libexec/rpcd/luci.airoha_npu'
acl=json.loads((root/'usr/share/rpcd/acl.d/luci-app-airoha-npu.json').read_text())['luci-app-airoha-npu']
read={"getStatus","getPpeEntries","getFrameEngine","getTokenInfo","getStressStatus","getBootProfile"}
write={"setGovernor","setMinFreq","setMaxFreq","resetCpuFreq","armOverclock","setOverclock","testOverclock","stopStressTest","confirmBootProfile"}
assert set(acl['read']['ubus']['luci.airoha_npu'])==read
assert set(acl['write']['ubus']['luci.airoha_npu'])==write
source=rpc.read_text()
assert 'ROOT=""' in source and 'AIROHA_NPU_ROOT' not in source
assert '. "$STATIC_CACHE"' not in source and 'eval ' not in source
assert 'uci -q commit' not in source and 'uci -q set' not in source
with tempfile.TemporaryDirectory(prefix='npu-rpc-fixture-') as directory:
    tmp=Path(directory)
    (tmp/"tmp").mkdir()
    def put(path,data,mode=0o644):
        p=tmp/path.lstrip('/');p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data if isinstance(data,bytes) else data.encode());p.chmod(mode);return p
    for prefix in ['/proc/','/sys/','/lib/firmware/','/tmp/sysinfo/','/tmp/dhcp.leases','/tmp/ponwrt-airoha-npu']:
        source=source.replace(prefix,str(tmp)+prefix)
    source=source.replace('[ "$3" = 0 ]','[ "$3" = "$(id -u)" ]').replace('[ "$4" = 0 ]','[ "$4" = "$(id -g)" ]')
    source=source.replace('PATH=/usr/sbin:/usr/bin:/sbin:/bin','PATH='+str(tmp/'bin')+':/usr/sbin:/usr/bin:/sbin:/bin')
    # Test only: fixture paths and local commands. Packaged script cannot target an alternate root.
    script=put('rpc',source,0o755)
    put('bin/devmem',f'#!/bin/sh\nprintf "%s\\n" "$*" >> {tmp}/devmem.log\n[ "$#" -eq 2 ] || {{ touch {tmp}/unsafe; exit 1; }}\nprintf "0x00000000\\n"\n',0o755)
    put('bin/uci',f'#!/bin/sh\ncase "$*" in *" get "*) exit 1;; *) touch {tmp}/unsafe;exit 1;;esac\n',0o755)
    for name,text in {'dmesg':'#!/bin/sh\nexit 0\n','iw':'#!/bin/sh\nexit 0\n','ip':'#!/bin/sh\nexit 0\n','bridge':'#!/bin/sh\nexit 0\n'}.items():put('bin/'+name,text,0o755)
    put('bin/jsonfilter','#!/usr/bin/env python3\nimport json,sys\ntry:\n v=json.load(sys.stdin)[sys.argv[-1].split(".")[-1]]\n if type(v) in (str,int): print(v)\n else: sys.exit(1)\nexcept Exception: sys.exit(1)\n',0o755)
    def call(*args,params=None,rc_ok=True):
        p=subprocess.run([str(script),*args],input=json.dumps(params or {})+'\n',text=True,capture_output=True,timeout=15)
        assert (p.returncode==0)==rc_ok,(args,p.returncode,p.stderr,p.stdout)
        try:return json.loads(p.stdout)
        except ValueError:raise AssertionError((args,p.stdout,p.stderr))
    assert set(call('list'))==read|write
    st=call('call','getStatus')
    assert st['soc']=='unknown' and st['oc_available'] is False and st['cpufreq_writable'] is False,st
    assert call('call','getFrameEngine')['unsupported'] is True
    assert call('call','getPpeEntries')['entries']==[]
    assert call('call','getTokenInfo')['token_available'] is False
    assert not (tmp/'devmem.log').exists()
    assert 'error' in call('call','setGovernor',params={'governor':'performance'})
    assert 'error' in call('call','setOverclock',params={'freq_mhz':1500})
    assert call('call','evil',rc_ok=False)['error']=='Invalid method'
    # Existing saved configuration is outside the manager's write scope.
    existing=put('/etc/config/cpufreq',"config settings 'cpufreq'\n option governor0 'schedutil'\n",0o600)
    baseline=existing.read_bytes()
    # Fixture with real kernel-like available choices and no experimental board.
    put('/proc/uptime','100.00 0.00\n')
    put('/proc/interrupts','1: airoha-npu-wdt\n2: airoha-npu-wdt\n')
    put('/sys/bus/platform/drivers/airoha-npu/1e900000.npu','')
    put('/sys/kernel/debug/clk/npu/clk_rate','500000000\n')
    cpu='/sys/devices/system/cpu/cpufreq/policy0/'
    for name,value in {'scaling_cur_freq':'1200000','cpuinfo_cur_freq':'1200000','scaling_governor':'schedutil','scaling_available_governors':'performance schedutil','scaling_min_freq':'500000','scaling_max_freq':'1400000','scaling_available_frequencies':'500000 1200000 1400000','cpuinfo_max_freq':'1400000'}.items():put(cpu+name,value+'\n')
    put('/sys/devices/system/cpu/cpu0/online','1\n')
    put('/sys/class/thermal/thermal_zone0/type','cpu-die\n')
    put('/sys/class/thermal/thermal_zone0/temp','48000\n')
    put('/tmp/sysinfo/board_name','fixture,board\n')
    line='{:04x} BND IPv4 HNAPT orig=192.0.2.1:1234->203.0.113.1:443 new=192.0.2.2:4444->203.0.113.1:443 eth=00:00:00:00:00:00->aa:bb:cc:dd:ee:ff\n'
    put('/sys/kernel/debug/ppe/entries',''.join(line.format(i) for i in range(305)))
    put('/sys/kernel/debug/ieee80211/phy0/mt76/token_info','  token_count: 5 / 20\nstatus: inactive\nband 0 npu 12 3 2 1\n')
    for compatible,expected in [('airoha,an7581','en7581'),('airoha,an7583','an7583')]:
        put('/proc/device-tree/compatible',b'fixture,board\0'+compatible.encode()+b'\0')
        put('/proc/device-tree/model','Fixture Router')
        # Advance beyond cache TTL when simulating another SoC in the fixture.
        stfile=tmp/'tmp/ponwrt-airoha-npu/static.data'
        if stfile.exists():stfile.unlink()
        st=call('call','getStatus')
        assert st['soc']==expected and st['cpu_hw_freq']==1200000 and st['cpu_governor']=='schedutil',st
        assert st['npu_loaded'] and st['npu_cores']==2 and st['offload_total']==305
        assert st['cpufreq_writable'] is True and st['oc_available'] is False
        pe=call('call','getPpeEntries')
        assert len(pe['entries'])==300 and pe['total_count']==305,pe.keys()
        tk=call('call','getTokenInfo')
        assert tk['token_available'] and not tk['npu_active']
        fe=call('call','getFrameEngine');assert fe['soc']==expected and 'pse_ports' in fe and 'wan' in fe
    # All read-only hardware reads use exact 32-bit reads, unknown board has no write.
    assert all(len(l.split())==2 and l.split()[-1]=='32' for l in (tmp/'devmem.log').read_text().splitlines())
    assert not (tmp/'unsafe').exists()
    # Cache text is data, not shell source. Unknown line fails closed, no execution.
    cp=tmp/'tmp/ponwrt-airoha-npu/static.data'
    cp.write_text('C_CACHE_VER=4\nC_CACHE_TS=100\ntouch '+str(tmp/'unsafe')+'\n');cp.chmod(0o600)
    assert call('call','getStatus')['soc']=='an7583';assert not (tmp/'unsafe').exists()
    # Do not ever attempt to source the legacy world-writable cache.
    put('/tmp/.airoha_npu_static.cache','touch '+str(tmp/'unsafe')+'\n')
    assert call('call','getStatus')['soc']=='an7583';assert not (tmp/'unsafe').exists()
    assert 'error' in call('call','setGovernor',params={'governor':'bad; reboot'})
    lock=tmp/'tmp/ponwrt-airoha-npu/control.lock'
    with lock.open('r+') as fp:
        fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert 'error' in call('call','setGovernor',params={'governor':'performance'},rc_ok=False)
        assert (tmp/(cpu.lstrip('/')+'scaling_governor')).read_text().strip()=='schedutil'
    assert call('call','setGovernor',params={'governor':'performance'})['result']=='ok'
    assert (tmp/(cpu.lstrip('/')+'scaling_governor')).read_text().strip()=='performance'
    assert 'error' in call('call','setMaxFreq',params={'freq':1450000})
    assert 'error' in call('call','setMinFreq',params={'freq':1400001})
    assert call('call','setMinFreq',params={'freq':1200000})['result']=='ok'
    assert 'error' in call('call','setMaxFreq',params={'freq':500000})
    assert call('call','setMaxFreq',params={'freq':1200000})['result']=='ok'
    assert 'error' in call('call','setMinFreq',params={'freq':1400000})
    assert call('call','resetCpuFreq')['result']=='ok'
    assert (tmp/(cpu.lstrip('/')+'scaling_min_freq')).read_text().strip()=='500000'
    assert (tmp/(cpu.lstrip('/')+'scaling_max_freq')).read_text().strip()=='1400000'
    assert 'error' in call('call','armOverclock',params={'freq_mhz':1450})
    assert 'error' in call('call','setOverclock',params={'freq_mhz':1450,'token':'a'*64})
    put('/tmp/ponwrt-airoha-npu/oc-active','test active',0o600)
    assert call('call','getStatus')['oc_active'] is True
    assert 'error' in call('call','setGovernor',params={'governor':'schedutil'})
    assert not (tmp/'unsafe').exists() and existing.read_bytes()==baseline
print('PASS actual RPC dispatch, strict ACL, missing/unknown and both SoC monitoring, 300 flow limit, private non-executable cache, valid/invalid cpufreq, range, no UCI mutation, OC blocked on unknown/active')
