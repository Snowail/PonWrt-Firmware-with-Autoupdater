#!/usr/bin/env python3
"""Native ARM64 nixio/libuci durable journal and exact field restoration."""
import os,sys,tempfile,subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[1]
root=Path(sys.argv[1]).resolve();qemu=Path(sys.argv[2]).resolve()
with tempfile.TemporaryDirectory() as d:
 t=Path(d);(t/'config').mkdir()
 (t/'config/firewall').write_text("config defaults 'settings'\n option flow_offloading '1'\n option flow_offloading_hw '1'\n option input 'REJECT'\nconfig zone 'lan'\n option name 'lan'\n")
 s=t/'test.lua';s.write_text("""local nx=require'nixio'
local fs=require'nixio.fs'
local store=require'luci.ponwrt_mwan_managed_store'
local M=require'luci.ponwrt_mwan_managed'
local uci=require'uci'
local base=arg[1]
local st=store.new(base..'/journal',base..'/config',base..'/saved',nx.getuid())
assert(not st.get())
local prior,section=st.fields();assert(section=='settings' and prior.flow_offloading.value=='1')
local q={enabled=true,mode='failover',links={{interface='wan',weight=1,priority=1},{interface='ponwrt_cellular',weight=1,priority=2}},rules={}}
local t=assert(M.create(st.generation(),string.rep('a',64),q,section,prior))
assert(st.put(t));local found=assert(st.get());assert(found.generation==t.generation)
assert(not st.cas(section,t.firewall.effective,t.firewall.prior))
assert(st.cas(section,t.firewall.prior,t.firewall.effective))
local c=uci.cursor(base..'/config',base..'/saved');assert(c:get('firewall','settings','input')=='REJECT');assert(c:get('firewall','lan','name')=='lan')
assert(st.cas(section,t.firewall.effective,t.firewall.prior))
local missing={flow_offloading={present=false},flow_offloading_hw={present=false}}
assert(st.cas(section,t.firewall.prior,missing));assert(M.equal(st.fields(),missing))
assert(st.cas(section,missing,t.firewall.prior))
assert(st.remove());assert(not st.get())
assert(st.put(t));assert(fs.chmod(base..'/journal/offload-transaction.json','644'))
local bad,why=st.get();assert(not bad and why=='journal-unsafe');assert(not st.put(t))
print('PASS native ARM64 durable journal, permission gate and UCI exact CAS including absence')
""")
 env={**os.environ,'LUA_PATH':f'{repo}/overlay/usr/lib/lua/?.lua;{root}/usr/lib/lua/?.lua;;','LUA_CPATH':f'{root}/usr/lib/lua/?.so;;'}
 p=subprocess.run([str(qemu),'-L',str(root),str(root/'usr/bin/lua5.1'),str(s),str(t)],env=env,check=True)
