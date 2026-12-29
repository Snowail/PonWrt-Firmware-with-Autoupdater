#!/usr/bin/env python3
"""Render installed sysauth Ucode from the real ARM64 runtime offline.
The dispatcher and cookies are independently tested by live-graphite.py.
"""
import argparse,html,json,re,subprocess,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
P=Path(__file__).resolve().parents[1]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--rootfs',type=Path,required=True);ap.add_argument('--qemu',type=Path,required=True);ap.add_argument('--chromium',required=True);ap.add_argument('--screenshots',type=Path,required=True);a=ap.parse_args()
    a.screenshots.mkdir(parents=True,exist_ok=True)
    root=a.rootfs;native=root/'www/luci-static'
    style=P/'overlay/www/luci-static/ponwrt/style.css'
    raw=(P/'overlay/usr/share/ucode/luci/template/themes/ponwrt/sysauth.ut').read_text()
    with tempfile.TemporaryDirectory() as td:
        temp=Path(td);code=temp/'sysauth-fixture.ut'
        # Real ARM64 Ucode template + HTML encoder; substitute only the
        # environment/outer includes supplied by the native dispatcher.
        prefix='{% import { entityencode } from "html"; import {load_catalog,change_catalog,translate} from "luci.core"; load_catalog("zh-cn",directory); change_catalog("zh-cn"); function _(s){return translate(s)||s;} function include(name,scope){} %}'
        code.write_text(prefix+raw)
        def render(user='root',fail=False,extra=False):
            scope=dict(directory=str(root/'usr/lib/lua/luci/i18n'),duser=user,fuser='fixture-denied' if fail else None,auth_fields=[{'name':'fixture_otp','label':'验证码','type':'text','autocomplete':'one-time-code','required':True}] if extra else None,auth_message=None,auth_html=None,auth_assets=None,auth_plugin=None)
            scopefile=temp/'scope.json';scopefile.write_text(json.dumps(scope,ensure_ascii=False))
            body=subprocess.check_output([str(a.qemu),'-L',str(root),str(root/'usr/bin/ucode'),'-L',str(root/'usr/lib/ucode'),'-T','-F',str(scopefile),str(code)]).decode()
            return '<!doctype html><html lang="zh-cn" data-darkmode="true"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>PonWrt</title><link rel="stylesheet" href="/native.css"><link rel="stylesheet" href="/graphite.css"></head><body class="lang_zh-cn ponwrt-graphite">'+body+'</body></html>'
        document=render(); assert 'name="luci_username"' in document and 'name="luci_password"' in document
        assert '&#60;img' in render('<img onerror="alert(1)">')
        assert 'name="fixture_otp"' in render(extra=True) and 'one-time-code' in render(extra=True)
        assert 'pg-login-feedback' in render(fail=True)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
            page=browser.new_page(viewport={'width':1366,'height':880})
            current={'doc':document};posted=[]
            def route(r):
                from urllib.parse import urlsplit
                p=urlsplit(r.request.url)
                if p.hostname!='ponwrt.test':return r.abort()
                if p.path=='/native.css':return r.fulfill(content_type='text/css',body=(native/'bootstrap/cascade.css').read_bytes())
                if p.path=='/graphite.css':return r.fulfill(content_type='text/css',body=style.read_bytes())
                if r.request.method=='POST':posted.append(r.request.post_data);return r.fulfill(content_type='text/html; charset=utf-8',body=render(fail=True))
                return r.fulfill(content_type='text/html; charset=utf-8',body=current['doc'])
            page.route('**/*',route)
            for w,h,theme in [(1366,880,'dark'),(390,844,'dark'),(768,900,'light'),(1920,1080,'dark')]:
                page.set_viewport_size({'width':w,'height':h});page.goto('http://ponwrt.test/');page.evaluate("document.documentElement.dataset.darkmode="+json.dumps('false' if theme=='light' else 'true'))
                card=page.locator('.pg-login-card').bounding_box();assert card
                assert abs(card['x']+card['width']/2-w/2)<5,card
                assert abs(card['y']+card['height']/2-h/2)<23,card
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
                page.screenshot(path=str(a.screenshots/f'graphite-login-{w}-{theme}.png'))
            page.locator('#luci_username').fill('fixture-root');page.locator('#luci_password').fill('fixture-password');page.locator('#luci_password').press('Enter')
            page.wait_for_selector('.pg-login-feedback')
            assert posted==['luci_username=fixture-root&luci_password=fixture-password'],posted
            browser.close()
    print('PASS native ARM64 Ucode login template, escaped username, extra auth fields, invalid feedback, centered 1366/1920/tablet/phone, native form POST/Enter in Chromium')
if __name__=='__main__':main()
