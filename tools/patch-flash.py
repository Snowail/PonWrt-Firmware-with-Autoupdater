#!/usr/bin/env python3
"""给 LuCI 的「系统 → 备份/升级」页面打补丁：底部追加「固件更新」面板。

用法:
  patch-flash.py <path/to/flash.js>          打补丁（重复执行会先撤销）
  patch-flash.py <path/to/flash.js> --undo   撤销

设计说明:
  上次用 form.NamedSection 注入区块，结果只渲染出标题——CBI 的 NamedSection
  依赖真实数据段，JSONMap 里补空对象也不行。
  这里改成不碰 CBI：直接构造 DOM，包一层 m.render()，把面板 append 到页面末尾。
  原有的备份 / 恢复 / mtdblock / 刷写 / sysupgrade.conf 五块完全不动。
"""
import re
import sys
from pathlib import Path

BEGIN = '/* ponwrt updater ==== 由 tools/patch-flash.py 注入，勿手改 ==== */'
END = '/* ponwrt updater ==== end ==== */'

BLOCK = BEGIN + '\n' + (Path(__file__).parent / 'ponwrt-proxy-dialog.js').read_text(encoding='utf-8') + '\n' + (Path(__file__).parent / 'ponwrt-uboot-card.js').read_text(encoding='utf-8') + r"""
var _ponwrtOrigRender = m.render.bind(m);
m.render = function () {
	var current = E('span', {}, '读取中…');
	var latest = E('span', {}, '—');
	var status = E('span', {}, '尚未检查');
	var proxyCell = E('span', {}, '读取中…');
	var proxyRevision = 0;
	var manualCheck = false;
	var announcement = null, announcementModule = null;
	var readyImage = null;
	var savedInterval;
	var scheduleHint = E('span', {}, '');
	var choices = { daily: '每天', weekly: '每周', monthly: '每 30 天', off: '关闭' };
	var interval = E('select', { 'disabled': true, 'aria-label': '固件检查频率', 'change': function () {
		var value = interval.value;
		interval.disabled = true;
		return fs.write('/etc/ponwrt-update.interval', value + '\n').then(function () {
			savedInterval = value;
			scheduleHint.textContent = ' 已保存';
		}).catch(function (err) {
			interval.value = savedInterval;
			scheduleHint.textContent = ' 保存失败：' + err.message;
		}).finally(function () { interval.disabled = isReadonlyView; });
	} }, Object.keys(choices).map(function (key) {
		return E('option', { value: key, selected: key === 'weekly' || null }, choices[key]);
	}));
	var cells = [
		[ '当前版本', current ], [ '最新版本', latest ],
		[ '状态', status ], [ 'GitHub 代理', proxyCell ],
		[ '固件检查频率', E('div', {}, [ interval, scheduleHint ]) ]
	];
	var btnCheck = E('button', { 'class': 'cbi-button cbi-button-action', 'click': function () {
		manualCheck = true;
		btnCheck.disabled = true;
		status.textContent = '正在检查…';
		latest.textContent = '—';
		return fs.exec('/usr/bin/ponwrt-update-check', [ '--json' ]).then(function (r) {
			if (r.code !== 0) throw new Error(r.stderr || '更新检查程序执行失败');
			var result = JSON.parse(r.stdout);
			if (result.error) throw new Error(result.error);
			if (!result.latest || (result.update !== 0 && result.update !== 1))
				throw new Error('更新检查返回的数据不完整');
			latest.textContent = result.latest_display || result.latest;
			if (result.current_display) current.textContent = result.current_display;
			status.textContent = result.uboot_blocked === 1 ? '请先更新 U-Boot 至 ' + result.minimum_uboot + ' 或更新版本' : result.update ? '发现新版本' : '已是最新';
			return loadAnnouncement(false);
		}).catch(function (err) {
			status.textContent = '检查失败：' + err.message;
		}).finally(function () { btnCheck.disabled = false; });
	} }, [ '立即检查' ]);
	var progress = E('span', {}, '读取中…'), timer;
	var restoreStatus = E('span', {}, '读取中…'), restoreBusy = false, restoreRevision = 0;
	var flashLaunching = false;
	var restoreCanRetry = false;
	var btnNotes = E('button', { 'class':'cbi-button cbi-button-action', 'disabled':true, click:function() {
		if (announcement && announcementModule) announcementModule.show(announcement);
	} }, ['查看更新公告']);
	function loadAnnouncement(updateRow) {
		return Promise.resolve().then(function() { return L.require('ponwrt.notice'); }).then(function(n) {
			announcementModule = n; return n.read();
		}).then(function(r) {
			announcement = r && r.available ? r : null;
			btnNotes.disabled = !announcement;
			if (updateRow && !manualCheck && r) {
				latest.textContent = r.display;
				status.textContent = (r.available ? '发现新版本' : '已是最新') + (r.checked ? '（上次检查：' + new Date(r.checked * 1000).toLocaleString() + '）' : '');
			}
		}).catch(function(){ announcement = null; btnNotes.disabled = true; });
	}
	function imageKey(j) {
		return j && j.phase === 'ready' && typeof j.version === 'string' && /^[a-zA-Z0-9._-]{1,160}$/.test(j.version) &&
			typeof j.sha256 === 'string' && /^[0-9a-f]{64}$/.test(j.sha256) && Number.isSafeInteger(j.bytes) && j.bytes > 0 ? j.version + ':' + j.sha256 : null;
	}
	cells.push([ '下载进度', progress ], [ '软件包恢复', restoreStatus ]);
	function command(arg) {
		return fs.exec('/usr/bin/ponwrt-update-check', Array.isArray(arg) ? arg : [ arg ]).then(function (r) {
			if (r.code !== 0) throw new Error(r.stderr || r.stdout || '任务启动失败');
			return r.stdout;
		});
	}
	function refreshRestore() {
		var revision = ++restoreRevision;
		return command('--restore-status').then(function (out) {
			if (revision !== restoreRevision) return;
			var j = JSON.parse(out);
			var labels = { idle: '未请求恢复', waiting: '等待恢复', running: '正在恢复', complete: '恢复完成', failed: '部分或全部软件包恢复失败', blocked: '恢复受阻' };
			if (!Object.prototype.hasOwnProperty.call(labels, j.phase) ||
			    !Array.isArray(j.pending) || !Array.isArray(j.failed) || !Array.isArray(j.restored))
				throw new Error('Invalid restoration status');
			var parts = [ labels[j.phase] ];
			if (j.phase !== 'idle') {
				parts.push('已恢复 ' + j.restored.length, '待恢复 ' + j.pending.length, '失败 ' + j.failed.length);
				var failures = j.failed.filter(function (name) {
					return typeof name === 'string' && /^[A-Za-z0-9][A-Za-z0-9+._-]{0,127}$/.test(name);
				}).slice(0, 20);
				if (failures.length) parts.push('失败的软件包：' + failures.join('、'));
			}
			// Constrained or system-package roots are intentionally excluded from automatic retry.
            var retired = Array.isArray(j.retired) ? j.retired.filter(function (n) { return /^[A-Za-z0-9][A-Za-z0-9+_.-]{0,127}$/.test(n); }) : [];
            if (retired.length) parts.push('已整合到新界面，跳过旧包 ' + retired.length + '：' + retired.slice(0, 10).join('、') + (retired.length > 10 ? '…' : ''));
			var manual = Array.isArray(j.manual) ? j.manual : [];
			if (manual.length) {
				var names = manual.filter(function (name) {
					return typeof name === 'string' && /^[A-Za-z0-9][A-Za-z0-9+._-]{0,127}$/.test(name);
				}).slice(0, 20);
				parts.push('需手动处理后重试 ' + manual.length +
					(names.length ? '：' + names.join('、') + (manual.length > names.length ? '…' : '') : ''));
			}
			restoreStatus.textContent = parts.join(' · ');
			restoreCanRetry = j.retryable === true && ['waiting', 'failed', 'blocked'].includes(j.phase);
		}).catch(function () {
			if (revision !== restoreRevision) return;
			restoreStatus.textContent = '无法读取软件包恢复状态';
			restoreCanRetry = false;
		}).finally(function () {
			if (revision === restoreRevision)
				btnRestoreRetry.disabled = isReadonlyView || restoreBusy || !restoreCanRetry;
		});
	}
	function refreshJob() {
		clearTimeout(timer);
		var restoreTask = refreshRestore();
		var downloadTask = command('--status').then(function (out) {
			var j = JSON.parse(out);
			var labels = { idle: '等待下载', preparing: '正在获取版本信息', downloading: '下载中', retrying: '等待重试', verifying: '正在校验',
				ready: '校验通过，可以刷写', flashing: '正在刷写，请等待设备重启', failed: '失败', interrupted: '任务中断，可重新下载' };
			var busy = ['preparing','downloading','retrying','verifying','flashing'].includes(j.phase);
			var size = (j.bytes / 1048576).toFixed(1) + ' MiB';
			if (j.total > 0) size += ' / ' + (j.total / 1048576).toFixed(1) + ' MiB (' + Math.min(100, Math.floor(100*j.bytes/j.total)) + '%)';
			progress.textContent = [labels[j.phase], j.version, j.bytes ? size : '', j.attempt ? '第 ' + j.attempt + '/' + j.max_attempts + ' 次尝试' : '', j.error].filter(Boolean).join(' · ');
			btnDownload.disabled = isReadonlyView || busy;
			readyImage = imageKey(j) ? j : null;
			btnFlash.disabled = isReadonlyView || flashLaunching || !readyImage;
			if (box.isConnected) timer = setTimeout(refreshJob, busy ? 2000 : 10000);
		}).catch(function (err) {
			progress.textContent = '读取下载状态失败：' + err.message;
			readyImage = null;
			btnFlash.disabled = true;
			if (box.isConnected) timer = setTimeout(refreshJob, 5000);
		});
		return Promise.all([downloadTask, restoreTask]);
	}
	function startJob(arg) {
		btnDownload.disabled = btnFlash.disabled = true;
		return command(arg).catch(function (err) { ui.addNotification(null, E('p', {}, err.message), 'error'); }).then(refreshJob);
	}
	var btnDownload = E('button', { 'disabled': true, 'class': 'cbi-button cbi-button-action', 'click': function () {
		return startJob('--download');
	} }, [ '下载固件' ]);
	function flashFailed(message) {
		flashLaunching = false;
		ui.hideModal();
		ui.addNotification(null, E('p', {}, message), 'error');
		return refreshJob();
	}
	function monitorFlash() {
		// Same native overlay as manual sysupgrade. Unlike the raw sysupgrade
		// RPC, the online worker returns before its final capacity/hash checks;
		// keep reading its state while it remains reachable.
		clearTimeout(timer);
		ui.showModal(_('Flashing…'), [
			E('p', { 'class':'spinning' }, '系统正在刷写，请勿断电！设备将自动重启，请等待重新连接。')
		]);
		var unreachable = 0, reconnecting = false;
		function reconnect() {
			if (reconnecting) return;
			reconnecting = true;
			ui.awaitReconnect();
		}
		function inspect() {
			return command('--status').then(function(out) {
				var j = JSON.parse(out);
				unreachable = 0;
				if (j.phase === 'failed' || j.phase === 'interrupted') return flashFailed('刷写任务未完成：' + String(j.error || '后台任务中断').slice(0,256));
				if (j.phase === 'idle') { reconnect(); return; }
				if (j.phase !== 'flashing') return flashFailed('刷写任务未进入预期状态，请检查下载与刷写进度。');
				timer = setTimeout(inspect, 2000);
			}).catch(function() {
				// Wait for a confirmed loss of RPC before using LuCI's native
				// reconnect probe; don't reload while the preflight still runs.
				if (++unreachable >= 2) reconnect();
				else timer = setTimeout(inspect, 2000);
			});
		}
		timer = setTimeout(inspect, 1000);
	}
	var btnFlash = E('button', { 'disabled': true, 'class': 'cbi-button cbi-button-negative', 'click': function () {
		if (btnFlash.disabled || flashLaunching || isReadonlyView || !L.hasViewPermission() || !readyImage) return;
		var reviewed = readyImage, expected = imageKey(reviewed);
		var restore = E('input', { type: 'checkbox' });
		restore.checked = false;
		var settled = false;
		var cancel = E('button', { 'class': 'btn cbi-button-neutral', click: function () {
			settled = true;
			ui.hideModal();
		} }, [ '取消' ]);
		var confirmFlash = E('button', { 'class': 'btn cbi-button-negative important', click: function () {
			if (settled || flashLaunching || isReadonlyView || !L.hasViewPermission()) return;
			settled = flashLaunching = true;
			confirmFlash.disabled = cancel.disabled = restore.disabled = true;
			btnDownload.disabled = btnFlash.disabled = true;
			clearTimeout(timer);
			var restoreRequested = restore.checked === true;
			var args = restoreRequested ? ['--flash', '--restore-packages', '--expected', expected] : ['--flash', '--expected', expected];
			// Verify the exact reviewed image under the worker lock, not just
			// an earlier client-side ready flag that auto-download may replace.
			return command('--status').then(function(out) {
				if (imageKey(JSON.parse(out)) !== expected) throw new Error('已下载固件发生变化，请重新确认。');
				return command(args);
			}).then(function() { monitorFlash(); }).catch(function(err) {
				return flashFailed('未能启动刷写：' + String(err.message || err).slice(0,256));
			});
		} }, [ '确认刷写' ]);
		ui.showModal(_('Flash image?'), [
			E('p', {}, '已下载固件通过镜像校验。请核对下面的信息，然后确认刷写。现有配置将保留。'),
			E('dl',{},[
				E('dt',{},'版本'), E('dd',{},reviewed.version),
				E('dt',{},'固件大小'), E('dd',{},(reviewed.bytes / 1048576).toFixed(2)+' MiB'),
				E('dt',{},'SHA-256'), E('dd',{'style':'overflow-wrap:anywhere;word-break:break-all'},reviewed.sha256)
			]),
			E('label', {}, [ restore, ' 恢复额外安装的软件包' ]),
			E('p', {}, '可选：首次启动后在网络可用时重新安装额外的软件包。设备将重启，请勿断电。'),
			E('div', { 'class': 'button-row' }, [ cancel, ' ', confirmFlash ])
		]);
	} }, [ '刷写已下载固件' ]);
	var btnRestoreRetry = E('button', { 'disabled': true, 'class': 'cbi-button', click: function () {
		if (isReadonlyView || !L.hasViewPermission() || restoreBusy || !restoreCanRetry) return;
		restoreBusy = btnRestoreRetry.disabled = true;
		restoreCanRetry = false;
		++restoreRevision;
		return command('--restore-retry').catch(function () {
			ui.addNotification(null, E('p', {}, '启动软件包恢复失败，请检查状态后重试。'), 'error');
		}).finally(function () {
			restoreBusy = false;
			return refreshRestore();
		});
	} }, [ '重试软件包恢复' ]);
	var btnProxy = E('button', { 'disabled': isReadonlyView || null, 'class': 'cbi-button', 'style': 'margin-left:.5em', 'click': function () {
		return ponwrtProxyDialog(isReadonlyView, function (value) {
			proxyRevision++;
			proxyCell.textContent = ponwrtProxySummary(value, true);
		}, true);
	} }, [ '设置代理' ]);
	var box = E('div', { 'class': 'cbi-section', 'id': 'ponwrt-update' }, [
		E('h3', {}, '在线更新检查'),
		E('div', { 'class': 'cbi-section-descr' }, '定时检查发现新固件后自动后台下载；校验通过后，请单独确认刷写。'),
		E('table', { 'class': 'table' }, cells.map(function (c) {
			return E('tr', { 'class': 'tr' }, [
				E('td', { 'class': 'td', 'width': '33%' }, c[0]),
				E('td', { 'class': 'td' }, c[1])
			]);
		})),
		E('div', { 'class': 'cbi-page-actions', 'style': 'margin-top:1em' }, [ btnCheck, btnNotes, btnDownload, btnFlash, btnProxy, btnRestoreRetry ])
	]);
	var attach = function (node) {
		node.appendChild(box);
		var uboot = ponwrtUbootCard();
		node.appendChild(uboot.node);
		uboot.refresh();
		refreshJob();
		fs.read('/etc/ponwrt-update.interval').then(function (text) {
			savedInterval = text.trim();
			if (!Object.prototype.hasOwnProperty.call(choices, savedInterval)) throw new Error('无效设置');
			interval.value = savedInterval;
			interval.disabled = isReadonlyView;
		}).catch(function (err) {
			scheduleHint.textContent = err.name === 'NotFoundError' ? ' 当前固件未内置定时检查' : ' 读取失败：' + err.message;
		});
		fs.read('/etc/ponwrt-version').then(function (text) {
			var device = /^device=([^\r\n]+)$/m.exec(text);
			var built = /^built=([^\r\n]+)$/m.exec(text);
			if (!device || !built) throw new Error('缺少 device 或 built 字段');
			var display = /^display_version=([^\r\n]+)$/m.exec(text);
			current.textContent = display ? display[1] : '检查后显示版本信息';
			return loadAnnouncement(true);
		}).catch(function (err) {
			current.textContent = '无法读取 /etc/ponwrt-version：' + err.message;
		});
		ponwrtProxyRead().then(function (value) {
			if (!proxyRevision) proxyCell.textContent = ponwrtProxySummary(value, true);
		}).catch(function () {
			if (!proxyRevision) proxyCell.textContent = '读取代理失败，请检查权限后重试。';
		});
		return node;
	};
	var r = _ponwrtOrigRender();
	return (r && typeof r.then === 'function') ? r.then(attach) : attach(r);
};
""" + END + "\n"

def undo(src):
    src = re.sub(r'\n' + re.escape(BEGIN) + r'.*?' + re.escape(END) + r'\n?', '', src, flags=re.S)
    src = re.sub(r"(?m)^[ \t]*tasks\.push\(fs\.exec\('/usr/bin/ponwrt-update-check'[^\n]*?\n", '', src)
    src = re.sub(r'render\(\[([^\]]*?),\s*pu\]\)', r'render([\1])', src)
    return src


def patch(src):
    src = undo(src)
    m2 = re.search(r'm\.readonly\s*=\s*isReadonlyView\s*;', src)
    if not m2:
        raise SystemExit('FAIL: form anchor not found')
    return src[:m2.end()] + '\n' + BLOCK + src[m2.end():]


def main(path, undo_only=False):
    src = open(path, encoding='utf-8').read()
    src = undo(src) if undo_only else patch(src)
    open(path, 'w', encoding='utf-8').write(src)
    print('undone' if undo_only else 'patched')
    return 0


if __name__ == '__main__':
    undo_only = '--undo' in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    sys.exit(main(args[0], undo_only))
