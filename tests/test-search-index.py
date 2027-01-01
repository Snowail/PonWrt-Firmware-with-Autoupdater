#!/usr/bin/env python3
"""Build-time static index: never read user values or evaluate source."""
import argparse,importlib.util,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('search_index',root/'tools/graphite/search-index.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path);p.add_argument('--snapshot',action='store_true');a=p.parse_args()
fixture="""
 // private comment: DO-NOT-INDEX-COMMENT
 const value='DO-NOT-INDEX-INTERNAL';
 b.field('Access username', b.input(runtimeUserValue));
 b.field('Password', b.input('DO-NOT-INDEX-PASSWORD'));
 b.field('DNS endpoint', b.input('https://private.example/token?q=secret'));
 E('input',{value:'DO-NOT-INDEX-INPUT'});
 b.card(tr('地址设置','Address settings'),tr('配置 IPv6 前缀','Configure the IPv6 prefix'),[]);
 s.taboption('logging', form.Value, 'log_size', _('System log buffer size'), _('Size in KiB'));
 s.value('DO-NOT-INDEX-ENUM-VALUE', _('Friendly option'));
 b.facts([['静态标签',runtimePrivateValue]]);
 """
data=m.extract(fixture,{m.sfh('System log buffer size'):'系统日志缓冲区大小'})
encoded=json.dumps(data,ensure_ascii=False)
assert 'DO-NOT-INDEX' not in encoded and 'private.example' not in encoded and 'runtimePrivateValue' not in encoded
assert 'Address settings' in encoded and '配置 IPv6 前缀' in encoded and 'Friendly option' in encoded and '静态标签' in encoded
assert any(r['kind']=='field' and r.get('option')=='log_size' and r.get('tab')=='logging' and '系统日志缓冲区大小' in r['labels'] for r in data),data
vpn='''function line(icon,title,hint,node) {} function metric(icon,label,value,foot) {} line('shield','启用 VPN','建立连接后使用家庭网络',state); btn('下载配置',func); ui.showModal('连接配置',data); metric('activity','累计发送',0,'now');'''
v=json.dumps(m.extract(vpn,{}),ensure_ascii=False)
assert all(x in v for x in ('启用 VPN','建立连接后使用家庭网络','下载配置','连接配置','累计发送'))
assert '"shield"' not in v and '"activity"' not in v
if a.rootfs:
 c=m.read_lmo((a.rootfs/'usr/lib/lua/luci/i18n').glob('*.zh-cn.lmo'))
 assert c[m.sfh('System log buffer size')]=='系统日志缓冲区大小'
 built=m.build([a.rootfs,root/'overlay'])
 assert len(built['views'])>=90
 assert any('IPv6 ULA 前缀' in r['labels'] for r in built['views']['ponwrt/basic/network/lan'])
 assert any(r.get('option')=='log_size' and r.get('tab')=='logging' for r in built['views']['system/system'])
 assert 'ponwrt/tv-client' in built['views']
 if a.snapshot:
  packed=json.loads((root/'overlay/www/luci-static/resources/ponwrt/search-index.json').read_text())
  assert packed==built, 'checked-in development snapshot differs from exact source generator'
 else:
  actual=a.rootfs/'www/luci-static/resources/ponwrt/search-index.json'
  if actual.is_file():
   installed=json.loads(actual.read_text())
   assert installed['schema']==1 and any(r.get('option')=='log_size' and r.get('tab')=='logging' for r in installed['views']['system/system'])
   assert any('IPv6 ULA 前缀' in r['labels'] for r in installed['views']['ponwrt/basic/network/lan'])
print('PASS static label/description/choice extraction, native translation/field anchors, no source values or private runtime data')
