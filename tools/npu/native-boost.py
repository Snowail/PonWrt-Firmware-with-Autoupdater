"""Integrate a native CPU boost maximum into the existing locked RPC.
The old raw PLL/boot profile/benchmark backend remains release-gated.
"""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
def once(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b)
def apply(path):
 p=Path(path);s=p.read_text()
 s=once(s,'oc_state=/tmp/ponwrt-airoha-npu', (HERE/'native-boost.sh').read_text()+'\noc_state=/tmp/ponwrt-airoha-npu')
 s=once(s,'\toc_probe || true','\toc_native_probe || true')
 s=once(s,'      setMaxFreq) set_max_freq "$input";;','      setMaxFreq) native_dispatch_max "$input";;')
 s=once(s,'      resetCpuFreq) reset_cpufreq;;','      resetCpuFreq) native_dispatch_reset;;')
 # Ordinary controls cannot bypass the native boost transaction.
 s=once(s,' [ ! -e "$NPU_STATE_DIR/oc-active" ] && [ ! -L "$NPU_STATE_DIR/oc-active" ] && cpu_policy_read',' [ "$(cat /sys/devices/system/cpu/cpufreq/boost 2>/dev/null)" != 1 ] &&\n [ ! -e "$NPU_STATE_DIR/oc-active" ] && [ ! -L "$NPU_STATE_DIR/oc-active" ] && cpu_policy_read')
 p.write_text(s)
if __name__=='__main__':apply(sys.argv[1])
