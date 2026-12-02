"""Interrupt the initial camera download while a visitor is filling in the booking form."""
import os
from playwright.sync_api import expect, sync_playwright


URL=os.environ.get('SITE_URL','http://127.0.0.1:8769')
BASELINE=os.environ.get('MEASURE_BASELINE')=='1'


def visit(browser, engine, persistent=False):
    page=browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce')
    page.set_default_timeout(50000)
    attempts={'manifest':0,'depth':0}
    held_offline=persistent
    def intercept(key):
        def handler(route):
            attempts[key]+=1
            if held_offline or (not persistent and attempts[key]==1):
                route.fulfill(status=503,body='Temporary interruption')
            else:
                route.continue_()
        return handler
    page.route('**/plates-m390.json',intercept('manifest'))
    page.route('**/m390-hero-d.png',intercept('depth'))
    page.goto(URL)
    # The booking form is loaded by the independent site entry point.
    name=page.locator('#f-name')
    name.fill('渡邊')
    if BASELINE or persistent:
        page.wait_for_function("document.documentElement.classList.contains('no-gl')")
        expect(page.locator('#dock')).to_be_hidden()
        page.wait_for_timeout(5500)
        assert name.input_value()=='渡邊'
        if BASELINE:
            assert attempts['manifest']==1 and not page.locator('#canal').evaluate("c=>c.classList.contains('ready')")
            print(engine,'baseline stayed on poster after one temporary 503',attempts,flush=True)
            page.close()
            return
        assert attempts['manifest']==3,attempts
        held_offline=False
        page.evaluate("dispatchEvent(new Event('online'))")
        page.evaluate("dispatchEvent(new Event('online'))")
    page.wait_for_function("window.__canal?.light.resolution==='full' && document.querySelector('#canal').classList.contains('ready')")
    assert not page.evaluate("document.documentElement.classList.contains('no-gl')")
    expect(name).to_have_value('渡邊')
    assert attempts==({'manifest':4,'depth':1} if persistent else {'manifest':3,'depth':2}),attempts
    page.locator('#lab-btn').click()
    page.locator('#lab [data-solo="sky"]').click()
    page.wait_for_function("__canal.light.solo==='sky'")
    print(engine,'reconnected' if persistent else 'two initial failures','form and sky control retained',attempts,flush=True)
    page.close()


def rotate(browser, engine):
    page=browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce')
    page.set_default_timeout(50000)
    desk={'width':1024,'height':640}
    portrait={'width':390,'height':844}
    calls=[]
    def interrupt(route):
        calls.append(route)
        if len(calls)==1:
            route.fulfill(status=503,body='Temporary interruption')
        elif len(calls)==2:
            route.continue_()
        # Leave the third request in flight until after the visitor turns back.
    page.route('**/plates-desk.json',interrupt)
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.resolution==='full'")
    page.locator('#lab-btn').click();page.locator('#lab [data-solo="lan"]').click()
    page.set_viewport_size(desk)
    page.wait_for_function("__canal.info().set==='desk' && __canal.light.resolution==='full'")
    assert len(calls)==2 and page.evaluate("__canal.light.solo==='lan'")
    page.set_viewport_size(portrait)
    page.wait_for_function("__canal.info().set==='m390' && __canal.light.resolution==='full'")
    with page.expect_request('**/plates-desk.json'):
        page.set_viewport_size(desk)
    page.set_viewport_size(portrait)
    page.wait_for_timeout(350)
    calls[2].continue_()
    page.wait_for_timeout(1300)
    assert page.evaluate("__canal.info().set==='m390' && __canal.light.solo==='lan' && __canal.light.resolution==='full'")
    assert len(calls)==3 and not page.evaluate("document.documentElement.classList.contains('no-gl')")
    print(engine,'rotation retried, then a late landscape response preserved portrait and the isolated lantern',flush=True)
    page.close()


if __name__=='__main__':
    with sync_playwright() as pw:
        for engine in (pw.chromium,pw.webkit):
            browser=engine.launch(channel='chrome',args=['--use-angle=metal']) if engine.name=='chromium' else engine.launch()
            try:
                visit(browser,engine.name)
                if not BASELINE:
                    visit(browser,engine.name,True)
                    rotate(browser,engine.name)
            finally:browser.close()
