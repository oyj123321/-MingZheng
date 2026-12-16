"""Browser exercise with fictional sign-offs and answers in an ephemeral database only."""
import json
import logging
import os
from pathlib import Path
import tempfile
import threading
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import app

def run():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as td,sync_playwright() as pw:
        app.app.config['DB']=str(Path(td)/'temporary.sqlite')
        app.init()
        server=make_server('127.0.0.1',0,app.app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        browser=pw.chromium.launch()
        p=browser.new_page(viewport={'width':1440,'height':950})
        p.set_default_timeout(6000)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('dialog',lambda d:d.accept())
        p.goto('http://127.0.0.1:'+str(server.server_port))
        p.get_by_text('教师审定 ↗',exact=True).click()
        def tab(name):p.click('[data-page='+name+']')
        def wait(sel,text):
            p.wait_for_function('([s,t])=>document.querySelector(s).textContent.includes(t)',arg=[sel,text])
        wait('#state','待审核')
        if os.getenv('MZ_TEACH_PNG'):p.screenshot(path=os.environ['MZ_TEACH_PNG'],full_page=True)
        tab('blind')
        assert p.is_disabled('#save')
        tab('rules')
        p.fill('#author','TEST')
        p.select_option('#priority','补核')
        for i in range(4):p.select_option('#vote'+str(i),'通过')
        for k in ('source','location','excerpt','reason'):p.fill('#'+k,'合成演示')
        p.click('#approve')
        wait('#state','通过 #1')
        tab('blind')
        for n in range(30):
            p.select_option('#conflict','yes' if n%2 else 'no')
            p.select_option('#action','补核' if n%2 else '转交')
            p.fill('#note','测试占位')
            p.click('#save')
            p.wait_for_function('n=>document.querySelector("#progress").value===n',arg=n+1)
            if n==0:
                p.reload()
                p.wait_for_selector('#vote0')
                p.fill('#author','TEST')
                tab('blind')
                assert p.input_value('#note')=='测试占位'
                p.locator('#numbers button').nth(1).click()
        p.click('#freeze')
        wait('#gate','已锁定')
        assert p.is_disabled('#save')
        tab('report')
        p.click('#score')
        wait('#scores','漏检')
        assert p.is_disabled('#score') and p.locator('#scores tr').count()==31
        assert '加冰块' in p.inner_text('#textMetrics')
        with p.expect_download() as exp:p.click('#export')
        dest=Path(td)/'packet.json'
        exp.value.save_as(dest)
        audit=json.loads(dest.read_text('utf8'))
        assert audit['report']['lock']==audit['packet']['hash']
        assert audit['report']['n']==len(audit['label_history'])==30
        p.set_viewport_size(dict(width=390,height=840))
        for name in ('report','blind','rules'):
            tab(name)
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),name
        p.click('#flow')
        p.wait_for_selector('#policy option[value="1"]',state='attached')
        assert p.input_value('#policy')=='1'
        p.click('#run')
        wait('#assessment','已审教学规则 #1')
        assert not errors,errors
        browser.close()
        server.shutdown()
        print('Teaching 1.7: review, 30 labels, replay, freeze, scoring, export, layout and reviewed run OK')

if __name__=='__main__':run()
