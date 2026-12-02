"""Check static AVIF selection, partial failure recovery, and legacy JPEG catalogs."""
import json
import os
import re

from playwright.sync_api import sync_playwright


URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8769')
HERO = re.compile(r'/m390-hero-(sky|sun|lan|win)(-v1\.avif|\.jpg)$')


def visit(browser, engine, mode, *, high_density=False):
    width, height, dpr = (430, 932, 3) if high_density else (390, 844, 2)
    page = browser.new_page(viewport={'width': width, 'height': height}, device_scale_factor=dpr, reduced_motion='reduce')
    if mode == 'slow':
        page.add_init_script("Object.defineProperty(navigator, 'connection', {value:{effectiveType:'3g'}})")
    elif mode != 'ordinary':
        page.add_init_script("Object.defineProperty(navigator, 'connection', {value:{saveData:true}})")
    errors, seen, master = [], set(), set()
    page.on('pageerror', lambda error: errors.append(str(error)))

    def group_request(route):
        group, ext = HERO.search(route.request.url).groups()
        seen.add((group, ext))
        master.add('/full/' in route.request.url)
        if mode == 'failure' and group == 'sun' and ext == '-v1.avif':
            route.fulfill(content_type='image/avif', body=b'incorrect image')
        else:
            route.continue_()

    def legacy_manifest(route):
        response = route.fetch()
        data = response.json()
        data['stations']['hero'].pop('compactLights', None)
        route.fulfill(response=response, content_type='application/json', body=json.dumps(data))

    if mode == 'legacy':
        page.route('**/plates-m390.json', legacy_manifest)
    page.route(HERO, group_request)
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.resolution==='full'", timeout=35000)
    groups = ('sky', 'sun', 'lan', 'win')
    if mode in ('compact', 'failure', 'slow'):
        assert {(g, '-v1.avif') for g in groups} <= seen, (mode, seen)
        fallback = {g for g, ext in seen if ext == '.jpg'}
        assert fallback == ({'sun'} if mode == 'failure' else set()), (mode, fallback)
    else:
        assert seen == {(g, '.jpg') for g in groups}, (mode, seen)
    assert master == {high_density and mode == 'ordinary'}, (mode, width, master)
    page.evaluate("__canal.setView({solo:'sun',inspecting:true})")
    assert page.evaluate("__canal.light.solo==='sun' && __canal.light.resolution==='full'")
    assert not errors, errors
    print(engine, width, mode, sorted(seen), flush=True)
    page.close()


if __name__ == '__main__':
    with sync_playwright() as playwright:
        for engine in ('chromium', 'webkit'):
            options = {'channel': 'chrome', 'args': ['--use-angle=metal']} if engine == 'chromium' else {}
            browser = getattr(playwright, engine).launch(**options)
            try:
                for mode in ('ordinary', 'compact', 'failure', 'legacy'):
                    visit(browser, engine, mode)
                for mode in ('ordinary', 'compact', 'slow'):
                    visit(browser, engine, mode, high_density=True)
            finally:
                browser.close()
