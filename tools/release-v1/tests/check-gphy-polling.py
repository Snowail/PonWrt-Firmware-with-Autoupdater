#!/usr/bin/env python3
"""Compile optional AN7581-only GPHY polling candidate in an isolated directory."""
import argparse,hashlib,os,pathlib,re,shlex,shutil,subprocess,tempfile
P=pathlib.Path
p=argparse.ArgumentParser();p.add_argument("kernel",type=P);p.add_argument("gcc",type=P)
p.add_argument("--output",type=P);a=p.parse_args();k=a.kernel.resolve()
f=P("drivers/net/phy/mediatek/mtk-ge-soc.c");r=P(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
 d=P(tmp);src=d/f;src.parent.mkdir(parents=True);shutil.copy(k/f,src)
 assert hashlib.sha256(src.read_bytes()).hexdigest()=="fd8b810266ff35add75f9f029860195000e61a2aa17d26b9d374fdf20c96993f"
 before=src.read_text()
 patch=r/"kernel/optional/999-z12-net-phy-an7581-link-polling.patch"
 with patch.open("rb") as fd:subprocess.run(["patch","--fuzz=0","--batch","-p1"],check=True,cwd=d,stdin=fd)
 after=src.read_text()
 def drv(text,ident):
  start=text.index("PHY_ID_MATCH_EXACT(MTK_GPHY_ID_"+ident+"),")
  return text[start:text.index("\n\t},",start)]
 for ident in ["AN7581","AN7583","MT7981","MT7988"]:
  x,y=drv(before,ident),drv(after,ident)
  if ident=="AN7581":
   assert y=="\n".join(line for line in x.split("\n") if ".config_intr" not in line and ".handle_interrupt" not in line) and x!=y
  else:assert x==y
 line=(k/f.parent/".mtk-ge-soc.o.cmd").read_text().splitlines()[0]
 cmd=shlex.split(line.split(":=",1)[1].split(";",1)[0]);cmd=cmd[1:] if cmd[0]=="ccache" else cmd
 assert cmd[-1]==str(f) and cmd[0].endswith("gcc")
 cmd[0]=str(a.gcc.resolve());cmd[cmd.index("-o")+1]=str(d/"gphy.o");cmd[-1]=str(src)
 cmd[1:1]=["-iquote",str(k/f.parent),"-ffile-prefix-map="+str(d)+"=/graphite-qa"]
 cmd=[("-Wp,-MMD,"+str(d/"gphy.d")) if v.startswith("-Wp,-MMD,") else v for v in cmd]
 env=dict(os.environ);env["PATH"]=str(a.gcc.parent.resolve())+":"+env["PATH"];env["STAGING_DIR"]=str(a.gcc.parent.parent.resolve())
 subprocess.run(cmd,check=True,cwd=k,env=env)
 assert "AArch64" in subprocess.check_output(["readelf","-h",str(d/"gphy.o")],text=True)
 print("AN7581 IRQ callbacks removed, 3 other PHY entries unchanged; ARM64 object SHA256",hashlib.sha256((d/"gphy.o").read_bytes()).hexdigest())
 if a.output:shutil.copy(d/"gphy.o",a.output)
