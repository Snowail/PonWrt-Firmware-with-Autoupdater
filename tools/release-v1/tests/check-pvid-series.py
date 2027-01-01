#!/usr/bin/env python3
"""Apply Graphite's two flow-path patches to a COPY and compile in the supplied
prepared kbuild context. Constrains outputs to scratch; never installs a kmod."""
import argparse, hashlib, pathlib, re, shlex, shutil, subprocess, tempfile, os
P=pathlib.Path
p=argparse.ArgumentParser()
p.add_argument("kernel", type=P);p.add_argument("gcc", type=P)
p.add_argument("--output",type=P)
p.add_argument("--module",type=P,help="save linked QA module (not an installation package)")
a=p.parse_args();k=a.kernel.resolve();gcc=a.gcc.resolve()
r=P(__file__).resolve().parents[1]
def run(cmd,**kw): return subprocess.run(cmd,check=True,**kw)
path=P("net/netfilter/nf_flow_table_path.c")
with tempfile.TemporaryDirectory() as tmp:
 d=P(tmp);src=d/path;src.parent.mkdir(parents=True)
 shutil.copy(k/path,src)
 if hashlib.sha256(src.read_bytes()).hexdigest()!="aa704e3d3ebb87a1c8aafc4dad9a3554e7daf3e68f21d2e02e6650cb8da52a33":
  raise SystemExit("Unexpected PonWrt 6.18.67 flow path; review before applying")
 for patch in sorted((r/"kernel").glob("999-z1[01]-*.patch")):
  with patch.open("rb") as fp:run(["patch","--fuzz=0","-p1","--batch","--forward"],cwd=d,stdin=fp)
 s=src.read_text()
 if "if (nft_dev_path_info(&stack, &info, dst_ha, &ft->data) < 0)" not in s:
  raise SystemExit("bridge path no longer propagates failure")
 if s.count("info->indev = NULL;"): raise SystemExit("incomplete VLAN path accepted")
 chunk=s[s.index("static bool nft_path_dsa_untags_pvid"):s.index("static bool nft_flowtable_find_dev")]
 info=s[s.index("struct nft_forward_info {"):s.index("static bool nft_path_dsa_untags_pvid")]
 for enabled in (0,1):
  (d/"path-under-test.inc").write_text(info+chunk)
  run(["cc","-std=c11","-Wall","-Werror",f"-DCONFIG_NET_DSA={enabled}","-DCONFIG_BRIDGE=1","-I",str(d),str(r/"tests/pvid-cases.c"),"-o",str(d/"cases")])
  run([str(d/"cases")])
 line=(k/path.parent/".nf_flow_table_path.o.cmd").read_text().splitlines()[0]
 cmd=shlex.split(line.split(":=",1)[1].split(";",1)[0])
 if cmd[0]=="ccache": cmd.pop(0)
 if not cmd[0].endswith("gcc") or cmd[-1]!=str(path):raise SystemExit("Unexpected kbuild command")
 cmd[0]=str(gcc);cmd[-1]=str(src)
 cmd.insert(1,"-ffile-prefix-map="+str(d)+"=/graphite-qa")
 obj=d/"patched.o"
 cmd[cmd.index("-o")+1]=str(obj)
 cmd=[("-Wp,-MMD,"+str(d/"object.d")) if x.startswith("-Wp,-MMD,") else x for x in cmd]
 env=dict(os.environ);env["PATH"]=str(a.gcc.parent.resolve())+":"+env["PATH"]
 env["STAGING_DIR"]=str(a.gcc.parent.parent.resolve())
 run(cmd,cwd=k,env=env)
 hdr=subprocess.check_output(["readelf","-h",str(obj)],text=True)
 assert re.search(r"Machine:\s+AArch64",hdr)
 nm=subprocess.check_output(["nm","-u",str(obj)],text=True)
 syms={line.split()[1] for line in (k/"Module.symvers").read_text().splitlines()}
 missing=set(re.findall(r"^\s+U (\w+)$",nm,re.M))-syms
 assert not missing,missing
 print("AArch64 object; all undefined symbols available in target Module.symvers;",hashlib.sha256(obj.read_bytes()).hexdigest())
 if a.output: shutil.copy(obj,a.output)

 # Reuse unchanged kernel objects, module metadata and exact linker options.
 # Full package/boot testing remains a separate integration step.
 ld=a.gcc.parent/(a.gcc.name.removesuffix("gcc")+"ld")
 def linkargs(name):
  line=(k/path.parent/("."+name+".cmd")).read_text().splitlines()[0]
  args=shlex.split(line.split(":=",1)[1].split(";",1)[0]);args[0]=str(ld);return args
 agg=d/"nf_flow_table.o";ko=d/"nf_flow_table.ko";opts=linkargs(agg.name)
 opts[opts.index("-o")+1]=str(agg)
 index=next(i for i,x in enumerate(opts) if x.startswith("@"))
 components=(k/opts[index][1:]).read_text().split()
 assert components.count(str(path.with_suffix(".o")))==1
 opts[index:index+1]=[str(obj) if x==str(path.with_suffix(".o")) else x for x in components]
 run(opts,cwd=k,env=env)
 opts=linkargs(ko.name);opts[opts.index("-o")+1]=str(ko)
 opts[opts.index(str(path.parent/agg.name))]=str(agg)
 run(opts,cwd=k,env=env)
 undefined=set(re.findall(r"^\s+U (\w+)$",subprocess.check_output(["nm","-u",str(ko)],text=True),re.M))
 assert undefined and not undefined-syms,undefined-syms
 orig=subprocess.check_output(["readelf","--string-dump=.modinfo",str(k/path.parent/ko.name)],text=True)
 new=subprocess.check_output(["readelf","--string-dump=.modinfo",str(ko)],text=True)
 for token in ["vermagic","depends","name"]:
  key=token+"="
  assert any(key in x for x in orig.splitlines())
  assert next(x.split(key)[1] for x in orig.splitlines() if key in x)==next(x.split(key)[1] for x in new.splitlines() if key in x)
 print("Linked full nf_flow_table.ko; dependency list, vermagic, name match original; SHA256",hashlib.sha256(ko.read_bytes()).hexdigest())
 if a.module:shutil.copy(ko,a.module)
