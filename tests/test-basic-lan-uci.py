#!/usr/bin/env python3
"""Exercise the exact ARM64 target UCI CLI on isolated configs. Never use host /etc/config."""
import argparse,json,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('rootfs',type=Path);p.add_argument('qemu',type=Path);a=p.parse_args();root=a.rootfs.resolve()
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp);conf=t/'config';stage=t/'stage';conf.mkdir();stage.mkdir();(t/'override').mkdir()
    f=t/'fixture.json';subprocess.run(['node','tests/test-basic-lan-model.js',str(f)],check=True)
    fixture=json.loads(f.read_text())
    def section(kind,name,opts):
        return "config %s '%s'\n"%(kind,name)+''.join([("\toption %s '%s'\n"%(k,v) if not isinstance(v,list) else ''.join("\tlist %s '%s'\n"%(k,x) for x in v)) for k,v in opts.items()])
    (conf/'network').write_text(section('interface','lan',fixture['lan'])+section('globals','globals',fixture['globals'])+section('interface','wan6',{'proto':'dhcpv6','reqprefix':'56','delegate':'1'}))
    (conf/'dhcp').write_text(section('dhcp','lan',fixture['dhcp'])+section('host','host1',{'ip':'192.0.2.2','mac':['02:00:00:00:00:01']}))
    cmd=[str(a.qemu.resolve()),'-L',str(root),str(root/'sbin/uci'),'-c',str(conf),'-C',str(t/'override'),'-t',str(stage),'-q']
    def run(*args):return subprocess.check_output(cmd+list(args),text=True).strip()
    orig={c:(conf/c).read_bytes() for c in ('network','dhcp')}
    def apply_plan():
        for c,s,row in [('network','lan','lan'),('network','globals','globals'),('dhcp','lan','dhcp')]:
            for k,v in fixture['change'][row].items():
                assert isinstance(v,str)
                run('set',f'{c}.{s}.{k}={v}')
    apply_plan()
    expect={'network.globals.ula_prefix':'fd00:1234:beef::/48','network.lan.ip6ifaceid':'::ab','network.lan.ip6addr':'fd12:3456:789a::42/64','network.lan.ip6assign':'60','network.lan.ip6hint':'0000','network.wan6.reqprefix':'56','network.wan6.delegate':'1','dhcp.lan.force':'0','dhcp.lan.start':'110','dhcp.lan.limit':'10','dhcp.lan.ra':'disabled','dhcp.lan.ra_slaac':'1','dhcp.lan.dhcpv6':'disabled','dhcp.host1.ip':'192.0.2.2'}
    for k,v in expect.items():assert run('get',k)==v,(k,run('get',k),v)
    assert all((conf/c).read_bytes()==raw for c,raw in orig.items())
    assert 'ula_prefix' in run('changes','network')
    run('revert','network');run('revert','dhcp')
    assert run('get','network.lan.ip6ifaceid')=='::1' and run('get','dhcp.lan.limit')=='150'
    assert not run('changes','network') and not run('changes','dhcp')
    apply_plan();run('commit','network');run('commit','dhcp')
    for k,v in expect.items():assert run('get',k)==v
    assert not run('changes','network') and not run('changes','dhcp')
    print('PASS actual V5 ARM64 libuci stage/revert/commit, exact ULA/management/suffix/DHCP values and preserved hidden PD/DHCPv6/static bind in isolated config')
