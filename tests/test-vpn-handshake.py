#!/usr/bin/env python3
"""Real local WireGuard handshake with model-generated client export.
Run inside unshare -Urn; this creates only temporary nested network namespaces.
No global routing, existing devices, firewall or real ONT are modified.
"""
import json,os,re,subprocess,sys,tempfile,time
from pathlib import Path
root,qemu=map(lambda x:Path(x).resolve(),sys.argv[1:3])
netlink_wg=[str(Path(sys.argv[3]).resolve())] if len(sys.argv)>3 else ['wg']
assert os.geteuid()==0, 'Run with unshare -Urn'
assert not subprocess.check_output(['ip','route']).strip(), 'Require isolated namespace'
assert len(json.loads(subprocess.check_output(['ip','-j','link'])))==1, 'Require empty namespace'
wg=[str(qemu),'-L',str(root),str(root/'usr/bin/wg')]
def run(args,*,ns=None,**kw):
    cmd=(['nsenter','-t',str(ns),'-n','--'] if ns else [])+list(map(str,args))
    return subprocess.run(cmd,check=True,**kw)
def keypair():
    private=subprocess.check_output(wg+['genkey']).decode().strip()
    public=subprocess.check_output(wg+['pubkey'],input=private.encode()+b'\n').decode().strip()
    return {'priv':private,'pub':public}
server,client=keypair(),keypair()
psk=subprocess.check_output(wg+['genpsk']).decode().strip()
basic=Path(__file__).resolve().parent.parent/'overlay/www/luci-static/resources/ponwrt/basic'
js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const cfg=vm.runInNewContext('(function(){'+fs.readFileSync(process.argv[1],'utf8')+'})()',{
 baseclass:{extend:x=>x},rpc:{declare:()=>()=>{}},net:{tr:(z,e)=>z}
});
const m=new Function('baseclass','cfg',fs.readFileSync(process.argv[2],'utf8'))({extend:x=>x},cfg);
const k=JSON.parse(fs.readFileSync(0,'utf8'));
const sec=(name,type,v)=>({'.name':name,'.type':type,...v});
const data={state:{network:[sec('lan','interface',{proto:'static',ipaddr:'192.168.50.1',netmask:'255.255.255.0'})],firewall:[sec('lan','zone',{name:'lan',network:['lan']}),sec('wan','zone',{name:'wan',network:['wan'],masq:'1'})]}};
function apply(ops){for(const o of ops){const rows=data.state[o.config];assert(o.action==='add');rows.push(sec(o.name||'testpeer',o.type,Object.fromEntries(Object.entries(o.values).filter(([k,v])=>v!=null))));}}
const p=m.planHome(data,{interface:[]},{name:'Fixture',address:'10.66.66.1/24',endpoint:'192.0.2.1',port:'51820',enabled:true,lan:true,full:false},k.server);apply(p.ops);
const q=m.planPeer(data,null,{name:'Client',address:'10.66.66.2',pub:k.client.pub,priv:k.client.priv,psk:k.psk,keep:25,enabled:true});apply(q.ops);
const owned=m.own(data.state);assert(owned.safe);
const peer=owned.peers[0],iface=owned.iface;
const exportText=m.exportClient(data.state,iface,peer,k.server.pub,k.client.pub);
assert(exportText.includes('Address = 10.66.66.2/32')&&exportText.includes('Endpoint = 192.0.2.1:51820'));
const serverText=['[Interface]','PrivateKey = '+iface.private_key,'ListenPort = '+iface.listen_port,'','[Peer]','PublicKey = '+peer.public_key,'PresharedKey = '+peer.preshared_key,'AllowedIPs = '+peer.allowed_ips.join(', ')].join('\n')+'\n';
process.stdout.write(JSON.stringify({serverText,exportText,serverAddr:iface.addresses[0],clientAddr:peer.allowed_ips[0],allowed:m.gateway(iface.addresses[0]).net}));
"""
config=json.loads(subprocess.check_output(['node','-e',js,str(basic/'config.js'),str(basic/'vpn-model.js')],input=json.dumps({'server':server,'client':client,'psk':psk}).encode()))
child=subprocess.Popen(['unshare','-n','sleep','60'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    our=os.readlink('/proc/self/ns/net')
    for _ in range(40):
        if child.poll() is not None:raise RuntimeError('nested namespace failed')
        if os.readlink(f'/proc/{child.pid}/ns/net')!=our:break
        time.sleep(.05)
    else:raise RuntimeError('nested namespace not created')
    pid=child.pid
    run(['ip','link','add','veth-wgs','type','veth','peer','name','veth-wgc'])
    run(['ip','link','set','veth-wgc','netns',pid])
    for ns,dev,addr in [(None,'veth-wgs','192.0.2.1/24'),(pid,'veth-wgc','192.0.2.2/24')]:
        run(['ip','link','set','lo','up'],ns=ns)
        run(['ip','addr','add',addr,'dev',dev],ns=ns)
        run(['ip','link','set',dev,'up'],ns=ns)
    with tempfile.TemporaryDirectory() as td:
        t=Path(td)
        a=t/'server.wg';b=t/'client.wg'
        # wg setconf takes native fields; wg-quick consumes Address/DNS.
        a.write_text(config['serverText']);b.write_text('\n'.join(x for x in config['exportText'].splitlines() if not re.match(r'^(Address|DNS)\s*=',x))+'\n')
        a.chmod(0o600);b.chmod(0o600)
        for ns,dev,addr,file in [(None,'pw_vpn',config['serverAddr'],a),(pid,'wg_client',config['clientAddr'],b)]:
            run(['ip','link','add','dev',dev,'type','wireguard'],ns=ns)
            run(netlink_wg+['setconf',dev,str(file)],ns=ns,stdout=subprocess.DEVNULL)
            run(['ip','addr','add',addr,'dev',dev],ns=ns)
            run(['ip','link','set',dev,'up'],ns=ns)
        run(['ip','route','add',config['allowed'],'dev','wg_client'],ns=pid)
        run(['ping','-c','2','-W','2','10.66.66.1'],ns=pid,stdout=subprocess.DEVNULL)
        for ns,dev,peer in [(None,'pw_vpn',client['pub']),(pid,'wg_client',server['pub'])]:
            handshake=run(netlink_wg+['show',dev,'latest-handshakes'],ns=ns,capture_output=True,text=True).stdout.split()
            assert handshake[0]==peer and int(handshake[1])>0
            transfer=run(netlink_wg+['show',dev,'transfer'],ns=ns,capture_output=True,text=True).stdout.split()
            assert transfer[0]==peer and all(int(v)>0 for v in transfer[1:])
    print('PASS actual WireGuard handshake and bidirectional traffic using native ARM64-generated keys and exported model client configuration in isolated WSL namespaces')
finally:
    child.terminate()
    child.wait(timeout=5)
