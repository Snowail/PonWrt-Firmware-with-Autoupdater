"""Deterministic same-owner guard override from verified native source."""
import json
def replace(s,a,b):
    if s.count(a)!=1:raise RuntimeError('native DAE guard anchor changed: '+a)
    return s.replace(a,b)
def patch_service(s):
    s=replace(s,"'use strict';","'use strict';'require ponwrt.dae-guard as guard';")
    old="handleSaveFiles(){const dirty=this.files.filter(f=>f.dirty);if(!dirty.length)\nreturn Promise.resolve();return Promise.all(dirty.map(f=>{"
    new="""async handleSaveFiles(){if(!L.hasViewPermission())return;const dirty=this.files.filter(f=>f.dirty);if(!dirty.length)return;
if(this.app.name==='dae'){const entry=this.files.find(f=>f.path===this.entry);if(!entry)return;
const valid=entry.dirty?await guard.draft(entry.editor.textarea.value):await guard.check(this.entry);if(!valid)return;}
return Promise.all(dirty.map(f=>{"""
    s=replace(s,old,new)
    # Native service action: do not stop another process or start/restart DAE
    # until the actual selected config passes the same guard.
    s=replace(s,"try{let stoppedOther=false;if(action==='start'","try{if(name==='dae'&&action!=='stop'&&!await guard.check(uci.get(name,'config','config_file')||this.app.defaultConfig))return;let stoppedOther=false;if(action==='start'")
    s=replace(s,"o.default='0';o.write=function(section_id,value)","o.default='0';const daeEnabledOption=o;o.write=function(section_id,value)")
    anchor="const{webUi,webUiFlag,storeFlag}=this.app;"
    s=replace(s,anchor,"""const daeConfigOption=o;const daemonMapSave=m.save.bind(m);
m.save=async(...args)=>{if(name==='dae'){const candidate=daeConfigOption.formvalue('config'),enabled=daeEnabledOption.formvalue('config')==='1',previous=uci.get(name,'config','config_file')||defaultConfig;
if((enabled||candidate!==previous)&&!await guard.check(candidate))throw new Error('SmartDNS bypass required');}return daemonMapSave(...args);};
"""+anchor)
    return s
def patch_acl(s):
    d=json.loads(s);a=d['luci-app-dae'];a['read']['ubus']['ponwrt.dae_guard']=['check'];a['write']['ubus']['ponwrt.dae_guard']=['draft']
    return json.dumps(d,indent=2,sort_keys=True)+'\n'
OVERRIDES={
    'www/luci-static/resources/daeuniverse/service.js':('luci-lib-daeuniverse',patch_service),
    'usr/share/rpcd/acl.d/luci-app-dae.json':('luci-app-dae',patch_acl),
}
