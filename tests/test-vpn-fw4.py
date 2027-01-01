#!/usr/bin/env python3
"""Verify native ARM64 fw4 parses the exact planned VPN rules; no device writes."""
import json,subprocess,sys,tempfile
from pathlib import Path
root,qemu=map(lambda x:Path(x).resolve(),sys.argv[1:])
repo=Path(__file__).resolve().parent.parent
basic=repo/'overlay/www/luci-static/resources/ponwrt/basic'
fixture=r"""
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const cfg=vm.runInNewContext('(function(){'+fs.readFileSync(process.argv[1],'utf8')+'})()',{
 baseclass:{extend:x=>x},rpc:{declare:()=>()=>{}},net:{tr:(z,e)=>z}
});
const model=new Function('baseclass','cfg',fs.readFileSync(process.argv[2],'utf8'))({extend:x=>x},cfg);
const sec=(name,type,v)=>({'.name':name,'.type':type,...v});
const state={network:[sec('lan','interface',{proto:'static',ipaddr:'192.168.50.1',netmask:'255.255.255.0'}),sec('wan','interface',{proto:'pppoe'})],firewall:[sec('lan','zone',{name:'lan',network:['lan']}),sec('wan','zone',{name:'wan',network:['wan'],masq:'1'})]};
const live={interface:[{interface:'lan','ipv4-address':[{address:'192.168.50.1',mask:24}]}]};
const key=n=>Buffer.alloc(32,n).toString('base64');
const cases=[];
for(const [enabled,lan,full] of [[true,true,true],[true,true,false],[true,false,false],[false,true,true]]){
 const plan=model.planHome({state},live,{name:'Fixture',address:'10.66.66.1/24',endpoint:'example.test',port:'51820',enabled,lan,full},{priv:key(1),pub:key(2)});
 const rows=plan.ops.filter(x=>x.config==='firewall').map(x=>sec(x.name,x.type,x.values));
 const zone=rows.find(x=>x['.type']==='zone');
 assert(zone.input==='REJECT'&&zone.output==='ACCEPT'&&zone.forward==='REJECT'&&zone.network[0]===model.IF);
 cases.push({enabled,lan,full,interface:model.IF,rows});
}
process.stdout.write(JSON.stringify(cases));
"""
cases=json.loads(subprocess.check_output(['node','-e',fixture,str(basic/'config.js'),str(basic/'vpn-model.js')]))
with tempfile.TemporaryDirectory() as td:
    f=Path(td)/'cases.json';f.write_text(json.dumps(cases))
    program='''
let fw=require("fw4");let fs=require("fs");let cases=json(fs.readfile(PATH));
let result=[];
for(let c in cases){
 fw.state={zones:[{name:"wan",dflags:{},masq:true},{name:"lan",dflags:{}},{name:c.interface,dflags:{}}],ipsets:[],rules:[],redirects:[]};
 fw.cursor={get_all:(conf,sid)=>filter(c.rows,r=>r[".name"]==sid)[0]};
 for(let r in c.rows){if(r[".type"]=="rule")fw.parse_rule(r);else if(r[".type"]=="forwarding")fw.parse_forwarding(r);}
 push(result,fw.state.rules);
}
printf("%J",result);
'''.replace('PATH',json.dumps(str(f)))
    parsed=json.loads(subprocess.check_output([str(qemu),'-L',str(root),str(root/'usr/bin/ucode'),'-L',str(root/'usr/lib/ucode'),'-L',str(root/'usr/share/ucode'),'-e',program],text=True))
    for c,rules in zip(cases,parsed):
        wan=[x for x in rules if x['chain']=='input_wan']
        assert len(wan)==int(c['enabled']),rules
        if wan:
            w=wan[0];assert w['target']=='accept' and w['proto']['name']=='udp' and len(w['dest_port'])==1 and w['dest_port'][0]['min']==51820 and w['dest_port'][0]['max']==51820,w
        fwd=[x for x in rules if x['chain']=='forward_'+c['interface']]
        assert sorted(x['jump_chain'] for x in fwd)==sorted(['accept_to_'+z for z,on in [('lan',c['lan']),('wan',c['full'])] if on and c['enabled']]),rules
        assert len(rules)==len(wan)+len(fwd),rules
print('PASS actual ARM64 fw4 VPN WAN UDP listener and independent LAN/WAN forward switches, disabled state, isolated input policy')
