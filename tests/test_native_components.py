"""Native component provenance gate without a live device or firmware build."""
import importlib.util,json,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('native_components',ROOT/'tools/release-v1/native-components/provenance.py')
native=importlib.util.module_from_spec(spec);spec.loader.exec_module(native)

class NativeReceiptTests(unittest.TestCase):
    def test_explicit_bundle_exact_receipt_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);bundle=t/'bundle';packages=bundle/'packages';keys=bundle/'keys'
            packages.mkdir(parents=True);keys.mkdir();(keys/'test.pem').write_bytes(b'fixture key')
            ib=t/'ib';(ib/'packages').mkdir(parents=True);feed=t/'feed';feed.mkdir()
            rows={}
            for n,(v,a,_) in native.LOCK.items():
                f=packages/f'{n}-{v}.apk';f.write_bytes(n.encode())
                rows[n]={'version':v,'arch':a,'sha256':native.sha(f),'adb_sha256':'1'*64,'payload':{}}
            r={'schema':1,'soc':'an7581','source':native.source_spec(),'signing_key_sha256':native.sha(keys/'test.pem'),'packages':rows}
            p=bundle/'native-components.json';p.write_text(json.dumps(r))
            receipt=t/'receipt.json'
            with patch.object(native,'verify_apk',side_effect=lambda _a,f,_k,n:{**rows[n],'sha256':native.sha(f)}):
                with self.assertRaises(AssertionError):native.stage(t,ib,feed,receipt,'an7581',bundle,'0'*64)
                self.assertFalse(any(feed.iterdir()))
                last=list(native.LOCK)[-1];changed=packages/f'{last}-{native.LOCK[last][0]}.apk';changed.write_bytes(b'tampered')
                with self.assertRaises(AssertionError):native.stage(t,ib,feed,receipt,'an7581',bundle,native.sha(p))
                self.assertFalse(any(feed.iterdir()))
                changed.write_bytes(last.encode())
                native.stage(t,ib,feed,receipt,'an7581',bundle,native.sha(p))
            selected=json.loads(receipt.read_text())
            self.assertEqual(set(selected['packages']),set(native.LOCK))
            self.assertEqual(len(list(feed.glob('*.apk'))),len(native.LOCK))
            self.assertTrue(receipt.with_suffix('.cache.json').is_file())
            self.assertEqual(dict(x.split('=',1) for x in receipt.with_suffix('.pins').read_text().split()),{n:v[0] for n,v in native.LOCK.items()})
    def test_source_and_exact_metadata(self):
        self.assertEqual(native.source_spec()['base'],native.BASE_COMMIT)
        self.assertEqual(native.LOCK['luci-app-pon'][0],'0.1.0-r4')
        self.assertEqual(native.LOCK['luci-i18n-pon-zh-cn'][0],'26.272.21110~cce9d75-r1')
        self.assertEqual(native.LOCK['ponwrt-vlan-probe'][2],{'libc','libgcc1'})
        self.assertEqual(len(native.PON_MENU),6)

    def test_every_signed_source_component_has_firmware_lock_reason(self):
        spec=importlib.util.spec_from_file_location('firmware_lock',ROOT/'tools/graphite/firmware_lock.py')
        firmware_lock=importlib.util.module_from_spec(spec);spec.loader.exec_module(firmware_lock)
        selected={n:v[0] for n,v in native.LOCK.items()}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            reasons=firmware_lock.reasons_for(root,selected,{},set(),{},root)
            self.assertEqual(set(reasons),set(native.LOCK))
            self.assertEqual(selected['airoha-ponctl'],'0.2.0-r2')
