#!/usr/bin/env python3
"""Check a prepared 6.18.67 source tree, without rebuilding it or touching a device."""
import argparse
import pathlib
import re
import subprocess
import tempfile

PIN = 'c2dec6dfb81255ba739eec13f186573318316fb8'

def fail(message):
    raise SystemExit('FAIL: ' + message)

def require(condition, message):
    if not condition:
        fail(message)

def body(source, name):
    # Linux kernel top-level function closing braces are at column 0.
    pattern = re.compile(r'(?m)^(?:static )?[\w* ]+(?:\n)?' + re.escape(name) +
                         r'\s*\([^;{}]*\)\s*\n\{.*?^\}', re.S)
    matches = list(pattern.finditer(source))
    require(len(matches) == 1, 'expected one function ' + name)
    return matches[0].group()

def check(root, soc):
    pin = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    require(pin == PIN, 'unexpected OpenWrt base; requalify before using')
    patches = root / 'target/linux/generic/pending-6.18'
    present = {p.name[:6] for p in patches.glob('675-*.patch')}
    require(present == {f'675-{i:02d}' for i in range(1, 15)}, 'bridge patch series drift')
    for prefix in ('930-', '931-', '953-', '999-z13-'):
        require(len(list((root/'target/linux/airoha/patches-6.18').glob(prefix+'*.patch'))) == 1,
                'expected one Airoha patch ' + prefix)
    k = root / f'build_dir/target-aarch64_cortex-a53_musl/linux-airoha_{soc}/linux-6.18.67'
    require(k.is_dir(), 'prepared Linux source missing')
    config = (k/'.config').read_text().splitlines()
    for key in ('BRIDGE', 'NF_CONNTRACK_BRIDGE', 'NF_TABLES_BRIDGE',
                'NF_FLOW_TABLE', 'NF_FLOW_TABLE_INET', 'NFT_FLOW_OFFLOAD', 'NFT_CT'):
        require(any(f'CONFIG_{key}={v}' in config for v in ('y','m')), f'missing {key}')
    # Do not globally enable br_netfilter to try to repair transparent PPPoE.
    # If future builds change this configuration, require a new review.
    require('# CONFIG_BRIDGE_NETFILTER is not set' in config,
            'bridge-netfilter configuration changed; review global bridge effects')

    net = k/'net/netfilter'
    path = (net/'nf_flow_table_path.c').read_text()
    ip = (net/'nf_flow_table_ip.c').read_text()
    ctb = (k/'net/bridge/netfilter/nf_conntrack_bridge.c').read_text()
    nft_ct = (net/'nft_ct.c').read_text()
    ppe = (k/'drivers/net/ethernet/airoha/airoha_ppe.c').read_text()
    eth = (k/'drivers/net/ethernet/airoha/airoha_eth.c').read_text()

    # A nondefault CT zone allows bridge conntrack to parse inner IPv4/IPv6.
    # That is necessary for tracking, not sufficient for transparent offload.
    zone = re.search(r'nf_ct_zone_id\(nf_ct_zone\(ct\), CTINFO2DIR\(ctinfo\)\)\s*!=\s*'
                     r'NF_CT_DEFAULT_ZONE_ID\)\s*\{\s*offset = nf_ct_bridge_inner', ctb)
    require(zone, 'bridge conntrack zone behavior changed')
    # The external sample assigns a fixed zone from its forward chain.
    # The first tracking decision actually happens earlier, in prerouting.
    require(re.search(r'\.hook\s*= nf_ct_bridge_pre,\s*\.pf\s*= NFPROTO_BRIDGE,\s*'
                      r'\.hooknum\s*= NF_BR_PRE_ROUTING,\s*\.priority\s*= NF_IP_PRI_CONNTRACK,',
                      ctb), 'bridge conntrack hook order changed')
    zone_setter = body(nft_ct, 'nft_ct_set_zone_eval')
    require(re.search(r'ct = nf_ct_get\(skb, &ctinfo\);\s*if \(ct\).*?return;',
                      zone_setter, re.S), 'nft ct zone setter no longer rejects tracked packet')
    inner = body(ctb, 'nf_ct_bridge_inner')
    require(all(x in inner for x in ('ETH_P_PPP_SES', 'PPP_IP', 'PPP_IPV6', 'PPPOE_SES_HLEN')),
            'bridge PPPoE inner protocol parsing changed')
    pop = body(ip, 'nf_flow_encap_pop')
    require('case htons(ETH_P_PPP_SES):' in pop and 'skb_pull(skb, PPPOE_SES_HLEN);' in pop,
            'software bypass PPPoE decapsulation changed')
    xmit = body(ip, 'nf_flow_queue_xmit')
    require('dev_hard_header(skb, dev, ntohs(skb->protocol)' in xmit and
            'dev_queue_xmit(skb)' in xmit and 'PPPOE' not in xmit and 'skb_push(' not in xmit,
            'software bypass now has different encapsulation/transmit path; reassess z13')
    offload = body(path, 'flow_offload_bridge_init')
    require('nft_flowtable_find_dev(in_dev, ft)' in offload and
            'nft_flowtable_find_dev(out_dev, ft)' in offload,
            'bridge flowtable membership checks changed')

    # Validate the actual prepared source, not the text of a repository patch.
    start = offload.find('\t/* The 6.18 direct bridge xmit path')
    end = offload.find('\ttuple->encap_num = i;', start)
    require(start >= 0 and end >= start, 'z13 bridge guard missing')
    extract = offload[start:end+len('\ttuple->encap_num = i;')]
    require('skb_header_pointer' in extract and 'ETH_P_PPP_SES' not in extract,
            'unexpected bridge admission parser')
    replace = body(ppe, 'airoha_ppe_flow_offload_replace')
    case = re.search(r'case 0:.*?(?=case FLOW_DISSECTOR_KEY_IPV4_ADDRS:)', replace, re.S)
    require(case and 'return -EOPNOTSUPP;' in case.group() and
            'offload_type = PPE_PKT_TYPE_BRIDGE' not in case.group(),
            'unqualified native MAC-pair templates now enabled')

    # Existing Airoha MTU programming already budgets VLAN plus 16 bytes;
    # this more than covers the extra 8 byte PPPoE session framing.
    frame = body(ppe, 'airoha_ppe_set_xmit_frame_size')
    wan = body(eth, 'airoha_dev_set_xmit_frame_size')
    require('len += VLAN_ETH_HLEN + 16;' in frame and
            'i < eth->soc->num_ppe' in frame and 'REG_PPE_MTU(i, index)' in frame,
            'PPE MTU headroom or multi-instance programming changed')
    require(wan.count('VLAN_ETH_HLEN + 16 + netdev->mtu') == 2 and
            'WAN_MTU0_MASK' in wan and 'WAN_MTU1_MASK' in wan,
            'WAN MTU headroom changed')

    with tempfile.TemporaryDirectory() as tmp:
        temp = pathlib.Path(tmp)
        (temp/'guard-under-test.inc').write_text(extract)
        case_src = pathlib.Path(__file__).with_name('l2b-guard-cases.c')
        subprocess.run(['cc','-Wall','-Werror','-I',str(temp),str(case_src),
                        '-o',str(temp/'cases')], check=True)
        subprocess.run([str(temp/'cases')], check=True)
    print(soc + ': pinned bridge series, CT zone/inner IPv4+IPv6, software fallback, native L2B guard, and existing MTU headroom verified')

if __name__ == '__main__':
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('openwrt_root', type=pathlib.Path)
    arg.add_argument('soc', choices=['an7581','an7583'])
    a = arg.parse_args()
    check(a.openwrt_root.resolve(), a.soc)
