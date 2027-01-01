#!/usr/bin/env python3
"""Exercise the real shell RPC/defaults in an isolated fixture, never host devices."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RPC = ROOT / 'overlay/usr/libexec/rpcd/ponwrt.setup'
DEFAULT = ROOT / 'overlay/etc/uci-defaults/94-ponwrt-first-setup'
# Independent expected values from c2dec6d configs, 03_pon_data and DTS.
PROFILES = [
 ('fiberhome,an4475-g2','usb-sfp','an7581','fiberhome_an4475-g2','factory',2097152,'ubi'),
 ('fiberhome,hg5382a','standard','an7581','fiberhome_hg5382a','factory',1048576,'ubi'),
 ('fiberhome,hg5385f-ct','standard','an7581','fiberhome_hg5385f-ct','factory',1048576,'ubi'),
 ('fiberhome,hg5385f-ct','usb-sfp','an7581','fiberhome_hg5385f-ct-usb-sfp','factory',1048576,'ubi'),
 ('fiberhome,hg5585f-ct','standard','an7581','fiberhome_hg5585f-ct','factory',1048576,'ubi'),
 ('fiberhome,hg5585f-ct','usb-sfp','an7581','fiberhome_hg5585f-ct-usb-sfp','factory',1048576,'ubi'),
 ('fiberhome,hg5585f-cu','standard','an7581','fiberhome_hg5585f-cu','factory',1048576,'ubi'),
 ('fiberhome,hg5585f-cu','usb-sfp','an7581','fiberhome_hg5585f-cu-usb-sfp','factory',1048576,'ubi'),
 ('gemtek,xg2010g','standard','an7581','gemtek_xg2010g','dsd',2097152,'ubi'),
 ('nokia,xg-040g-md-ubi','standard','an7581','nokia_xg-040g-md-ubi','bosa-ri',262144,'ubi'),
 ('nokia,xg-040g-md-ubi','usb-sfp','an7581','nokia_xg-040g-md-ubi-usb-sfp','bosa-ri',262144,'ubi'),
 ('nokia,xg-040g-tf-ubi','standard','an7581','nokia_xg-040g-tf-ubi','bosa-ri',262144,'ubi'),
 ('unionman,ung00a','standard','an7581','unionman_ung00a','reservearea',2359296,'ubi'),
 ('znxt,zn504xg-d','standard','an7581','znxt_zn504xg-d','reservearea',2359296,'ubi'),
 ('znxt,zn515xg-d','standard','an7581','znxt_zn515xg-d','reservearea',2359296,'ubi'),
 ('fiberhome,hg5380a-ubi','standard','an7583','fiberhome_hg5380a-ubi','bosa-ri',380928,'ubi'),
 ('fiberhome,hg5580a-ubi','standard','an7583','fiberhome_hg5580a-ubi','bosa-ri',380928,'ubi'),
 ('nokia,xg-040g-mf','standard','an7583','nokia_xg-040g-mf','bosa-ri',262144,'mtd'),
 ('nokia,xg-040g-mf-ubi','standard','an7583','nokia_xg-040g-mf-ubi','bosa-ri',262144,'ubi')
]
MD = PROFILES[9]

# Minimal compatible fixture for the exact jsonfilter expressions used by
# this RPC. Not a replacement for target jsonfilter; no shell invocation.
FILTER = '''#!/usr/bin/env python3
import json,sys,re
a=sys.argv[1:]
try:
 if '-i' in a: d=json.load(open(a[a.index('-i')+1]))
 else: d=json.load(sys.stdin)
 e=a[a.index('-e')+1][1:]
 if e == '.route[@.mask=0].target':
  v=[x.get('target') for x in d.get('route',[]) if x.get('mask') == 0]
 else:
  assert re.fullmatch(r'(?:\\.[a-zA-Z0-9_]+|\\["[a-zA-Z0-9_-]+"\\]|\\[\\*\\])*', e)
  v=[d]
  for field in re.findall(r'\\.([a-zA-Z0-9_]+)|\\["([a-zA-Z0-9_-]+)"\\]|(\\[\\*\\])',e):
   if field[2]: v=[x for xs in v if isinstance(xs,list) for x in xs]
   else: v=[x.get(field[0] or field[1]) for x in v if isinstance(x,dict)]
 for x in v:
  if x is not None:
   print(json.dumps(x,separators=(',',':')) if not isinstance(x,str) else x)
except Exception: sys.exit(1)
'''
UCI = '''#!/usr/bin/env python3
import sys,os,json
if sys.argv[1:3] != ['-q','get']: sys.exit(99)
d=json.load(open(os.environ['FIXTURE'] + '/uci.json'))
if sys.argv[3] in d: print(d[sys.argv[3]])
'''
UBUS = '''#!/bin/sh
case "$*" in
  'call network.interface.wan status') cat "$FIXTURE/wan.json";;
  'call network.interface.wan6 status') cat "$FIXTURE/wan6.json";;
  *) exit 99;;
esac
'''
PON = '''#!/bin/sh
[ "$*" = '--device pon0 status --json' ] || exit 99
cat "$FIXTURE/pon.json"
'''

# Host-only parser fixture for source tests; the exact native parser has a
# separate ARM64 regression and the final-image native HTTP test.
RPC_ARGS = """#!/usr/bin/env python3
import json,sys,re
try:
 d=json.loads(sys.stdin.read() or '{}')
 assert sys.argv[1]=='setup' and sys.argv[2] in ('intro','status','mark') and isinstance(d,dict)
 sid=d.pop('ubus_rpc_session',None)
 assert sid is None or isinstance(sid,str) and re.fullmatch('[0-9a-fA-F]{32}',sid)
 assert set(d)<=({'state'} if sys.argv[2]=='mark' else set()) and all(isinstance(v,str) for v in d.values())
 print(json.dumps(d))
except Exception:sys.exit(1)
"""

class Fixture:
    def __init__(self, profile=MD):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.env = {**os.environ, 'FIXTURE':str(self.root), 'PATH':str(self.root/'bin')+':'+os.environ['PATH']}
        # Optional actual target JSONFilter wrapper for ARM64 regression.
        real_filter=os.environ.get('PONWRT_TEST_JSONFILTER')
        filter_script=('#!/bin/sh\nexec '+shlex.quote(real_filter)+' "$@"\n') if real_filter else FILTER
        for filename, content in [('bin/jsonfilter', filter_script),('bin/rpc-args',RPC_ARGS),('bin/uci', UCI),('bin/ubus', UBUS),('usr/sbin/ponctl',PON)]:
            self.put(filename,content); (self.root/filename).chmod(0o755)
        # Rewrite every OS path to the fixture. The production script has
        # no user-controlled root override.
        for path in [RPC, DEFAULT]:
            text=path.read_text()
            text=text.replace('/usr/bin/lua5.1 /usr/libexec/ponwrt-rpc-args.lua',str(self.root/'bin/rpc-args'))
            for prefix in ['/etc/', '/tmp/sysinfo/', '/sys/class/', '/proc/device-tree/', '/usr/sbin/ponctl', '/sysupgrade.tgz', '/tmp/sysupgrade.tar']:
                text=text.replace(prefix,str(self.root)+prefix)
            self.put(path.name,text)
        board, variant, soc, pname, source, size, kind=profile
        self.names=['bosa','ri'] if source=='bosa-ri' else ['factory']
        self.put('tmp/sysinfo/board_name',board+'\n')
        self.put('proc/device-tree/compatible',(board+'\0airoha,'+soc+'\0').encode())
        if variant!='standard': self.put('proc/device-tree/variant',(variant+'\0').encode())
        self.put('etc/ponwrt-version',f'device={pname}\ntarget={soc}\n')
        self.put('etc/board.json',json.dumps({'model':{'id':board},'pon_data':{
            name:{'type':kind,'size':size,**({'parent':'ubi'} if kind=='ubi' else {})} for name in self.names
        }}))
        if kind=='ubi':
            self.put('sys/class/mtd/mtd3/name','ubi\n')
            self.put('sys/class/mtd/mtd3/type','nand\n')
            self.put('sys/class/mtd/mtd3/size','268304384\n')
            self.put('sys/class/ubi/ubi0/mtd_num','3\n')
            for i,name in enumerate(self.names):
                for k,v in {'name':name,'type':'static','corrupted':0,'upd_marker':0,'usable_eb_size':126976,
                            'reserved_ebs':(size+126975)//126976,'data_bytes':size}.items():
                    self.put(f'sys/class/ubi/ubi0_{i}/{k}',str(v)+'\n')
        else:
            for i,name in enumerate(self.names):
                for k,v in {'name':name,'type':'nand','size':size}.items(): self.put(f'sys/class/mtd/mtd{i}/{k}',str(v)+'\n')
        (self.root/'sys/class/net/pon0').mkdir(parents=True)
        self.put('pon.json',json.dumps({
            'line':{'active_mode':'xgspon','lifecycle':'operational','phy_ready':True,'serial_number':'SECRET_SN'},
            'frontend':{'calibration':'ready','raw':'SECRET_CAL'},
            'registration':{'onu_state':'O5','registration_id':'SECRET_PASSWORD'},
            'datapath':{'service_ready':True}
        }))
        self.put('wan.json',json.dumps({'up':True,'available':True,'username':'SECRET_USER','password':'SECRET_PW','ipv4-address':[{'address':'192.0.2.11'}],
                      'route':[{'target':'0.0.0.0','mask':0,'nexthop':'192.0.2.1'}],'dns-server':['192.0.2.53']}))
        self.put('wan6.json','{}')
        self.uci={'network.lan.ipaddr':'10.0.0.1','network.lan.netmask':'255.255.255.0','network.wan.device':'pon0','network.wan.proto':'dhcp','pon.line0.device':'pon0'}
        self.put('uci.json',json.dumps(self.uci))
    def put(self,path,content):
        p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(content if isinstance(content,bytes) else content.encode())
    def run(self,*args,input=''):
        p=subprocess.run(['sh',str(self.root/RPC.name),*args],input=input,capture_output=True,text=True,env=self.env,check=True)
        return json.loads(p.stdout)
    def default(self):
        subprocess.run(['sh',str(self.root/DEFAULT.name)],env=self.env,check=True)
        return (self.root/'etc/ponwrt-setup.state').read_text().strip()
    def close(self): self.temp.cleanup()

class SetupTests(unittest.TestCase):
    def fixture(self,p=MD):
        f=Fixture(p); self.addCleanup(f.close);return f
    def test_all_nineteen_profiles(self):
        for p in PROFILES:
            with self.subTest(profile=p[3]):
                f=self.fixture(p)
                d=f.run('call','status')
                self.assertTrue(d['supported'],d)
                self.assertEqual((d['profile'],d['soc'],d['source']),(p[3],p[2],p[4]))
                self.assertEqual([x['name'] for x in d['targets']],f.names)
                self.assertTrue(all(x['type']==p[6] and x['expected_bytes']==p[5] and x['status']=='present' for x in d['targets']),d)
    def test_bad_identification(self):
        for path,value in [('tmp/sysinfo/board_name','unknown SECRET!'),('proc/device-tree/compatible',b'nokia,xg-040g-md-ubi\0airoha,an7583\0'),
                           ('proc/device-tree/variant',b'usb-sfp\0'),('proc/device-tree/variant',b'weird\0'),('etc/ponwrt-version','device=nokia_xg-040g-mf\ntarget=an7583\n'),
                           ('etc/board.json','{}')]:
            with self.subTest(path=path,value=value):
                f=self.fixture();f.put(path,value)
                self.assertEqual(f.run('call','status'),{'state':'quiet','supported':False,'targets':[]})
        f=self.fixture(); path=f.root/'etc/board.json';d=json.loads(path.read_text());d['pon_data']['bosa']['size']=100;path.write_text(json.dumps(d))
        self.assertFalse(f.run('call','status')['supported'])
    def test_ubi_metadata(self):
        for path,value,want in [
          ('sys/class/mtd/mtd3/name','wrong','missing-or-ambiguous'),
          ('sys/class/mtd/mtd4/name','ubi','missing-or-ambiguous'),
          ('sys/class/mtd/mtd3/size','999','layout-mismatch'),
          ('sys/class/ubi/ubi0/mtd_num','4','not-attached'),
          ('sys/class/ubi/ubi1/mtd_num','3','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/name','other','missing'),
          ('sys/class/ubi/ubi0_2/name','bosa','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/type','dynamic','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/corrupted','1','check-required'),
          ('sys/class/ubi/ubi0_0/upd_marker','1','check-required'),
          ('sys/class/ubi/ubi0_0/usable_eb_size','bad','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/reserved_ebs','2','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/reserved_ebs','4','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/data_bytes','512','length-mismatch'),
          ('sys/class/ubi/ubi0_0/data_bytes','000262144','layout-mismatch')]:
            with self.subTest(path=path,value=value):
                f=self.fixture();f.put(path,value)
                self.assertEqual(f.run('call','status')['targets'][0]['status'],want)
        f=self.fixture();(f.root/'sys/class/ubi/ubi0_0/corrupted').unlink()
        self.assertEqual(f.run('call','status')['targets'][0]['status'],'check-required')
    def test_md_dynamic_metadata_only(self):
        def dynamic(f):
            f.put('sys/class/mtd/mtd3/erasesize','131072')
            f.put('sys/class/ubi/ubi0/ro_mode','0')
            for i in range(2):
                f.put(f'sys/class/ubi/ubi0_{i}/type','dynamic')
                f.put(f'sys/class/ubi/ubi0_{i}/data_bytes','380928')
            return f
        f=dynamic(self.fixture())
        d=f.run('call','status')
        self.assertTrue(all(t['status']=='present' and t['expected_bytes']==262144 for t in d['targets']),d)
        self.assertNotIn('migration_verified',d)
        for path,value,want in [
          ('sys/class/mtd/mtd3/erasesize','65536','layout-mismatch'),
          ('sys/class/ubi/ubi0/ro_mode','1','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/usable_eb_size','122880','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/reserved_ebs','4','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/data_bytes','262144','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/data_bytes','0','layout-mismatch'),
          ('sys/class/ubi/ubi0_0/corrupted','1','check-required'),
          ('sys/class/ubi/ubi0_0/upd_marker','1','check-required')]:
            with self.subTest(path=path,value=value):
                f=dynamic(self.fixture());f.put(path,value)
                self.assertEqual(f.run('call','status')['targets'][0]['status'],want)
        for p in (PROFILES[10],PROFILES[11]):
            f=dynamic(self.fixture(p))
            self.assertEqual(f.run('call','status')['targets'][0]['status'],'layout-mismatch')
    def test_stock_mtd(self):
        f=self.fixture(PROFILES[17]); f.put('sys/class/mtd/mtd0/size','123')
        self.assertEqual(f.run('call','status')['targets'][0]['status'],'layout-mismatch')
        f=self.fixture(PROFILES[17]); f.put('sys/class/mtd/mtd2/name','bosa')
        self.assertEqual(f.run('call','status')['targets'][0]['status'],'missing-or-ambiguous')
    def test_sensitive_and_status(self):
        f=self.fixture();d=f.run('call','status'); raw=json.dumps(d)
        self.assertNotIn('SECRET',raw); self.assertNotIn('192.0.2',raw)
        self.assertEqual(d['pon'],{'mode':'xgspon','calibration':'ready','line':'operational','registration':'O5','phy':'yes','service':'yes'})
        self.assertEqual(d['wan'],{'up':'yes','available':'yes','address':'yes','default_route':'yes','dns':'yes','device':'pon0','bridge_kind':'none','bridge_port':'unknown','bridge_target':'unknown'})
        f.put('pon.json',json.dumps({'line':{'active_mode':'epon-10g-1g','lifecycle':'INJECTION'},'frontend':{'calibration':'SECRET'},
                          'registration':{'onu_state':'O5','mpcp_state':'registered'}}))
        f.put('wan.json',json.dumps({'up':True,'route':[{'target':'0.0.0.0','mask':24}]}))
        d=f.run('call','status');self.assertEqual(d['pon']['registration'],'registered');self.assertEqual(d['pon']['calibration'],'unknown')
        self.assertEqual(d['pon']['line'],'unknown');self.assertEqual(d['wan']['default_route'],'no')
        f.put('pon.json','not json');f.put('wan.json','not json')
        d=f.run('call','status');self.assertTrue(all(v=='unknown' for v in d['pon'].values()));self.assertTrue(all(d['wan'][k]=='unknown' for k in ('up','available','address','default_route','dns')));self.assertEqual(d['wan']['device'],'pon0');self.assertEqual(d['wan']['bridge_kind'],'none')
    def test_bridge_mode_metadata(self):
        f=self.fixture();f.uci.update({'network.wan.device':'pon0.81','network.pw_pon_bridge_meta.kind':'internet','network.pw_pon_bridge_meta.port':'lan2','network.pw_pon_bridge_meta.target':'pon0.81','network.pw_pon_bridge.proto':'none','network.pw_pon_bridge.device':'br-pw-pon'});f.put('uci.json',json.dumps(f.uci))
        d=f.run('call','status'); self.assertEqual((d['wan']['device'],d['wan']['bridge_kind'],d['wan']['bridge_port'],d['wan']['bridge_target']),('pon0.81','internet','lan2','pon0.81'));self.assertNotIn('SECRET',json.dumps(d))
        for key,value in [('network.pw_pon_bridge_meta.target','pon0.4095'),('network.pw_pon_bridge_meta.target','SECRET"/path'),('network.pw_pon_bridge_meta.port','../../SECRET'),('network.pw_pon_bridge.proto','dhcp')]:
            old=f.uci[key];f.uci[key]=value;f.put('uci.json',json.dumps(f.uci));d=f.run('call','status');self.assertEqual(d['wan']['bridge_kind'],'none');self.assertEqual(d['wan']['bridge_target'],'unknown');self.assertEqual(d['wan']['bridge_port'],'unknown');self.assertNotIn('SECRET',json.dumps(d));f.uci[key]=old
    def test_transport_metadata_and_unknown_keys(self):
        f=self.fixture(); sid='0'*32
        self.assertEqual(f.run('call','intro',input=json.dumps({'ubus_rpc_session':sid})),f.run('call','intro'))
        self.assertTrue(f.run('call','status',input=json.dumps({'ubus_rpc_session':sid}))['supported'])
        self.assertFalse(f.run('call','status',input=json.dumps({'unexpected':True,'ubus_rpc_session':sid}))['ok'])
        self.assertFalse(f.run('call','mark',input=json.dumps({'state':'complete','ubus_rpc_session':'malformed'}))['ok'])

    def test_firstboot_and_marker(self):
        f=self.fixture(); self.assertEqual(f.default(),'pending')
        self.assertEqual(f.run('call','intro'),{'state':'pending'})
        for value in ['pending','../../etc/passwd','',None,{'state':'complete'}]:
            self.assertFalse(f.run('call','mark',input=json.dumps({'state':value}))['ok'])
        self.assertEqual(f.run('call','intro'),{'state':'pending'})
        self.assertTrue(f.run('call','mark',input='{"state":"skipped"}')['ok'])
        self.assertEqual(f.default(),'skipped')
        self.assertTrue(f.run('call','mark',input='{"state":"complete"}')['ok'])
        self.assertEqual(f.default(),'complete')
        self.assertEqual((f.root/'etc/ponwrt-setup.state').stat().st_mode&0o777,0o600)
        for path in ['sysupgrade.tgz','tmp/sysupgrade.tar']:
            f=self.fixture();f.put(path,'backup')
            self.assertEqual(f.default(),'quiet')
        for field,value in [('network.lan.ipaddr','10.1.0.1'),('network.wan.proto','pppoe'),('network.wan.device','pon0.81'),('pon.line0.serial_number','SECRET'),('pon.line0_omci.loid','SECRET')]:
            f=self.fixture();f.uci[field]=value;f.put('uci.json',json.dumps(f.uci));self.assertEqual(f.default(),'quiet')
        f=self.fixture();(f.root/'etc/ponwrt-setup.state').symlink_to('/dev/null')
        self.assertFalse(f.run('call','mark',input='{"state":"complete"}')['ok'])
        f=self.fixture();(f.root/'etc/ponwrt-setup.state').mkdir()
        self.assertFalse(f.run('call','mark',input='{"state":"complete"}')['ok'])
    def test_acl_and_no_device_actions(self):
        a=json.loads((ROOT/'overlay/usr/share/rpcd/acl.d/luci-app-ponwrt-setup.json').read_text())['luci-app-ponwrt-setup']
        self.assertEqual(a['read'],{'ubus':{'ponwrt.setup':['intro','status']}})
        self.assertEqual(a['write'],{'ubus':{'ponwrt.setup':['mark']}})
        self.assertEqual(self.fixture().run('list'),{'intro':{},'status':{},'mark':{'state':'String'}})
        # No storage target names ever become paths outside kernel metadata;
        # no writer, attach, raw device read, service reload, exec or UCI mutation.
        body='\n'.join(l for l in RPC.read_text().splitlines() if not l.strip().startswith('#'))
        self.assertNotRegex(body,r'\b(?:ubiattach|ubimkvol|ubiupdatevol|mtd|nanddump|uci|eval|sysupgrade)\s+(?:write|set|add|commit|-[mf])')
        self.assertNotIn('/dev/mtd',body);self.assertNotIn('/dev/ubi',body)
        self.assertNotIn('airoha-pon-data',body);self.assertNotIn('pon-board-identity',body)
        menus=json.loads((ROOT/'overlay/usr/share/luci/menu.d/luci-app-ponwrt-setup.json').read_text())
        self.assertEqual(menus['admin/pon/setup']['depends']['acl'],['luci-app-ponwrt-setup'])
        self.assertEqual(menus['admin/system/ponwrt_setup']['depends'],menus['admin/pon/setup']['depends'])
        self.assertEqual(menus['admin/system/ponwrt_setup']['action'],{'type':'alias','path':'admin/pon/setup'})
        self.assertNotIn('title',menus['admin/system/ponwrt_setup'])

if __name__=='__main__': unittest.main()
