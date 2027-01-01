"""The native browser fixture may stub absent status reads only."""
from pathlib import Path
import importlib.util, tempfile, unittest
p=Path(__file__).resolve().parents[1]/'tools/apk-proxy/live-graphite.py'
spec=importlib.util.spec_from_file_location('live_graphite',p)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def request(obj,method,args=None):
    return {'jsonrpc':'2.0','id':1,'method':'call','params':['fixture',obj,method,args or {}]}

class HardwareFixture(unittest.TestCase):
    def test_exact_loopback_ubus_routing_with_luci_suffixes(self):
        for path in ('/ubus','/ubus/','/ubus/?v=1','/ubus//system.info;luci.airoha_npu.getStatus'):
            self.assertTrue(m.local_ubus_url('http://127.0.0.1:42670'+path,42670))
        for url in ('http://127.0.0.1:42670/cgi-bin/luci/admin/ubus','http://127.0.0.1:42670/ubus-other',
                    'http://127.0.0.1:42671/ubus/','https://127.0.0.1:42670/ubus/','http://example.test:42670/ubus/'):
            self.assertFalse(m.local_ubus_url(url,42670))
    def test_absent_hardware_only(self):
        for obj,method in m.MISSING_READS:
            self.assertTrue(m.hardware_unavailable(request(obj,method)))
        self.assertTrue(m.hardware_unavailable(request('file','read',{'path':'/proc/uptime'})))
        self.assertTrue(m.hardware_unavailable(request('file','read',{'path':'/sys/class/net/pon0/operstate'})))
    def test_actual_auth_config_and_writes_always_forward(self):
        for obj,method in [('session','login'),('session','access'),('uci','get'),('uci','set'),
                           ('uci','apply'),('file','list'),('file','exec'),('file','write'),
                           ('system','reboot'),('ponwrt.setup','apply'),
                           ('ponwrt.calibration','restore'),('ponwrt.diagnostics','run'),
                           ('luci.airoha_npu','setGovernor'),('network.interface','up')]:
            self.assertFalse(m.hardware_unavailable(request(obj,method)),(obj,method))
        for path in ['/etc/config/network','/www/luci-static/resources/view/plugins','/tmp/foo']:
            self.assertFalse(m.hardware_unavailable(request('file','read',{'path':path})))
        self.assertFalse(m.hardware_unavailable({'method':'list','params':[]}))
        self.assertFalse(m.hardware_unavailable({'method':'call','params':['bad',{},[]]}))

    def test_missing_firstboot_network_is_seeded_without_overwriting_existing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cfg=root/'etc/config';cfg.mkdir(parents=True)
            self.assertTrue(m.seed_detached_firstboot_network(root))
            path=cfg/'network';text=path.read_text()
            self.assertIn("option ipaddr '192.0.2.1'",text)
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertEqual([p.name for p in cfg.iterdir()],['network'])
            path.write_text("config interface 'fixture-retained'\n")
            self.assertFalse(m.seed_detached_firstboot_network(root))
            self.assertEqual(path.read_text(),"config interface 'fixture-retained'\n")
            path.unlink();path.symlink_to(cfg/'not-created')
            with self.assertRaises(AssertionError):
                m.seed_detached_firstboot_network(root)
            self.assertFalse((cfg/'not-created').exists())

class NativeIptvWireResponses(unittest.TestCase):
    def test_exact_unknown_field_results_only(self):
        results={
            'ponwrt.iptv':{'ok':False,'errors':['Unexpected request field'],'message':'Unexpected request field'},
            'ponwrt.iptv-playlist':{'ok':False,'error':'Invalid request'},
            'ponwrt.tv':{'ok':False,'error':'Unexpected request field'},
        }
        for obj,payload in results.items():
            self.assertTrue(m.iptv_unknown_argument_rejected(obj,[0,payload]))
            for negative in ([0,{'ok':False}], [0,{'ok':False,'error':'runtime unavailable'}],
                             [0,{**payload,'ok':True}],[0,{**payload,'ok':0}],
                             [0,{**payload,'extra':'unexpected'}], [6], None, [0,payload,'extra']):
                self.assertFalse(m.iptv_unknown_argument_rejected(obj,negative),(obj,negative))
            for other,wrong in results.items():
                if obj!=other:self.assertFalse(m.iptv_unknown_argument_rejected(obj,[0,wrong]))
            self.assertFalse(m.iptv_status_valid(obj,[0,payload]))
        self.assertFalse(m.iptv_unknown_argument_rejected('other',[0,results['ponwrt.tv']]))
    def test_positive_status_requires_normal_shape(self):
        normal={
            'ponwrt.iptv':{'state':{'mode':'off'},'services':{'udpxy':{'enabled':False,'running':False},'igmpproxy':{'enabled':False,'running':False}},'eligible':{},'devices':[],'interfaces':[]},
            'ponwrt.iptv-playlist':{'ok':True,'counts':{'multicast':0},'rows':[],'preset':{},'custom':{}},
            'ponwrt.tv':{'ok':True,'enabled':False,'running':False,'lanSafe':False,'approvedCount':0},
        }
        for obj,payload in normal.items():
            self.assertTrue(m.iptv_status_valid(obj,[0,payload]))
            self.assertFalse(m.iptv_unknown_argument_rejected(obj,[0,payload]))
            for bad in ([0,{'ok':False}],[0,{'ok':True}],[0,{**payload,'ok':False}], [6],None):
                self.assertFalse(m.iptv_status_valid(obj,bad),(obj,bad))

class DetachedIptvFixture(unittest.TestCase):
    def test_minimum_readonly_provider_and_proc_tables(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('sys','proc','usr/libexec/rpcd'):(root/name).mkdir(parents=True)
            self.assertFalse(m.seed_detached_iptv_runtime(root))
            (root/'usr/libexec/rpcd/ponwrt.iptv').touch()
            (root/'usr/libexec/ponwrt-rpc-args.lua').touch()
            self.assertTrue(m.seed_detached_iptv_runtime(root))
            plugin=root/'usr/libexec/rpcd/network.interface'
            self.assertEqual(plugin.stat().st_mode & 0o777,0o755)
            self.assertEqual(plugin.read_text(),m.DETACHED_IPTV_PLUGIN)
            self.assertEqual(list((root/'sys/class/net').iterdir()),[])
            self.assertEqual((root/'proc/net/tcp').read_text(),m.DETACHED_TCP_HEADER)
            self.assertEqual((root/'proc/net/tcp6').read_text(),m.DETACHED_TCP_HEADER)
            import json,subprocess
            def call(*args):return subprocess.run(['/bin/sh',plugin,*args],capture_output=True,text=True)
            self.assertEqual(json.loads(call('list').stdout),{'dump':{}})
            self.assertEqual(json.loads(call('call','dump').stdout),m.DETACHED_IPTV_DUMP)
            for method in ('up','down','add_device','remove_device','status'):
                result=call('call',method);self.assertNotEqual(result.returncode,0);self.assertEqual(result.stdout,'')
            with self.assertRaises(AssertionError):m.seed_detached_iptv_runtime(root)
            # Existing fixture content may not be overwritten.
            self.assertEqual(plugin.read_text(),m.DETACHED_IPTV_PLUGIN)
    def test_safe_failure_summary_only_known_types_and_fixed_errors(self):
        import json
        secret='fixture-secret-that-must-not-be-printed'
        result=[0,{'ok':False,'message':secret,'errors':[secret],secret:secret,'url':'https://example.test/'+secret,'state':{'private':secret}}]
        summary=m.rpc_response_summary(200,result)
        self.assertEqual(summary['http'],200);self.assertEqual(summary['ubus_status'],0)
        self.assertEqual(summary['message_class'],'unrecognized');self.assertEqual(summary['errors_class'],'unrecognized')
        self.assertEqual(summary['unlisted_fields'],1);self.assertEqual(summary['fields']['state'],'dict')
        self.assertNotIn(secret,json.dumps(summary))
        fixed=m.rpc_response_summary(200,[0,{'ok':False,'errors':['Cannot inspect system'],'message':'Cannot inspect system'}])
        self.assertEqual(fixed['message_class'],'Cannot inspect system');self.assertEqual(fixed['errors_class'],'Cannot inspect system')
        self.assertNotIn(secret,json.dumps(m.rpc_response_summary(200,[secret,secret])))

    def test_collects_all_three_iptv_failures_without_payload_leak(self):
        import json
        from unittest.mock import patch
        secret='fixture-private-diagnostic-value';visited=[]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'usr/libexec/rpcd').mkdir(parents=True);(root/'etc/config').mkdir(parents=True)
            (root/'usr/libexec/ponwrt-rpc-args.lua').touch()
            for obj in m.IPTV_RPC_OBJECTS:(root/'usr/libexec/rpcd'/obj).touch()
            def fake(_port,_method,_path,body,_headers):
                sid,obj,method,args=json.loads(body)['params'];visited.append((obj,method))
                if sid=='0'*32:r=[6]
                elif 'ponwrt_unknown_field' in args:
                    r=[0,{'ok':False,'error':'invalid'}]
                    if obj=='ponwrt.iptv':r=[0,{'ok':False,'message':'Unexpected request field','errors':['Unexpected request field']}]
                    elif obj=='ponwrt.iptv-playlist':r=[0,{'ok':False,'error':'Invalid request'}]
                    elif obj=='ponwrt.tv':r=[0,{'ok':False,'error':'Unexpected request field'}]
                elif obj in m.IPTV_RPC_OBJECTS:r=[0,{'ok':False,'error':secret}]
                else:r=[0,{'ok':True,'readonly':True}]
                return 200,{},json.dumps({'result':r})
            with patch.object(m,'request',side_effect=fake),self.assertRaises(AssertionError) as err:
                m.check_ordinary_rpc_transport(root,1,'sysauth_http='+'a'*32,'')
            for obj in m.IPTV_RPC_OBJECTS:self.assertEqual(visited.count((obj,'status')),3);self.assertIn(obj,str(err.exception))
            self.assertNotIn(secret,str(err.exception));self.assertIn('unrecognized',str(err.exception))
