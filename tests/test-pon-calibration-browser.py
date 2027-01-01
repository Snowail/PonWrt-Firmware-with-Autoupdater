#!/usr/bin/env python3
"""Actual shared LuCI DOM for the professional view and ordinary setup step.
All RPCs are inert fixtures; no actual device/partition writes."""
from pathlib import Path
import os, tempfile, shutil
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
STATIC=ROOT/'overlay/www/luci-static/resources'
SOURCES=[(STATIC/p).read_text() for p in ('view/ponwrt/calibration.js','ponwrt/calibration-panel.js','ponwrt/calibration-legacy.js')]

def setup(br,*,wizard=False,actual_wizard=False,width=1440,route_write=True,cal_write=True,assessment='online',direct=False,unsupported=False,delayed=False,generic=None,migration_verified=None):
    pg=br.new_page(viewport={'width':width,'height':900},accept_downloads=True)
    errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
    pg.set_content('<html lang=zh><head><meta name=viewport content="width=device-width, initial-scale=1"></head><body></body></html>')
    pg.evaluate("""([src,panelSrc,legacySrc,wizardSrc,opt])=>{
      const E=(tag,a,c)=>{let el=document.createElement(tag);Object.entries(a||{}).forEach(([k,v])=>{if(k==='click')el.addEventListener(k,v);else if(v!==null)el.setAttribute(k,v);});
        (Array.isArray(c)?c:[c]).forEach(o=>{if(o!=null)el.append(o)});return el};
      const dom={content:(x,a)=>x.replaceChildren(...(Array.isArray(a)?a:[a]).filter(o=>o!=null))};
      const ui={addNotification:(_,el,s)=>{el.dataset.notification=s;document.body.appendChild(el)}};
      const L={hasViewPermission:()=>opt.route_write,url:(...k)=>'/'+k.join('/')};const baseclass={extend:x=>x},view=baseclass;
      const direct=opt.direct;window.log=[];window.events=[];window.busy=[];
      const success=(m)=>m==='commit'?{ok:true,target:'bosa',retained:true}:{ok:true,changes:'bosa+ri',direct:direct};
      const rpc={declare:sp=>async(...a)=>{
        window.log.push([sp.method,...a.map(x=>(typeof x==='string'&&x.length>64?'[chunk]':x))]);
        if(sp.object==='session')return opt.cal_write;
        if(sp.object==='ponwrt.setup'){
          if(sp.method==='status')return {supported:true,profile:'nokia_xg-040g-md-ubi',soc:'an7581',pon:{registration:opt.assessment==='online'?'O5':'O1'},wan:{device:'pon0.81',up:'yes',address:'yes',default_route:'yes',dns:'yes'}};
          if(sp.method==='mark')return {ok:true};
        }
        if(sp.method==='status'&&opt.generic)return {ok:true,generic:true,profile:opt.generic.profile,model:opt.generic.model,storage:opt.generic.storage,volumes:opt.generic.volumes,restoreAllowed:opt.generic.storage==='ubi',ready:true};
        if(sp.method==='status')return opt.unsupported?{ok:false,error:'unsupported'}:{ok:true,profile:'nokia_xg-040g-md-ubi',bosa:opt.assessment!=='missing',ri:true,enrolled:opt.assessment==='online',free:direct?0:12,bosa_type:'dynamic',ri_type:'dynamic',ready:opt.assessment==='online',format_valid:opt.assessment==='online'||opt.assessment==='plausible',migration_verified:opt.migration_verified,assessment:opt.assessment,bosa_state:opt.assessment==='missing'?'missing':opt.assessment==='empty'?'empty':'present',ri_state:'present',offline:true,quarantine:opt.assessment==='quarantine',direct_pending:opt.assessment==='quarantine'};
        if(sp.method==='modelBackup'||sp.method==='modelStart')return {ok:true,token:'generic',rollback_bytes:16,before:Object.fromEntries(opt.generic.volumes.map(v=>[v.name,v.size]))};
        if(sp.method==='modelDownload')return {ok:true,bytes:16,hex:'61'.repeat(16)};
        if(sp.method==='modelChunk')return {ok:true};
        if(sp.method==='modelPreview')return a[1]!==opt.generic.profile||a[2]!=='ABCD00112233'||a[3]!=='020102030405'?{ok:false,error:'label_mismatch'}:{ok:true,mode:direct?'direct':'atomic',changes:opt.generic.volumes[0].name,phrase:(direct?'DIRECT ':'')+'RESTORE '+opt.generic.profile+' abcd1234'};
        if(sp.method==='modelCommit')return {ok:true,changes:opt.generic.volumes[0].name,direct};
        if(sp.method==='backup')return {ok:true,token:'raw',bytes:16};
        if(sp.method==='register')return {ok:true,token:'withhold',size:262144,bosa:'1'.repeat(64),ri:'2'.repeat(64)};
        if(sp.method==='start')return direct?{ok:false,error:'needs_recovery'}:{ok:true,target:'bosa',token:'new',expected:'1'.repeat(64),rollback_bytes:16,profile:'nokia_xg-040g-md-ubi'};
        if(sp.method==='legacyStart')return {ok:true,token:'manual',rollback_bytes:16,before_bosa:direct?380928:-1,before_ri:direct?380928:0};
        if(sp.method==='legacyPreview')return direct&&!a[5]?{ok:false,error:'direct_confirm'}:a[2]==='ABCD00112233'?{ok:true,phrase:(direct?'DIRECT ':'')+'RESTORE MD bosa+ri abcd1234',direct:direct,changes:'bosa+ri',masked_mac:'…0405',masked_sn:'ABCD…2233',bosa:'3'.repeat(64),ri:'4'.repeat(64)}:{ok:false,error:'label_mismatch'};
        if(sp.method==='legacyCommit'||sp.method==='commit'){
          if(opt.delayed)return await new Promise(resolve=>window.finishPending=(ok)=>resolve(ok?success(sp.method):{ok:false,error:'direct_interrupted'}));
          return success(sp.method);
        }
        if(sp.method==='legacyChunk'||sp.method==='chunk')return {ok:true};
        if(sp.method==='download'||sp.method==='legacyDownload')return {ok:true,bytes:16,hex:'61'.repeat(16)};
        if(sp.method==='preview')return {ok:true,phrase:'RESTORE bosa 87654321'};
        throw Error('unexpected') }};
      const legacy=new Function('baseclass','dom','E',legacySrc)(baseclass,dom,E);
      const panel=new Function('baseclass','E','dom','ui','rpc','L','legacy',panelSrc)(baseclass,E,dom,ui,rpc,L,legacy);
      if(opt.actual_wizard){
        const page={card:(title,desc,children)=>E('section',{class:'pg-card'},[E('h3',{},title),E('p',{},desc),...children]),header:(title,desc)=>E('header',{},[E('h2',{},title),E('p',{},desc)])};
        const net={tr:(a,b)=>a,styles:()=>E('style',{}),icon:n=>E('span',{},n),section:(i,t,d,c)=>E('section',{},[E('h3',{},t),E('p',{},d),...c]),facts:r=>E('dl',{},r.flatMap(x=>[E('dt',{},x[0]),E('dd',{},x[1])]))};
        const wan={render:()=>E('div',{},'WAN fixture only')};
        const actual=new Function('view','rpc','ui','dom','page','net','wan','calibrationPanel','E','L',wizardSrc)(view,rpc,ui,dom,page,net,wan,panel,E,L);
        return actual.load().then(info=>document.body.appendChild(actual.render(info)));
      }
      if(opt.wizard){
        const next=E('button',{id:'next-step',type:'button'},'下一步');
        return panel.load().then(info=>{
          const step=panel.render(info,{wizard:true,onBusy:b=>{window.busy.push(b);next.disabled=b;},onResult:e=>window.events.push(e)});
          document.body.appendChild(step);document.body.appendChild(next);
        });
      }
      // Exercise the actual professional view wrapper, rather than bypassing it.
      const v=new Function('view','calibrationPanel',src)(view,panel);
      return v.load().then(info=>document.body.appendChild(v.render(info)));
    }""",[*SOURCES,read_wizard() if actual_wizard else "",{'wizard':wizard,'actual_wizard':actual_wizard,'route_write':route_write,'cal_write':cal_write,'assessment':assessment,'direct':direct,'unsupported':unsupported,'delayed':delayed,'generic':generic,'migration_verified':migration_verified}])
    return pg,errors

def count(pg,method):
    return pg.evaluate('(method)=>log.filter(x=>x[0]===method).length',method)
def idle(pg):
    pg.wait_for_function("document.querySelector('.ponwrt-calibration-panel').getAttribute('aria-busy')==='false'")
def assert_panel(pg,errors):
    assert not errors,errors
    assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth')
def snapshot(pg,button,td):
    with pg.expect_download() as d:pg.get_by_text(button,exact=True).click()
    assert d.value.suggested_filename.endswith('.pwb')
    f=Path(td)/'current.pwb';d.value.save_as(f);assert f.read_bytes()==b'a'*16
    idle(pg)
    return f

def manual(pg,*,direct,td,delayed=False,fail=False):
    panel=pg.locator('.ponwrt-calibration-panel')
    adv=panel.locator('.ponwrt-calibration-legacy')
    if not adv.get_attribute('open')=='' and not adv.evaluate('(el)=>el.open'):
        adv.locator('summary').click()
    adv.locator('[type=checkbox]').first.check()
    adv.get_by_text('进入旧备份人工恢复').click()
    adv.get_by_text('写前状态：',exact=False).wait_for();idle(pg)
    f=snapshot(pg,'下载旧备份恢复前的完整快照',td)
    adv.locator('input[type=file]').nth(0).set_input_files(str(f))
    # Wrong lengths must stop before any upload; then valid complete padded
    # dynamic-volume originals are normalized using only the FF tail.
    adv.locator('input[type=file]').nth(1).set_input_files({'name':'BOSA.bin','mimeType':'application/octet-stream','buffer':b'G'*262144+b'!'*118784})
    adv.locator('input[type=file]').nth(2).set_input_files({'name':'RI.bin','mimeType':'application/octet-stream','buffer':b'R'*262144+b'\xff'*118784})
    for idx,value in enumerate(['XG-040G-MD','ABCD00112234','02:01:02:03:04:05']):adv.locator('input[type=text]').nth(idx).fill(value)
    adv.locator('input[type=checkbox]').nth(1).check()
    adv.get_by_text('核对原件、铭牌及写前快照').click()
    pg.get_by_text('整卷末尾包含其他数据',exact=False).wait_for();idle(pg)
    assert count(pg,'legacyChunk')==0
    adv.locator('input[type=file]').nth(1).set_input_files({'name':'BOSA.bin','mimeType':'application/octet-stream','buffer':b'G'*262144+b'\xff'*118784})
    if direct:
        adv.get_by_text('核对原件、铭牌及写前快照').click()
        pg.get_by_text('没有足够暂存空间。仅可在高级恢复中明确接受直接写入的额外风险。').wait_for();idle(pg)
        adv.locator('input[type=checkbox]').nth(2).check()
    adv.get_by_text('核对原件、铭牌及写前快照').click()
    pg.get_by_text('铭牌与 RI 不匹配，请核对本机备份。').wait_for();idle(pg)
    assert count(pg,'legacyCommit')==0
    adv.locator('input[type=text]').nth(1).fill('ABCD00112233')
    adv.get_by_text('核对原件、铭牌及写前快照').click()
    b=adv.get_by_text('确认恢复旧原件并回读',exact=True);b.wait_for();idle(pg)
    b.click();idle(pg);assert count(pg,'legacyCommit')==0
    adv.locator('input[type=text]').nth(3).fill(('DIRECT ' if direct else '')+'RESTORE MD bosa+ri abcd1234')
    adv.locator('input[type=checkbox]').nth(3 if direct else 2).check()
    if direct:
        b.click();idle(pg);assert count(pg,'legacyCommit')==0
        adv.locator('input[type=checkbox]').nth(4).check()
    b.click()
    if delayed:
        pg.wait_for_function('typeof window.finishPending==="function"')
        assert pg.get_by_role('button',name='下一步',exact=True).is_disabled()
        assert panel.get_attribute('aria-busy')=='true'
        assert pg.locator('.ponwrt-calibration-panel input[type=radio]').first.is_disabled()
        pg.evaluate('(ok)=>finishPending(ok)',not fail)
    idle(pg)
    assert count(pg,'legacyCommit')==1
    if not fail:
        adv.get_by_text('bosa+ri 已直接更新并完整回读。' if direct else 'bosa+ri 已切换并完整回读。',exact=False).wait_for()
    else:
        pg.get_by_text('恢复写入或回读失败',exact=False).wait_for()
        assert panel.locator('button:not(:disabled)').count()==0

def ordinary(pg,td):
    # Professional standalone still exposes original single-volume path.
    pg.get_by_text('重新校验并导出原件').click();pg.get_by_text('下载 BOSA.bin').wait_for();idle(pg)
    pg.get_by_text('预检本机与当前分区').click();idle(pg)
    f=snapshot(pg,'下载写前备份',td)
    pg.locator('input[type=file]').nth(0).set_input_files(str(f))
    pg.locator('input[type=file]').nth(1).set_input_files({'name':'short.bin','mimeType':'application/octet-stream','buffer':b'!'*4})
    pg.get_by_text('核验两份文件并预览').click();pg.get_by_text('请先选择正确长度的两份文件。').wait_for();idle(pg)
    pg.locator('input[type=file]').nth(1).set_input_files({'name':'BOSA.bin','mimeType':'application/octet-stream','buffer':b'G'*262144})
    pg.get_by_text('核验两份文件并预览').click();b=pg.get_by_text('确认写入并回读',exact=True);b.wait_for();idle(pg)
    b.click();idle(pg);assert count(pg,'commit')==0
    pg.locator('input[type=text]:visible').fill('RESTORE bosa 87654321')
    pg.locator('section input[type=checkbox]:visible').check()
    b.click();pg.get_by_text('已完成切换和完整回读',exact=False).wait_for();idle(pg);assert count(pg,'commit')==1

def read_wizard():
    p=Path(os.environ.get('WIZARD_SOURCE',STATIC/'view/system/ponwrt-setup.js'))
    return p.read_text()

def actual_wizard_cases(br,td):
    if 'ponwrt.calibration-panel' not in read_wizard():
        print('SKIP actual V4 wizard source not merged in this checkout; standalone/embedded panel tested')
        return
    pg,errors=setup(br,wizard=True,actual_wizard=True,assessment='online')
    next_button=pg.get_by_role('button',name='下一步',exact=True)
    before=pg.url;next_button.click()
    pg.get_by_text('你现在的情况是哪一种？').wait_for()
    assert pg.get_by_label('保留现有校准，不需要恢复').is_checked()
    assert not pg.get_by_text('进入旧备份人工恢复').is_visible()
    next_button.click();pg.get_by_text('确认光路',exact=True).last.wait_for()
    assert pg.url==before and count(pg,'legacyCommit')==count(pg,'commit')==0
    assert_panel(pg,errors);pg.close()
    # A verified assistant receipt adds context; it does not advance the
    # wizard or remove the existing manual restore path.
    for width in [360,1440]:
        pg,errors=setup(br,wizard=True,actual_wizard=True,width=width,assessment='plausible',migration_verified=True)
        next_button=pg.get_by_role('button',name='下一步',exact=True)
        next_button.click()
        pg.get_by_text('已通过刷机助手恢复',exact=True).wait_for()
        assert pg.locator('[aria-current=step]').inner_text().endswith('校准恢复')
        assert pg.get_by_label('保留现有校准，不需要恢复').is_checked()
        pg.get_by_label('我有这台光猫的原始 BOSA 和 RI，需要恢复').check()
        assert pg.get_by_text('进入旧备份人工恢复').is_visible()
        assert count(pg,'legacyStart')==count(pg,'legacyCommit')==count(pg,'commit')==0
        assert_panel(pg,errors);pg.close()
    for assessment,verified in [('plausible',None),('plausible','true'),('empty',True),('quarantine',True)]:
        pg,errors=setup(br,wizard=True,actual_wizard=True,assessment=assessment,migration_verified=verified)
        pg.get_by_role('button',name='下一步',exact=True).click()
        pg.get_by_text('你现在的情况是哪一种？').wait_for()
        assert not pg.get_by_text('已通过刷机助手恢复',exact=True).is_visible()
        assert_panel(pg,errors);pg.close()
    pg,errors=setup(br,wizard=True,actual_wizard=True,assessment='empty',direct=True,delayed=True)
    before=pg.url;pg.get_by_role('button',name='下一步',exact=True).click()
    pg.get_by_label('我有这台光猫的原始 BOSA 和 RI，需要恢复').check()
    manual(pg,direct=True,td=td,delayed=True)
    assert pg.get_by_text('校准回读成功',exact=False).is_visible()
    assert pg.url==before
    assert pg.get_by_role('button',name='下一步',exact=True).is_enabled()
    assert_panel(pg,errors);pg.close()
    pg,errors=setup(br,wizard=True,actual_wizard=True,assessment='empty',direct=True,delayed=True)
    pg.get_by_role('button',name='下一步',exact=True).click()
    pg.get_by_label('我有这台光猫的原始 BOSA 和 RI，需要恢复').check()
    manual(pg,direct=True,td=td,delayed=True,fail=True)
    assert pg.get_by_text('请保持光纤断开，按校准恢复指引完成维修。',exact=True).is_visible()
    assert pg.get_by_role('button',name='下一步',exact=True).is_disabled()
    assert pg.get_by_label('保留现有校准，不需要恢复').is_disabled()
    assert_panel(pg,errors);pg.close()
    print('PASS actual V4 first-setup view with real shared calibration component, inline/no route jumps and busy navigation')

def modeled_cases(br,td):
    def vol(n,size,cap=None):
        return dict(name=n,size=size,cap=cap or size,bytes=size,kind='dynamic',healthy=True)
    factory=dict(profile='fiberhome_hg5382a',model='FiberHome HG5382A',storage='ubi',volumes=[vol('factory',1048576,1142784)])
    pair=dict(profile='fiberhome_hg5580a-ubi',model='FiberHome HG5580A (UBI)',storage='ubi',volumes=[vol('bosa',380928),vol('ri',380928)])
    stock=dict(profile='nokia_xg-040g-mf',model='Nokia XG-040G-MF',storage='mtd',volumes=[vol('bosa',262144),vol('ri',262144)])
    for item,direct in [(factory,True),(pair,False)]:
        pg,errors=setup(br,wizard=True,width=360,generic=item,direct=direct)
        pg.get_by_text(item['model'],exact=True).wait_for()
        panel=pg.locator('.ponwrt-calibration-panel')
        assert 'BOSA 保存光模块' not in panel.inner_text()
        pg.get_by_text('读取并生成备份',exact=True).click()
        pg.get_by_text('下载完整快照',exact=True).wait_for();idle(pg)
        rb=snapshot(pg,'下载完整快照',td)
        assert count(pg,'modelCommit')==0
        panel.locator('details summary').click()
        panel.get_by_label('我确认所选文件来自手中这台光猫，并保留原始备份').check()
        panel.get_by_text('开始高级恢复',exact=True).click()
        panel.get_by_text('下载写前完整快照',exact=True).wait_for();idle(pg)
        rb=snapshot(pg,'下载写前完整快照',td)
        panel.get_by_label('重新选回刚下载的快照').set_input_files(str(rb))
        for i,v in enumerate(item['volumes']):
            f=Path(td)/f"{v['name']}.bin";f.write_bytes(b'x'*v['size'])
            panel.locator('input[type=file]').nth(i+1).set_input_files(str(f))
        panel.get_by_label('机型标识',exact=True).fill(item['profile'])
        panel.get_by_label('机身 PON SN').fill('ABCD00112233')
        panel.get_by_label('机身 MAC').fill('020102030405')
        panel.get_by_label('实体标签已核对，所有原件来自本机').check()
        if direct:panel.get_by_label('若无足够暂存空间，允许直接更新健康的现有动态卷（断电可能损坏原卷）').check()
        panel.get_by_text('核验快照、原件及铭牌',exact=True).click()
        panel.get_by_label('恢复确认文本').wait_for();idle(pg)
        panel.get_by_label('恢复确认文本').fill(('DIRECT ' if direct else '')+'RESTORE '+item['profile']+' abcd1234')
        panel.get_by_label('已断开光纤，并确认恢复本机原件').check()
        if direct:panel.get_by_label('再次确认直接更新及不可自动回滚风险').check()
        panel.get_by_text('确认恢复并完整回读',exact=True).click()
        panel.get_by_text('恢复完成，已通过完整回读',exact=False).wait_for();idle(pg)
        assert count(pg,'modelCommit')==1 and pg.evaluate("events.some(e=>e.kind==='restored')")
        assert_panel(pg,errors);pg.close()
    pg,errors=setup(br,generic=stock,width=360)
    pg.get_by_text('原厂 MTD 分区布局（仅备份）').wait_for()
    assert pg.locator('.ponwrt-calibration-panel input[type=file]').count()==0
    assert pg.get_by_text('开始高级恢复',exact=True).count()==0
    pg.get_by_text('读取并生成备份',exact=True).click();pg.get_by_text('下载完整快照',exact=True).wait_for();idle(pg)
    snapshot(pg,'下载完整快照',td);assert count(pg,'modelStart')==count(pg,'modelCommit')==0
    assert_panel(pg,errors);pg.close()
    pg,errors=setup(br,generic=factory,cal_write=False,width=360)
    assert pg.locator('.ponwrt-calibration-panel button').count()==0
    assert_panel(pg,errors);pg.close()
    print('PASS model-specific factory/pair advanced flow, direct confirm, stock MTD read-only backup, and ACL')
def run():
    with sync_playwright() as w:
        br=w.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'),headless=True,args=['--no-sandbox'])
        with tempfile.TemporaryDirectory() as td:
            pg,errors=setup(br)
            snapshot(pg,'导出当前完整双卷快照',td);ordinary(pg,td);manual(pg,direct=False,td=td)
            assert_panel(pg,errors);pg.close()
            # Setup-route write permission alone never grants calibration authority.
            for opt in [dict(wizard=True,route_write=True,cal_write=False),dict(wizard=False,route_write=False),dict(wizard=True,unsupported=True)]:
                pg,errors=setup(br,width=360,**opt)
                assert pg.locator('.ponwrt-calibration-panel button').count()==0
                assert pg.locator('.ponwrt-calibration-panel input[type=file]').count()==0
                assert count(pg,'legacyCommit')==count(pg,'commit')==0
                assert_panel(pg,errors);pg.close()
            # Existing working installation defaults to preserve; no writes.
            pg,errors=setup(br,wizard=True,width=360,assessment='online',direct=True)
            keep=pg.get_by_label('保留现有校准，不需要恢复');assert keep.is_checked()
            assert pg.get_by_text('光路已注册',exact=False).is_visible()
            assert not pg.get_by_text('进入旧备份人工恢复').is_visible()
            assert not pg.get_by_text('暂存空间不足',exact=False).is_visible()
            assert pg.get_by_role('button',name='下一步',exact=True).is_enabled()
            snapshot(pg,'导出当前完整双卷快照',td);assert count(pg,'commit')==count(pg,'legacyCommit')==0
            assert pg.evaluate('events.some(e=>e.kind==="backup-offered")');assert_panel(pg,errors);pg.close()
            # Blank or missing data: rescue is a choice; only an explicit
            # restore choice reveals the actual embedded original-file workflow.
            for direct,fail in [(False,False),(True,False),(True,True)]:
                pg,errors=setup(br,wizard=True,width=1440,assessment='empty' if direct else 'missing',direct=direct,delayed=True)
                pg.get_by_label('没有原件或不确定来源，暂不写入').check()
                assert pg.get_by_text('有本机刷机前的完整 NAND 备份时',exact=False).is_visible()
                assert not pg.get_by_text('进入旧备份人工恢复').is_visible()
                assert count(pg,'legacyStart')==0
                pg.get_by_label('我有这台光猫的原始 BOSA 和 RI，需要恢复').check()
                assert pg.locator('.ponwrt-calibration-panel .ponwrt-calibration-legacy').evaluate('(el)=>el.open')
                pg.get_by_text('重新检查 pon0 是否已停用').click();idle(pg)
                assert pg.get_by_text('pon0 已停用',exact=False).is_visible()
                manual(pg,direct=direct,td=td,delayed=True,fail=fail)
                assert pg.get_by_role('button',name='下一步',exact=True).is_enabled()
                if fail: assert pg.evaluate('events.some(e=>e.kind==="write-failed")&&!events.some(e=>e.kind==="restored")')
                else: assert pg.evaluate('events.some(e=>e.kind==="restored")')
                assert pg.evaluate('busy.length>0&&busy[busy.length-1]===false')
                assert_panel(pg,errors);pg.close()
            pg,errors=setup(br,wizard=True,assessment='quarantine')
            assert pg.get_by_label('我有这台光猫的原始 BOSA 和 RI，需要恢复').is_disabled()
            assert not pg.get_by_text('进入旧备份人工恢复').is_visible()
            assert count(pg,'legacyStart')==0;assert_panel(pg,errors);pg.close()
            actual_wizard_cases(br,td)
            modeled_cases(br,td)
        br.close()
    print('PASS native professional view + embedded setup panel: ACL, healthy skip/backup, missing/blank rescue, inline restore, direct double confirmation, pending nav lock, failure, desktop/mobile; all RPCs mocked')
if __name__=='__main__':run()
