"""Keep the current bridge viewpoint while using an open control as the reservation section enters."""
from playwright.sync_api import sync_playwright
from travel_prow import URL, SCROLL


def check(browser, dev):
    portrait = dev == 'm390'
    page = browser.new_page(viewport={'width':390 if portrait else 1024, 'height':844 if portrait else 640},has_touch=portrait)
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.resolution==='full'")
    page.locator('#lab-btn').click()
    catalog = page.evaluate("async d=>(await(await fetch('assets/plates/plates-'+d+'.json')).json()).stations",dev)
    page.evaluate(SCROLL,[catalog['c1']['pos'][2],portrait])
    page.wait_for_function("__canal.info().displayStation==='c1' && __canal.light.resolution==='full'")
    y=page.evaluate('scrollY')
    for selector in ['#lab-shift','#lab-shift','#lab-btn','#lab-btn','#lab-btn']:
        page.locator(selector).click()
        page.wait_for_timeout(450)
        assert abs(page.evaluate('scrollY')-y)<=2, (dev, selector, y, page.evaluate('scrollY'))
        assert page.evaluate("__canal.info().displayStation==='c1'")
    page.locator('.bar a[href="#reserve"]').click()
    page.wait_for_function("document.querySelector('#reserve-tools').contains(document.querySelector('#dock'))")
    assert page.locator('#lab-btn').is_visible()
    page.close()


if __name__=='__main__':
    with sync_playwright() as pw:
        for engine in (pw.chromium,pw.webkit):
            browser=engine.launch(channel='chrome',args=['--use-angle=metal']) if engine.name=='chromium' else engine.launch()
            for dev in ('m390','desk'):
                check(browser,dev)
                print(engine.name,dev,'approach, shift, close, reopen and inline booking controls passed',flush=True)
            browser.close()
