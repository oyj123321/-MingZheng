"""End-to-end teacher review using only temporary accounts and synthetic images."""
import logging,os,tempfile,threading
from pathlib import Path
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import app
from test_coat_review import fixture

def run():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        fixture(Path(tmp),12)
        server=make_server('127.0.0.1',0,app.app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        b=pw.chromium.launch()
        p=b.new_page(viewport=dict(width=1450,height=940))
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.set_default_timeout(6000)
        p.goto('http://127.0.0.1:'+str(server.server_port)+'/#coat')
        p.wait_for_selector('#coatImage')
        def click(s):p.get_by_text(s,exact=True).first.click()
        for name,label in [('T01','灰'),('T02','黑'),('T03','灰')]:
            p.locator('.coatQueue button[data-id="1"]').click()
            p.wait_for_selector('#coatImage[src="/api/coat-review/1/photo"]')
            click('注册评审账号')
            for key,value in [('who',name),('password','practice'),('repeat','practice')]:
                p.fill('dialog [name='+key+']',value)
            click('注册账号')
            p.wait_for_selector('dialog',state='hidden')
            assert '来源标签' not in p.inner_text('#coatWork')
            p.locator('#coatImage').click(position=dict(x=240,y=156))
            p.locator('#coatVote label span',has_text=label).first.click()
            p.select_option('#coatVote [name=quality]','清晰')
            p.fill('#coatVote [name=reason]','合成图演示 · 观察中央色块')
            if name=='T01':
                if os.getenv('MZ_COAT_DESK'):p.screenshot(path=os.getenv('MZ_COAT_DESK'),full_page=True)
                for width in [1024,768,390,340]:
                    p.set_viewport_size(dict(width=width,height=850))
                    assert p.evaluate('document.documentElement.scrollWidth<=window.innerWidth'),width
                p.set_viewport_size(dict(width=1450,height=940))
            p.fill('#coatVote [name=who]',name)
            p.fill('#coatVote [name=password]','practice')
            click('提交独立标注')
            p.wait_for_selector('#coatImage[src="/api/coat-review/2/photo"]')
        p.select_option('#coatFilter','locked')
        p.wait_for_selector('#coatRight .rule')
        assert '教师共识　灰' in p.inner_text('#coatRight')
        assert p.locator('.coatPoint').count()==3
        with p.expect_download() as download:click('导出已结束记录 ↓')
        csv=download.value.path().read_text('utf-8-sig')
        assert 'practice' not in csv and 'T03' in csv
        click('苔厚薄')
        p.wait_for_selector('#coatVote legend:has-text("苔厚薄")')
        assert '来源标签' not in p.inner_text('#coatWork')
        click('无苔')
        p.select_option('#coatVote [name=quality]','清晰')
        p.fill('#coatVote [name=reason]','仅功能测试')
        p.fill('#coatVote [name=who]','T01')
        p.fill('#coatVote [name=password]','practice')
        click('提交独立标注')
        p.wait_for_selector('.coatNotice')
        click('苔色')
        p.wait_for_selector('#coatVote legend:has-text("苔色")')
        p.locator('#reviewStats summary').click()
        assert 'Cohen' in p.inner_text('#reviewStats')
        click('颜色盲评')
        p.wait_for_selector('.blindGrid')
        p.locator('#nav').get_by_text('舌象复核',exact=True).click()
        p.wait_for_selector('#coatBody')
        assert not errors,errors
        b.close()
        server.shutdown()
        print('REVIEW PASS')
if __name__=='__main__':run()
