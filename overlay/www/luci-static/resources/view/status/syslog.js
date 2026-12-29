'use strict';
'require view';
'require ponwrt.logs as logs';
return view.extend({load:()=>logs.load(false),render:d=>logs.render(false,d),handleSave:null,handleSaveApply:null,handleReset:null});
