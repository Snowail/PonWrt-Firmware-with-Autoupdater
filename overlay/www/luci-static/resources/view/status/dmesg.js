'use strict';
'require view';
'require ponwrt.logs as logs';
return view.extend({load:()=>logs.load(true),render:d=>logs.render(true,d),handleSave:null,handleSaveApply:null,handleReset:null});
