"""Close unqualified release PLL path while retaining standard cpufreq controls.
The gate is compiled into generated RPC source, not an environment, UCI,
mutable marker or user-supplied fixture. No hardware writer added.
"""
from pathlib import Path
import sys
GUARD=' oc_reason "Above-stock frequencies are not yet qualified for this board"; return 1 # GRAPHITE_PLL_RELEASE_GATE'
def apply(path):
 p=Path(path);s=p.read_text()
 needle=' oc_board || { oc_reason "Unsupported board or device-tree identity"; return 1; }'
 assert s.count(needle)==1 and GUARD not in s
 s=s.replace(needle,needle+'\n'+GUARD)
 p.write_text(s)
if __name__=='__main__':apply(sys.argv[1])
