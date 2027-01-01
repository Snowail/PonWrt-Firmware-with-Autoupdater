// SPDX-License-Identifier: Apache-2.0
'use strict';
'require view';
'require ponwrt.iptv-channels as channels';
return view.extend({handleSave:null,handleSaveApply:null,handleReset:null,load:channels.load,render:channels.render});
