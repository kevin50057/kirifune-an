"""Check the on-demand comparison camera, its light layers and the original-depth diagnostic."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8769')
OUT = Path(os.environ['RIGHT_VIEW_OUT']) if os.environ.get('RIGHT_VIEW_OUT') else None


def inspect(browser, engine, viewport):
    dev = 'm390' if viewport['width'] < 600 else 'desk'
    page = browser.new_page(viewport=viewport, reduced_motion='reduce')
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda req: requests.append(req.url))
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.resolution === 'full'")
    page.locator('#lab-btn').click()
    page.wait_for_function("document.fonts.status === 'loaded'")
    assert not any('right12' in url or f'right-{dev}.json' in url for url in requests)
    shift = page.locator('#lab-shift')
    shift.click()
    expect(shift).to_have_attribute('aria-pressed', 'true')
    page.wait_for_function("performance.getEntriesByType('resource').some(e=>e.name.includes('/right-'))")
    has_camera = page.evaluate("""async (dev) => {
        const center = await (await fetch('assets/plates/plates-'+dev+'.json')).json();
        const index = await (await fetch('assets/plates/right-'+dev+'.json')).json();
        return !!index.hero?.[center.stations.hero.sceneRevision];
    }""",dev)
    if has_camera:
        page.wait_for_function("__canal.info().rightCamera && __canal.light.resolution==='full'")
        if not page.locator('#hud').is_visible():
            page.locator('#lab-details').click()
        expect(page.locator('#hud-st')).to_contain_text('右機位')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(OUT / f'{engine}-{dev}-shift.png'),scale='css')
        snapshots = set()
        for layer in ('sky','sun','lan','win'):
            page.locator(f'#lab [data-solo="{layer}"]').click()
            page.wait_for_function("g=>__canal.info().rightCamera && __canal.light.solo===g",arg=layer)
            hidden = page.add_style_tag(content='body > :not(#canal){visibility:hidden!important} #canal{visibility:visible!important}')
            snapshots.add(page.screenshot())
            if layer == 'sky':
                page.evaluate('__canal.setTod(0)')
                night = page.screenshot()
                page.evaluate('__canal.setTod(1)')
                assert night == page.screenshot(), 'The isolated right-camera light changed with the time of day'
                page.evaluate('__canal.setTod(null)')
            hidden.evaluate('node => node.remove()')
        assert len(snapshots) == 4
        page.locator('#lab [data-solo=""]').click()
        page.locator('#lab [data-view="1"]').click()
        page.wait_for_function("!__canal.info().rightCamera && __canal._shared.uView.value===1")
        page.locator('#lab [data-view="0"]').click()
        page.wait_for_function("__canal.info().rightCamera")
    else:
        assert not page.evaluate('__canal.info().rightCamera')
    shift.click()
    expect(shift).to_have_attribute('aria-pressed','false')
    page.wait_for_function("!__canal.info().rightCamera && __canal.light.resolution==='full'")
    baseline=page.evaluate('__canal.renderInfo.textures')
    for _ in range(3):
        shift.click()
        if has_camera:
            page.wait_for_function('__canal.info().rightCamera')
        shift.click()
        page.wait_for_function('!__canal.info().rightCamera')
        assert page.evaluate('__canal.renderInfo.textures') <= baseline+1
    assert not errors, errors
    print(json.dumps(dict(engine=engine,device=dev,physical=has_camera,returnedTextures=baseline,
                          capturedSolo=len(snapshots) if has_camera else 0)),flush=True)
    page.close()
    return has_camera


def rejected_decode(browser, engine):
    page = browser.new_page(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
    page.add_init_script("""window.rejectedDecodes = [];
        HTMLImageElement.prototype.decode = function () {
            window.rejectedDecodes.push(new URL(this.currentSrc || this.src).pathname);
            return Promise.reject(new DOMException('Decoder declined the hint', 'EncodingError'));
        };""")
    page.goto(URL)
    page.wait_for_function('window.__canal?.light.resolution === "full"')
    page.locator('#lab-btn').click()
    page.locator('#lab-shift').click()
    page.wait_for_function('__canal.info().rightCamera && __canal.light.resolution === "full"')
    page.locator('#lab [data-solo="sky"]').click()
    page.wait_for_function('__canal.light.solo === "sky"')
    page.locator('#lab-shift').click()
    page.wait_for_function('!__canal.info().rightCamera && __canal.light.resolution === "full"')
    files = page.evaluate('window.rejectedDecodes')
    assert all(any(name.endswith('m390-hero-right12' + suffix) for name in files)
               for suffix in ('.jpg', '-m.png', '-sky.jpg')), files
    page.close()
    print(engine, 'loaded camera, mask and lighting survive a rejected decode hint', flush=True)


def main():
    supported=0
    with sync_playwright() as pw:
        for engine in (pw.chromium,pw.webkit):
            browser=engine.launch(channel='chrome',args=['--use-angle=metal']) if engine.name=='chromium' else engine.launch()
            for viewport in ({'width':390,'height':844},{'width':1024,'height':640}):
                supported+=inspect(browser,engine.name,viewport)
            rejected_decode(browser,engine.name)
            recover(browser,engine.name)
            browser.close()
    assert supported >= 2, 'Expected at least one version-matched comparison camera in both engines'


def recover(browser, engine):
    page = browser.new_page(viewport={'width':390,'height':844},reduced_motion='reduce')
    attempts = {'index':0, 'mask':0}
    def once(route,key):
        attempts[key] += 1
        if attempts[key] == 1:
            route.fulfill(status=503,body='Temporary interruption')
        else:
            route.continue_()
    page.route('**/right-m390.json',lambda route:once(route,'index'))
    page.route('**/m390-hero-right12-m.png',lambda route:once(route,'mask'))
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.resolution==='full'")
    page.locator('#lab-btn').click()
    page.locator('#lab [data-solo="lan"]').click()
    page.locator('#lab-shift').click()
    page.wait_for_timeout(400)
    assert not page.evaluate('__canal.info().rightCamera')
    assert page.evaluate("__canal.light.solo==='lan' && __canal.light.resolution==='full'")
    page.wait_for_function('__canal.info().rightCamera',timeout=35000)
    assert page.evaluate("__canal.light.solo==='lan' && __canal.light.resolution==='full'")
    assert attempts['index'] >= 2 and attempts['mask'] >= 2
    print(engine,'recovered after both 503 responses',flush=True)
    page.close()


if __name__=='__main__':
    main()
