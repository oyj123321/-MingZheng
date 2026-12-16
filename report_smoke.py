"""Exercise all completed result panels in isolation and optionally print a PDF."""
import json,os,shutil,tempfile,threading,logging
from pathlib import Path
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
import app

def check():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        target=Path(tmp)/'research'
        source=Path(os.getenv('MZ_REPORTS',Path(app.app.config['DB']).parent/'research'))
        target.mkdir()
        keys=['segmentation','coating','crack','stability','text','synthetic']
        for key in keys:shutil.copyfile(source/(key+'.json'),target/(key+'.json'))
        app.app.config['DB']=str(Path(tmp)/'demo.sqlite')
        app.init()
        server=make_server('127.0.0.1',0,app.app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        b=pw.chromium.launch()
        p=b.new_page(viewport={'width':1400,'height':960})
        p.set_default_timeout(7000)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.goto('http://127.0.0.1:'+str(server.server_port)+'/#research')
        p.wait_for_selector('.rStats')
        if os.getenv('MZ_VIEW'):p.screenshot(path=os.getenv('MZ_VIEW'),full_page=True)
        for width in [1400,390]:
            p.set_viewport_size(dict(width=width,height=920))
            for idx,key in enumerate(keys):
                p.locator('.rTabs button').nth(idx).click()
                p.wait_for_selector('.rStats')
                assert p.evaluate('document.documentElement.scrollWidth<=window.innerWidth'),(key,width)
                if key in ('coating','segmentation') and 'baseline' in json.loads((target/(key+'.json')).read_text(encoding='utf8'))['summary']:
                    assert p.locator('.beforeAfter').count()==1
                    if width==1400 and key=='coating' and os.getenv('MZ_COAT_VIEW'):
                        p.screenshot(path=os.getenv('MZ_COAT_VIEW'),full_page=True)
                if key=='coating' and json.loads((target/'coating.json').read_text(encoding='utf8'))['summary'].get('experiments'):
                    assert 'Coat-04' in p.inner_text('#research')
                if key=='coating' and json.loads((target/'coating.json').read_text(encoding='utf8'))['summary'].get('gray_review'):
                    assert 'Coat-06' in p.inner_text('#research') and '提示不计为判对' in p.inner_text('#research')
                if key in ('text','synthetic'):
                    p.get_by_text('词表单一命中',exact=False).first.click()
                    assert p.locator('table.heat').count()==1
                with p.expect_download() as dl:p.get_by_text('逐项 CSV ↓').click()
                rows=json.loads((target/(key+'.json')).read_text(encoding='utf8'))['rows']
                assert len(dl.value.path().read_text('utf-8-sig').splitlines())==len(rows)+1
        p.set_viewport_size(dict(width=1400,height=960))
        p.evaluate('window.print=()=>{}')
        p.get_by_text('打印全部报告').click()
        assert p.locator('#research article').count()==7
        if os.getenv('MZ_PDF'):
            p.pdf(path=os.getenv('MZ_PDF'),format='A4',print_background=True,
                  margin={k:'14mm' for k in ('top','right','bottom','left')})
        assert not errors,errors
        b.close()
        server.shutdown()
        print('REPORT PASS')

if __name__=='__main__':check()
