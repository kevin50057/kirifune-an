"""Check the visible foreground at the end of the canal in both WebGL engines."""
from io import BytesIO
import os
from pathlib import Path

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import sync_playwright


URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8769')
OUT = Path(os.environ['PROW_OUT']) if os.environ.get('PROW_OUT') else None


def terminal(page, dev):
    station = 'c4' if dev == 'm390' else 'c2'
    page.evaluate("window.scrollTo({top:document.documentElement.scrollHeight,behavior:'instant'})")
    page.wait_for_function("n=>__canal.info().displayStation===n && __canal.light.resolution==='full'", arg=station)
    page.evaluate('__canal.setReducedMotion(true)')
    page.add_style_tag(content='main, header, footer, .dock {visibility:hidden!important}')


def single_position(page):
    def legacy_lighting(route):
        response = route.fetch()
        data = response.json()
        data.get('prowLight', {}).pop('travel', None)
        route.fulfill(response=response, json=data)
    page.route('**/plates-*.json', legacy_lighting)


def check(browser, engine, dev, mode):
    w, h = (390, 844) if dev == 'm390' else (1024, 640)
    page = browser.new_page(viewport={'width': w, 'height': h}, has_touch=dev=='m390')
    resources, errors = [], []
    page.on('request', lambda req: resources.append(req.url.split('/')[-1]))
    page.on('pageerror', lambda err: errors.append(str(err)))
    if mode != 'legacy':
        single_position(page)
    if mode == 'broken':
        failed = []
        def fail_once(route):
            if failed:
                route.continue_()
            else:
                failed.append(True)
                route.fulfill(status=503)
        page.route('**/*-prow-lights-*.webp', fail_once)
    if mode == 'legacy':
        def old_catalog(route):
            response = route.fetch()
            data = response.json()
            data.pop('prowLight', None)
            route.fulfill(response=response, json=data)
        page.route('**/plates-*.json', old_catalog)
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.resolution==='full'")
    assert not any('-prow-lights-' in path for path in resources)
    terminal(page, dev)
    expected = 'layered' if mode=='layered' else 'static'
    page.wait_for_function('mode=>__canal.info().prowLighting===mode', arg=expected)
    # Freeze the stationary view, then drive the same controls exposed by the panel.
    if mode == 'broken':
        page.wait_for_function("__canal.info().prowLighting==='layered'", timeout=20000)
        assert sum('-prow-lights-' in path for path in resources)==2 and resources.count(f'{dev}-prow.png')==1
        assert not errors,errors
        page.close()
        return {}
    frames = {}
    for label, tod, solo in [('night',0,None),('dawn',.35,None),('sunrise',1,None),
                             ('sky',.35,'sky'),('sun',.35,'sun'),('lan',.35,'lan'),('win',.35,'win')]:
        page.evaluate("([t,g])=>{__canal.setTod(t);__canal.setView({solo:g});}", [tod, solo])
        page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
        shot = Image.open(BytesIO(page.screenshot(scale='css'))).convert('RGB')
        # Keep the camera boat and just enough of the adjacent water to see the silhouette.
        crop = shot.crop((int(w*.46), int(h*(.82 if dev=='m390' else .72)), int(w*.93), h))
        frames[label] = crop
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            crop.save(OUT/f'{engine}-{dev}-{mode}-{label}.png')
            if label in ('dawn', 'sunrise'):
                shot.save(OUT/f'{engine}-{dev}-{mode}-{label}-full.png')
    atlas_count = sum('-prow-lights-' in path for path in resources)
    png_count = resources.count(f'{dev}-prow.png')
    assert atlas_count == int(mode != 'legacy') and png_count == int(mode != 'layered'), (mode,resources)
    assert not errors, errors
    assert sum(ImageStat.Stat(ImageChops.difference(frames['sky'], frames['lan'])).mean)>1
    page.close()
    return frames


def check_rotation(browser, engine):
    page = browser.new_page(viewport={'width': 390, 'height': 844})
    single_position(page)
    held = []
    page.route('**/m390-prow-lights-*.webp', lambda route: held.append(route))
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.resolution==='full'")
    with page.expect_request('**/m390-prow-lights-*.webp'):
        page.evaluate("scrollTo({top:document.documentElement.scrollHeight,behavior:'instant'})")
    page.set_viewport_size({'width':1024,'height':640})
    page.wait_for_function("__canal.info().set==='desk' && __canal.info().prowLighting==='layered'")
    terminal(page, 'desk')
    page.evaluate('__canal.setTod(.35)')
    page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
    before = page.locator('#canal').screenshot()
    held[0].continue_()
    page.wait_for_load_state('networkidle')
    assert page.evaluate("__canal.info().set==='desk' && __canal.info().prowLighting==='layered'")
    assert before == page.locator('#canal').screenshot(), 'Detached portrait request altered the active landscape foreground'
    page.close()
    print(engine,'delayed portrait texture did not replace the landscape texture',flush=True)


if __name__ == '__main__':
    with sync_playwright() as pw:
        for engine in (pw.chromium, pw.webkit):
            browser = engine.launch(channel='chrome', args=['--use-angle=metal']) if engine==pw.chromium else engine.launch()
            for dev in ('m390','desk'):
                actual=check(browser, engine.name, dev, 'layered')
                prior=check(browser, engine.name, dev, 'legacy')
                diffs={g:round(sum(ImageStat.Stat(ImageChops.difference(actual[g],prior[g])).mean)/3,2) for g in actual}
                assert diffs['sky']>0.3 and diffs['dawn']>0.3, diffs
                print(engine.name,dev,'visible foreground differences',diffs,flush=True)
            check(browser, engine.name, 'm390', 'broken')
            print(engine.name,'static fallback survived the 503 and upgraded in place',flush=True)
            check_rotation(browser,engine.name)
            browser.close()
