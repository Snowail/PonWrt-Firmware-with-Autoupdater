// SPDX-License-Identifier: Apache-2.0
// Exact production helper + engine branch, independent of synthetic network.
'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const dir=process.argv[2]||path.resolve(__dirname,'../root/usr/share/ponwrt-tv/www');
const Hls=require(path.resolve(dir,'vendor/hls.js'));
const s=fs.readFileSync(path.resolve(dir,'app.js'),'utf8');
const fn=s.slice(s.indexOf('function ottResourceDenied('),s.indexOf('function showOttDenial('));
const row={id:'ott-0123456789abcdef01234567',kind:'ott-hls'};
const ctx={window:{Hls},URL,location:{href:'https://tv.router.lan:8443/'},api:'./cgi-bin/tv-api',seq:17,active:row};
const classify=vm.runInNewContext(fn+';ottResourceDenied',ctx);
const url='https://tv.router.lan:8443/cgi-bin/tv-api/ott-resource?key='+'a'.repeat(64)+'&n=1';
assert.strictEqual(classify(17,row,url,url,403),true);
for(const [name,args] of [
 ['old session',[16,row,url,url,403]],
 ['other active row',[17,{id:'different',kind:'ott-hls'},url,url,403]],
 ['different kind',[17,{id:row.id,kind:'hls'},url,url,403]],
 ['wrong origin',[17,row,url.replace('tv.router.lan','external.example'),url.replace('tv.router.lan','external.example'),403]],
 ['wrong path',[17,row,url.replace('/ott-resource','/unowned'),url.replace('/ott-resource','/unowned'),403]],
 ['extra query',[17,row,url+'&extra=1',url+'&extra=1',403]],
 ['invalid opaque token',[17,row,url.replace('aaa','xyz'),url.replace('aaa','xyz'),403]],
 ['out of range',[17,row,url.replace('n=1','n=121'),url.replace('n=1','n=121'),403]],
 ['wrong HTTP status',[17,row,url,url,500]],
 ['timeout',[17,row,url,'',0]],
 ['response URL mismatch',[17,row,url,url.replace('n=1','n=2'),403]],
 ['insecure origin',[17,row,url.replace('https:','http:'),url.replace('https:','http:'),403]],
 ['hash',[17,row,url+'#x',url+'#x',403]],
])assert.strictEqual(classify(...args),false,name);
const diagnosticSource=s.slice(s.indexOf('const OTT_REASONS='),s.indexOf('function showOttDiagnostic('));
const diagnostic=vm.runInNewContext(fn+diagnosticSource+';ottDiagnostic',ctx);
const master='https://tv.router.lan:8443/cgi-bin/tv-api/ott-manifest?id='+row.id;
assert(diagnostic(17,row,master,master,403,'network_policy').includes('公网 IPv4'));
assert(diagnostic(17,row,url,url,403,'manifest_scope'));
assert(diagnostic(17,row,url,url,403,'segment_size').includes('32 MiB'));
for(const args of [[16,row,master,master,403,'network_policy'],[17,row,master,master,500,'network_policy'],[17,row,master,master,403,'unknown'],[17,row,master,master+'x',403,'network_policy'],[17,row,master.replace(row.id,'ott-'+'f'.repeat(24)),master.replace(row.id,'ott-'+'f'.repeat(24)),403,'network_policy'],[17,row,url+'#x',url+'#x',403,'manifest_scope']])assert.strictEqual(diagnostic(...args),null);
ctx.active=null;
assert.strictEqual(classify(17,row,url,url,403),false,'missing active');
const expr=s.match(/else if\((video\.canPlayType\('application\/vnd\.apple\.mpegurl'\).*?)\)\{/)[1];
for(const [kind,native,mse,expected] of [
 ['ott-hls','maybe',true,false],['ott-hls','maybe',false,true],['ott-hls','',true,false],
 ['hls','maybe',true,true],['hls','',true,false],
])assert.strictEqual(Boolean(vm.runInNewContext(expr,{row:{kind},video:{canPlayType:()=>native},window:{Hls:{isSupported:()=>mse}}})),expected,[kind,native,mse]);
console.log('PASS exact OTT 403 active-session/URL/status guard; old session, wrong source, HTTP500, timeout and malformed resource excluded; OTT MSE priority/native fallback, ordinary HTTPS native-first');
