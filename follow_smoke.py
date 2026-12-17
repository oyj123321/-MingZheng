"""Browser acceptance using only temporary fictitious records. Live mode is read-only."""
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
    live=os.environ.get('MZ19_LIVE')=='1'
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as temp,sync_playwright() as pw:
        if live:
            url='http://127.0.0.1:5191'
        else:
            app.app.config['DB']=str(Path(temp)/'temp.sqlite')
            app.init()
            server=make_server('127.0.0.1',0,app.app,threaded=True)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            url='http://127.0.0.1:'+str(server.server_port)
        browser=pw.chromium.launch()
        p=browser.new_page(viewport={'width':1440,'height':960})
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('dialog',lambda d:d.accept())
        p.set_default_timeout(10000)
        assert p.goto(url).ok
        p.locator('a.badge').click()
        p.wait_for_selector('#rows details')
        assert p.locator('#rows details').count()==2
        assert '0 / 2' in p.inner_text('#warning')
        p.select_option('#filter','all')
        assert p.locator('#rows details').count()==60
        p.set_viewport_size({'width':390,'height':844})
        assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
        p.set_viewport_size({'width':1440,'height':960})
        if live:
            info=p.request.get(url+'/api/deployment21').json()
            assert info['mode']=='live' and info['vision'] and info['version']=='2.1.3.2'
            print(info)
            assert p.goto(url+'/static/attribution.html?run=3').ok
            p.get_by_text('证据溯源与移除实验',exact=True).wait_for()
            assert p.goto(url+'/static/flow.html?case=4&run=3').ok
            p.wait_for_selector('#follow')
            assert '历史记录' in p.inner_text('#follow')
            assert p.locator('#photo img').evaluate('e=>e.naturalWidth>0')
            assert p.goto(url+'/static/teaching.html').ok
            assert p.goto(url+'/static/atlas.html').ok
        else:
            p.goto(url+'/static/flow.html?case=2&goal=A10')
            p.wait_for_function("document.querySelector('#cases').value==='2'")
            p.click('#run')
            p.wait_for_selector('#follow .primary')
            p.click('#follow .primary')
            p.fill('#follow input','我怕冷，喜欢喝热水。')
            p.get_by_text('保存回答并重新核查',exact=True).click()
            p.wait_for_function("document.querySelector('#identity').textContent.includes('v2')")
            p.click('#follow .primary')
            p.wait_for_selector('#follow blockquote')
            assert '怕冷' in p.inner_text('#text mark')
            p.fill('#who','TEST')
            p.click('form button')
            p.wait_for_selector('#assessment button.checked')
            p.locator('#assessment button').nth(1).click()
            p.click('form button')
            p.wait_for_function("document.querySelector('#follow').textContent.includes('前提齐全')")
            p.reload()
            p.wait_for_function("document.querySelector('#follow').textContent.includes('前提齐全')")
            p.select_option('#runs',index=1)
            p.wait_for_function("document.querySelector('#status').textContent.includes('只读')")
            assert not p.locator('#follow input').count()
        assert not errors,errors
        browser.close()
        if not live:server.shutdown()
        print('v1.9 browser OK',url)

if __name__=='__main__':run()
