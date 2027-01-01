// SPDX-License-Identifier: Apache-2.0
'use strict';
'require baseclass';
'require fs';
'require ui';
// Same dialog and shared configuration contract as tools/ponwrt-proxy-dialog.js.
function ponwrtProxyText(en, zh, chinese) {
	return chinese || _('Save') === '保存' ? zh : _(en);
}

function ponwrtProxyRead() {
	return fs.read('/etc/ponwrt-update.proxy').then(function (text) {
		return text.trim();
	}).catch(function (err) {
		if (err.name === 'NotFoundError') return '';
		throw err;
	});
}

function ponwrtProxyValid(value) {
	if (!value) return true;
	if (new TextEncoder().encode(value).length > 1022 || /\\|\s|[\x00-\x1f\x7f]/.test(value) || !/^(?:https?|socks4a?|socks5h?):\/\//i.test(value)) return false;
	try {
		var url = new URL(value);
		return !!url.hostname && !!new URL(value.replace(/^[^:]+:/, 'http:')).hostname &&
			(url.pathname === '/' || url.pathname === '') && !url.search && !url.hash &&
			/^(?:https?|socks4a?|socks5h?):\/\/[^/?#]+\/?$/i.test(value);
	} catch (err) { return false; }
}

function ponwrtProxySummary(value, chinese) {
	if (!value) return ponwrtProxyText('Direct connection', '直连', chinese);
	if (!ponwrtProxyValid(value)) return ponwrtProxyText('Invalid proxy configuration', '代理配置无效', chinese);
	var url = new URL(value);
	return url.protocol + '//' + url.host;
}

function ponwrtProxyDialog(readonly, onSaved, chinese) {
	if (readonly || !L.hasViewPermission()) return Promise.resolve();
	var t = function (en, zh) { return ponwrtProxyText(en, zh, chinese); };
	var title = t('Set proxy', '设置代理');
	return ponwrtProxyRead().then(function (original) {
		var busy = false;
		var inp = E('input', {
			type: 'text', 'class': 'cbi-input-text',
			'style': 'width:100%', placeholder: 'http://192.0.2.10:7897',
			value: original, autocomplete: 'off', spellcheck: false
		});
		var status = E('p', {}, '');
		var cancel = E('button', { 'class': 'btn cbi-button-neutral', click: function () {
			if (!busy) ui.hideModal();
		} }, [ t('Cancel', '取消') ]);
		var save = E('button', { 'class': 'btn cbi-button-action important', click: function () {
			if (busy || !L.hasViewPermission()) return Promise.resolve();
			var value = inp.value.trim().replace(/^[A-Za-z0-9]+:/, function (scheme) { return scheme.toLowerCase(); });
			if (!ponwrtProxyValid(value)) {
				status.textContent = t('Enter an HTTP(S) or SOCKS proxy URL, or leave it empty.', '请输入有效的 HTTP(S) 或 SOCKS 代理地址，或留空。');
				return Promise.resolve();
			}
			busy = inp.disabled = cancel.disabled = save.disabled = true;
			status.textContent = '';
			return ponwrtProxyRead().then(function (current) {
				if (current !== original) {
					status.textContent = t('Proxy configuration changed elsewhere. Close and reopen this dialog before saving.', '其他页面已修改代理，请关闭并重新打开此对话框。');
					return;
				}
				if (value === original) {
					if (onSaved) onSaved(value);
					ui.hideModal();
					return;
				}
				return fs.write('/etc/ponwrt-update.proxy', value + '\n').then(function () {
					if (onSaved) onSaved(value);
					ui.hideModal();
				});
			}).catch(function () {
				status.textContent = t('Unable to save proxy configuration. Check permissions and try again.', '保存代理失败，请检查权限后重试。');
			}).finally(function () { busy = inp.disabled = cancel.disabled = save.disabled = false; });
		} }, [ t('Save', '保存') ]);
		ui.showModal(title, [
			E('p', {}, t('Shares the firmware update, software package and IPTV GitHub subscription proxy. Leave empty for direct access.', '固件更新、软件包下载和 IPTV GitHub 订阅共用此代理，留空表示直连。')),
			inp,
			status,
			E('div', { 'class': 'button-row' }, [ cancel, ' ', save ])
		]);
	}).catch(function () {
		ui.addNotification(null, E('p', {}, t('Unable to read proxy configuration. Check permissions and try again.', '读取代理失败，请检查权限后重试。')), 'error');
	});
}

return baseclass.extend({open: ponwrtProxyDialog});
