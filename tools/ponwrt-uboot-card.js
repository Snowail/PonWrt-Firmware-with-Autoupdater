// U-Boot diagnostic and optional private backup panel: no flash, download or arbitrary file RPC.
function ponwrtUbootCard(graphite) {
	var unknown = '待识别';
	var fields = {
		board: E('span', {}, '读取中…'),
		soc: E('span', {}, '读取中…'),
		layout: E('span', {}, '读取中…'),
		version: E('span', {}, '读取中…'),
		support: E('span', {}, '读取中…'),
		assets: E('span', {}, '读取中…'),
		diagnostic: E('span', { 'aria-live':'polite' }, '读取中…'),
		backup: E('span', { 'aria-live':'polite' }, '尚未创建备份'),
        update: E('span', { 'aria-live':'polite' }, '尚未检查更新')
	};
	var busy = false, backupBusy = false, canBackup = false, canCheck = false, ready = null, revision = 0, dialogRevision = 0;
	var diagnostics = {
		unsupported_board: '机型未进入已审查清单',
		layout_unverified: '分区布局待验证',
		bootloader_unattested: '运行中的引导程序版本无法独立证明',
		no_trusted_assets: '尚无可信签名的适配镜像',
		write_disabled: '引导程序维护：只读',
        manual_update: '支持手动检查与校验',
		status_unavailable: '诊断信息读取失败'
	};
	function field(value) {
		// Fixed local metadata only: never display paths, credentials, URLs,
		// HTML, control characters or arbitrarily long backend strings.
		return typeof value === 'string' && value !== 'unknown' &&
			/^[A-Za-z0-9][A-Za-z0-9 _.,()+/-]{0,127}$/.test(value) ? value : unknown;
	}
	function reset() {
		canBackup = false; canCheck = false; ready = null;
		['board','soc','layout','version'].forEach(function (key) { fields[key].textContent = unknown; });
		fields.support.textContent = graphite ? '未识别' : '当前布局待核对';
		fields.assets.textContent = graphite ? '待验证' : '镜像待验证';
		fields.diagnostic.textContent = graphite ? '读取失败，请重新检查。' : '本地状态检查失败或格式不符；请勿据此刷写';
	}
	function validStatus(data) {
		return data && data.schema === 1 && typeof data.supported === 'boolean' &&
			['board','soc','layout','current_version'].every(function (key) { return typeof data[key] === 'string'; }) &&
			Array.isArray(data.diagnostic_codes) && data.diagnostic_codes.length <= 32 &&
			data.capabilities && typeof data.capabilities.backup === 'boolean' &&
			['verify','flash'].every(function (key) { return data.capabilities[key] === false; }) &&
            typeof data.capabilities.download === 'boolean' && ['unavailable','unverified','unchecked'].includes(data.asset_status);
	}
	function refresh() {
		if (busy || backupBusy) return Promise.resolve();
		canBackup = false; canCheck = false; ready = null;
		++revision;
		busy = btnRefresh.disabled = true;
		btnBackup.disabled = btnCheckUpdate.disabled = btnInstall.disabled = true;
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
            canCheck = data.supported && known && data.capabilities.download === true && data.asset_status === 'unchecked';
            fields.update.textContent = canCheck ? '尚未检查更新' : '暂无适配更新';
			fields.support.textContent = graphite ? (canBackup ? '支持备份' : data.supported && known ? '已识别' : '待适配') : data.supported && known ? (canBackup ? '机型及布局已核对，可备份引导程序。' : '机型及布局已识别，可查看诊断信息。') : '请先核对机型与分区布局。';
			fields.assets.textContent = graphite ? (data.asset_status === 'unavailable' ? '暂无适配更新' : '待验证') : data.asset_status === 'unavailable' ? '无已审查的可信签名镜像' : '请先校验匹配机型的镜像。';
			var hints = data.diagnostic_codes.filter(function(code){return !graphite || !['write_disabled','no_trusted_assets'].includes(code);}).map(function (code) {
				return typeof code === 'string' && Object.prototype.hasOwnProperty.call(diagnostics, code) ?
					diagnostics[code] : '存在未识别的诊断状态';
			});
			fields.diagnostic.textContent = Array.from(new Set(hints)).join(' · ') || (graphite ? '本机分区检查完成' : '引导程序状态已读取');
		}).catch(function () {
			reset();
		}).finally(function () {
			busy = btnRefresh.disabled = false;
			btnBackup.disabled = !canBackup || !L.hasViewPermission();
            btnCheckUpdate.disabled = !canCheck || !L.hasViewPermission();
            btnInstall.disabled = true;
		});
	}
    function version(v) { return typeof v === 'string' && /^(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})$/.test(v); }
    function checkUpdate() {
        if (busy || backupBusy || !canCheck || !L.hasViewPermission()) return;
        var expectedRevision = ++revision;
        ready = null; busy = true; btnCheckUpdate.disabled = btnInstall.disabled = btnRefresh.disabled = btnBackup.disabled = true;
        fields.update.textContent = '正在检查、下载并校验适配镜像…';
        return fs.exec('/usr/sbin/ponwrt-uboot', ['--check']).then(function(res) {
            if (!res || res.code !== 0 || typeof res.stdout !== 'string' || res.stdout.length > 2048) throw new Error('check');
            var data = JSON.parse(res.stdout);
            if (revision !== expectedRevision) return;
            if (data.state === 'current' && version(data.current)) { fields.update.textContent = '当前已是最新适配版本'; return; }
            if (data.state !== 'ready' || !version(data.current) || !version(data.version) || data.board !== fields.board.textContent ||
                !Number.isSafeInteger(data.size) || data.size < 136 || data.size > 522240 ||
                typeof data.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(data.sha256)) throw new Error('bad result');
            ready = data;
            fields.update.textContent = '发现 ' + data.version + '，镜像签名和 SHA256 已校验';
        }).catch(function() { ready = null; fields.update.textContent = '更新检查失败，请检查本机状态后重试。'; }).finally(function() {
            busy = btnRefresh.disabled = false;
            btnBackup.disabled = !canBackup || !L.hasViewPermission();
            btnCheckUpdate.disabled = !canCheck || !L.hasViewPermission();
            btnInstall.disabled = !ready || !L.hasViewPermission();
        });
    }
    function installUpdate() {
        if (busy || backupBusy || !ready || !canCheck || !L.hasViewPermission()) return;
        var candidate = ready, rev = revision, settled = false;
        var cancel = E('button', {'class':'btn cbi-button-neutral',click:function(){settled=true;ui.hideModal();}},['取消']);
        var confirm = E('button', {'class':'btn cbi-button-action important',click:function(){
            if (settled || busy || backupBusy || rev !== revision || ready !== candidate || !L.hasViewPermission()) return;
            settled = busy = true; ready = null; btnInstall.disabled = btnCheckUpdate.disabled = btnRefresh.disabled = btnBackup.disabled = true;
            ui.hideModal(); fields.update.textContent='正在写入并复核引导程序，请勿断电或手动重启…';
            return fs.exec('/usr/sbin/ponwrt-uboot',['--install',candidate.version+':'+candidate.sha256]).then(function(res){
                var j=JSON.parse(res.stdout);
                if (res.code!==0 || j.state!=='rebooting' || j.version!==candidate.version) throw new Error('update');
                fields.update.textContent='已核对写入内容，设备即将重启；重新连接后查看运行版本。';
            }).catch(function(){
                fields.update.textContent='未确认更新完成。请保持供电并检查本机维护状态，不要立即重试或重启。';
            });
        }},['确认更新并重启']);
        ui.showModal('更新 U-Boot 引导程序？',[
            E('p',{},'当前运行版本：'+candidate.current+' → '+candidate.version),
            E('p',{},'设备：'+candidate.board+' · '+candidate.size+' 字节'),
            E('p',{},'SHA256：'+candidate.sha256),
            E('p',{'class':'alert-message warning'},'如无必要，不要更新。请先备份引导程序并保存到电脑，确保电源稳定。更新中断可能导致设备无法启动，无法保证自动回退。'),
            E('div',{'class':'button-row'},[cancel,' ',confirm])
        ]);
    }
    var btnCheckUpdate = E('button', {'class':'cbi-button cbi-button-action',disabled:true,click:checkUpdate},['检查更新']);
    var btnInstall = E('button', {'class':'cbi-button important',disabled:true,click:installUpdate},['更新并重启']);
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
			settled = backupBusy = btnBackup.disabled = btnRefresh.disabled = btnCheckUpdate.disabled = btnInstall.disabled = true;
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
                btnCheckUpdate.disabled = !canCheck || !L.hasViewPermission();
                btnInstall.disabled = !ready || !L.hasViewPermission();
			});
		} }, [ '确认创建 U-Boot 备份' ]);
		ui.showModal('创建 U-Boot 私有备份？', [
			E('p', {}, '备份本机 FIP 和环境变量，并生成校验清单。'),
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
		['可信镜像签名状态', fields.assets], ['诊断', fields.diagnostic], ['备份状态', fields.backup], ['更新状态', fields.update]
	];
	var card = E('div', { 'class':'cbi-section', id:'ponwrt-uboot' }, [
		E('h3', {}, 'U-Boot 引导程序（高级 / 诊断与备份）'),
		E('div', { 'class':'cbi-section-descr' }, '用于查看引导程序信息、分区状态与备份。'),
		E('p', { 'class':'alert-message warning' }, '更新引导程序前请核对机型、分区布局和签名镜像。错误的镜像可能导致设备无法启动。'),
		E('table', { 'class':'table' }, rows.map(function (row) {
			return E('tr', { 'class':'tr' }, [
				E('td', { 'class':'td', width:'33%' }, row[0]),
				E('td', { 'class':'td' }, row[1])
			]);
		})),
		E('div', { 'class':'cbi-page-actions' }, [
			btnRefresh, ' ', btnBackup, ' ', btnCheckUpdate, ' ', btnInstall
		]),
		E('p', { id:'ponwrt-uboot-action-note' }, '如无必要，不要更新 U-Boot。仅手动检查；适配镜像校验通过后才可更新。')
	]);
    // The original status validation and backup handlers remain unchanged.
    // Only the Graphite maintenance layout uses these compact native cards.
    if (graphite) {
        const fact = ([label,value]) => E('div',{'class':'pg-uboot-fact'},[E('small',{},label),value]);
        const info = E('div',{'class':'pg-uboot-facts'},rows.slice(0,6).map(fact));
        card = E('div',{id:'ponwrt-uboot','class':'pg-uboot-layout'},[
            graphite.card(graphite.taskTitle('chip','U-Boot 引导程序'),'如无必要，不要更新。可手动检查适配版本，并备份本机引导数据。',[
                info,
                E('div',{'class':'pg-uboot-detail'},[fact(rows[6]),fact(rows[7]),fact(rows[8])]),
                E('div',{'class':'pg-basic-update-actions'},[btnRefresh,btnBackup,btnCheckUpdate,btnInstall])
            ])
        ]);
    }
    return { node:card, refresh:refresh };
}
