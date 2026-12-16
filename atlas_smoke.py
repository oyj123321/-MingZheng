"""Exercise the teaching atlas in an isolated local workbench."""
from pathlib import Path
import json, logging, os, tempfile, threading
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import app

def run():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as td, sync_playwright() as pw:
        app.app.config['DB']=str(Path(td)/'test.sqlite')
        app.init()
        server=make_server('127.0.0.1',0,app.app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        b=pw.chromium.launch()
        p=b.new_page(viewport={'width':1440,'height':900})
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.set_default_timeout(5000)
        p.goto('http://127.0.0.1:'+str(server.server_port))
        p.get_by_text('证据图谱 ↗',exact=True).click()
        def click(label):p.get_by_text(label,exact=True).click()
        def check(selector,text):assert text in p.inner_text(selector),p.inner_text(selector)
        check('#detail','图像观察')
        p.locator('[data-node=E15]').click()
        check('#detail','寒热自述')
        click('完整图谱')
        assert p.locator('#nodes button').count()==53
        p.locator('[data-node=A08]').click()
        check('#scope','A08')
        click('局部图谱')
        p.fill('#who','T01')
        p.fill('textarea','仅合成示例')
        for item in p.locator('select').all():item.select_option('1')
        check('#state','已审核')
        p.reload()
        p.locator('nav button').nth(7).click()
        check('#state','已审核')
        with p.expect_download() as d:click('导出 JSON')
        f=Path(td)/'notes.json'
        d.value.save_as(f)
        data=json.loads(f.read_text(encoding='utf8'))
        assert data['items'][7]['note']=='仅合成示例'
        p.locator('select').first.select_option('2')
        p.on('dialog',lambda box:box.accept())
        p.set_input_files('#file',str(f))
        p.get_by_text('已导入 10 项审核记录').wait_for()
        check('#state','已审核')
        f.write_text(json.dumps(dict(version='mz-atlas-1.3.0',items=data['items'][:8])),encoding='utf8')
        p.set_input_files('#file',str(f))
        p.get_by_text('已导入 8 项审核记录').wait_for()
        check('#state','已审核')
        data['items'][0]['grades']=[42]*4
        f.write_text(json.dumps(data),encoding='utf8')
        p.set_input_files('#file',str(f))
        p.get_by_text('导入失败',exact=False).wait_for()
        check('#state','已审核')
        click('病例回放')
        check('#top','记录同向')
        p.click('#step')
        check('#top','已核对来源')
        click('02 缺项补核')
        check('#top','缺项 · 暂停')
        p.click('#step')
        check('#detail','补录原句')
        click('03 冲突转交')
        check('#top','方向冲突')
        p.click('#step')
        check('#top','转人工')
        if os.getenv('MZ_ATLAS_PNG'):p.screenshot(path=os.environ['MZ_ATLAS_PNG'])
        for w in (1100,390):
            p.set_viewport_size({'width':w,'height':850})
            click('完整图谱')
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            click('局部图谱')
        p.locator('nav button').last.click()
        check('#state','待审核')
        p.locator('#top a').click()
        p.wait_for_selector('#goal option[value=A10]',state='attached')
        assert p.input_value('#goal')=='A10'
        assert not errors,errors
        print('Atlas: 53 nodes, replay, save, export, import, rollback and layout OK')
        b.close()
        server.shutdown()

if __name__=='__main__':run()
