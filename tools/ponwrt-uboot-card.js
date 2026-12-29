// U-Boot diagnostic and optional private backup panel: no flash, download or arbitrary file RPC.
function ponwrtUbootCard() {
	var unknown = '未知 / 无法确认';
	var fields = {
		board: E('span', {}, '读取中…'),
		soc: E('span', {}, '读取中…'),
		layout: E('span', {}, '读取中…'),
		version: E('span', {}, '读取中…'),
		support: E('span', {}, '读取中…'),
		assets: E('span', {}, '读取中…'),
		diagnostic: E('span', { 'aria-live':'polite' }, '读取中…'),
		backup: E('span', { 'aria-live':'polite' }, '尚未创建备份')
	};
	var busy = false, backupBusy = false, canBackup = false, revision = 0, dialogRevision = 0;
	var diagnostics = {
		unsupported_board: '机型未进入已审查清单',
		layout_unverified: '分区布局尚未验证',
		bootloader_unattested: '运行中的引导程序版本无法独立证明',
		no_trusted_assets: '尚无可信签名的适配镜像',
		write_disabled: '此版本不提供任何写入功能',
		status_unavailable: '无法获取诊断信息'
	};
	function field(value) {
		// Fixed local metadata only: never display paths, credentials, URLs,
		// HTML, control characters or arbitrarily long backend strings.
		return typeof value === 'string' && value !== 'unknown' &&
			/^[A-Za-z0-9][A-Za-z0-9 _.,()+/-]{0,127}$/.test(value) ? value : unknown;
	}
	function reset() {
		canBackup = false;
		['board','soc','layout','version'].forEach(function (key) { fields[key].textContent = unknown; });
		fields.support.textContent = '无法确认；不允许更新';
		fields.assets.textContent = '未验证；不允许下载或写入';
		fields.diagnostic.textContent = '本地状态检查失败或格式不符；请勿据此刷写';
	}
	function validStatus(data) {
		return data && data.schema === 1 && typeof data.supported === 'boolean' &&
			['board','soc','layout','current_version'].every(function (key) { return typeof data[key] === 'string'; }) &&
			Array.isArray(data.diagnostic_codes) && data.diagnostic_codes.length <= 32 &&
			data.capabilities && typeof data.capabilities.backup === 'boolean' &&
			['verify','download','flash'].every(function (key) { return data.capabilities[key] === false; }) &&
			['unavailable','unverified'].includes(data.asset_status);
	}
	function refresh() {
		if (busy || backupBusy) return Promise.resolve();
		canBackup = false;
		++revision;
		busy = btnRefresh.disabled = true;
		btnBackup.disabled = true;
		fields.diagnostic.textContent = '正在读取本机只读状态…';
		return fs.exec('/usr/sbin/ponwrt-uboot', ['--status']).then(function (res) {
			if (!res || res.code !== 0 || typeof res.stdout !== 'string' || res.stdout.length > 8192)
				throw new Error('Invalid local status');
			var data = JSON.parse(res.stdout);
			if (!validStatus(data)) throw new Error('Unexpected local status schema or capabilities');
			fields.board.textContent = field(data.board);
			fields.soc.textContent = field(data.soc);
			fields.layout.textContent = field(data.layout);
			fields.version.textContent = field(data.current_version);
			var known = fields.board.textContent !== unknown && fields.soc.textContent !== unknown && fields.layout.textContent !== unknown;
			canBackup = data.supported && known && data.capabilities.backup === true &&
				!data.diagnostic_codes.some(function (code) { return ['unsupported_board','layout_unverified','status_unavailable'].includes(code); });
			fields.support.textContent = data.supported && known ? (canBackup ? '机型及布局已核对；可生成本机私有备份，不支持刷写' : '机型及布局已识别；此版本仍仅支持只读诊断') : '机型或布局未验证；禁止更新';
			fields.assets.textContent = data.asset_status === 'unavailable' ? '无已审查的可信签名镜像' : '镜像未验证；禁止下载或写入';
			var hints = data.diagnostic_codes.map(function (code) {
				return typeof code === 'string' && Object.prototype.hasOwnProperty.call(diagnostics, code) ?
					diagnostics[code] : '存在未识别的诊断状态';
			});
			fields.diagnostic.textContent = Array.from(new Set(hints)).join(' · ') || '只读状态已读取；不代表允许刷写';
		}).catch(function () {
			reset();
		}).finally(function () {
			busy = btnRefresh.disabled = false;
			btnBackup.disabled = !canBackup || !L.hasViewPermission();
		});
	}
	var btnRefresh = E('button', { 'class':'cbi-button cbi-button-action', click:refresh }, [ '检查 U-Boot 本机状态' ]);
	function backup() {
		if (busy || backupBusy || !canBackup || !L.hasViewPermission()) return;
		var expectedRevision = revision, expectedDialog = ++dialogRevision;
		var settled = false;
		var cancel = E('button', { 'class':'btn cbi-button-neutral', click:function () {
			settled = true;
			ui.hideModal();
		} }, [ '取消 U-Boot 备份' ]);
		var confirmBackup = E('button', { 'class':'btn cbi-button-action important', click:function () {
			if (settled || busy || backupBusy || !canBackup || !L.hasViewPermission() ||
			    revision !== expectedRevision || dialogRevision !== expectedDialog) return;
			settled = backupBusy = btnBackup.disabled = btnRefresh.disabled = true;
			confirmBackup.disabled = cancel.disabled = true;
			ui.hideModal();
			fields.backup.textContent = '正在读取本机引导程序并创建私有临时备份…';
			return fs.exec('/usr/sbin/ponwrt-uboot', ['--backup']).then(function (res) {
				if (!res || res.code !== 0 || typeof res.stdout !== 'string' || res.stdout.length > 1024)
					throw new Error('Invalid backup response');
				var data = JSON.parse(res.stdout);
				if (!data || data.backup !== true || data.files !== 3 || data.flash !== false ||
				    typeof data.private_path !== 'string' || !/^\/tmp\/ponwrt-uboot-backup\.[A-Za-z0-9]{1,64}$/.test(data.private_path))
					throw new Error('Invalid backup result');
				fields.backup.textContent = '已生成本机私有临时备份：' + data.private_path +
					'（含 FIP、两个环境变量备份及校验清单）。请通过 SSH 手动取回，环境数据可能包含敏感配置，谨慎保管。临时文件可能在重启或清理时消失。';
			}).catch(function () {
				fields.backup.textContent = '备份未获确认；请检查本机状态和存储条件，不要依据部分文件进行恢复。';
			}).finally(function () {
				backupBusy = btnRefresh.disabled = false;
				btnBackup.disabled = !canBackup || !L.hasViewPermission();
			});
		} }, [ '确认创建 U-Boot 备份' ]);
		ui.showModal('创建 U-Boot 私有备份？', [
			E('p', {}, '此操作只读取已核对布局的引导程序 FIP 和两个环境变量区域，在本机 /tmp 生成 root 专属临时目录及校验清单。不上传文件，不写入闪存，不进行刷写。'),
			E('p', { 'class':'alert-message warning' }, '环境变量可能含设备及网络敏感配置。备份完成后，请用 SSH 手动复制到安全位置，切勿公开分享。'),
			E('div', { 'class':'button-row' }, [ cancel, ' ', confirmBackup ])
		]);
	}
	var btnBackup = E('button', { 'class':'cbi-button', disabled:true, click:backup }, [ '备份引导程序' ]);
	function blockedButton(label) {
		return E('button', { 'class':'cbi-button', disabled:true, 'aria-describedby':'ponwrt-uboot-action-note' }, [ label ]);
	}
	var rows = [
		['设备机型', fields.board], ['SoC', fields.soc], ['分区布局', fields.layout],
		['当前 U-Boot 版本', fields.version], ['支持状态', fields.support],
		['可信镜像签名状态', fields.assets], ['诊断', fields.diagnostic], ['备份状态', fields.backup]
	];
	var card = E('div', { 'class':'cbi-section', id:'ponwrt-uboot' }, [
		E('h3', {}, 'U-Boot 引导程序（高级 / 诊断与备份）'),
		E('div', { 'class':'cbi-section-descr' }, '与普通固件在线升级独立。此功能仅读取本机信息；经确认可在已核对布局的设备创建私有临时备份，不会联网检查、不上传镜像、不修改引导程序或分区，也不触发 sysupgrade。'),
		E('p', { 'class':'alert-message warning' }, '引导程序或分区布局不匹配可能导致设备无法启动。未独立验证当前版本、机型布局和可信签名资产前，不可执行更新。'),
		E('table', { 'class':'table' }, rows.map(function (row) {
			return E('tr', { 'class':'tr' }, [
				E('td', { 'class':'td', width:'33%' }, row[0]),
				E('td', { 'class':'td' }, row[1])
			]);
		})),
		E('div', { 'class':'cbi-page-actions' }, [
			btnRefresh, ' ', blockedButton('验证镜像'), ' ', blockedButton('下载引导程序'), ' ', btnBackup
		]),
		E('p', { id:'ponwrt-uboot-action-note' }, '此版本未开放镜像验证、下载或刷写操作。仅在本机布局已核对且有写操作权限时开放手动备份。若需维修引导程序，请先核对准确机型和分区布局，准备该机型已验证的官方恢复方案并保留校准数据；仅按照该机型的维护文档手动恢复。')
	]);
	return { node:card, refresh:refresh };
}
