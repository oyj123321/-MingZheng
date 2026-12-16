"""Browser regression for case-level evidence and append-only teacher feedback."""
import logging,os,tempfile,threading
from pathlib import Path
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import app

def run():
    os.environ.pop('MZ_PLANNER_PATH',None)
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        app.app.config['DB']=str(Path(tmp)/'test.sqlite')
        app.init()
        server=make_server('127.0.0.1',0,app.app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        b=pw.chromium.launch()
        p=b.new_page(viewport={'width':1440,'height':920})
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('dialog',lambda d:d.accept())
        p.set_default_timeout(30000)
        p.goto('http://127.0.0.1:'+str(server.server_port))
        p.get_by_text('执行图 ↗',exact=True).click()
        p.click('#sample')
        p.wait_for_selector('#photo img')
        p.select_option('#mode','model')
        p.click('#run')
        p.wait_for_selector('.step')
        assert '固定回退' in p.inner_text('#status')
        p.locator('.item',has_text='失眠').first.click()
        assert p.inner_text('#text mark')=='失眠'
        assert '既往' in p.inner_text('#details')
        p.fill('#who','T01')
        p.select_option('#decision','纠正')
        p.fill('textarea','既往描述，当前状态待核。')
        p.click('form button')
        p.wait_for_selector('#notes div')
        p.reload()
        p.wait_for_selector('.step')
        p.locator('.item',has_text='失眠').first.click()
        assert 'T01' in p.inner_text('#notes')
        if os.getenv('MZ_FLOW_REAL'):
            p.locator('.item',has_text='苔色').first.click()
            assert 'SHA-256' in p.inner_text('#details')
        p.select_option('#mode','fixed')
        p.click('#run')
        p.wait_for_function('document.querySelectorAll("#runs option").length===2')
        p.wait_for_function('document.querySelector("#status").textContent.includes("固定清单")')
        p.select_option('#runs',index=1)
        p.wait_for_function('document.querySelector("#status").textContent.includes("固定回退")')
        p.set_viewport_size(dict(width=390,height=830))
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert not errors,errors
        print('Flow: source, review, persistence, history, fallback and layout OK')
        b.close()
        server.shutdown()

if __name__=='__main__':run()
