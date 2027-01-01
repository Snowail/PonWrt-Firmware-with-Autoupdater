'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
const base=__dirname+'/../overlay/www/luci-static/resources/';
const wizard=fs.readFileSync(base+'view/system/ponwrt-setup.js','utf8');
const notice=fs.readFileSync(base+'ponwrt/setup-notice.js','utf8');
// Quick CI contract test. Complete actual DOM and shared calibration/WAN RPC
// workflow has independent Chromium tests and ARM64 fixture regression.
assert.match(wizard,/require ponwrt\.calibration-panel as calibrationPanel/);
assert.match(wizard,/require ponwrt\.basic\.access as wan/);
assert.match(wizard,/calibrationPanel\.render\(info,\{wizard:true,onBusy:setBusy/);
assert.match(wizard,/wan\.render\(null,\{wizard:true,onBusy:setBusy/);
assert.match(wizard,/if\(calOutcome==='uncertain'\|\|current===2&&!opticalReady\)return false/);
assert.match(wizard,/registration\.render\(null,\{onReady/);
assert.match(wizard,/!verified\|\|calOutcome==='uncertain'/);
assert.match(wizard,/wanOutcome==='kept'\|\|wanOutcome==='no-change'/);
assert.doesNotMatch(wizard,/href:.*admin.*pon.*calibration/);
const noop=new Function('baseclass',notice)({extend:x=>x});
Promise.resolve(noop.start()).then(()=>console.log('PASS V4 embedded guard contracts and no legacy Dashboard invitation')).catch(e=>{console.error(e);process.exitCode=1;});
