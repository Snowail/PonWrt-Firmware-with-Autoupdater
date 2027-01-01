#!/usr/bin/env python3
"""Installed release guard verification, fake sysfs and fail-on-MMIO only."""
import importlib.util,json,sys,pathlib,subprocess,os
ROOT=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('advanced_fixture',ROOT/'test-npu-advanced.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
# Actual generated RPC shell, not source approximation.
rpc=pathlib.Path(sys.argv[1]).read_text()
assert rpc.count('# GRAPHITE_PLL_RELEASE_GATE')==1
src=rpc[rpc.index('oc_state=/tmp/ponwrt-airoha-npu'):rpc.index('# devmem prints')]
assert 'set_overclock()' in src and 'oc_probe()' in src
a=mod.Advanced();a.setUp()
try:
 for k,v in {'/tmp/ponwrt-airoha-npu':'state','/sys/devices/system/cpu/cpufreq/policy0':'policy','/tmp/sysinfo/board_name':'sysinfo/board_name','/proc/device-tree/compatible':'compatible','/proc/device-tree/chosen':'chosen','/sys/class/thermal':'thermal','/sys/devices/system/cpu/cpufreq/boost':'policy/boost','/proc/uptime':'uptime'}.items():src=src.replace(k,str(a.p/v))
 a.write('test.sh','#!/bin/sh\njson_escape(){ printf "%s" "$1"; }\n'+src+'\ncase "$1" in probe) oc_probe; printf \'{"available":%s,"reason":"%s"}\\n\' "$OC_AVAILABLE" "$OC_REASON";; arm) arm_overclock "$2";; set) set_overclock "$2";; esac\n')
 assert not a.call('probe')['available'];assert 'not yet qualified' in a.call('probe')['reason']
 assert 'error' in a.call('arm',{'freq_mhz':1250})
 assert not a.log()
 # Fake stale token cannot bypass gate after one-use consumption.
 a.write('state/oc-token','a'*64+' 1250 1030 nokia,xg-040g-md-ubi\n')
 assert 'error' in a.call('set',{'freq_mhz':1250,'token':'a'*64})
 assert not a.log()
 assert not (a.p/'state/oc-token').exists()
 print('PASS generated release RPC refuses unqualified PLL probe/arm/stale token; zero MMIO reads/writes')
finally:a.tearDown()
