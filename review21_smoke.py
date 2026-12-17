"""Browser exercise on disposable data. Live checks only navigate."""
import os
import logging
import tempfile
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import app
import experiment21 as exp

def run():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    live=os.getenv('MZ21_LIVE')=='1'
    with tempfile.TemporaryDirectory() as folder,sync_playwright() as pw:
        if live:
            url='http://127.0.0.1:5191'
        else:
            temp=Path(folder)
            exp.generate(temp/'demo',exp.DEV,['fixed','model'],choose=lambda *a:(0,{}))
            app.app.config.update(DB=str(temp/'demo.sqlite'),REPORT21=temp/'demo/progress.json')
            app.init()
            server=make_server('127.0.0.1',0,app.app,threaded=True)
            Thread(target=server.serve_forever,daemon=True).start()
            url='http://127.0.0.1:'+str(server.server_port)
        b=pw.chromium.launch()
        p=b.new_page(viewport=dict(width=1350,height=950))
        errors=[]
        p.on('pageerror',lambda x:errors.append(str(x)))
        p.on('dialog',lambda d:d.accept())
        try:
            p.goto(url)
            p.click('a[href="/static/review21.html"]')
            p.wait_for_selector('#home')
            assert '12 例' in p.inner_text('#meta')
            assert '运行完成' in p.inner_text('#stats')
            p.click('summary')
            assert p.locator('#plan div').count()==6
            p.set_viewport_size(dict(width=385,height=840))
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            if live:
                info=p.request.get(url+'/api/deployment21').json()
                stats=p.request.get(url+'/api/review21').json()['stats']
                assert info['version']=='2.1.3.2' and info['mode']=='live' and info['vision']
                assert stats['processed']==stats['total']==60 and stats['methods']['model']['fallback']==0
                print(info,stats['methods']['model'])
            else:
                def login(role):
                    p.select_option('#role',role)
                    if p.is_visible('#bind'):p.check('#bind')
                    p.fill('#code','TEMP-pass-'+role)
                    p.click('#login button')
                    p.wait_for_selector('#stage h2')
                def exit_seat():
                    p.click('#leave')
                    p.wait_for_selector('#home')
                def finish():
                    p.select_option('[name=issue]',label='主体')
                    p.select_option('[name=decision]','check')
                    p.fill('[name=source]','记录第 1 行')
                    p.fill('[name=condition]','先确认直接依据')
                    p.click('#vote button')
                    p.wait_for_selector('[name=condition]',state='detached')
                for role in 'AB':
                    login(role)
                    for i in range(12):
                        p.wait_for_selector('[name=reason]')
                        assert '补充材料 · 所有' not in p.inner_text('#stage')
                        p.locator('[name=first]').nth(int(role=='B' and i==0)).check()
                        p.fill('[name=reason]','核对原始材料')
                        p.click('#vote button')
                        p.wait_for_selector('[name=condition]')
                        if i==0:
                            exit_seat()
                            login(role)
                            p.wait_for_selector('[name=condition]')
                        assert '首步已锁定' in p.inner_text('#stage')
                        finish()
                    exit_seat()
                login('C')
                assert '意见 2' in p.inner_text('#stage')
                p.locator('[name=first]').first.check()
                p.fill('[name=reason]','仲裁测试')
                finish()
                p.click('#stage button')
                p.get_by_text('参考已锁定',exact=True).first.wait_for()
                with p.expect_download() as f:p.click('#stage button')
                assert exp.load(f.value.path())['agreement']['first']==11
            assert not errors,errors
            print('research browser OK',url)
        finally:
            b.close()
            if not live:server.shutdown()

if __name__=='__main__':run()
