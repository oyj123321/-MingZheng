"""Read-only verification on the original DX10 aggregate."""
import logging
import os
from pathlib import Path
from threading import Thread
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright
import app

def run():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    live=os.getenv('MZ_DX_LIVE')=='1'
    if live:url='http://127.0.0.1:5191'
    else:
        assert os.getenv('MZ_DX_REPORT')
        server=make_server('127.0.0.1',0,app.app,threaded=True)
        Thread(target=server.serve_forever,daemon=True).start()
        url='http://127.0.0.1:'+str(server.server_port)
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        try:
            p=b.new_page(viewport=dict(width=1400,height=950))
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)))
            assert p.goto(url).ok
            p.click('a[href="/static/dx213.html"]')
            p.wait_for_selector('#report')
            assert '0.7897' in p.inner_text('#metrics')
            assert p.locator('tbody tr').count()==8
            assert '24 张' in p.inner_text('#caution')
            with p.expect_download() as download:p.click('#export')
            source=Path(download.value.path()).read_text(encoding='utf-8-sig')
            assert len(source.splitlines())==10 and 'image_path' not in source
            for split,part,n in [('official','test',895),('official','oof',4214),('strict','oof',4184)]:
                p.select_option('#split',split)
                p.select_option('#part',part)
                assert str(n) in p.inner_text('#metrics')
            p.set_viewport_size(dict(width=385,height=840))
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors,errors
            print(url,p.inner_text('#status'))
        finally:
            b.close()
            if not live:server.shutdown()
if __name__=='__main__':run()
