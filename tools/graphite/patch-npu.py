#!/usr/bin/env python3
# Edit exact prepared upstream NPU JS only; fail closed if its anchors change.
import sys
from pathlib import Path
p=Path(sys.argv[1]); s=p.read_text()
def once(a,b):
 global s
 if s.count(a)!=1: raise ValueError('NPU Graphite anchor changed: '+a[:80])
 s=s.replace(a,b,1)
once("'require ui';","'require ui';\n'require ponwrt.icons as pgIcons';\n'require ponwrt.page as pgPage';\n'require ponwrt.wan-sampler as pgWan';\n'require ponwrt.routes as pgRoutes';")
once("return view.extend({",(Path(__file__).parent/'npu-home.js').read_text()+"\nreturn view.extend({")
once("processSnapshot(st, ppe, fe);\n\n\t\tvar rootEl","processSnapshot(st, ppe, fe);\n\t\tif ((L.env?.dispatchpath||[]).join('/')==='admin/status/ponwrt-home') return pgHome();\n\n\t\tvar rootEl")
once("processSnapshot(d[0] || {}, d[1] || {}, d[2] || {});\n\t\t\tupdateAllDom();","processSnapshot(d[0] || {}, d[1] || {}, d[2] || {});\n\t\t\tif (document.getElementById('pg-client-list')) pgUpdateHome(); else updateAllDom();")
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
s=s[:begin]+topology+s[end:]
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
p.write_text(s)
