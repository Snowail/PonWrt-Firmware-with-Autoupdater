'use strict';
'require view';
'require ponwrt.basic.gameblock-matrix as matrix';
'require ponwrt.basic.gameblock-legacy as legacy';
return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:()=>Promise.all([matrix.load(),legacy.load()]),
 render(data){return E('div',{},[matrix.render(data[0]),E('details',{class:'pg-guidance'},[
  E('summary',{},'高级手动规则（预览 / DAE 导出）'),legacy.render(data[1])
 ])]);}
});
