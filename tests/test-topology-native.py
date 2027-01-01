#!/usr/bin/env python3
"""Run native ARM64 rpc + real nixio; redirect only exact fixture filesystem paths."""
import argparse,json,os,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];RPC=ROOT/'overlay/usr/libexec/rpcd/ponwrt.topology'
PRE=r"""
local N,F=require('nixio'),require('nixio.fs')
local source,dir,method=arg[1],arg[2],arg[3]
local allowed={['/etc/board.json']=true,['/etc/ponwrt-topology.json']=true,['/etc/ponwrt-topology.json.next']=true,['/var/lock/ponwrt-topology.lock']=true}
local function map(p)assert(allowed[p],p);return dir..'/'..p:match('[^/]+$') end
local iopen,nopen,lstat,unlink,rename=io.open,N.open,F.lstat,F.unlink,F.rename
io.open=function(p,...)return iopen(map(p),...)end
N.open=function(p,...)return nopen(map(p),...)end
F.lstat=function(p,...)return lstat(map(p),...)end
F.unlink=function(p,...)return unlink(map(p),...)end
F.rename=function(p,q,...)return rename(map(p),map(q),...)end
arg={'call',method};assert(loadfile(source))()
"""
def node(id,kind,parent='',device='',mac='',name='',ssid=''):
 return dict(id=id,kind=kind,parent=parent,device=device,mac=mac,name=name,model='',ssid=ssid,port='')
def main():
 p=argparse.ArgumentParser();p.add_argument('--rootfs',type=Path,required=True);a=p.parse_args();r=a.rootfs
 env={**os.environ,'LUA_PATH':str(ROOT/'overlay/usr/lib/lua/?.lua')+';'+str(r/'usr/lib/lua/?.lua'),'LUA_CPATH':str(r/'usr/lib/lua/?.so')}
 with tempfile.TemporaryDirectory() as temp:
  td=Path(temp);(td/'board.json').write_text(json.dumps({'network':{'lan':{'ports':['lan1','lan2','lan3','lan4']}}}))
  shim=td/'shim.lua';shim.write_text(PRE)
  def call(m,body):
   q=subprocess.run(['/usr/bin/qemu-aarch64-static','-L',str(r),str(r/'usr/bin/lua5.1'),str(shim),str(RPC),str(td),m],input=json.dumps(body),text=True,capture_output=True,check=True,timeout=8,env=env)
   return json.loads(q.stdout)
  def save(g,rev=0):return call('save',dict(revision=rev,graph=json.dumps(g)))
  sw=node('n-switch','switch','lan1',name='Living room switch');ap=node('n-ap','ap','n-switch',name='TP-LINK AP',ssid='home')
  ip=node('n-phone','terminal','n-ap','br-lan','02:00:00:11:22:33',name='iPhone')
  nas=node('n-nas','terminal','n-switch','br-lan','02:00:00:11:22:34',name='Home NAS')
  g=[sw,ap,ip,nas]
  assert call('read',{})['revision']==0 and call('read',{})['positions']==[]
  z=save(g);assert z['ok'],z
  assert z['revision']==1 and call('read',{})['nodes']==g
  assert (td/'ponwrt-topology.json').stat().st_mode&0o777==0o600
  assert save([],0)['error']=='stale'
  assert save([{**sw,'parent':'n-ap'},ap,ip,nas],1)['error']=='invalid'
  assert save([{**sw,'parent':'lan9'},ap,ip,nas],1)['error']=='invalid'
  assert save([sw,ap,ip,{**nas,'mac':ip['mac']}],1)['error']=='invalid'
  assert save([sw,ap,{**ip,'parent':'n-nas'},nas],1)['error']=='invalid'
  assert save([sw,ap,ip,nas,{**nas,'id':'n-x','mac':'02:00:00:11:22:35','name':'<script>'}],1)['error']=='invalid'
  assert save([sw,ap,ip,nas,{**nas,'id':'n-x','mac':'02:00:00:11:22:35','extra':'x'}],1)['error']=='invalid'
  assert save([sw,ap,ip,nas,{**nas,'id':'n-x','mac':'02:00:00:11:22:35','parent':'n-x'}],1)['error']=='invalid'
  assert save([node('n-'+str(i),'switch','lan1' if i==0 else 'n-'+str(i-1)) for i in range(9)],1)['error']=='invalid'
  assert call('read',{})['nodes']==g
  pos={'n-phone':{'x':1500,'y':9000},'n-auto-001122334455':{'x':5000,'y':0},'local-ap':{'x':8000,'y':2500}}
  for bad in ({'lan1':{'x':0,'y':1}},{'n-phone':{'x':-1,'y':5}},{'n-phone':{'x':1.25,'y':5}},{'n-phone':{'x':0,'y':5,'z':2}},{'n-phone':{'x':0}},dict((f'n-{i}',{'x':0,'y':0}) for i in range(97))):
   assert call('save',dict(revision=1,graph=json.dumps(g),positions=json.dumps(bad)))['error']=='invalid'
  got=call('save',dict(revision=1,graph=json.dumps(g),positions=json.dumps(pos)));assert got['ok'] and got['positions']==pos and got['nodes']==g
  # Legacy save without positions preserves display metadata.
  assert save(g,2)['ok'] and call('read',{})['positions']==pos
  assert call('save',dict(revision=3,graph=json.dumps(g),positions='{}'))['ok']
  assert call('read',{})['positions']==[]
  assert save([],4)['ok'] and call('read',{})['revision']==5
  (td/'ponwrt-topology.json').write_text('broken')
  assert call('read',{})['error']=='stored-invalid'
  assert save(g,5)['error']=='stored-invalid'
  # Sanitized real 0.9 -> 0.9.1 shape: revision 4, AP, two terminals,
  # then bound switch. Old file has no positions key. Read must retain
  # every node exactly and expose native empty array serialization.
  old=[
   node('n-fixture-1','ap','n-fixture-4','br-lan','02:00:00:00:00:01','Fixture AP'),
   node('n-fixture-2','terminal','n-fixture-1','br-lan','02:00:00:00:00:02','Phone1'),
   node('n-fixture-3','terminal','n-fixture-1','br-lan','02:00:00:00:00:03','FixtureHost'),
   node('n-fixture-4','switch','lan1','br-lan','02:00:00:00:00:04','Switch')]
  old[0]['model']='Model-1234'
  raw=json.dumps({'revision':4,'nodes':old});(td/'ponwrt-topology.json').write_text(raw)
  restored=call('read',{});assert restored['ok'] and restored['revision']==4 and restored['nodes']==old and restored['positions']==[]
  assert (td/'ponwrt-topology.json').read_text()==raw
  icons=[{**old[0],'icon':'speaker'},{**old[1],'icon':'projector'},*old[2:]]
  assert save(icons,4)['ok'] and call('read',{})['nodes']==icons
  assert save([{**icons[0],'icon':'<svg>'},*icons[1:]],5)['error']=='invalid'
  assert call('read',{})['nodes']==icons
  print('PASS native ARM64 topology atomic 0600 persistence, stale-revision, invalid/cycle/MAC/downstream/invalid port/depth, empty graph, corrupt storage preservation.')
if __name__=='__main__':main()
