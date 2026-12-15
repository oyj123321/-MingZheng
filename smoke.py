import tempfile, threading, logging, os
from pathlib import Path
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
from PIL import Image
import app
logging.getLogger('werkzeug').setLevel(logging.ERROR)
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    app.app.config['DB']=tmp+'/demo.sqlite'
    app.init()
    server=make_server('127.0.0.1',0,app.app,threaded=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    b=pw.chromium.launch()
    p=b.new_page(viewport={'width':1400,'height':930})
    p.set_default_timeout(3500)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)) or print(e))
    p.goto('http://127.0.0.1:'+str(server.server_port))
    def click(s):p.get_by_text(s,exact=True).first.click()
    def fill(k,v):p.fill('[name='+k+']',v)
    p.wait_for_selector('.map')
    if os.getenv('MZ_PREVIEW'):p.screenshot(path=os.getenv('MZ_PREVIEW'),full_page=True)
    click('＋ 新建病例')
    fill('name','教学四')
    file=tmp+'/test.png'
    Image.new('RGB',(240,160),'pink').save(file)
    p.set_input_files('#file',file)
    p.wait_for_selector('canvas')
    c=p.locator('canvas').bounding_box()
    p.mouse.move(c['x']+20,c['y']+30);p.mouse.down();p.mouse.move(c['x']+180,c['y']+130);p.mouse.up()
    fill('obs','测试标注');p.select_option('[name=t]','热')
    fill('text','今日怕冷，喜欢喝热水。');click('查找饮水关键词')
    assert p.input_value('#excerpt')=='喜欢喝热水'
    p.select_option('[name=q]','寒');fill('student','仅采信问诊')
    click('建立证据图');click('教师复核 →');fill('who','T01');fill('reason','核对引文');click('保存意见并留档')
    p.wait_for_selector('.result .box.log')
    p.reload();p.wait_for_selector('.result .box.log')
    assert p.locator('.photo img').evaluate('el=>el.naturalWidth')==240
    click('补核记录');p.select_option('[name=t]','寒');click('保存并重算');p.wait_for_selector('.result .candidate')
    p.wait_for_function("document.querySelectorAll('.result .candidate').length==1")
    click('评测中心')
    for mode in ['人工','辅助']:
        fill('teacher','T01');p.select_option('[name=mode]',mode);click('开始计时')
        if mode=='辅助':
            assert not p.locator('#pick').is_visible()
            p.locator('.node').nth(1).click();p.wait_for_selector('blockquote');p.keyboard.press('Escape')
        click('结束并评分');fill('score','4');fill('missed','0');fill('checked','100');click('保存评测');p.wait_for_selector('#trial')
    assert p.locator('.kpi').first.inner_text()=='1'
    with p.expect_download() as dl:click('导出 CSV')
    assert 'T01' in dl.value.path().read_text('utf-8-sig')
    click('审计记录');assert p.locator('details').count()==6
    assert not errors,errors
    b.close();server.shutdown();print('PASS')
