'use strict';
'require baseclass';
// Compatibility with the shared first-use banner loader. V4 exposes the guide
// only from Optical status in Basic mode; no Dashboard popup or redirect.
return baseclass.extend({start:function(){return Promise.resolve();}});
