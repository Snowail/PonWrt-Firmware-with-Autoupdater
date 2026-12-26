// SPDX-License-Identifier: Apache-2.0
// Based on pbs05/openwrt-pon-userspace luci-app-iptv (0.1.0-r1),
// pinned cce9d756742487b378749c606b30e13ee9b0f093. Adapted for PonWrt.
'use strict';
'require view';
'require rpc';
'require ui';

var statusRPC = rpc.declare({ object: 'ponwrt.iptv', method: 'status', expect: { '': {} } });
var previewRPC = rpc.declare({ object: 'ponwrt.iptv', method: 'preview', params: ['request'], expect: { '': {} } });
var applyRPC = rpc.declare({ object: 'ponwrt.iptv', method: 'apply', params: ['token'], expect: { '': {} } });
var confirmRPC = rpc.declare({ object: 'ponwrt.iptv', method: 'confirm', params: ['token'], expect: { '': {} } });
var rollbackRPC = rpc.declare({ object: 'ponwrt.iptv', method: 'rollback', params: ['token'], expect: { '': {} } });

function ip4(s) {
	var a = String(s).split('.');
	return a.length === 4 && a.every(function(p) { return /^(0|[1-9][0-9]{0,2})$/.test(p) && +p <= 255; }) ? a.map(Number) : null;
}

function numeric(s, lo, hi) {
	return /^(0|[1-9][0-9]*)$/.test(s) && +s >= lo && +s <= hi;
}

function channelURL(input, addr, port) {
	// No embedded credentials, path, query, IPv6, controls, playlist or shell text.
	var m = /^(udp|rtp):\/\/@?([0-9.]+):([0-9]+)$/.exec(input || '');
	var group = m && ip4(m[2]), lan = ip4(addr);
	if (!m || m[0] !== input || !group || group[0] < 224 || group[0] > 239 ||
	    !lan || lan[0] === 0 || lan[0] === 127 || lan[0] >= 224 ||
	    !numeric(m[3], 1, 65535) || !numeric(String(port), 1, 65535))
		throw new Error(_('Enter a single valid IPv4 multicast UDP/RTP URL and a LAN address with valid ports.'));
	return 'http://' + addr + ':' + port + '/' + m[1] + '/' + m[2] + ':' + m[3];
}

function values(row) { return Array.isArray(row) ? row : []; }
function nameList(rows) { return values(rows).map(function(r) { return typeof r === 'string' ? r : r.name; }).filter(Boolean); }
function addrList(rows, iface) {
	var row = values(rows).filter(function(i) { return i.name === iface; })[0];
	return row ? values(row.ipv4).map(function(x) { return typeof x === 'string' ? x.split('/')[0] : x.address; }).filter(ip4) : [];
}
function text(x) { return (typeof x === 'string') ? x : JSON.stringify(x); }
function note(msg) { ui.addNotification(null, E('p', {}, [msg]), 'error'); }

function input(id, kind, val, placeholder) {
	var n = E('input', { 'id': 'iptv-' + id, 'class': 'cbi-input-text', 'type': kind || 'text', 'placeholder': placeholder || '' });
	n.value = val == null ? '' : String(val);
	return n;
}
function select(id, choices, current) {
	var s = E('select', { 'id': 'iptv-' + id, 'class': 'cbi-input-select' });
	s.appendChild(E('option', { 'value': '' }, [_('Select…')]));
	choices.forEach(function(x) {
		var value = typeof x === 'object' ? x.value : x;
		var label = typeof x === 'object' ? x.label : x;
		s.appendChild(E('option', { 'value': value }, [label]));
	});
	if (current && !choices.some(function(x) { return (typeof x === 'object' ? x.value : x) === current; }))
		s.appendChild(E('option', { 'value': current, 'disabled': 'disabled' }, [current + ' (' + _('not currently available') + ')']));
	s.value = current || '';
	return s;
}
function field(label, element, help) {
	return E('div', { 'class': 'cbi-value' }, [
		E('label', { 'class': 'cbi-value-title', 'for': element.id }, [_(label)]),
		E('div', { 'class': 'cbi-value-field' }, [element, help ? E('div', { 'class': 'cbi-value-description' }, [_(help)]) : ''])
	]);
}
function button(label, klass, fn) {
	var b = E('button', { 'type': 'button', 'class': 'btn cbi-button ' + (klass || '') }, [_(label)]);
	b.addEventListener('click', fn);
	return b;
}
function serviceState(val) {
	if (typeof val === 'boolean') return val ? _('Running') : _('Stopped');
	if (val && typeof val.running === 'boolean') return val.running ? _('Running') : _('Stopped');
	return val == null ? _('Unknown') : text(val);
}
function renderView(st) {
	st = st || {};
	var state = st.state || {}, choices = [
		{ value: 'off', label: _('Off') },
		{ value: 'bridge', label: _('Set-top box (dedicated VLAN bridge)') },
		{ value: 'direct', label: _('LAN direct multicast (IGMP proxy)') },
		{ value: 'http', label: _('Phone / TV app (UDP to HTTP)') }
	];
	var root = E('div', { 'class': 'cbi-map' }, [
		E('h2', {}, [_('IPTV')]),
		E('p', {}, [E('a', { 'href': L.url('admin/network/iptv-player') }, ['打开 IPTV 直播播放器（独立页面）'])]),
		E('p', {}, ['高级 HTTP 转播标签为 udpxy 原生手动设置；请不要与 IPTV 统一管理同时使用。']),
		E('div', { 'class': 'cbi-map-descr' }, [_('Choose one IPTV mode. No operator VLAN or authentication is assumed. Preview all changes before applying. Unconfirmed changes are rolled back automatically.')])
	]);
	var errorBox = E('div', { 'class': 'alert-message warning' });
	errorBox.hidden = !st.error && !values(st.errors).length;
	errorBox.textContent = [st.error].concat(values(st.errors)).filter(Boolean).map(text).join('；');
	root.appendChild(errorBox);
	var summary = E('div', { 'class': 'cbi-section' }, [
		E('h3', {}, [_('Current status')]),
		E('p', {}, [_('Configured mode') + ': ' + (choices.filter(function(x) { return x.value === state.mode; })[0] || {label: _('Unknown')}).label]),
		E('p', {}, ['igmpproxy: ' + serviceState((st.services || {}).igmpproxy) + ' · udpxy: ' + serviceState((st.services || {}).udpxy)])
	]);
	root.appendChild(summary);

	var control = {};
	var mode = control.mode = select('mode', choices, state.mode || 'off');
	var devices = nameList(st.devices), interfaces = nameList(st.interfaces);
	var lan = values(st.devices).filter(function(d) { return typeof d === 'object' && d.lan === true; });
	// A backend-provided explicit eligible list takes precedence. No guessed LAN ports.
	control.port = select('bridge-port', nameList(lan), state.mode === 'bridge' ? state.port : '');
	control.uplink = select('uplink', devices, state.uplink);
	control.service_vlan = input('service-vlan', 'text', state.service_vlan);
	control.multicast_vlan = input('multicast-vlan', 'text', state.multicast_vlan);
	control.igmp_vlan = input('igmp-vlan', 'text', state.igmp_vlan);
	control.upstream = select('upstream', interfaces, state.upstream);
	control.downstream = select('downstream', interfaces, state.downstream);
	control.sources = E('textarea', { 'id': 'iptv-sources', 'rows': '3', 'class': 'cbi-input-text' });
	control.sources.value = values(state.sources).join('\n');
	control.listen_addr = select('listen-addr', addrList(st.interfaces, control.downstream.value), state.listen_addr);
	control.http_port = input('http-port', 'text', state.mode === 'http' ? state.port : '', '4022');

	var bridge = E('div', {}, [
		E('div', { 'class': 'alert-message warning' }, [_('The selected physical port will be removed from br-lan. Do not use the port through which you manage this router. Disconnect the set-top box until changes are confirmed.')]),
		field('Dedicated set-top box port', control.port, 'Only an eligible LAN port may be selected.'),
		field('Operator uplink device', control.uplink, 'Select the actual existing uplink.'),
		field('Service VLAN', control.service_vlan, 'Required: 1–4094.'),
		field('Multicast VLAN', control.multicast_vlan, 'Optional; leave empty if shared with the service VLAN.'),
		field('IGMP upstream VLAN', control.igmp_vlan, 'Optional; leave empty to use the multicast or service VLAN.')
	]);
	var routed = E('div', {}, [
		field('IPTV upstream interface', control.upstream, 'Select an existing IPTV interface, not the ordinary Internet WAN.'),
		field('LAN downstream interface', control.downstream, 'Select the existing LAN interface used for viewing.')
	]);
	var direct = E('div', {}, [field('Operator source networks (IPv4 CIDR)', control.sources, 'One CIDR per line. Use only the known operator source networks, not 0.0.0.0/0.')]);
	var urlInput = input('channel-url', 'text', '', 'udp://@239.1.2.3:1234');
	var urlOut = input('channel-http', 'text', ''); urlOut.readOnly = true;
	var http = E('div', {}, [
		field('Listen on LAN IPv4 address', control.listen_addr, 'Only an address assigned to the selected downstream interface.'),
		field('HTTP port', control.http_port, 'Choose a free TCP port.'),
		E('h4', {}, [_('Convert a channel URL')]),
		field('Multicast channel URL', urlInput, 'A single udp:// or rtp:// IPv4 multicast URL, not a playlist.'),
		field('HTTP URL', urlOut),
		button('Generate URL', '', function() {
			try { urlOut.value = channelURL(urlInput.value, control.listen_addr.value, control.http_port.value); }
			catch (e) { urlOut.value = ''; note(e.message); }
		}), ' ',
		button('Copy URL', '', function() {
			if (!urlOut.value) return note(_('Generate a URL first.'));
			if (navigator.clipboard && navigator.clipboard.writeText)
				navigator.clipboard.writeText(urlOut.value).catch(function() { urlOut.select(); note(_('Copy the selected URL manually.')); });
			else { urlOut.select(); note(_('Copy the selected URL manually.')); }
		})
	]);
	var form = E('div', { 'class': 'cbi-section' }, [
		E('h3', {}, [_('IPTV mode')]), field('Mode', mode),
		bridge, routed, direct, http
	]);
	root.appendChild(form);
	function sync() {
		bridge.hidden = mode.value !== 'bridge';
		routed.hidden = mode.value !== 'direct' && mode.value !== 'http';
		direct.hidden = mode.value !== 'direct'; http.hidden = mode.value !== 'http';
	}
	mode.addEventListener('change', sync); sync();
	control.downstream.addEventListener('change', function() {
		var a = addrList(st.interfaces, control.downstream.value);
		control.listen_addr.replaceChildren(E('option', {value: ''}, [_('Select…')]));
		a.forEach(function(x) { control.listen_addr.appendChild(E('option', {value: x}, [x])); });
		urlOut.value = '';
	});
	[control.listen_addr, control.http_port, urlInput].forEach(function(el) { el.addEventListener('input', function() { urlOut.value = ''; }); });

	function request() {
		var m = mode.value, obj = { mode: m };
		if (m === 'bridge') {
			if (!control.port.value || !control.uplink.value) throw new Error(_('Select the dedicated port and uplink.'));
			if (!numeric(control.service_vlan.value, 1, 4094) ||
			    [control.multicast_vlan.value, control.igmp_vlan.value].some(function(v) { return v && !numeric(v, 1, 4094); }))
				throw new Error(_('VLAN IDs must be integers from 1 to 4094.'));
			if (control.multicast_vlan.value === control.service_vlan.value) throw new Error(_('Leave the multicast VLAN empty when shared with the service VLAN.'));
			['port', 'uplink', 'service_vlan', 'multicast_vlan', 'igmp_vlan'].forEach(function(k) { obj[k] = control[k].value; });
		} else if (m === 'direct' || m === 'http') {
			obj.upstream = control.upstream.value; obj.downstream = control.downstream.value;
			if (!obj.upstream || !obj.downstream || obj.upstream === obj.downstream) throw new Error(_('Select different upstream and downstream interfaces.'));
			if (m === 'direct') {
				obj.sources = control.sources.value.split(/\r?\n/).map(function(x) { return x.trim(); }).filter(Boolean);
				if (!obj.sources.length || obj.sources.some(function(v) {
					var a = v.split('/'); return a.length !== 2 || !ip4(a[0]) || !numeric(a[1], 1, 32);
				})) throw new Error(_('Enter valid IPv4 source networks, one CIDR per line.'));
			} else {
				obj.listen_addr = control.listen_addr.value; obj.port = control.http_port.value;
				if (addrList(st.interfaces, obj.downstream).indexOf(obj.listen_addr) < 0 || !numeric(obj.port, 1, 65535))
					throw new Error(_('Select a valid LAN listen address and TCP port.'));
			}
		} else if (m !== 'off') {
			throw new Error(_('Choose an IPTV mode.'));
		}
		return obj;
	}

	function refresh() {
		return statusRPC().then(function(s) {
			if (root.parentNode) root.parentNode.replaceChild(renderView(s), root);
		}).catch(function(e) { note(_('Status unavailable: ') + e.message); });
	}
	var pendingBox = E('div', { 'class': 'cbi-section' }); root.appendChild(pendingBox);
	var previewBtn = button('Preview changes', 'cbi-button-action', function() {
		var req;
		try { req = request(); } catch (e) { return note(e.message); }
		previewBtn.disabled = true;
		previewRPC(JSON.stringify(req)).then(function(p) {
			if (!p || !p.ok || !p.token) throw new Error(values(p && p.errors).map(text).join('；') || _('Preview failed.'));
			var list = E('ul', {}, values(p.changes).map(function(c) { return E('li', {}, [text(c)]); }));
			ui.showModal(_('Review IPTV changes'), [
				E('p', {}, [_('Only the listed changes will be applied. If your connection is interrupted, wait for automatic rollback. Confirm the new configuration only after checking connectivity.')]),
				list, E('div', { 'class': 'right' }, [
					button('Cancel', '', function() { ui.hideModal(); }), ' ',
					button('Apply and start rollback timer', 'cbi-button-action', function(ev) {
						ev.currentTarget.disabled = true;
						applyRPC(p.token).then(function(a) {
							if (!a || !a.ok) throw new Error(a && a.message || _('Apply failed.'));
							ui.hideModal();
							var pending = {token: a.token || p.token, rollback_seconds: a.rollback_seconds, expires: a.expires};
							showPending(pending);
							return refresh();
						}).catch(function(e) { ui.hideModal(); note(_('Apply result unavailable: ') + e.message + ' ' + _('Check status or wait for automatic rollback.')); showPending({token:p.token}); });
					})
				])
			]);
		}).catch(function(e) { note(e.message); }).finally(function() { previewBtn.disabled = false; });
	});
	form.appendChild(previewBtn);
	form.appendChild(E('p', {}, [_('Apply requires a successful preview and explicit confirmation. Existing configurations not owned by this page are never silently replaced.')]));
	function showPending(p) {
		if (!p) return;
		var token = p.token || p.id, end = Number(p.expires || p.deadline) || 0;
		if (end && end < 100000000000) end *= 1000;
		if (!end && p.rollback_seconds) end = Date.now() + Number(p.rollback_seconds) * 1000;
		form.hidden = true; pendingBox.replaceChildren();
		var countdown = E('span');
		pendingBox.appendChild(E('div', { 'class': 'alert-message warning' }, [
			E('p', {}, [_('Changes are pending. Check network access, then keep or roll back the settings.')]), countdown
		]));
		function finish(fn, b) {
			if (!token) return note(_('Pending transaction identifier unavailable. Refresh status.'));
			b.disabled = true;
			fn(token).then(function(r) { if (!r || !r.ok) throw new Error(r && r.message || _('Operation failed.')); return refresh(); })
				.catch(function(e) { note(e.message); b.disabled = false; });
		}
		pendingBox.appendChild(button('Keep changes', 'cbi-button-positive', function(e) { finish(confirmRPC, e.currentTarget); }));
		pendingBox.appendChild(E('span', {}, [' ']));
		pendingBox.appendChild(button('Roll back now', 'cbi-button-negative', function(e) { finish(rollbackRPC, e.currentTarget); }));
		pendingBox.appendChild(E('span', {}, [' ']));
		pendingBox.appendChild(button('Refresh status', '', refresh));
		function tick() {
			countdown.textContent = end ? _('Seconds remaining (approximate): ') + Math.max(0, Math.ceil((end-Date.now())/1000)) : _('Automatic rollback is managed by the router.');
		}
		tick();
		var timer = setInterval(function() {
			if (!countdown.isConnected || (end && Date.now() >= end)) { clearInterval(timer); if (countdown.isConnected) { tick(); refresh(); } }
			else tick();
		}, 1000);
	}
	if (st.pending) showPending(st.pending);
	return root;
}

return view.extend({
	load: function() { return statusRPC(); },
	render: renderView,
	handleSave: null,
	handleSaveApply: null,
	handleReset: null
});
