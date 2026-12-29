import importlib.util
import struct
import tempfile
import unittest
from pathlib import Path
p=Path(__file__).resolve().parents[1]/"tools/dae-kernel/prove-kernel.py"
spec=importlib.util.spec_from_file_location("dae_proof",p)
proof=importlib.util.module_from_spec(spec);spec.loader.exec_module(proof)

class TestDAEProof(unittest.TestCase):
    def test_disabled_mandatory_options_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"config"
            good="\n".join([f"CONFIG_{k}=y" for k in proof.REQ_Y]+[f"CONFIG_{k}=m" for k in proof.REQ_M]+[f"# CONFIG_{k} is not set" for k in proof.REQ_N]+["CONFIG_DEBUG_INFO_DWARF5=y"])+"\n"
            p.write_text(good);proof.verify_config(p)
            for a,b in (("CONFIG_DEBUG_INFO_BTF=y","# CONFIG_DEBUG_INFO_BTF is not set"),("CONFIG_NET_CLS_BPF=m","# CONFIG_NET_CLS_BPF is not set"),("# CONFIG_DEBUG_INFO_REDUCED is not set","CONFIG_DEBUG_INFO_REDUCED=y"),("# CONFIG_MODULE_ALLOW_BTF_MISMATCH is not set","CONFIG_MODULE_ALLOW_BTF_MISMATCH=y")):
                p.write_text(good.replace(a,b))
                with self.assertRaises(AssertionError):proof.verify_config(p)
    def test_reject_bad_btf(self):
        strings=b"\0task_struct\0sk_buff\0sock\0net_device\0bpf_prog\0bpf_map\0"+b"X"*1024
        raw=struct.pack("<HBBIIIII",0xeb9f,1,0,24,0,4,4,len(strings))+b"\0"*4+strings
        self.assertEqual(proof.verify_btf(raw)["bytes"],len(raw))
        for bad in (b"\x00"*len(raw),raw.replace(b"task_struct",b"other_thing"),raw[:-1]):
            with self.assertRaises(AssertionError):proof.verify_btf(bad)
