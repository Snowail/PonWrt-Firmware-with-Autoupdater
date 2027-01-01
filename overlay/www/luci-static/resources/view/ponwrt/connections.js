'use strict';
'require view';
'require rpc';
'require ui';
'require poll';
'require ponwrt.page as pgPage';
'require ponwrt.icons as pgIcons';

const snapshot = rpc.declare({object:'ponwrt.connections', method:'snapshot',
  params:['start','offset','limit','family','protocol','state','query','devices'], reject:true});
const hints = rpc.declare({object:'luci-rpc', method:'getHostHints', reject:true});
const PAGE = 25;
function getPage(offset,f,start=0) {
  return snapshot(start,offset,PAGE,f.family,f.protocol,f.state,f.query,f.devices)
    .catch(() => ({ok:false,error:'rpc'}));
}
function txt(v) { return document.createTextNode(v == null ? '' : String(v)); }
function el(tag,atts,...kids) { return E(tag,atts,kids); } // arrays: LuCI inserts text nodes, never HTML
function endpoint(t,k) {
  if (!t || !t[k]) return '—';
  const p=t[k==='src'?'sport':'dport'];
  if (p==null) return t[k];
  return (t[k].includes(':')?'['+t[k]+']':t[k])+':'+p;
}
function addressKey(x) {
  // IPv4 DHCP data and IPv6 compressed conntrack/hint representations must compare equally.
  x=String(x||'').toLowerCase();
  if (/^[0-9.]+$/.test(x)) return x;
  if (!/^[a-f0-9:.]+$/.test(x) || !x.includes(':')) return null;
  try { return new URL('http://['+x+']/').hostname.slice(1,-1); } catch (_) {return null;}
}
function namedHosts(data) {
  const list=[], names=new Map();
  for (const [mac,h] of Object.entries(data||{})) {
    if (!/^(?:[a-f0-9]{2}:){5}[a-f0-9]{2}$/i.test(mac) || !h || typeof h!=='object') continue;
    const ips=[];
    for (const v of [h.ipaddrs,h.ip6addrs,h.ipv4,h.ipv6])
      for (const ip of (Array.isArray(v)?v:(typeof v==='string'?[v]:[]))) {
        const a=addressKey(ip); if (a && !ips.includes(a)) ips.push(a);
      }
    if (!ips.length) continue;
    const name=typeof h.name==='string'?h.name.trim().slice(0,100):'';
    ips.forEach(ip=>names.set(ip,name||mac));
    list.push({label:(name?name+' · ':'')+mac+(ips.length>16?'（前 16 个地址）':''),ips:ips.slice(0,16).join(',')});
  }
  list.sort((a,b)=>a.label.localeCompare(b.label));
  return {list,names};
}
function control(label,input) {input.setAttribute('aria-label',label);return el('label',{class:'pcn-field'},el('span',{},label),input);}
function button(label,fn,klass) {
  return el('button',{type:'button',class:klass||'btn cbi-button',click:fn},label);
}
function options(node,values,current) {
  // Keep focus on refresh and do not reset an explicitly selected filter if its count drops to zero.
  if (current && !values.some(v=>v[0]===current)) values.push([current,current+' · 0']);
  const key=JSON.stringify(values);
  if (node.dataset.key!==key) {
    node.replaceChildren(...values.map(v=>el('option',{value:v[0]},v[1])));
    node.dataset.key=key;
  }
  node.value=current;
}
function trState(s) {return s==='UNSPECIFIED'?'未提供状态':s;}
function showFlow(r,host) {
  const pair=t=>t?endpoint(t,'src')+' → '+endpoint(t,'dst'):'—';
  const nat=r.snat&&r.dnat?'源及目标转换':r.snat?'源转换（SNAT）':r.dnat?'目标转换（DNAT）':
    r.snat===false && r.dnat===false?'未见转换':'未提供完整元组';
  const fields=[['网络层',r.family.toUpperCase()],['传输协议',r.protocol+' · IP 协议号 '+r.proto],
    ['原始方向',pair(r.original)],['回复方向',pair(r.reply)],['地址 / 端口转换',nat],
    ['本地设备提示',[...new Set([r.original?.src,r.original?.dst,r.reply?.src,r.reply?.dst]
      .map(a=>host.names.get(addressKey(a))).filter(Boolean))].join('、')||'—'],
    ['连接状态',r.state||'—'],['跟踪标志',r.status||'—'],
    ['卸载标志',r.offload==='HW_OFFLOAD'?'硬件卸载（HW_OFFLOAD）':r.offload==='OFFLOAD'?'流卸载（OFFLOAD）':'内核未报告标志'],
    ['剩余跟踪时长',r.timeout==null?'内核未提供':r.timeout+' 秒']];
  if (r.original?.type!=null) fields.push(['ICMP 类型 / 代码',r.original.type+' / '+r.original.code]);
  ui.showModal('连接详情',[
    el('dl',{class:'pcn-details'},...fields.flatMap(v=>[el('dt',{},v[0]),el('dd',{},v[1])])),
    el('p',{class:'pcn-note'},'地址转换来自本次采样的原始和回复连接元组。'),
    el('div',{class:'right'},button('关闭',ui.hideModal))
  ]);
}
return view.extend({
  load() {
    const empty={family:'',protocol:'',state:'',query:'',devices:''};
    return Promise.all([getPage(0,empty),hints().catch(()=>({}))]);
  },
  render(data) {
    const pro=pgPage.isPro();
    const host=namedHosts(data[1]), f={family:'',protocol:'',state:'',query:'',devices:''};
    let offset=0,start=0,pause=false,busy=false,again=false,mounted=false,rev=0,latest=null,lastTime=Date.now(),nextInterval=5000;
    const css=el('link',{rel:'stylesheet',type:'text/css',href:L.resource('ponwrt/connections.css')+'?v='+encodeURIComponent(L.env.resource_version||'2')});
    const summary=el('div',{class:'pcn-summary','aria-label':'全表统计'});
    const breakdown=el('div',{class:'pcn-breakdown'});
    const status=el('p',{class:'pcn-status',role:'status','aria-live':'polite'});
    const body=el('tbody',{}), head=el('thead',{},el('tr',{},...['协议','来源','目标','状态',''].map(s=>el('th',{scope:'col'},s))));
    const table=el('table',{class:'table pcn-table'},head,body);
    const results=el('span',{class:'pcn-pageinfo'}),family=el('select',{}),proto=el('select',{}),
      state=el('select',{}),device=el('select',{}),query=el('input',{type:'search',maxlength:80,
      placeholder:'IP、地址片段或端口',autocomplete:'off',spellcheck:'false'});
    const error=el('span',{class:'pcn-error',role:'alert'});
    options(family,[['','全部地址族'],['ipv4','IPv4'],['ipv6','IPv6']],'');
    options(device,[['','全部设备'],...host.list.map(h=>[h.ips,h.label])],'');
    options(proto,[['','全部协议']],'');options(state,[['','全部状态']],'');
    function invalidate() { offset=start=0;++rev;void refresh(); }
    for (const [node,key] of [[family,'family'],[proto,'protocol'],[state,'state'],[device,'devices']])
      node.addEventListener('change',()=>{f[key]=node.value;invalidate();});
    function search(ev) {
      ev?.preventDefault();const q=query.value.trim();
      if (!/^[a-fA-F0-9.:]{0,80}$/.test(q) || (/^[0-9]+$/.test(q)&&Number(q)>65535)) {
        error.textContent='请输入 IP、地址片段或 0–65535 的端口；按设备名请用设备筛选。';return;
      }
      error.textContent=''; f.query=q; invalidate();
    }
    const prev=button('上一页',()=>{if(offset>=PAGE){offset-=PAGE;++rev;void refresh();}});
    const next=button('下一页',()=>{if(latest && offset+PAGE<latest.matched){offset+=PAGE;++rev;void refresh();}});
    const forward=button('下一段连接',()=>{if(latest?.nextStart!=null){start=latest.nextStart;offset=0;++rev;void refresh();}});
    const first=button('回到表首',()=>{start=offset=0;++rev;void refresh();});
    forward.hidden=first.hidden=true;
    const now=button('立即刷新连接',()=>{++rev;void refresh();});
    const toggle=button('暂停连接采样',()=>{pause=!pause;toggle.textContent=pause?'继续连接采样':'暂停连接采样';
      toggle.setAttribute('aria-pressed',String(pause));if(!pause){++rev;void refresh();}else setStatus(latest);});
    toggle.setAttribute('aria-pressed','false');
    function setStatus(d) {
      const mode=pause?'自动刷新已暂停':'每 '+(nextInterval/1000)+' 秒刷新';
      status.textContent=d?.ok?mode+' · 上次取样 '+new Date(d.ts*1000).toLocaleTimeString()
        +(d.partial?' · 达到扫描上限，下方是部分统计':'')+(d.skipped?' · 跳过 '+d.skipped+' 条未知格式':'')
        :mode;
    }
    function cell(label,...children){return el('td',{'data-label':label},...children);}
    function address(t,k) {
      const display=endpoint(t,k),hint=host.names.get(addressKey(t?.[k]));
      return [el('code',{},display),hint?el('small',{class:'pcn-host'},hint):null];
    }
    function draw(d) {
      if (!d?.ok || !d.totals || !Array.isArray(d.rows)) {
        // Do not leave stale numeric values looking current, or mistake unavailable for a genuine zero.
        latest=null;summary.replaceChildren();breakdown.replaceChildren();body.replaceChildren();results.textContent='';
        status.textContent=(d?.error==='invalid'?'筛选条件无效。':d?.error==='cursor-budget'?'读取此段超过安全预算，可回到表首重新取样。':d?.error==='unavailable'?
          '当前内核未提供可读的连接跟踪表，无法显示连接。':'读取失败：请检查会话权限及连接跟踪服务。')+' 可稍后刷新。';
        prev.disabled=next.disabled=true;forward.hidden=true;first.hidden=start===0;return;
      }
      latest=d;
      const t=d.totals,ps=Array.isArray(t.protocols)?t.protocols:[];
      nextInterval=d.partial||d.start>0||t.total>=32768?60000:t.total>=8192?30000:t.total>=2048?10000:5000;
      const num=n=>Number(n||0).toLocaleString();
      const metric=(label,n,icon)=>el('div',{class:'pcn-metric pg-metric-tile'},pgIcons.node(icon),el('div',{class:'pg-metric-content'},el('span',{class:'pg-metric-label'},label),el('strong',{class:'pg-metric-number'},num(n))));
      const segmented=d.partial||d.start>0;
      summary.replaceChildren(...[[segmented?'本段连接':'追踪连接',t.total,'link'],['TCP',ps.find(p=>p.id===6)?.count,'activity'],['UDP',ps.find(p=>p.id===17)?.count,'activity'],
        ['IPv4',t.ipv4,'network'],['IPv6',t.ipv6,'network']].map(x=>metric(x[0],x[1],x[2])));
      breakdown.replaceChildren(txt((segmented?'本段协议（非全表）：':'全表协议：')+(ps.length?ps.map(p=>p.name+' '+num(p.count)).join(' · '):'无条目')
        +'　｜　HW_OFFLOAD '+num(t.hw)+' · OFFLOAD '+num(t.sw)+(segmented&&d.kernelCount!=null?'　｜　内核总计数 '+num(d.kernelCount):'')));
      options(proto,[['','全部协议'],...ps.map(p=>[String(p.id),p.name+' · '+num(p.count)])],f.protocol);
      options(state,[['','全部状态'],...Object.entries(t.states||{}).sort((a,b)=>b[1]-a[1]).map(
        ([k,v])=>[k,trState(k)+' · '+num(v)])],f.state);
      body.replaceChildren(...d.rows.map(r=>el('tr',{},
        cell('协议',el('b',{},r.protocol),el('small',{class:'pcn-host'},r.family.toUpperCase())),
        cell('来源',...address(r.original,'src')),cell('目标',...address(r.original,'dst')),
        cell('状态',r.state||r.status||'—',r.offload?el('small',{class:'pcn-host'},r.offload):null),
        cell('',button('详情',()=>showFlow(r,host),'btn pcn-more')))));
      if(!d.rows.length) body.appendChild(el('tr',{},el('td',{colspan:5,class:'pcn-empty'},!t.total?'当前没有可见的跟踪连接。':
        offset?'列表已变化，此页没有条目。请返回上一页。':'没有符合筛选条件的连接。')));
      results.textContent=(segmented?'本段匹配 ':'匹配 ')+num(d.matched)+' 条'+
        (d.rows.length?' · '+num(offset+1)+'–'+num(offset+d.rows.length):'');
      prev.disabled=offset===0;next.disabled=offset+PAGE>=d.matched;
      forward.hidden=d.nextStart==null;first.hidden=start===0;
      if(segmented) results.appendChild(txt(' · 分段起点 '+num(d.start+1)+(d.partial&&d.nextStart==null?' · 已到保护上限':'')));
      setStatus(d);
    }
    const stateControl=control('状态',state);stateControl.hidden=!pro;
    const root=el('section',{class:'pcn-page'},css,pgPage.header('实时连接',
      '观察内核当前追踪的网络连接与协议分布。', [toggle,now]),
      pgPage.card('连接统计',null,[summary,breakdown,status]),
      pgPage.card('连接列表',null,[
       el('div',{class:'pcn-filters'},control('本地设备',device),control('地址族',family),control('协议',proto),stateControl),
       el('form',{class:'pcn-search',submit:search},control('地址或端口',query),el('button',{type:'submit',class:'btn cbi-button'},'筛选'),
        button('重置',()=>{for(const k in f) f[k]='';family.value=proto.value=state.value=device.value=query.value='';error.textContent='';invalidate();})),
       error,table,el('div',{class:'pcn-pagination'},results,el('div',{},prev,next,forward,first)),
       el('p',{class:'pcn-note'},'列表和统计来自同一次连接跟踪采样；大表自动降低刷新频率，翻页或换段时重新采样。表内展示已跟踪的连接；详情会标明内核是否报告卸载标志。')]));

    async function refresh() {
      if (busy) {again=true;return;}busy=true;
      const token=rev;
      try {const d=await getPage(offset,f,start); if(token===rev) draw(d);}
      finally {busy=false;lastTime=Date.now();if(again){again=false;void refresh();}}
    }
    draw(data[0]);
    const tick=()=>{if(!root.isConnected){if(mounted) poll.remove(tick);return;} mounted=true;
      if(!pause && !document.hidden && !busy && Date.now()-lastTime>=nextInterval-150) return refresh();};
    poll.add(tick,5);
    return root;
  },
  handleSave:null,handleSaveApply:null,handleReset:null
});
