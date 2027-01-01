#!/usr/bin/env python3
# Edit exact prepared upstream NPU JS only; fail closed if its anchors change.
import sys
from pathlib import Path
p=Path(sys.argv[1]); s=p.read_text()
def once(a,b):
 global s
 if s.count(a)!=1: raise ValueError('NPU Graphite anchor changed: '+a[:80])
 s=s.replace(a,b,1)
once("'require ui';","'require ui';\n'require ponwrt.icons as pgIcons';\n'require ponwrt.page as pgPage';\n'require ponwrt.wan-sampler as pgWan';\n'require ponwrt.traffic-sampler as pgTraffic';\n'require ponwrt.routes as pgRoutes';")
once("return view.extend({",(Path(__file__).parent/'npu-home.js').read_text()+"\nreturn view.extend({")
once("processSnapshot(st, ppe, fe);\n\n\t\tvar rootEl","processSnapshot(st, ppe, fe);\n\t\tpgFetchTerminalTraffic();\n\t\tif ((L.env?.dispatchpath||[]).join('/')==='admin/status/ponwrt-home') return pgHome();\n\n\t\tvar rootEl")
once("processSnapshot(d[0] || {}, d[1] || {}, d[2] || {});\n\t\t\tupdateAllDom();","processSnapshot(d[0] || {}, d[1] || {}, d[2] || {});\n\t\t\tpgFetchTerminalTraffic();\n\t\t\tif (document.getElementById('pg-client-list')) pgUpdateHome(); else updateAllDom();")
once("E('strong', { 'style': 'overflow:hidden;text-overflow:ellipsis;white-space:nowrap' }, c.displayName),","pgClientLabel(c),")
once("E('strong', {}, c.displayName + ' (' + c.access + ')'),","pgClientLabel(c),")
once("E('span', { 'class': 'anpu-cli-link', 'click': onDrill, 'title': _('Filter PPE flows by MAC (IPv4 & IPv6)') }, c.displayName)","E('span', { 'class': 'anpu-cli-link', 'click': onDrill, 'title': _('Filter PPE flows by MAC (IPv4 & IPv6)') }, pgClientLabel(c))")
once("E('span', { 'class': 'anpu-cli-link', 'click': onDrill }, c.displayName),","E('span', { 'class': 'anpu-cli-link', 'click': onDrill }, pgClientLabel(c)),")
once("E('strong', {}, _('WAN / Upstream')),\n\t\t\t\t\t\tE('span', { 'class': 'anpu-mono anpu-muted' }, wanTag)", "E('strong', {'class':'pg-map-source-title'}, _('WAN / Upstream')),\n\t\t\t\t\t\tE('span', { 'class': 'anpu-mono anpu-muted pg-map-wan-tag', 'title':wanTag }, wanTag)")
# Replace the native nested title card with the same first-party header used
# by ordinary mode. Keep the original polling controls and their DOM IDs.
begin=s.index("// ── Top Header Bar ──")
end=s.index("// ── Row 1 (TOP):",begin)
s=s[:begin]+"pgHardwareHeader(st),\n\n\t\t\t"+s[end:]
once("'class': 'cbi-map anpu-root', 'id': 'anpu-root'","'class': 'anpu-root pg-hardware', 'id': 'anpu-root'")
# Keep the compact CPU/NPU status row, and put the expanding advanced
# hardware controls in their own full-width card. Neither status panel needs
# to grow to match the warning, stress and boot-trial form.
once("\t\t\t\t\tE('div', {'class':'anpu-muted','style':'font-size:11px;line-height:1.4'}, _('Governor and frequency limits are saved to /etc/config/cpufreq and re-applied at boot.')),\n\t\t\t\t\trenderOcControls(st)",
     "\t\t\t\t\tE('div', {'class':'anpu-muted','style':'font-size:11px;line-height:1.4'}, _('Governor and frequency limits are saved to /etc/config/cpufreq and re-applied at boot.'))")
once("\t\t\trenderTokenInfo(),", "\t\t\t(pgPage.isPro()?E('div', {'class':'anpu-card pg-advanced-oc-card'},renderOcControls(st)):null),\n\t\t\trenderTokenInfo(),")
# Align only the trend and its port/queue stack. Never stretch unrelated
# native forms or the independently opening advanced controls.
once("E('div', { 'class': 'anpu-grid-3-2' }, [", "E('div', { 'class': 'anpu-grid-3-2 pg-hardware-trends' }, [")
once("E('div', { 'class': 'anpu-grid-3-2 pg-hardware-trends' }, [\n\t\t\t\tE('div', { 'class': 'anpu-card' }", "E('div', { 'class': 'anpu-grid-3-2 pg-hardware-trends' }, [\n\t\t\t\tE('div', { 'class': 'anpu-card pg-hardware-trend' }")
once("E('div', { 'style': 'display:flex;flex-direction:column;gap:12px;min-width:0' }, [\n\t\t\t\t\t// CDM4", "E('div', {'class':'pg-hardware-port-stack','style': 'display:flex;flex-direction:column;gap:12px;min-width:0' }, [\n\t\t\t\t\t// CDM4")
once("bandsEl.style.gridTemplateColumns = '1fr';", "bandsEl.style.gridTemplateColumns = 'minmax(0,1fr)';")
# Port data are optional on detached fixtures or unsupported hardware. A
# missing measurement is not a healthy queue or zero active ports.
once("elC4Chip.textContent = gdmDropSum > 0 ? _('Drops: %s').format(fmtK(gdmDropSum)) : _('%d active').format(activeGdmMeta.length);", "elC4Chip.textContent = !Array.isArray(fe.gdm_meta) ? _('Unknown') : gdmDropSum > 0 ? _('Drops: %s').format(fmtK(gdmDropSum)) : _('%d active').format(activeGdmMeta.length);")
once("elC4Chip.className = 'anpu-badge ' + (gdmDropSum > 0 ? 'anpu-badge-err' : 'anpu-badge-ok');", "elC4Chip.className = 'anpu-badge ' + (!Array.isArray(fe.gdm_meta) ? 'anpu-badge-off' : gdmDropSum > 0 ? 'anpu-badge-err' : 'anpu-badge-ok');")
once("mh.textContent = bad ? _('Congestion / Drops') : _('All Healthy');", "mh.textContent = !M.psePorts.length ? _('Unknown') : bad ? _('Congestion / Drops') : _('All Healthy');")
once("mh.style.color = bad ? 'var(--anpu-err)' : 'var(--anpu-ok)';", "mh.style.color = !M.psePorts.length ? 'var(--anpu-muted)' : bad ? 'var(--anpu-err)' : 'var(--anpu-ok)';")
once("requestAnimationFrame(function() {\n\t\t\tupdateAllDom();", "requestAnimationFrame(function() {\n\t\t\tupdateAllDom();\n\t\t\tif (typeof ResizeObserver==='function') { const box=document.querySelector('.pg-hardware-trend .anpu-trend-box'); if (box) new ResizeObserver(()=>drawTrendChart()).observe(box); }")
# Distinguish a first sampling interval from a measured zero; preserve all native
# counters, rates and tuning logic.
once("var sirqPct = 0, cpuBusyPct = 0;\n\tif (cpuStat && _st.prevCpuStat && cpuStat.total > _st.prevCpuStat.total) {","var sirqPct = 0, cpuBusyPct = 0;\n\tvar cpuSampleReady=!!(cpuStat && _st.prevCpuStat && cpuStat.total > _st.prevCpuStat.total);\n\tif (cpuSampleReady) {")
once("var wanDownMbps = 0, wanUpMbps = 0;","var wanDownMbps = 0, wanUpMbps = 0;\n\tvar wanSampleReady=!!(dt > 0 && wanPre && wanCur.iface && wanCur.iface === wanPre.iface && (wanCur.phys_iface || '') === (wanPre.phys_iface || '') && [wanCur.rx_bytes,wanCur.tx_bytes,wanPre.rx_bytes,wanPre.tx_bytes].every(v=>Number.isFinite(Number(v)) && v!=null) && Number(wanCur.rx_bytes)>=Number(wanPre.rx_bytes) && Number(wanCur.tx_bytes)>=Number(wanPre.tx_bytes));")
once("var metrics = {\n\t\thasWifi: hasWifi,","var metrics = {\n\t\tsampleReady: dt > 0 && !!fe && Object.keys(fe).length>0 && !fe.error && !fe.unsupported, wanSampleReady: wanSampleReady, cpuSampleReady: cpuSampleReady,\n\t\thasWifi: hasWifi,")
begin=s.index("function renderTopologySection()")
end=s.index("function drawTrendChart()",begin)
topology=s[begin:end].replace("fmtRate(","pgMapRate(")
topology=topology.replace("M.sirqPct.toFixed(1) + '%'","(M.cpuSampleReady ? M.sirqPct.toFixed(1) + '%' : '—')")
topology=topology.replace("M.offloadPct.toFixed(1) + '%'","(M.sampleReady && M.totalMbps > 0.05 ? M.offloadPct.toFixed(1) + '%' : '—')")
topology=topology.replace("st.offload_bound || 0","Number.isFinite(st.offload_bound) ? st.offload_bound : '—'").replace("st.offload_total || 0","Number.isFinite(st.offload_total) ? st.offload_total : '—'")
# Terminal labels and animations consume the same measured projection as
# online terminals; native FE/PPE path split remains explicitly estimated.
topology=topology.replace("(_st.latest.clients || []).slice(0, 5)","pgMeasuredClients(_st.latest.clients).slice(0, 5)")
topology=topology.replace("pgMapRate(c.totalRate)","pgClientRate(c)")
topology=topology.replace("pgMapRate(M.wanDownMbps)","pgSharedWanRate('d')").replace("pgMapRate(M.wanUpMbps)","pgSharedWanRate('u')")
topology=topology.replace("c.totalRate > 0.05","(pgClientRateValue(c)??0) > 0.05")
topology=topology.replace("c.totalRate, cWarn","pgClientRateValue(c), cWarn").replace("c.totalRate, cWifi","pgClientRateValue(c), cWifi").replace("c.totalRate, cHw","pgClientRateValue(c), cHw")
s=s[:begin]+topology+s[end:]
# Native downstream client table only. Leave actual per-flow rows and
# the engine diagnostics unmodified.
once("var fClients = clients.filter(function(c) {","var fClients = pgMeasuredClients(clients).filter(function(c) {")
begin=s.index("var maxCliRate = Math.max(0.1")
end=s.index("// 2.",begin)
client_table=s[begin:end]
client_table=client_table.replace("c.totalRate", "(pgClientRateValue(c)??0)")
client_table=client_table.replace("Math.max(3, Math.round", "Math.max(0, Math.round")
client_table=client_table.replace("fmtRate(c.downMbps)","pgClientRate(c,'down')").replace("fmtRate(c.upMbps)","pgClientRate(c,'up')")
client_table=client_table.replace("fmtBytes(c.totalBytes)","pgClientVolume(c)+' · '+pgClientCoverage(c)")
s=s[:begin]+client_table+s[end:]
# Native wired-only diagnostic label shares the measured WAN source;
# preserve the unrelated Wi-Fi queue IQ/OQ label.
once("if (elC4Q) elC4Q.textContent = '\\u2193 ' + fmtRate(M.wanDownMbps) + ' / \\u2191 ' + fmtRate(M.wanUpMbps);","if (elC4Q) elC4Q.textContent = '\\u2193 ' + pgSharedWanRate('d') + ' / \\u2191 ' + pgSharedWanRate('u');")


# Do not let native placeholder gauges imply a measured CPU frequency or
# hardware offload percentage before data arrives.
once("'style': 'width:50%;background:var(--anpu-ok)'", "'style': 'width:0%;background:var(--anpu-ok)'")
once("if (elFreqFill && fs.max > 0) {","if (elFreqFill && fs.max > 0 && fs.freq > 0) {")
once("elFreqFill.style.background = fs.oc ? 'var(--anpu-warn)' : 'var(--anpu-ok)';\n\t}","elFreqFill.style.background = fs.oc ? 'var(--anpu-warn)' : 'var(--anpu-ok)';\n\t} else if (elFreqFill) { elFreqFill.style.width='0%'; }")
once("'class': 'anpu-badge ' + (st.npu_loaded ? 'anpu-badge-ok' : 'anpu-badge-err') }, st.npu_loaded ? _('Active') : _('Not Active')","'class': 'anpu-badge ' + (st.npu_loaded===true ? 'anpu-badge-ok' : st.npu_loaded===false ? 'anpu-badge-err' : 'anpu-badge-off') }, st.npu_loaded===true ? _('Active') : st.npu_loaded===false ? _('Not Active') : _('Unknown')")
once("elNpuBadge.className = 'anpu-badge ' + (st.npu_loaded ? 'anpu-badge-ok' : 'anpu-badge-err');\n\t\telNpuBadge.textContent = st.npu_loaded ? _('Active') : _('Not Active');","elNpuBadge.className = 'anpu-badge ' + (st.npu_loaded===true ? 'anpu-badge-ok' : st.npu_loaded===false ? 'anpu-badge-err' : 'anpu-badge-off');\n\t\telNpuBadge.textContent = st.npu_loaded===true ? _('Active') : st.npu_loaded===false ? _('Not Active') : _('Unknown');")
once("'id': 'anpu-kpi-off', 'class': 'anpu-badge anpu-badge-ok' }, '100%'","'id': 'anpu-kpi-off', 'class': 'anpu-badge anpu-badge-off' }, '—'")
once("if (elKRate) elKRate.textContent = fmtRate(M.totalMbps);","if (elKRate) elKRate.textContent = M.sampleReady ? fmtRate(M.totalMbps) : '—';")
once("if (elKPps) elKPps.textContent = M.totalPpsK.toFixed(1) + ' Kpps';","if (elKPps) elKPps.textContent = M.sampleReady ? M.totalPpsK.toFixed(1) + ' Kpps' : '—';")
once("if (M.totalMbps < 0.05 && !(st.offload_bound > 0)) {","if (!M.sampleReady) { elKOff.textContent='—'; elKOff.className='anpu-badge anpu-badge-off'; } else if (M.totalMbps < 0.05 && !(st.offload_bound > 0)) {")
once("elHwB.style.width = M.offloadPct.toFixed(1) + '%';\n\t\telCpuB.style.width = (100 - M.offloadPct).toFixed(1) + '%';","elHwB.style.width = M.sampleReady && M.totalMbps>0.05 ? M.offloadPct.toFixed(1) + '%' : '0%';\n\t\telCpuB.style.width = M.sampleReady && M.totalMbps>0.05 ? (100 - M.offloadPct).toFixed(1) + '%' : '0%';")
# A zero-rate idle sample must not claim an observed 100% offload ratio.

once("if (elBnd) elBnd.textContent = String(st.offload_bound || 0);","if (elBnd) elBnd.textContent = Number.isFinite(st.offload_bound) ? String(st.offload_bound) : '—';")
once("elSirq.textContent = M.sirqPct.toFixed(1) + '%';","elSirq.textContent = M.cpuSampleReady ? M.sirqPct.toFixed(1) + '%' : '—';")
# Native semantic colors remain available under other themes.
for old,new in [("var cLocal = hasWifi ? cWifi : '#0284c7';","var cLocal = hasWifi ? cWifi : 'var(--pg-direct,#0284c7)';")]:
 once(old,new)
for old,new in [('#16a34a','var(--pg-ppe,#16a34a)'),('#22c55e','var(--pg-ppe,#22c55e)'),('#d97706','var(--pg-cpu,#d97706)'),('#f59e0b','var(--pg-cpu,#f59e0b)'),('#9333ea','var(--pg-direct,#9333ea)'),('#c084fc','var(--pg-direct,#c084fc)')]:
 # Replace only palette declarations; no tuning behavior changes.
 for prop in ('ok','warn','wifi'):
  s=s.replace('--anpu-'+prop+':'+old,'--anpu-'+prop+':'+new)
s=s.replace('.anpu-badge-ok{background:#16a34a;color:#fff}', '.anpu-badge-ok{background:var(--pg-surface2,#16a34a);color:var(--pg-ppe,#fff)}')
s=s.replace('.anpu-badge-wifi{background:#9333ea;color:#fff}', '.anpu-badge-wifi{background:var(--pg-surface2,#9333ea);color:var(--pg-direct,#fff)}')

# PSE/GDM hardware counters are lifetime counters. Alert only on a comparable
# adjacent sample, retaining a neutral historical count. Reboot/reset/wrap and
# duplicate/missing timestamps establish a new baseline instead of spiking.
once("function pushHist(arr, v) {", """function counterStep(cur, prev, comparable) {
\treturn comparable && Number.isSafeInteger(cur) && cur >= 0 && Number.isSafeInteger(prev) && prev >= 0 && cur >= prev ? cur-prev : null;
}
function queueCongested(p) { return Number(p.iq) >= 64 || Number(p.oq) >= 64; }
function dropLine(total, step) { return _('Cumulative drops: %s').format(fmtK(total)) + ' · ' + _('New: %s').format(step == null ? '—' : fmtK(step)); }
function pushHist(arr, v) {""")
once("var smacMap = st.smac_map || {};", """var counterComparable = curTsMs > 0 && prevTsMs > 0 && curTsMs > prevTsMs;
\tvar smacMap = st.smac_map || {};""")
once("gdmRates[id] = { txMbps: txM, rxMbps: rxM, pps: pps, tx: txPkt, rx: rxPkt, drop: (cur.tx_drop || 0) + (cur.rx_drop || 0) };", """var txDropStep = counterStep(cur.tx_drop, pre && pre.tx_drop, counterComparable);
\t\tvar rxDropStep = counterStep(cur.rx_drop, pre && pre.rx_drop, counterComparable);
\t\tgdmRates[id] = { txMbps: txM, rxMbps: rxM, pps: pps, tx: txPkt, rx: rxPkt, drop: (cur.tx_drop || 0) + (cur.rx_drop || 0), dropStep: txDropStep == null || rxDropStep == null ? null : txDropStep + rxDropStep };""")
once("""var psePorts = Array.isArray(fe && fe.pse_ports) ? fe.pse_ports : [];
\tvar totalDrops = 0;
\tpsePorts.forEach(function(p) { if (p.port !== 7) totalDrops += (p.drops || 0); });
\tvar p7 = psePorts[7] || { iq: 0, oq: 0, drops: 0, stalled: false };""", """var lastPsePorts = Array.isArray(prevFe && prevFe.pse_ports) ? prevFe.pse_ports : [];
\tvar psePorts = (Array.isArray(fe && fe.pse_ports) ? fe.pse_ports : []).map(function(p) {
\t\tvar previous = lastPsePorts.find(function(q) { return q.port === p.port; });
\t\treturn Object.assign({}, p, { dropStep: p.port === 7 ? null : counterStep(p.drops, previous && previous.drops, counterComparable) });
\t});
\tvar p7 = psePorts.find(function(p) { return p.port === 7; }) || { iq: 0, oq: 0, drops: 0, stalled: false };""")
once("p7: p7, psePorts: psePorts, totalDrops: totalDrops,","p7: p7, psePorts: psePorts,")
# Aggregate the same visible hardware ports in the KPI and queue matrix.
once("""if (elDrp) {
\t\telDrp.textContent = _('Drops: %s').format(fmtK(M.totalDrops));
\t\telDrp.style.color = M.totalDrops > 0 ? 'var(--anpu-err)' : '';
\t}""","""var gdm3En = Array.isArray(fe.gdm_meta) && fe.gdm_meta.some(function(m) { return m.id === 3 && m.enabled; });
\tvar pseVisible = M.psePorts.filter(function(p) {
\t\tif (p.port === 7) return false;
\t\tif (p.port === 3) return !!(hasWifi && (fe.wed_active || st.wed_active)) || gdm3En;
\t\treturn true;
\t});
\tvar pseTotal = pseVisible.reduce(function(n,p) { return n + (p.drops || 0); }, 0);
\tvar pseNew = pseVisible.reduce(function(n,p) { return n + (p.dropStep || 0); }, 0);
\tvar pseReady = pseVisible.length > 0 && pseVisible.every(function(p) { return p.dropStep != null; });
\tif (elDrp) {
\t\telDrp.textContent = pseVisible.length ? dropLine(pseTotal, pseNew > 0 || pseReady ? pseNew : null) : '—';
\t\telDrp.style.color = pseNew > 0 ? 'var(--anpu-err)' : '';
\t}""")
once("""var gdmDropSum = 0;
\t\tactiveGdmMeta.forEach(function(m) { gdmDropSum += ((M.gdmRates[m.id] || {}).drop || 0); });""","""var gdmDropSum = 0, gdmNew = 0;
\t\tactiveGdmMeta.forEach(function(m) { var r=M.gdmRates[m.id] || {}; gdmDropSum += r.drop || 0; gdmNew += r.dropStep || 0; });""")
once("""gdmDropSum > 0 ? _('Drops: %s').format(fmtK(gdmDropSum)) : _('%d active').format(activeGdmMeta.length);""","""gdmNew > 0 ? _('New: %s').format(fmtK(gdmNew)) : _('%d active').format(activeGdmMeta.length);
\t\t\telC4Chip.title = dropLine(gdmDropSum, activeGdmMeta.length && activeGdmMeta.every(function(m){return M.gdmRates[m.id] && M.gdmRates[m.id].dropStep != null;}) || gdmNew > 0 ? gdmNew : null);""")
once("gdmDropSum > 0 ? 'anpu-badge-err' : 'anpu-badge-ok'","gdmNew > 0 ? 'anpu-badge-err' : 'anpu-badge-ok'")
once("var hasDrop = (gr.drop || 0) > 0;","var hasDrop = (gr.dropStep || 0) > 0;")
once("hasDrop ? _('Drop %s').format(fmtK(gr.drop)) : rateTxt","hasDrop ? _('New: %s').format(fmtK(gr.dropStep)) : rateTxt")
once("""bandsEl.appendChild(E('div', { 'class': 'anpu-band-card', 'style': 'padding:7px 10px' }""","""bandsEl.appendChild(E('div', { 'class': 'anpu-band-card', 'style': 'padding:7px 10px', 'title': dropLine(gr.drop || 0, gr.dropStep) }""")
once("""var gdm3En = Array.isArray(fe.gdm_meta) && fe.gdm_meta.some(function(m) { return m.id === 3 && m.enabled; });
\t\tM.psePorts.filter(function(p) {
\t\t\tif (p.port === 7) return false;
\t\t\tif (p.port === 3) return !!(hasWifi && (fe.wed_active || st.wed_active)) || gdm3En;
\t\t\treturn true;
\t\t}).forEach(function(p) {""","""pseVisible.forEach(function(p) {""")
once("var hot = (p.drops || 0) > 0 || p.iq >= 64;","var hot = (p.dropStep || 0) > 0 || queueCongested(p);")
once("""p.drops > 0 ? E('div', { 'class': 'anpu-mono', 'style': 'color:var(--anpu-err);font-weight:600;margin-top:1px' }, _('Drop %s').format(fmtK(p.drops))) : null""","""p.drops > 0 ? E('div', { 'class': 'anpu-mono anpu-pse-drops', 'style': 'color:' + ((p.dropStep || 0) > 0 ? 'var(--anpu-err)' : 'var(--anpu-muted)') + ';margin-top:1px;overflow-wrap:anywhere' }, _('Cumulative: %s').format(fmtK(p.drops)) + ' · ' + _('New: %s').format(p.dropStep == null ? '—' : fmtK(p.dropStep))) : null""")
once("""var bad = M.totalDrops > 0 || (hasWifi && M.p7.stalled);
\t\tmh.textContent = !M.psePorts.length ? _('Unknown') : bad ? _('Congestion / Drops') : _('All Healthy');
\t\tmh.style.color = !M.psePorts.length ? 'var(--anpu-muted)' : bad ? 'var(--anpu-err)' : 'var(--anpu-ok)';""","""var bad = pseNew > 0 || pseVisible.some(queueCongested) || (hasWifi && M.p7.stalled);
\t\tmh.textContent = bad ? _('Congestion / Drops') : !pseReady ? _('Waiting for sample') : _('All Healthy');
\t\tmh.style.color = bad ? 'var(--anpu-err)' : !pseReady ? 'var(--anpu-muted)' : 'var(--anpu-ok)';""")
once("E('span', { 'id': 'anpu-kpi-drops' }, _('Drops: %s').format('0'))","E('span', { 'id': 'anpu-kpi-drops' }, '—')")
once("E('span', { 'id': 'anpu-pse-health', 'style': 'font-size:11.5px;font-weight:600' }, _('All Healthy'))","E('span', { 'id': 'anpu-pse-health', 'style': 'font-size:11.5px;font-weight:600;color:var(--anpu-muted)' }, _('Waiting for sample'))")

# Replace experimental raw-PLL UI (including old stress/boot profile)
# with native kernel cpufreq maximum slider. No raw PLL writes exposed.
# Keep rated governor/min/max control and telemetry.
begin=s.index('function renderStressPanel() {')
end=s.index('function updateCpuAccess(st) {',begin)
s=s[:begin]+(Path(__file__).parent/'npu-cpu-trial.js').read_text()+'\n'+s[end:]
# The removed view was the only consumer of these legacy raw-PLL and
# volatile test/boot-profile RPCs. Remove their declarations too.
for name in ('callArmOverclock','callSetOverclock','callTestOverclock','callStressStatus','callStopStress','callBootProfile','callConfirmBootProfile'):
 line=next(x for x in s.splitlines(keepends=True) if x.startswith('var '+name+' = rpc.declare('))
 once(line,'')
begin=s.index('function ocLimits(st) {')
end=s.index('function ensureOk(r) {',begin)
s=s[:begin]+s[end:]
begin=s.index('function ocReason(st) {')
end=s.index('function renderOcControls(st) {',begin)
# Preserve the new qualification comment with the replacement module.
s=s[:begin]+s[end:]
p.write_text(s)
