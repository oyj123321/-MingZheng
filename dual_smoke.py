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
            page.click('a[href="/static/dual215.html"]')
            page.wait_for_selector('#report')
            for key,n in [('tmc',551),('dx',891),('tmc',551)]:
                page.click(f'[data-key="{key}"]')
                assert str(n) in page.inner_text('#metrics')
                assert page.locator('#paired tbody tr').count()==4
                assert page.locator('#base tbody tr').count()==5
                assert page.locator('#shape tbody tr').count()==2
                assert 'NaN' not in page.inner_text('main')
                assert 'undefined' not in page.inner_text('main')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                with page.expect_download() as dl:
                    page.click('#export')
                lines = Path(dl.value.path()).read_text().splitlines()
                assert len(lines)==12 and all(r.startswith(key+',') for r in lines[1:])
                page.set_viewport_size(dict(width=375,height=820))
            assert not errors,errors
            browser.close()
            print('dual215 OK',url)
    finally:
        if server:
            server.shutdown()


if __name__=='__main__':
    run()
