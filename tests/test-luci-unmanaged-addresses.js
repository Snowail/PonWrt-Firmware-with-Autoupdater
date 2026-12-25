'use strict';
// Run the unmodified public poll_status entry point in the assembled LuCI view.
// Only LuCI's runtime, Device/Protocol APIs and the small DOM surface are fixtures.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const src = fs.readFileSync(process.argv[2], 'utf8');
const none = () => null, yes = () => true, no = () => false, empty = () => [];
const E = () => ({});
const ui = { changes: { changes: {}, displayChanges: none } };
const stat = { hasAttribute: no }, box = { previousElementSibling: { style: {} } };
const modal = {};
const btn = { classList: { contains: no } };
const row = { querySelector: s => s.includes('_ifacestat') ? stat : s.includes('_ifacebox') ? box : btn };
const L = {
	hasViewPermission: yes, isObject: v => !!v && typeof v === 'object',
	resource: v => v, bind: (f, t) => f.bind(t),
	itemlist: (node, values) => Object.assign(node, { values })
};
const maskBits = new Map([['255.255.255.0', 24], ['255.255.255.252', 30],
	['ffff:ffff:ffff:ffff::', 64], ['ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff', 128]]);
const network = { flushCache: none, maskToPrefix(mask, v6) {
	assert.equal(typeof mask, 'string'); assert.equal(mask.includes(':'), v6);
	return maskBits.get(mask) ?? null;
}};
const ctx = vm.createContext({ L, E, ui, network, uci: { get: yes }, _: s => s,
	dom: { content: (node, contents) => { node.contents = contents; } },
	rpc: { declare: () => () => { throw Error('unexpected out-of-band RPC'); } },
	view: { extend: x => x }, firewall: { getZoneByNetwork: async () => null },
	document: { querySelector: () => modal, querySelectorAll: empty }
});
vm.runInContext("String.prototype.format = function(...args){ let n=0; return this.replace(/%[ds]/g, () => args[n++]); };", ctx);
const view = vm.runInContext('(function(){' + src + '\n})()', ctx);
const dev4 = ['10.147.4.2/255.255.255.0', '192.0.2.1/30', '10.147.4.2/24'];
const dev6 = ['fe80::4/64', 'FE9A::4/64', 'fea0::1/64', 'fEBF::1/64',
	'fd89::4/ffff:ffff:ffff:ffff::', '2001:db8::2/128'];
const dual = [['10.147.4.2/24', '192.0.2.1/30'], ['fd89::4/64', '2001:db8::2/128']];
function addresses(node) {
	const items = Array.from(node.values); const values = label => {
		const out = [];
		for (let i = 0; i < items.length; i += 2)
			if (items[i] === label && items[i+1] != null) out.push(items[i+1]);
		return out;
	};
	return [values('IPv4'), values('IPv6')];
}
async function check(name, o, expected, modalExpected = expected) {
	const ip4 = o.ip4 ?? [], ip6 = o.ip6 ?? []; let reads = 0;
	const dev = { getIPAddrs: () => { reads++; return o.dev4 ?? dev4; },
		getIP6Addrs: () => { reads++; return o.dev6 ?? dev6; }, getMAC: none, getCarrier: yes,
		getShortName: () => 'ztabc123', getName: () => 'ztabc123', getPorts: empty,
		getType: () => 'ethernet', getTypeI18n: () => 'Ethernet', isUp: yes,
		getRXBytes: none, getRXPackets: none, getTXBytes: none, getTXPackets: none };
	const ifc = { isDynamic: no, isAlias: no, isPending: no, get: none, getName: () => 'my_zerotier',
		getI18n: () => 'Unmanaged', getProtocol: () => o.proto ?? 'none',
		getIPAddrs: () => ip4, getIP6Addrs: () => ip6, getErrors: empty,
		getL3Device: () => o.l3 ? dev : null, getDevice: () => o.missing || o.l3 ? null : dev,
		isUp: no };
	ui.changes.changes = o.pending ? { network: [['set', 'my_zerotier']] } : {};
	await view.poll_status({ querySelector: () => row }, [ifc]);
	assert.deepEqual(addresses(stat), expected, name + ': list');
	assert.deepEqual(addresses(modal.contents[1]), modalExpected, name + ': open detail');
	const wanted = !o.missing && (!o.proto || o.proto === 'none') && !ip4.length && !ip6.length;
	assert.equal(reads, wanted ? (o.pending ? 2 : 4) : 0, name + ': lookup only when appropriate');
	console.log('PASS', name);
}
(async () => {
	await check('none/configured UCI device, both families, link-local /10, CIDR and duplicate', {}, dual);
	await check('current L3 device, no configured device', { l3: true }, dual);
	await check('absent device', { missing: true }, [[], []]);
	await check('existing device without addresses', { dev4: [], dev6: [] }, [[], []]);
	await check('link-local only', { dev4: [], dev6: ['fe80::1/64', 'FEBF:ffff::3/64'] }, [[], []]);
	await check('device IPv6 only', { dev4: [] }, [[], dual[1]]);
	await check('device IPv4 only', { dev6: [] }, [dual[0], []]);
	await check('existing netifd IPv4 suppresses both fallbacks', {ip4:['10.0.0.1/8']}, [['10.0.0.1/8'], []]);
	await check('existing netifd IPv6 (even link-local) preserved', {ip6:['fe80::9/64']}, [[], ['fe80::9/64']]);
	await check('static with no lease or addresses', {proto:'static'}, [[], []]);
	await check('normal dual-stack DHCP is unchanged', {proto:'dhcp', ip4:['192.0.2.6/24'], ip6:['fdab::4/80']},
		[['192.0.2.6/24'], ['fdab::4/80']]);
	await check('pending UCI edits retain original overview suppression', {pending:true}, [[],[]], dual);
})().catch(err => { console.error(err); process.exitCode = 1; });
