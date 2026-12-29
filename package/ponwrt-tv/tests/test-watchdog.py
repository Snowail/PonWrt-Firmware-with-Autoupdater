#!/usr/bin/env python3
"""Exact ARM64 BusyBox service wrapper: guarded open/stop, no real firewall/socket."""
import argparse,os,pathlib,re,shlex,subprocess as sp
P=pathlib.Path(__file__).resolve().parents[1]
def write(p,s,mode=0o644):p.write_text(s);p.chmod(mode)
def main():
 a=argparse.ArgumentParser();a.add_argument('--rootfs',type=pathlib.Path,required=True);a.add_argument('--qemu',type=pathlib.Path,required=True);a.add_argument('--work',type=pathlib.Path,required=True);a=a.parse_args()
 root,qemu,w=a.rootfs.resolve(),a.qemu.resolve(),a.work.resolve();w.mkdir(parents=True);bin=w/'bin';bin.mkdir();run=w/'runtime';run.mkdir(mode=0o700)
 def q(x):return shlex.quote(str(x))
 log=w/'log';on=w/'on';table=w/'table';guard=w/'guard';flag=w/'mutate'
 write(log,'');write(on,'0');write(guard,'{"nftables":[{"table":{"name":"ponwrt_tv"}}]}\n')
 write(bin/'uci','#!/bin/sh\ncase "$*" in "-q get ponwrt_tv.main.access") echo lan;; *) cat '+q(on)+';; esac\n',0o755)
 write(bin/'nft','#!/bin/sh\ncase "$*" in "list table inet ponwrt_tv") [ -f '+q(table)+' ];; "-f -") cat > '+q(w/'rules')+'; touch '+q(table)+'; echo guard-add >> '+q(log)+';; "-j list table inet ponwrt_tv") [ -f '+q(table)+' ] || exit 1; cat '+q(guard)+';; "delete table inet ponwrt_tv") rm -f '+q(table)+'; echo guard-delete >> '+q(log)+';; *) exit 2;; esac\n',0o755)
 write(bin/'lua','#!/bin/sh\ncase "$2" in prepare) echo "{}" > '+q(run/'listener.json')+'; echo "192.168.40.1 192.168.40.0/24";; check-runtime) echo runtime-rejected >> '+q(log)+'; if [ -f '+q(flag)+' ]; then echo mutated > '+q(guard)+'; fi; exit 1;; *) exit 2;; esac\n',0o755)
 write(bin/'uhttpd','#!/bin/sh\necho listener-open >> '+q(log)+'\ntrap \'echo listener-close >> '+q(log)+'; exit 0\' TERM INT\nwhile :; do sleep .05; done\n',0o755)
 source=(P/'root/usr/libexec/ponwrt-tv-service').read_text().replace('/usr/bin/lua5.1',str(bin/'lua')).replace('/usr/sbin/uhttpd',str(bin/'uhttpd')).replace('/var/run/ponwrt-tv',str(run)).replace('/var/lock/ponwrt-tv-service.lock',str(w/'service.lock')).replace('sleep 10 &','sleep .3 &')
 write(w/'service.sh',source,0o755)
 env={**os.environ,'PATH':str(bin)+':/usr/bin:/bin'}
 cmd=[str(qemu),'-L',str(root),str(root/'bin/busybox'),'ash',str(w/'service.sh')]
 assert sp.run(cmd,env=env,timeout=10).returncode==0 and not log.read_text() and not table.exists()
 write(on,'1');r=sp.run(cmd,env=env,timeout=10);assert r.returncode!=0
 assert 'iifname != { "br-lan", "lo" } drop' in (w/'rules').read_text() and 'meta nfproto ipv6 tcp dport 8443 drop' in (w/'rules').read_text()
 assert log.read_text().splitlines()==['guard-add','listener-open','runtime-rejected','listener-close','guard-delete'],log.read_text()
 assert not table.exists() and not (run/'guard.sha').exists()
 write(log,'');write(flag,'1');write(guard,'{"nftables":[{"table":{"name":"ponwrt_tv"}}]}\n')
 r=sp.run(cmd,env=env,timeout=10);assert r.returncode!=0 and table.exists()
 assert log.read_text().splitlines()==['guard-add','listener-open','runtime-rejected','listener-close'],log.read_text()
 print('PASS actual ARM64 ash service: disabled untouched, guard-before-listen, runtime failure closes listener before own guard removal, changed table preserved')
if __name__=='__main__':main()
