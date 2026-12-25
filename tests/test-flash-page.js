// Exercise the generated page through the LuCI view entry points, without a router.
'use strict';
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const source = readFileSync(process.argv[2], 'utf8');

async function test(metadata, expected, readonly = false) {
	const rows = new Map();
	const buttons = new Map();
	let interval, saved, poll, proxyInput, savedProxy, notification;
	let failSave = false, modalClosed = false, proxyStatus, restoreInput;
	let restoreState = { phase: 'idle', pending: [], failed: [], restored: [], retryable: false };
	let flashCalls = [], retryCalls = 0, retryFail = false;
	function E(tag, attrs, children) {
		const element = { isConnected: true, textContent: typeof children === 'string' ? children : '', ...attrs };
		if (tag === 'td') element.content = children;
		if (tag === 'tr') rows.set(children[0].content, children[1].content);
		if (tag === 'button') buttons.set(children[0], element);
		if (tag === 'select') interval = element;
		if (tag === 'input' && attrs.type === 'text') proxyInput = element;
		if (tag === 'input' && attrs.type === 'checkbox') restoreInput = element;
		if (tag === 'p' && children === '') proxyStatus = element;
		return element;
	}
	const section = { option: () => ({ subsection: section }) };
	class JSONMap {
		section() { return section; }
		render() { return Promise.resolve({ appendChild(box) { assert.equal(box.id, 'ponwrt-update'); } }); }
	}
	let calls = 0;
	let phase = 'idle';
	let online = false;
	const fs = {
		stat: async () => ({}),
		trimmed: async () => '',
		read: async path => {
			if (path === '/etc/ponwrt-update.proxy') return savedProxy || '';
			if (path === '/etc/ponwrt-update.interval') return 'weekly\n';
			if (path === '/etc/ponwrt-update.state') return '';
			assert.equal(path, '/etc/ponwrt-version');
			if (metadata instanceof Error) throw metadata;
			return metadata;
		},
		write: async (path, value) => {
			if (path === '/etc/ponwrt-update.proxy') {
				if (failSave) throw new Error('Permission denied');
				savedProxy = value;
				return;
			}
			assert.equal(path, '/etc/ponwrt-update.interval');
			saved = value;
		},
		exec: async (cmd, args) => {
			if (args[0] === '--status') return { code: 0, stdout: JSON.stringify({phase, bytes: 1048576, total: 2097152, attempt: 2, max_attempts: 4, error: phase === 'failed' ? '连接超时（curl 28）' : ''}) };
			if (args[0] === '--restore-status') return { code: 0, stdout: JSON.stringify(restoreState) };
			if (args[0] === '--restore-retry') {
				retryCalls++;
				assert.deepEqual(args, ['--restore-retry']);
				if (retryFail) return { code: 1, stderr: 'secret-credential' };
				restoreState = { phase: 'running', pending: ['pkg'], failed: [], restored: [], retryable: false };
				return { code: 0 };
			}
			if (args[0] === '--flash') {
				flashCalls.push(args);
				return { code: 0 };
			}
			if (args[0] === '--download') { phase = 'downloading'; return { code: 0 }; }
			calls++;
			assert.equal(cmd, '/usr/bin/ponwrt-update-check');
			assert.deepEqual(args, ['--json']);
			if (!online) throw new Error('RPC timeout');
			return { code: 0, stdout: JSON.stringify({ latest: 'v2', update: 1 }) };
		}
	};
	const L = { hasViewPermission: () => !readonly, resolveDefault: p => p, bind: fn => fn };
	const ui = {
		showModal() { modalClosed = false; },
		hideModal() { modalClosed = true; },
		addNotification(title, body) { notification = body.textContent; }
	};
	const view = new Function('view', 'rpc', 'fs', 'form', 'L', 'E', '_', 'setTimeout', 'clearTimeout', 'ui', source)(
		{ extend: v => v }, { declare: () => () => {} }, fs, { JSONMap }, L, E, s => s, (fn, delay) => { poll = { fn, delay }; return 1; }, () => {}, ui);
	await view.render(await view.load());
	await new Promise(resolve => setImmediate(resolve));
	const value = key => rows.get(key).textContent;
	assert.equal(calls, 0);
	if (readonly) {
		phase = 'ready';
		restoreState = { phase: 'failed', pending: ['pkg'], failed: ['pkg'], restored: [], retryable: true };
		await poll.fn();
		assert.equal(buttons.get('刷写已下载固件').disabled, true);
		assert.equal(buttons.get('重试软件包恢复').disabled, true);
		await buttons.get('刷写已下载固件').click();
		await buttons.get('重试软件包恢复').click();
		assert.equal(flashCalls.length, 0);
		assert.equal(retryCalls, 0);
		return;
	}
	assert.equal(poll.delay, 10000); // Detect downloads started by cron while the page stays open.
	assert.equal(buttons.get('刷写已下载固件').disabled, true);
	await buttons.get('下载固件').click();
	assert.match(value('下载进度'), /50%/);
	assert.equal(buttons.get('刷写已下载固件').disabled, true);
	phase = 'retrying';
	await poll.fn();
	assert.match(value('下载进度'), /等待重试.*第 2\/4 次尝试/);
	assert.equal(buttons.get('下载固件').disabled, true);
	phase = 'failed';
	await poll.fn();
	assert.match(value('下载进度'), /curl 28/);
	assert.equal(buttons.get('下载固件').disabled, false);
	assert.equal(buttons.get('刷写已下载固件').disabled, true);
	phase = 'ready';
	await poll.fn();
	assert.equal(buttons.get('刷写已下载固件').disabled, false);
	await buttons.get('刷写已下载固件').click();
	assert.equal(restoreInput.checked, false);
	restoreInput.checked = true;
	await buttons.get('取消').click();
	await buttons.get('确认刷写').click(); // Stale modal callback must not submit.
	assert.deepEqual(flashCalls, []);
	await buttons.get('刷写已下载固件').click();
	assert.equal(restoreInput.checked, false);
	await buttons.get('确认刷写').click();
	assert.deepEqual(flashCalls, [['--flash']]);
	await poll.fn();
	await buttons.get('刷写已下载固件').click();
	assert.equal(restoreInput.checked, false);
	restoreInput.checked = true;
	await buttons.get('确认刷写').click();
	assert.deepEqual(flashCalls, [['--flash'], ['--flash', '--restore-packages']]);
	assert.equal(retryCalls, 0);
	assert.match(value('软件包恢复'), /未请求恢复/);
	restoreState = { phase: 'failed', pending: ['pkg'], failed: ['abc', 'http://user:secret@host'], restored: ['def'], retryable: true, message:'secret-credential', manual:['kmod-example','https://user:secret@host'] };
	await poll.fn();
	assert.match(value('软件包恢复'), /已恢复 1.*待恢复 1.*失败 2.*abc/);
	assert.match(value('软件包恢复'), /需手动处理.*kmod-example/);
	assert.doesNotMatch(value('软件包恢复'), /secret|http:\/\//);
	assert.equal(buttons.get('重试软件包恢复').disabled, false);
	retryFail = true;
	await buttons.get('重试软件包恢复').click();
	assert.equal(retryCalls, 1);
	assert.match(notification, /启动软件包恢复失败/);
	assert.doesNotMatch(notification, /secret/);
	assert.equal(buttons.get('重试软件包恢复').disabled, false);
	retryFail = false;
	const retry = buttons.get('重试软件包恢复').click();
	await buttons.get('重试软件包恢复').click();
	await retry;
	assert.equal(retryCalls, 2);
	assert.match(value('软件包恢复'), /正在恢复/);
	assert.equal(buttons.get('重试软件包恢复').disabled, true);
	restoreState = { phase: 'complete', pending: [], failed: [], restored: ['pkg'], retryable: false, manual: ['pinned-package', 'kmod-foo'] };
	await poll.fn();
	assert.match(value('软件包恢复'), /恢复完成.*已恢复 1/);
	assert.match(value('软件包恢复'), /需手动处理（不会自动改源或重试） 2：pinned-package、kmod-foo/);
	assert.equal(buttons.get('重试软件包恢复').disabled, true);
	assert.match(value('当前版本'), expected);
	const local = value('当前版本');
	assert.equal(value('状态'), '尚未检查');
	assert.equal(interval.value, 'weekly');
	interval.value = 'daily';
	await interval.change();
	assert.equal(saved, 'daily\n');
	await buttons.get('立即检查').click();
	assert.equal(calls, 1);
	assert.match(value('状态'), /RPC timeout/);
	assert.equal(value('当前版本'), local);
	assert.equal(buttons.get('立即检查').disabled, false);
	online = true;
	await buttons.get('立即检查').click();
	assert.equal(value('最新版本'), 'v2');
	assert.equal(value('状态'), '发现新版本');
	assert.equal(value('当前版本'), local);
	await buttons.get('设置代理').click();
	proxyInput.value = ' http://user:secret@10.0.0.5:7897 ';
	await buttons.get('保存').click();
	assert.equal(savedProxy, 'http://user:secret@10.0.0.5:7897\n');
	assert.equal(value('GitHub 代理'), 'http://10.0.0.5:7897');
	assert.equal(modalClosed, true);
	await buttons.get('设置代理').click();
	assert.equal(proxyInput.value, 'http://user:secret@10.0.0.5:7897');
	proxyInput.value = 'http://10.0.0.6:7897';
	failSave = true;
	await buttons.get('保存').click();
	assert.match(proxyStatus.textContent, /保存代理失败/);
	assert.equal(modalClosed, false);
	assert.equal(value('GitHub 代理'), 'http://10.0.0.5:7897');
	failSave = false;
	proxyInput.value = '';
	await buttons.get('保存').click();
	assert.equal(savedProxy, '\n');
	assert.equal(value('GitHub 代理'), '直连');
}
Promise.all([
	test('device=nokia_xg-040g-md-ubi\ntarget=an7581\nbuilt=20261031-184422\n', /^检查后显示版本信息$/),
	test('device=nokia_xg-040g-md-ubi\nbuilt=20261102-100000\ndisplay_version=6.18.55 / 2026-10-23 20:56:41\n', /^6\.18\.55 \/ 2026-10-23 20:56:41$/),
	test('device=only\n', /缺少 device 或 built/),
	test(new Error('Permission denied'), /Permission denied/),
	test('device=nokia_xg-040g-md-ubi\nbuilt=20261102-100000\n', /./, true)
]).catch(err => { console.error(err); process.exitCode = 1; });
