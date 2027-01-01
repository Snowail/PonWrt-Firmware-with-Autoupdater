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
	let flashCalls = [], retryCalls = 0, retryFail = false, modalTitle, reconnectCalls = 0, flashDispatchFail = false, statusOffline = false;
	const digest = 'a'.repeat(64), expectedImage = 'v2:'+digest;
	const disabledUboot = { verify:false, backup:false, download:false, flash:false };
	let ubootData = {schema:1, board:'nokia,xg-040g-md-ubi', soc:'AN7581', layout:'NAND/UBI', current_version:'unknown',
		supported:true, asset_status:'unavailable', capabilities:disabledUboot,
		diagnostic_codes:['layout_unverified','bootloader_unattested','no_trusted_assets','write_disabled']};
	let ubootCalls = 0, ubootError = false, ubootDeferred, sections = [];
	let ubootCheckCalls = 0, ubootInstallCalls = 0;
	let ubootBackupCalls = 0, ubootBackupError = false, ubootBackupDeferred;
	let ubootBackupResult = {backup:true,private_path:'/tmp/ponwrt-uboot-backup.ABC123',files:3,flash:false};

	function E(tag, attrs, children) {
		const element = { isConnected: true, textContent: typeof children === 'string' ? children : '', ...attrs };
		if (tag === 'td') element.content = children;
		if (tag === 'tr') rows.set(children[0].content, children[1].content);
		if (tag === 'button') buttons.set(children[0], element);
		if (tag === 'select') interval = element;
		if (tag === 'input' && attrs.type === 'text') proxyInput = element;
		if (tag === 'input' && attrs.type === 'checkbox') {
            // Mirror actual HTML boolean attribute semantics used by LuCI E().
            element.checked = attrs.checked != null;
            restoreInput = element;
        }
		if (tag === 'p' && children === '') proxyStatus = element;
		return element;
	}
	const section = { option: () => ({ subsection: section }) };
	class JSONMap {
		section() { return section; }
		render() { return Promise.resolve({ appendChild(box) { sections.push(box.id); } }); }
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
			if (cmd === '/usr/sbin/ponwrt-uboot') {
                if (args[0] === '--check') {
                    ubootCheckCalls++; assert.deepEqual(args,['--check']);
                    return {code:0,stdout:JSON.stringify({state:'ready',current:'1.2.0',version:'1.10.0',size:4096,sha256:'a'.repeat(64),board:'nokia,xg-040g-md-ubi'})};
                }
                if (args[0] === '--install') {
                    ubootInstallCalls++; assert.deepEqual(args,['--install','1.10.0:'+'a'.repeat(64)]);
                    return {code:0,stdout:JSON.stringify({state:'rebooting',version:'1.10.0'})};
                }
				if (args[0] === '--backup') {
					assert.deepEqual(args,['--backup']);
					ubootBackupCalls++;
					if (ubootBackupDeferred) await ubootBackupDeferred;
					if (ubootBackupError) return {code:1,stderr:'password-secret'};
					return {code:0,stdout:JSON.stringify(ubootBackupResult)};
				}
				assert.deepEqual(args, ['--status']);
				ubootCalls++;
				if (ubootDeferred) await ubootDeferred;
				if (ubootError) throw new Error('secret-credentials');
				return { code: 0, stdout: typeof ubootData === 'string' ? ubootData : JSON.stringify(ubootData) };
			}
			if (args[0] === '--status' && statusOffline) throw new Error('RPC disconnected');
			if (args[0] === '--status') return { code: 0, stdout: JSON.stringify({phase, version:"v2", sha256:digest, bytes: 1048576, total: 2097152, attempt: 2, max_attempts: 4, error: phase === 'failed' ? '连接超时（curl 28）' : ''}) };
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
				if (flashDispatchFail) return { code: 1, stderr: '模拟调度失败' };
				phase = 'flashing'; return { code: 0 };
			}
			if (args[0] === '--download') { phase = 'downloading'; return { code: 0 }; }
			calls++;
			assert.equal(cmd, '/usr/bin/ponwrt-update-check');
			assert.deepEqual(args, ['--json']);
			if (!online) throw new Error('RPC timeout');
			return { code: 0, stdout: JSON.stringify({ latest: 'v2', update: 1 }) };
		}
	};
	const L = { hasViewPermission: () => !readonly, resolveDefault: p => p, bind: fn => fn, require: async()=>({read:async()=>null,show:()=>{}}) };
	const ui = {
		showModal(title) { modalTitle=title; modalClosed = false; },
		awaitReconnect() { reconnectCalls++; },
		hideModal() { modalClosed = true; },
		addNotification(title, body) { notification = body.textContent; }
	};
	const view = new Function('view', 'rpc', 'fs', 'form', 'L', 'E', '_', 'setTimeout', 'clearTimeout', 'ui', source)(
		{ extend: v => v }, { declare: () => () => {} }, fs, { JSONMap }, L, E, s => s, (fn, delay) => { poll = { fn, delay }; return 1; }, () => {}, ui);
	await view.render(await view.load());
	await new Promise(resolve => setImmediate(resolve));
	const value = key => rows.get(key).textContent;
	assert.deepEqual(sections, ['ponwrt-update','ponwrt-uboot']);
	assert.equal(ubootCalls,1);
	assert.equal(value('设备机型'),'nokia,xg-040g-md-ubi');
	assert.equal(value('SoC'),'AN7581');
	assert.equal(value('分区布局'),'NAND/UBI');
	assert.match(value('当前 U-Boot 版本'),/待识别/);
	assert.match(value('支持状态'),/已识别，可查看诊断信息/);
	assert.match(value('可信镜像签名状态'),/无已审查/);
	assert.match(value('诊断'),/布局待验证.*无法独立证明.*引导程序维护：只读/);
	for(const label of ['检查更新','更新并重启']){
		assert.equal(buttons.get(label).disabled,true);
		await buttons.get(label).click(); assert.equal(ubootCalls,1);
	}
	const backupUboot=buttons.get('备份引导程序');
	assert.equal(backupUboot.disabled,true);
	await backupUboot.click(); assert.equal(ubootBackupCalls,0);
	const checkUboot=buttons.get('检查 U-Boot 本机状态');
	assert.equal(checkUboot.disabled,false);
	const original=ubootData;
	ubootData={...original,supported:false,board:'unverified-board',asset_status:'unverified',diagnostic_codes:['unsupported_board','private=secret?']};
	await checkUboot.click();
	assert.match(value('支持状态'),/请先核对机型与分区布局/);
	assert.match(value('可信镜像签名状态'),/请先校验匹配机型的镜像/);
	assert.match(value('诊断'),/未识别/);
	assert.doesNotMatch(value('诊断'),/private|secret/);
	ubootData={...original,asset_status:'verified',capabilities:{...disabledUboot,flash:true}};
	await checkUboot.click();
	assert.match(value('支持状态'),/当前布局待核对/);
	assert.match(value('可信镜像签名状态'),/镜像待验证/);
	ubootData='incomplete';
	await checkUboot.click(); assert.match(value('诊断'),/检查失败/);
	ubootError=true;
	await checkUboot.click(); assert.doesNotMatch(value('诊断'),/secret/);
	ubootError=false;
	ubootData={...original,board:'https://user:secret@evil',current_version:'v2026.07.01'};
	await checkUboot.click();
	assert.match(value('设备机型'),/待识别/); assert.match(value('支持状态'),/请先核对机型与分区布局/);
	assert.equal(value('当前 U-Boot 版本'),'v2026.07.01');
	ubootData={...original};
	let resume; ubootDeferred=new Promise(r=>resume=r);
	let before=ubootCalls;
	const pending=checkUboot.click();
	await checkUboot.click(); assert.equal(checkUboot.disabled,true); assert.equal(ubootCalls,before+1);
	resume();await pending;ubootDeferred=null;
	assert.equal(checkUboot.disabled,false);
	const eligible={...original,supported:true, capabilities:{...disabledUboot,backup:true},diagnostic_codes:['bootloader_unattested','write_disabled','no_trusted_assets']};
	ubootData={...eligible,supported:false};
	await checkUboot.click();
	assert.equal(backupUboot.disabled,true);await backupUboot.click();assert.equal(ubootBackupCalls,0);
	ubootData={...eligible,diagnostic_codes:['layout_unverified']};
	await checkUboot.click();assert.equal(backupUboot.disabled,true);
	ubootData=eligible;await checkUboot.click();
	assert.equal(backupUboot.disabled,readonly);
	if (readonly) {
		await backupUboot.click();assert.equal(ubootBackupCalls,0);
	} else {
		assert.match(value('支持状态'),/可备份引导程序/);
		// Canceling or refreshing the underlying status invalidates the confirmation.
		await backupUboot.click();
		assert.equal(ubootBackupCalls,0);
		await buttons.get('取消 U-Boot 备份').click();
		await buttons.get('确认创建 U-Boot 备份').click();assert.equal(ubootBackupCalls,0);
		await backupUboot.click();await checkUboot.click();
		await buttons.get('确认创建 U-Boot 备份').click();assert.equal(ubootBackupCalls,0);
		await backupUboot.click();
		let resolveBackup;ubootBackupDeferred=new Promise(r=>resolveBackup=r);
		const started=buttons.get('确认创建 U-Boot 备份').click();
		await buttons.get('确认创建 U-Boot 备份').click();
		await backupUboot.click();assert.equal(ubootBackupCalls,1);
		assert.equal(backupUboot.disabled,true);assert.equal(checkUboot.disabled,true);
		resolveBackup();await started;ubootBackupDeferred=null;
		assert.match(value('备份状态'),/已生成本机私有临时备份.*\/tmp\/ponwrt-uboot-backup\.ABC123.*SSH.*敏感/);
		assert.equal(backupUboot.disabled,false);
		for (const private_path of ['/tmp/ponwrt-uboot-backup.X/../secret','/tmp/ponwrt-uboot-backup.A?password=secret','/etc/passwd','https://user:secret@evil']) {
			ubootBackupResult={backup:true,private_path,files:3,flash:false};
			await backupUboot.click();await buttons.get('确认创建 U-Boot 备份').click();
			assert.match(value('备份状态'),/备份未获确认/);assert.doesNotMatch(value('备份状态'),/secret|passwd/);
		}
		ubootBackupResult={backup:true,private_path:'/tmp/ponwrt-uboot-backup.ABC123',files:2,flash:false};
		await backupUboot.click();await buttons.get('确认创建 U-Boot 备份').click();
		assert.match(value('备份状态'),/备份未获确认/);
		ubootBackupError=true;
		await backupUboot.click();await buttons.get('确认创建 U-Boot 备份').click();
		assert.match(value('备份状态'),/备份未获确认/);assert.doesNotMatch(value('备份状态'),/secret/);
	}
	assert.equal(calls,0);
	assert.equal(flashCalls.length,0);
	assert.equal(retryCalls,0);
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
	flashDispatchFail=true; await buttons.get('确认刷写').click();
	assert.match(notification,/未能启动刷写/);assert.equal(reconnectCalls,0);assert.notEqual(modalTitle,'Flashing…');
	flashDispatchFail=false;flashCalls=[];
	await buttons.get('刷写已下载固件').click();
	assert.equal(restoreInput.checked, false);
	await buttons.get('确认刷写').click();
	assert.deepEqual(flashCalls, [['--flash','--expected',expectedImage]]);
	assert.equal(modalTitle,'Flashing…');assert.equal(reconnectCalls,0);
	phase='failed'; await poll.fn(); assert.match(notification,/刷写任务未完成/);assert.equal(reconnectCalls,0);
	phase='ready'; await poll.fn();
	await buttons.get('刷写已下载固件').click();
	assert.equal(restoreInput.checked, false);
	restoreInput.checked = true;
	await buttons.get('确认刷写').click();
	assert.deepEqual(flashCalls, [['--flash','--expected',expectedImage], ['--flash','--restore-packages','--expected',expectedImage]]);
	assert.equal(modalTitle,'Flashing…');assert.equal(reconnectCalls,0);
	statusOffline=true; await poll.fn();assert.equal(reconnectCalls,0);await poll.fn();assert.equal(reconnectCalls,1);
	statusOffline=false; phase='failed'; await poll.fn();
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
	assert.match(value('软件包恢复'), /需手动处理后重试 2：pinned-package、kmod-foo/);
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
	proxyInput.value = ' http://user:secret@192.0.2.10:7897 ';
	await buttons.get('保存').click();
	assert.equal(savedProxy, 'http://user:secret@192.0.2.10:7897\n');
	assert.equal(value('GitHub 代理'), 'http://192.0.2.10:7897');
	assert.equal(modalClosed, true);
	await buttons.get('设置代理').click();
	assert.equal(proxyInput.value, 'http://user:secret@192.0.2.10:7897');
	proxyInput.value = 'http://10.0.0.6:7897';
	failSave = true;
	await buttons.get('保存').click();
	assert.match(proxyStatus.textContent, /保存代理失败/);
	assert.equal(modalClosed, false);
	assert.equal(value('GitHub 代理'), 'http://192.0.2.10:7897');
	failSave = false;
	proxyInput.value = '';
	await buttons.get('保存').click();
	assert.equal(savedProxy, '\n');
	assert.equal(value('GitHub 代理'), '直连');

    // Manual U-Boot check never fires during view load; explicit confirmation only.
    assert.equal(ubootCheckCalls,0); assert.equal(ubootInstallCalls,0);
    ubootData={...original,current_version:'1.2.0',asset_status:'unchecked',capabilities:{...disabledUboot,download:true},diagnostic_codes:['manual_update']};
    await checkUboot.click();
    const manual=buttons.get('检查更新'), install=buttons.get('更新并重启');
    assert.equal(manual.disabled,readonly); assert.equal(install.disabled,true);
    await manual.click();
    if (readonly) { assert.equal(ubootCheckCalls,0); assert.equal(install.disabled,true); }
    else {
        assert.equal(ubootCheckCalls,1); assert.equal(install.disabled,false);
        await install.click(); assert.equal(ubootInstallCalls,0);
        await buttons.get('取消').click(); await buttons.get('确认更新并重启').click(); assert.equal(ubootInstallCalls,0);
        await install.click(); await buttons.get('确认更新并重启').click(); assert.equal(ubootInstallCalls,1);
        await buttons.get('确认更新并重启').click(); assert.equal(ubootInstallCalls,1);
    }
}
Promise.all([
	test('device=nokia_xg-040g-md-ubi\ntarget=an7581\nbuilt=20261031-184422\n', /^检查后显示版本信息$/),
	test('device=nokia_xg-040g-md-ubi\nbuilt=20261102-100000\ndisplay_version=6.18.55 / 2026-10-23 20:56:41\n', /^6\.18\.55 \/ 2026-10-23 20:56:41$/),
	test('device=only\n', /缺少 device 或 built/),
	test(new Error('Permission denied'), /Permission denied/),
	test('device=nokia_xg-040g-md-ubi\nbuilt=20261102-100000\n', /./, true)
]).catch(err => { console.error(err); process.exitCode = 1; });
