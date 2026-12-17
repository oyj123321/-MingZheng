"""Exercise the actual teaching UI on a temporary database. Live mode never submits."""
import logging
import os
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import app

def run():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        live=os.getenv('MZ20_LIVE')=='1'
        if live:
            url='http://127.0.0.1:5191'
        else:
            app.app.config['DB']=str(Path(tmp)/'test.sqlite')
            app.init()
            server=make_server('127.0.0.1',0,app.app,threaded=True)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            url='http://127.0.0.1:'+str(server.server_port)
        browser=pw.chromium.launch()
        p=browser.new_page(viewport={'width':1440,'height':960})
        errors=[]
        p.on('pageerror',lambda err:errors.append(str(err)))
        p.on('dialog',lambda dialog:dialog.accept())
        p.set_default_timeout(30000)
        def press(label):p.get_by_text(label,exact=True).first.click()
        def tab(name):p.click('[data-view="'+name+'"]')
        try:
            assert p.goto(url).ok
            press('进入带教工作台 →')
            if not live:
                p.click('#create20')
                press('载入语境练习 · 谁在怕冷')
                p.wait_for_function("document.querySelector('#identity').textContent.includes('谁在怕冷')")
                p.click('#run')
            else:
                info=p.request.get(url+'/api/deployment21').json()
                assert info['version']=='2.1.3.2' and info['mode']=='live' and info['vision']
                print(info)
                p.goto(url+'/static/flow.html?case=4&run=3')
            p.wait_for_selector('#worktabs')
            tab('checks20')
            assert p.locator('#checks20 details').count()==7
            p.locator('#checks20 summary').nth(3).click()
            if not live:
                p.locator('#checks20 details[open] button.ref20').first.click()
                assert '室友' in p.inner_text('#text mark')
                p.locator('#checks20 details[open]').get_by_text('审核检查依据',exact=True).click()
                p.fill('[aria-label="审核代号"]','TEST')
                p.fill('[aria-label="审核意见"]','仅临时测试')
                press('保存审核版本')
                p.wait_for_function("document.querySelector('#checks20').textContent.includes('退修')")
            tab('feedback20')
            if not live:
                press('生成草稿')
                p.wait_for_selector('[aria-label="签注代号"]')
                press('修改此句')
                p.fill('[aria-label="反馈正文"]','核对室友与本人。')
                press('保留修改')
                p.fill('[aria-label="签注代号"]','TEST')
                press('确认并签注')
                p.wait_for_function("document.querySelector('#feedback20').textContent.includes('教师签注')")
                p.reload()
                tab('feedback20')
                assert '核对室友与本人' in p.inner_text('#feedback20')
                tab('path')
                p.locator('#assessment button').nth(1).click()
                p.fill('#who','TEST')
                p.click('form button')
                p.wait_for_selector('#notes div')
            tab('remove20')
            p.wait_for_selector('#remove20 a')
            if not live:
                for choice in p.locator('#remove20 select').all():choice.select_option(label='不变')
                p.fill('#remove20 [aria-label="代号"]','TEMP')
                p.fill('[aria-label="预期理由"]','试验')
                press('锁定三项预期')
                press('运行并计分')
                p.wait_for_selector('#remove20 .card20')
                assert p.locator('#remove20 .card20').count()==3
                p.click('#exercise20')
                p.wait_for_selector('#feedback20 .card20')
                assert '其他主体' in p.inner_text('#feedback20')
            p.set_viewport_size(dict(width=390,height=844))
            for pane in ('path','checks20','feedback20','remove20'):
                tab(pane)
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),pane
            press('12 例带教试验 ↗')
            p.wait_for_selector('#author')
            if not live:
                p.fill('#author','TEMP')
                p.click('#open')
                press('锁定材料并创建试验')
                press('开始本例 →')
                p.wait_for_selector('#clock20')
                assert '系统提示' not in p.inner_text('#stage')
                p.locator('[name="issues"]').first.check()
                p.fill('textarea','临时测试')
                p.select_option('#stage select','4')
                press('保存草稿')
                p.wait_for_function("document.querySelector('#notice').textContent.includes('已保存')")
                p.reload()
                p.fill('#author','TEMP')
                p.click('#open')
                p.wait_for_selector('#clock20')
                assert p.input_value('textarea')=='临时测试'
                press('锁定提交')
                p.wait_for_function("document.querySelector('#stage').textContent.includes('第 2 / 12 例')")
                from unittest.mock import patch
                import time
                for i in range(11):
                    press('开始本例 →')
                    press('跳过本例')
                p.wait_for_function("document.querySelector('#stage').textContent.includes('两轮间隔')")
                with patch('study20.time.time',return_value=time.time()+86410):
                    p.click('#open')
                    for i in range(12):
                        press('开始本例 →')
                        p.wait_for_selector('#clock20')
                        assert '系统提示' in p.inner_text('#stage')
                        if i==6:
                            p.fill('textarea','模拟辅助')
                            p.select_option('#stage select','4')
                            press('锁定提交')
                        else:press('跳过本例')
                    p.wait_for_selector('#stage table')
                    assert '1 对有效记录' in p.inner_text('#stage')
                    with p.expect_download() as dl:press('导出两轮记录与材料 ↓')
                    assert dl.value.path().stat().st_size>0
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors,errors
            print('MZ2 browser checks OK',url)
        except Exception:
            print(errors,p.locator('body').inner_text()[-700:])
            raise
        finally:
            browser.close()
            if not live:server.shutdown()

if __name__=='__main__':run()
