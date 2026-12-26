'use strict';
'require baseclass';
'require rpc';
'require ui';
var intro = rpc.declare({ object: 'ponwrt.setup', method: 'intro', expect: { '': {} } });
return baseclass.extend({
    start: function() {
        // Passive, closable invitation on the actual native overview only.
        // No redirect or status probe on other configuration pages.
        var path = L.env && L.env.dispatchpath;
        if (!Array.isArray(path) || path.join('/') !== 'admin/status/overview')
            return Promise.resolve();
        return intro().then(function(result) {
            if (result.state !== 'pending') return;
            ui.addNotification('首次配置 / First setup', E('p', {}, [
                document.createTextNode('新设备？先核对光猫校准备份、注册及上网设置。New device? Check your optical calibration backup and connection settings. '),
                E('a', { href: L.url('admin', 'pon', 'setup') }, '打开向导 / Open guide')
            ]), 'info');
        }).catch(function() {});
    }
});
