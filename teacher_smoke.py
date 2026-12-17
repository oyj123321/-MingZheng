"""Check the aggregate page locally or through the authorized loopback tunnel."""
from threading import Thread
import os
from pathlib import Path
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright
import app


def run():
    server = None
    url = 'http://127.0.0.1:5191'
    if not os.getenv('MZ_DUAL_LIVE'):
        server = make_server('127.0.0.1',0,app.app,threaded=True)
        Thread(target=server.serve_forever,daemon=True).start()
        url = 'http://127.0.0.1:'+str(server.server_port)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport=dict(width=1440,height=950))
            errors = []
            page.on('pageerror',lambda e:errors.append(str(e)))
            assert page.goto(url).ok
            page.click('a[href="/static/teachers216.html"]')
            page.wait_for_selector('#report')
            for key,n in [('val',390),('tmc',491),('dx',891)]:
                page.select_option('#split',key)
                assert str(n) in page.inner_text('#size')
                assert page.locator('#matrix tr').count()==3
                assert page.is_visible('#route')==(key!='val')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                assert 'undefined' not in page.inner_text('#report')
                page.set_viewport_size(dict(width=375,height=820))
            with page.expect_download() as dl:
                page.click('[download]')
            assert Path(dl.value.path()).read_bytes().replace(b'\r\n',b'\n')==Path('static/teachers216.json').read_bytes().replace(b'\r\n',b'\n')
            assert not errors,errors
            browser.close()
            print('teachers216 OK',url)
    finally:
        if server:
            server.shutdown()


if __name__=='__main__':
    run()
