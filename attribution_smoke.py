"""Temporary browser test. No real teacher decisions or production database."""
import logging,os,tempfile,threading,json
from pathlib import Path
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import app

def run():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        app.app.config['DB']=str(Path(tmp)/'demo.sqlite')
        app.init()
        server=make_server('127.0.0.1',0,app.app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        b=pw.chromium.launch()
        p=b.new_page(viewport=dict(width=1440,height=940))
        p.set_default_timeout(7500)
        p.on('dialog',lambda d:d.accept())
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.goto('http://127.0.0.1:'+str(server.server_port))
        p.get_by_text('执行图 ↗',exact=True).click()
        p.click('#sample')
        p.wait_for_selector('#photo img')
        p.click('#run')
        # The first image invocation includes a cold PyTorch import on Windows.
        p.wait_for_selector('#assessment strong',timeout=60000)
        def wait(sel,text):p.wait_for_function('([s,t])=>document.querySelector(s).textContent.includes(t)',arg=[sel,text])
        p.locator('#assessment button').nth(1).click()
        p.fill('#who','TEMP')
        p.click('form button')
        p.wait_for_selector('#notes div')
        p.click('#details a')
        p.wait_for_selector('#original mark')
        assert '怕冷' in p.inner_text('#original mark')
        p.fill('#who','TEMP')
        p.fill('#reason','核对虚构材料')
        p.select_option('#verdict','吻合')
        p.click('#check button')
        wait('#checks','吻合')
        if os.getenv('MZ_FLOW_REAL'):
            p.click('[data-key=E001]')
            p.wait_for_selector('#photo img')
            assert '像素框' in p.inner_text('#locator')
        def tab(k):p.click('[data-tab='+k+']')
        tab('experiment')
        for k,v in [('text','候选变化'),('image','不变'),('student','不变')]:
            p.select_option('[data-arm='+k+']',v)
        p.fill('#author','TEMP')
        p.fill('#why','仅有一项已确认，移除后应有变化')
        p.click('#declare button')
        p.wait_for_selector('#score')
        p.reload()
        p.click('#score')
        wait('#locked','3 / 3')
        with p.expect_download() as d:p.click('#export')
        saved=json.loads(d.value.path().read_text('utf8'))
        assert saved['experiments'][0]['report']['summary']['all']['hits']==3
        if os.getenv('MZ_ATTR_PNG'):p.screenshot(path=os.environ['MZ_ATTR_PNG'],full_page=True)
        tab('summary')
        wait('#stats','位置吻合')
        wait('#bench','60 / 60')
        p.set_viewport_size(dict(width=390,height=850))
        for page in ('summary','experiment','origin'):
            tab(page)
            p.wait_for_selector('#'+page)
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),page
        p.click('#back')
        wait('#assessment','已满足 1 / 3 项')
        assert not errors,errors
        print('Attribution: anchors, audit, freeze, replay, summary, export, mobile and return OK')
        b.close()
        server.shutdown()

if __name__=='__main__':run()
