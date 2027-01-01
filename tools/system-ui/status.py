#!/usr/bin/env python3
'''Presentation-only patches to pinned authentic LuCI status views.'''
from pathlib import Path
import subprocess

NAMES=('routes','routesj','iptables','nftables','syslog','dmesg','processes','load','bandwidth','connections','wireless','channel_analysis')
VIEW='www/luci-static/resources/view/status/'
ASSETS=('www/luci-static/resources/ponwrt/status-style.js','www/luci-static/resources/ponwrt/status-style.css')
OVERRIDES={VIEW+name+'.js':'luci-mod-status' for name in NAMES}

def exact(s,a,b):
    if s.count(a)!=1:raise RuntimeError('native status anchor drift: '+a[:100])
    return s.replace(a,b,1)

def patch(s,name):
    s=exact(s,"'use strict';","'use strict';'require ponwrt.status-style as pgStatus';")
    if name=='bandwidth':
        # Preserve native interface tabs, history RPC for logical devices, and
        # styling. Physical board ports use the same exact MIB source as
        # switch/topology and WAN monitor. Unknown/reset gaps never plot zero.
        s=exact(s,"'require network';","'require network';'require ponwrt.traffic-model as pgCounters';'require ponwrt.traffic-sampler as pgTraffic';")
        s=exact(s,'n=(n||0).toFixed(2);', "if(n==null||!Number.isFinite(n)||n<0)return ['—'];n=n.toFixed(2);")
        s=exact(s,'data_values[i][j]=0;', 'data_values[i][j]=null;')
        s=exact(s,"tasks.push(L.resolveDefault(callLuciRealtimeStats('interface',ctx.ifname),[]));","tasks.push(pgTraffic.interfaceHistory(ctx.ifname,()=>L.resolveDefault(callLuciRealtimeStats('interface',ctx.ifname),[])));")
        s=exact(s,'const data=datasets[gi];','''const sample=datasets[gi],data=Array.isArray(sample?.rows)?sample.rows:[],identity=sample?.identity;
if(ctx.identity!==identity||(data.length&&ctx.timestamp>data[data.length-1][0])){ctx.identity=identity;ctx.timestamp=0;ctx.fill=0;ctx.values.forEach(a=>a.fill(null));ctx.info.line_current=[];ctx.info.line_average=[];ctx.info.line_peak=[];}
if(!data.length)ctx.info.line_current=[];''')
        a='if(time_delta){info.line_current[i]=(data[j][di+1]*multiply-data[j-1][di+1]*multiply)/time_delta;info.line_current[i]-=Math.min(info.line_current[i],offset);values[i].push(info.line_current[i]);}'
        s=exact(s,a,'''var measured=pgCounters.rate(data[j][di+1],data[j-1][di+1],time_delta,.05,15);info.line_current[i]=measured===null?null:Math.max(0,measured*multiply-offset);values[i].push(info.line_current[i]);''')
        a='info.line_peak[i]=NaN;info.line_average[i]=0;for(let j=0;j<values[i].length;j++){info.line_peak[i]=isNaN(info.line_peak[i])?values[i][j]:Math.max(info.line_peak[i],values[i][j]);info.line_average[i]+=values[i][j];}'
        s=exact(s,a,'''const known=values[i].filter(n=>typeof n==='number'&&Number.isFinite(n));info.line_peak[i]=known.length?Math.max(...known):null;info.line_average[i]=known.length?known.reduce((a,b)=>a+b,0)/known.length:null;''')
        s=exact(s,'info.line_average[i]=info.line_average[i]/ctx.fill;', '')
        s=exact(s,'info.peak=Math.max.apply(Math,info.line_peak);','info.peak=Math.max(1,...info.line_peak.filter(n=>typeof n==="number"&&Number.isFinite(n)));')
        # Use unique anchors for the entire plotting range (pinned native
        # source carries no whitespace between minified statements).
        start=s.index('let pt=');end=s.index("el.setAttribute('points',pt);",start)+len("el.setAttribute('points',pt);")
        s=s[:start]+'''if(!el)continue;const axis=lines[di].line;
for(const old of ctx.svg.firstElementChild.querySelectorAll('[data-pg-bandwidth-series="'+axis+'"]'))old.remove();
el.setAttribute('points','');let run=[];
const flush=()=>{if(!run.length)return;const clone=el.cloneNode(false);clone.removeAttribute('id');clone.setAttribute('data-pg-bandwidth-series',axis);clone.setAttribute('points',run[0][0]+','+ctx.height+' '+run.map(v=>v.join(',')).join(' ')+' '+run[run.length-1][0]+','+ctx.height);el.after(clone);run=[];};
for(let j=0;j<values[i].length;j++){const n=values[i][j];if(typeof n!=='number'||!Number.isFinite(n)){flush();continue;}run.push([j*ctx.step,ctx.height-Math.floor(n*data_scale)]);}flush();'''+s[end:]
        if s.count('rate(0,true)')!=6:raise RuntimeError('native bandwidth value anchors changed')
        s=s.replace('rate(0,true)','rate(null,true)')
        s=exact(s,"_('This page displays the bandwidth used for all available physical interfaces.')","(/^zh/i.test(document.documentElement.lang)?'接口流量 · 物理口总流量或逻辑接口统计': 'Interface traffic · physical port totals or logical interface statistics')")
    if name=='syslog':
        return exact(s,"return views.LogreadBox(null,_('System Log'));","return pgStatus.decorate(views.LogreadBox(null,_('System Log')),'syslog');")
    if name=='dmesg':
        s=exact(s,"value:loglines.map(l=>l.text).join('\\n'),rows:loglines.length+1","value:loglines.map(l=>l.text).join('\\n'),rows:loglines.length+1,levels:loglines.map(l=>l.severity)")
    if name=='channel_analysis':
        s=exact(s,'random.derive_color(res.bssid)','pgStatus.channelColor(res.bssid)')
        # Preserve native 400 px RF geometry, anchor viewBox at its measured
        # coordinates so viewport resize scales data and grid together.
        s=exact(s,'createGraphHLine(G,curr_offset+step,0.1,1);chan_analysis.tab.addEventListener','createGraphHLine(G,curr_offset+step,0.1,1);pgStatus.placeAxis(chan_graph,G);chan_analysis.tab.addEventListener')
        s=exact(s,'const step=(chan_graph.offsetWidth-2)/columns;',"const step=(chan_graph.offsetWidth-2)/columns;G.setAttribute('viewBox','0 0 '+Math.max(1,chan_graph.offsetWidth-2)+' '+Math.max(1,chan_graph.offsetHeight-2));G.setAttribute('preserveAspectRatio','none');")
    if name=='processes':
        # Native E() treats bare strings as markup; process argv is untrusted.
        s=exact(s,"proc.PID,proc.USER,E('span',{'style':'word-break: break-word'},proc.COMMAND)","proc.PID,E('span',{},document.createTextNode(String(proc.USER??''))),E('span',{'style':'word-break: break-word'},document.createTextNode(String(proc.COMMAND??'')))")
        s=exact(s,'handleSignal:function(signum,pid,ev){','handleSignal:function(signum,pid,ev){if(!L.hasViewPermission())return Promise.resolve();')
        for signal in (1,15,9):
            a="'click':ui.createHandlerFn(this,'handleSignal',"+str(signal)+",proc.PID)"
            s=exact(s,a,"'disabled':!L.hasViewPermission()||null,"+a)
    if name=='iptables':
        s=exact(s,'handleCounterReset(has_ip6tables,ev){','handleCounterReset(has_ip6tables,ev){if(!L.hasViewPermission())return Promise.resolve();')
        s=exact(s,'handleRestart(ev){','handleRestart(ev){if(!L.hasViewPermission())return Promise.resolve();')
        for action in ("'handleCounterReset',has_ip6tables","'handleRestart'"):
            a="'click':ui.createHandlerFn(this,"+action+")"
            s=exact(s,a,"'disabled':!L.hasViewPermission()||null,"+a)
    s=exact(s,'return view.extend({','return pgStatus.decorate(view.extend({')
    if not s.rstrip().endswith('});'):raise RuntimeError('native status ending drift '+name)
    return s.rstrip()[:-3]+"}),"+repr(name)+");\n"

def stage(native,files):
    native,files=Path(native),Path(files)
    for name in NAMES:
        rel=VIEW+name+'.js';src=native/rel;dst=files/rel
        if not src.is_file():raise RuntimeError('missing pinned status view '+rel)
        out=patch(src.read_text(),name)
        dst.parent.mkdir(parents=True,exist_ok=True);dst.write_text(out);dst.chmod(0o644)
        subprocess.run(['node','-e',"new Function(require('fs').readFileSync(process.argv[1],'utf8'))",str(dst)],check=True)
    for rel in ASSETS:
        if not (files/rel).is_file():raise RuntimeError('missing status style asset '+rel)
if __name__=='__main__':
    import sys
    stage(*sys.argv[1:])
