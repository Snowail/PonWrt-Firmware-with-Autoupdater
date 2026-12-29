#!/usr/bin/env python3
"""Guard the local build's default read-only and hard-blocked safety boundary."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
linux=Path(sys.argv[2])
def body(text, name):
    at=text.index(name+'(')
    start=text.index('{',at)
    level=1
    pos=start+1
    while level:
        level += (text[pos]=='{') - (text[pos]=='}')
        pos+=1
    return text[start:pos]
x=(root/'airoha-xpon-xgpon.c').read_text()
d=(root/'airoha-xpon-diagnostics.c').read_text()
fe=(linux/'drivers/net/ethernet/airoha/airoha_eth.c').read_text()
obs=body(x,'void airoha_xpon_mbi_observe_locked')
assert 'airoha_xgpon_write' not in obs and 'airoha_pon_phy_write' not in obs
assert 'airoha_xgpon_update_bits' not in obs and 'airoha_pon_phy_update_bits' not in obs
assert 'airoha_eth_pon_get_mbi_sample' in obs and 'AIROHA_XGPON_PHY_FEC_UNCORRECTED_CW' in obs
fobs=body(fe,'int airoha_eth_pon_get_mbi_sample')
assert 'airoha_fe_rr' in fobs and 'airoha_fe_wr' not in fobs and 'airoha_fe_rmw' not in fobs
assert 'static bool mbi_experiment;' in x
gate=body(x,'static int mbi_verify_retention_locked')
assert 'return -EOPNOTSUPP;' in gate and gate.count('return ') == 1
cand=body(x,'static int mbi_local_reset_locked')
assert cand.index('mbi_verify_retention_locked') < cand.index('netif_tx_disable')
assert 'airoha_xpon_set_onu_state' not in cand and 'AIROHA_XGPON_ACTIVATION_ST,' not in cand
assert 'airoha_xpon_xgpon_restart_mac' not in cand
assert 'airoha_eth_pon_mbi_terminate_rx' in cand
assert 'mbi_verify_retention_locked(xpon)' in cand
assert 'write_path_retention_verified: 0' in d
dbg=body(d,'static int pon_mbi_debug_show')
assert 'airoha_xgpon_read' not in dbg and 'airoha_eth_pon_get_mbi_sample' not in dbg
print('source audit: FE/PHY observer read-only; candidate verifier precedes writes; no forced O5/full restart; cached debugfs')
