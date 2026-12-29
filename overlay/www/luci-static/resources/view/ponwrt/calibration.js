'use strict';
'require view';
'require ponwrt.calibration-panel as calibrationPanel';

return view.extend({
 handleSave:null,handleSaveApply:null,handleReset:null,
 load:function(){return calibrationPanel.load();},
 render:function(info){return calibrationPanel.render(info);}
});
