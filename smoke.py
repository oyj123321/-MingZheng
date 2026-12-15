import tempfile, threading, logging, os
from pathlib import Path
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
from PIL import Image,ImageDraw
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
    phantom=Image.new('RGB',(240,160),'#352424')
    draw=ImageDraw.Draw(phantom)
    draw.ellipse((25,17,173,150),fill='#cd6962')
    draw.ellipse((53,30,148,110),fill='#d29276')
    phantom.save(file)
    p.set_input_files('#file',file)
    p.wait_for_selector('canvas')
    c=p.locator('canvas').bounding_box()
    p.mouse.move(c['x']+20,c['y']+30);p.mouse.down();p.mouse.move(c['x']+180,c['y']+130);p.mouse.up()
    fill('obs','测试标注');p.select_option('[name=t]','热')
    fill('text','今日怕冷，喜欢喝热水。');click('查找饮水关键词')
    assert p.input_value('#excerpt')=='喜欢喝热水'
    p.select_option('[name=q]','寒');fill('student','仅采信问诊')
    click('提取全部线索')
    p.locator('#spanList .mention').last.click()
    click('建立证据图')
    p.wait_for_selector('.photo img')
    if os.getenv('MZ_INFER'):
        click('分析舌色与苔色 →')
        p.check('[name=confirmed]')
        click('运行本地模型')
        p.wait_for_selector('.models',timeout=60000)
        assert p.locator('.dist').count()==8
        if os.getenv('MZ_RESULT'):p.screenshot(path=os.getenv('MZ_RESULT'))
        click('记录人工核对');fill('who','T01');p.select_option('[name=choice]','无法判断');fill('reason','模拟图仅供流程测试');click('保存核对意见')
        p.wait_for_function('current().vision_review?.choice==="无法判断"')
    click('教师复核 →');fill('who','T01');fill('reason','核对引文');click('保存意见并留档')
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
    click('审计记录');assert p.locator('details').count()==(8 if os.getenv('MZ_INFER') else 6)
    click('病例工作台');click('打开试跑病例 →')
    p.wait_for_selector('[name=confirmed]');p.keyboard.press('Escape')
    click('问诊线索　4 项 ↗');p.locator('.mention').nth(1).click()
    assert '口渴' in p.inner_text('blockquote mark')
    assert not errors,errors
    b.close();server.shutdown();print('PASS')
