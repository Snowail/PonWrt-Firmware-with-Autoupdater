#!/usr/bin/env python3
"""Compile exact fallback patch on a copy; never modify a build tree."""
import pathlib as pl, subprocess as sp, tempfile, shutil, shlex, os, sys
k=pl.Path(sys.argv[1]).resolve()
gcc=pl.Path(sys.argv[2]).resolve()
root=pl.Path(__file__).resolve().parents[1]
paths=[pl.Path('net/netfilter/nf_flow_table_path.c'),pl.Path('drivers/net/ethernet/airoha/airoha_ppe.c')]
env=dict(os.environ)
env['PATH']=str(gcc.parent)+':'+env['PATH']
env['STAGING_DIR']=str(gcc.parent.parent)
with tempfile.TemporaryDirectory() as temp:
 d=pl.Path(temp)
 for path in paths:
  (d/path).parent.mkdir(parents=True,exist_ok=True)
  shutil.copyfile(k/path,d/path)
 for number in (10,11,13):
  patch=next((root/'kernel').glob(f'999-z{number}-*.patch'))
  sp.run(['patch','--fuzz=0','-p1','--batch'],cwd=d,input=patch.read_bytes(),check=True)
 source=(d/paths[0]).read_text()
 start=source.index('\t/* The 6.18 direct bridge xmit path')
 end=source.index('\ttuple->encap_num = i;',start)+len('\ttuple->encap_num = i;')
 (d/'guard-under-test.inc').write_text(source[start:end])
 sp.run(['cc','-Wall','-Werror','-I',str(d),str(root/'tests/l2b-guard-cases.c'),'-o',str(d/'cases')],check=True)
 sp.run([str(d/'cases')],check=True)
 for path in paths:
  obj=d/path.with_suffix('.o')
  line=(k/path.parent/('.'+path.stem+'.o.cmd')).read_text().splitlines()[0]
  cmd=shlex.split(line.split(':=',1)[1].split(';',1)[0])
  if cmd[0]=='ccache':cmd.pop(0)
  assert cmd[-1]==str(path)
  cmd[0]=str(gcc);cmd[-1]=str(d/path)
  cmd.insert(1,"-I"+str(k/path.parent))
  cmd[cmd.index('-o')+1]=str(obj)
  cmd=[('-Wp,-MMD,'+str(d/'dep.d')) if x.startswith('-Wp,-MMD,') else x for x in cmd]
  sp.run(cmd,cwd=k,env=env,check=True)
  assert 'AArch64' in sp.check_output(['readelf','-h',obj],text=True)
  print(path, 'native target AArch64 compiled')
