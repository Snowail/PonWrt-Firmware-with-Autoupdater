'use strict';
'require view';
'require rpc';
'require dom';
'require ponwrt.page as pgPage';
'require ponwrt.network-page as net';

var tools=rpc.declare({object:'ponwrt.diagnostics',method:'tools',expect:{'':{}}});
var run=rpc.declare({object:'ponwrt.diagnostics',method:'run',params:['tool','target','family','rr','port','rate','direction','accept'],expect:{'':{}}});
var zh=/^zh/i.test(document.documentElement.lang||'');
function tr(z,e) { return zh?z:_(e); }
function txt(x) { return document.createTextNode(String(x)); }
function options(values) {return values.map(function(p){ return E('option',{value:p[0]},txt(p[1])); });}
function row(title,field,hint) {
 field.setAttribute('aria-label',title);
 if(field.type==='checkbox')return E('label',{class:'pg-basic-check'},[field,E('span',{},[E('strong',{},txt(title)),hint?E('span',{class:'pg-muted'},txt(' '+hint)):null])]);
 return E('label',{class:'pg-basic-field'},[E('span',{class:'pg-basic-label'},txt(title)),field,hint?E('small',{class:'pg-muted'},txt(hint)):null]);
}
function select(values) { return E('select',{class:'cbi-input-select'},options(values)); }
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:function(){return tools().catch(function(){return {ok:false};});},
 render:function(result){
  var have=result.tools||{},busy=false,pro=pgPage.isPro();
  var choice=select([['ping',tr('Ping · 连通性','Ping · Reachability')],['traceroute',tr('Traceroute · 路径','Traceroute · Network path')],['dig',tr('Dig · DNS 查询','Dig · DNS lookup')],['iperf3',tr('iperf3 · 网络测速','iperf3 · Speed test')]]);
  var target=E('input',{type:'text',class:'cbi-input-text',maxlength:253,autocomplete:'off',spellcheck:'false',placeholder:tr('目标 IP 或主机名，不含端口','Target IP or hostname, without port')});
  var family=select([['auto',tr('自动（域名默认 IPv4）','Auto (IPv4 for hostnames)')],['4','IPv4'],['6','IPv6']]);
  var rr=select([['A',tr('A · IPv4 地址','A · IPv4 address')],['AAAA',tr('AAAA · IPv6 地址','AAAA · IPv6 address')],['CNAME','CNAME'],['MX','MX']]);
  var port=E('input',{type:'number',value:'5201',min:1,max:65535,class:'cbi-input-text'});
  var rate=select([['10M','10 Mbit/s'],['100M','100 Mbit/s'],['1G','1 Gbit/s']]);
  var direction=select([['up',tr('从光猫发出','Transmit from router')],['down',tr('向光猫接收','Receive on router')]]);
  var consent=E('input',{type:'checkbox'});
  var extra=E('div',{'data-diagnostic-advanced':'',class:'pg-basic-form'}),consentBox=E('div'),hint=E('p',{class:'pg-muted'});
  var reason=E('p',{'role':'status','aria-live':'polite'}),out=E('pre',{style:'white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%','aria-live':'polite'},txt(tr('等待手动运行。不会自动连接外部目标。','Ready. No external target is contacted automatically.')));
  var btn=E('button',{type:'button',class:'btn cbi-button-action'},txt(tr('运行','Run')));
  var descriptions={
   ping:tr('发送 3 个探测包，检查目标是否可达和往返延迟。','Send three probes to check reachability and round-trip latency.'),
   traceroute:tr('探测到目标的路径，最多 10 跳。部分节点可能不响应。','Trace the path to the target, up to 10 hops. Some hosts may not reply.'),
   dig:tr('使用光猫当前的 DNS 解析器查询域名。','Query a hostname using the router’s configured DNS resolver.'),
   iperf3:tr('连接已运行的授权 iperf3 服务端，单条 TCP 连接、3 秒。不会在光猫上启动监听服务。','Test one TCP stream for three seconds against an authorized running iperf3 server. No listener is started on the router.')
  };
  function selectedFamily(){
   if(choice.value==='dig')return '4';
   if(pro&&(family.value==='4'||family.value==='6'))return family.value;
   return target.value.indexOf(':')>=0?'6':'4';
  }
  function available(){var k=choice.value||'ping';return !!have[k+((k==='ping'||k==='traceroute')&&selectedFamily()==='6'?'6':'')];}
  function sync(){
   [choice,target,family,rr,port,rate,direction,consent].forEach(function(n){n.disabled=busy;});
   btn.disabled=busy||!result.ok||!available()||!L.hasViewPermission();
   dom.content(reason,txt(!L.hasViewPermission()?tr('只读会话可查看工具，不能发起探测。','Read-only sessions can inspect tools but cannot run probes.'):
    !result.ok?tr('无法读取诊断工具清单。','Could not read the diagnostic tool list.'):
    !available()?tr('当前固件缺少选中的诊断程序或超时保护。','The selected tool or its timeout protection is not installed.') : ''));
  }
  function redrawTool(){
   var k=choice.value||'ping';
   var extraRows=k==='dig'?[row(tr('记录类型','Record type'),rr,tr('使用路由器当前的 DNS 解析器','Uses the configured DNS resolver'))]:[row(tr('地址族','Address family'),family)].concat(k==='iperf3'?[
    row(tr('服务端端口','Server port'),port),row(tr('方向','Direction'),direction),row(tr('TCP 目标速率上限','TCP rate limit'),rate,tr('1 Gbit/s 档可能产生约 375 MB 流量。','The 1 Gbit/s setting may generate approximately 375 MB of traffic.'))
   ]:[]);
   dom.content(extra,pro?extraRows:k==='iperf3'?extraRows.slice(1):[]);extra.hidden=!extra.childNodes.length;
   dom.content(consentBox,k==='iperf3'?[row(tr('测试授权','Test authorization'),consent,tr('我已获准测试该服务器，确认可能占用带宽和流量。','I have permission to test this server and accept the bandwidth and data usage.'))]:[]);
   dom.content(hint,txt(descriptions[k]+(!k==='iperf3'?tr(' 请填写已获授权的测速服务器；默认 5201 端口、上行、10 Mbit/s，可在下方调整。',' Enter an authorized test server. Defaults are port 5201, transmit and 10 Mbit/s; adjust below.'):
    !pro&&k==='dig'?tr(' 默认查询 A 记录。',' The default record type is A.'):
    !pro?tr(' 自动识别 IPv6 地址，域名默认 IPv4。',' IPv6 literals are recognized automatically; hostnames default to IPv4.') : '')));
   sync();
  }
  choice.addEventListener('change',function(){consent.checked=false;redrawTool();});
  // A bandwidth authorization is specific to the displayed target and parameters.
  [target,port].forEach(function(n){n.addEventListener('input',function(){consent.checked=false;sync();});});
  [family,rate,direction].forEach(function(n){n.addEventListener('change',function(){consent.checked=false;sync();});});
  function runNow(){
   if(busy||!L.hasViewPermission()||!available()||!result.ok)return;
   var host=target.value.trim(),k=choice.value;
   if(!host||(k==='iperf3'&&!consent.checked)){dom.content(out,txt(tr('请填写明确的测试目标；吞吐测试还须勾选授权。','Enter an explicit test target; throughput testing also requires authorization.')));return;}
   busy=true;sync();dom.content(out,txt(tr('正在等待诊断结果…','Waiting for diagnostic results…')));
   // Hidden controls never affect basic-mode requests. Server-side ACL, validation,
   // bounded argv and timeout remain authoritative for both modes.
   var addressFamily=selectedFamily();
   var recordType=pro&&k==='dig'?rr.value:'A';
   var testPort=k==='iperf3'?String(port.value):'5201';
   var testRate=k==='iperf3'?rate.value:'10M';
   var testDirection=k==='iperf3'?direction.value:'up';
   return run(k,host,addressFamily,recordType,testPort,testRate,testDirection,k==='iperf3'&&consent.checked===true).then(function(r){
    if(!r.ok){dom.content(out,txt((r.error==='busy'?tr('已有诊断运行。','A diagnostic test is already running.'):
     r.error==='missing'?tr('所需程序未安装。','The required tool is not installed.'):
     tr('诊断未运行，请检查目标、地址族和参数。','The diagnostic did not run. Check the target, address family and parameters.'))+' ['+(r.error||'unknown')+']'));return;}
    dom.content(out,txt((r.code===124?tr('达到 10 秒上限，以下为已有输出。','Reached the 10-second limit; available output follows.'):
     tr('结束 · 退出码 ','Finished · exit code ')+r.code)+'\n\n'+(r.output||tr('无输出','No output'))+(r.truncated?tr('\n[输出已截断]','\n[Output truncated]'):'')));
   }).catch(function(){dom.content(out,txt(tr('请求失败或权限不足；请检查登录状态及本机服务。','Request failed or permission was denied; check login status and local services.')));}).finally(function(){if(k==='iperf3')consent.checked=false;busy=false;sync();});
  }
  btn.addEventListener('click',runNow);redrawTool();
  return E('div',{class:'pg-network-page pg-basic-network pg-diagnostics'},[net.styles(),
   pgPage.header(tr('连接诊断','Connection diagnostics'),tr('从光猫发起单目标诊断，检查连通性、DNS、网络路径和吞吐。','Run single-target tests from the router for connectivity, DNS, paths and throughput.')),
   pgPage.card(tr('诊断工具','Diagnostic tool'),null,[E('div',{class:'pg-basic-form'},[row(tr('工具','Tool'),choice),row(tr('测试目标','Target'),target)]),hint,extra,consentBox,reason,E('div',{class:'pg-toolbar-row'},btn)]),
   pgPage.card(tr('结果','Result'),tr('测试完成后在此显示原始诊断输出。','Raw diagnostic output appears here after the test.'),[out])
  ]);
 }
});
