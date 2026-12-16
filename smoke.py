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
    p.on('response',lambda r:print('HTTP',r.status,r.url,flush=True) if r.status>=400 else None)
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
    p.keyboard.press('Escape')
    if os.getenv('MZ_FULL'):
        p.set_default_timeout(90000)
        click('分析舌色与苔色 →')
        click('预览自动分割')
        p.wait_for_selector('#maskForm')
        if os.getenv('MZ_MASK'):p.screenshot(path=os.getenv('MZ_MASK'))
        p.check('#maskForm [name=confirmed]')
        click('按分割区域分析')
        p.wait_for_selector('.models')
        assert p.evaluate('current().vision.segment.fraction')>0
        assert 'ROI-02' in p.evaluate('current().vision.segment.method')
        if app.vision.has_coat():
            assert 'Coat-02' in p.evaluate('current().vision.version')
            assert p.evaluate('current().vision.digests.tongue_coat_color')==app.vision.digests()['tongue_coat_color']
        if (app.vision.DIR/'coat06.json').exists():
            assert 'Coat-06' in p.inner_text('#grayHint')
            assert p.evaluate('current().vision.gray_review.threshold')>0
        click('舌形、齿痕、裂纹与苔厚薄 ↗')
        p.wait_for_selector('.anatomy polygon')
        assert p.evaluate('current().vision.morphology.outline.ratio')>0
        if (app.vision.DIR/'thickness.pth').exists():
            assert len(p.evaluate('current().vision.thickness'))==2
        if p.evaluate('Boolean(current().vision.morphology.crack)'):
            assert 'DSCT' not in p.inner_text('#crackGroup')
            p.select_option('[name=crack]','有')
            assert 'DSCT' in p.inner_text('#crackGroup')
            p.select_option('[name=crack]','无')
            assert 'DSCT' not in p.inner_text('#crackGroup')
        if os.getenv('MZ_FEATURES'):p.screenshot(path=os.getenv('MZ_FEATURES'))
        for attr in ['shape','notch','crack','thickness']:
            p.select_option('[name='+attr+']','无法判断')
        fill('who','T07');fill('reason','合成图仅演示流程');click('保存形态核对')
        p.wait_for_function('Boolean(current().feature_review)')
        click('重新画框')
        p.wait_for_selector('#draw')
        c=p.locator('#draw').bounding_box()
        p.mouse.move(c['x']+c['width']*.1,c['y']+c['height']*.12)
        p.mouse.down()
        p.mouse.move(c['x']+c['width']*.9,c['y']+c['height']*.88)
        p.mouse.up()
        p.check('[name=confirmed]')
        click('按新选区分析')
        p.wait_for_selector('.models')
        assert not p.evaluate('Boolean(current().vision.segment || current().feature_review)')
        p.keyboard.press('Escape')
        click('本机模型分句 ↗')
        p.wait_for_function("document.querySelector('#topicView .mention')!==null || document.querySelector('#topicView')?.innerText.includes('不可用')")
        assert p.locator('#topicView .mention').count(),p.inner_text('#topicView')
        assert p.locator('#topicView .mention').count()==4
        print(p.locator('#topicView .mention').all_inner_texts(),flush=True)
        p.locator('#topicView .mention').last.click()
        assert p.inner_text('#topicContext mark')=='喜欢喝热水'
        p.keyboard.press('Escape')
        p.set_default_timeout(8000)
    click('颜色盲评')
    click('＋ 添加独立样本')
    fill('group','G001')
    p.select_option('[name=split]','cal')
    draw.rectangle((40,40,90,90),fill='#bc7360')
    phantom.save(file)
    p.set_input_files('[name=photo]',file)
    p.check('[name=independent]')
    click('确认入库')
    for who in ('T01','T02'):
        click('注册评审账号')
        fill('who',who)
        fill('password','test-only')
        fill('repeat','test-only')
        click('注册账号')
        p.wait_for_selector('dialog',state='hidden')
        click('独立标注')
        fill('password','test-only')
        fill('who',who)
        p.select_option('[name=tongue_color]','淡红')
        p.select_option('[name=tongue_coat_color]','白')
        click('提交标注')
        p.wait_for_selector('dialog',state='hidden')
    p.wait_for_selector('text=共识已锁定')
    if os.getenv('MZ_INFER'):
        click('运行分类')
        click('确认运行')
        p.wait_for_selector('text=已计入',timeout=30000)
        with p.expect_download() as dl:click('导出 CSV ↓')
        assert 'G001,cal,淡红,' in dl.value.path().read_text('utf-8-sig')
    click('科研评测')
    p.wait_for_selector('.rTabs')
    click('本机盲评')
    p.wait_for_selector('text=前两位教师的一致性')
    assert p.locator('#research tbody tr').count()==2
    with p.expect_download() as dl:click('导出全部 JSON')
    assert 'test-only' not in dl.value.path().read_text('utf8')
    p.set_viewport_size({'width':390,'height':844})
    assert p.evaluate('document.documentElement.scrollWidth<=390')
    assert not errors,errors
    b.close();server.shutdown();print('PASS')
