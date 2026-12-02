"""Exercise the visitor's photo viewer with native images, missing catalogs, and keyboard navigation."""
import os
from pathlib import Path
from urllib.parse import urljoin
from playwright.sync_api import expect, sync_playwright

URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8769')
OUT = Path(os.environ['PHOTO_OUT']) if os.environ.get('PHOTO_OUT') else None


def test_photos(browser, engine, width, unavailable=False):
    page = browser.new_page(viewport={'width': width, 'height': 844}, reduced_motion='reduce')
    if unavailable:
        art = urljoin(page.request.get(URL).url, 'assets/plates/')
        manifest = page.request.get(urljoin(art, 'plates-desk.json')).json()
        for name in ('boat', 'water'):
            bundle = manifest['stations'][name].get('bundle')
            if bundle:
                filename = f'desk-{name}.jpg'
                fallback = page.request.get(urljoin(art, filename))
                current = page.request.get(urljoin(art, f'{bundle}/{filename}'))
                assert current.ok and fallback.ok and current.body() == fallback.body(), name
        page.route('**/plates-desk.json', lambda r: r.fulfill(status=503))
        page.add_init_script("const get = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function(t,...a){ return /webgl/.test(t) ? null : get.call(this,t,...a) }")
    requested = []
    page.on('request', lambda r: requested.append(r.url))
    page.goto(URL)
    assert not any('boat-photos.js' in u or u.endswith(('desk-boat.jpg','desk-water.jpg')) for u in requested)
    link = page.locator('#boat-photos-open')
    link.click()
    dialog = page.locator('#boat-photos')
    expect(dialog).to_be_visible()
    zoom = dialog.locator('#photo-zoom')
    expect(zoom).to_be_enabled()
    img = dialog.locator('img')
    assert img.evaluate("im=>im.naturalWidth>500 && im.currentSrc.endsWith('desk-boat.jpg')")
    if unavailable:
        assert '/renders/' not in img.get_attribute('src')
    dialog.get_by_role('button', name='船尾水面').click()
    expect(zoom).to_be_enabled()
    assert img.evaluate("im=>im.currentSrc.endsWith('desk-water.jpg')")
    zoom.click()
    assert zoom.get_attribute('aria-pressed') == 'true'
    assert dialog.locator('.photo-frame').evaluate("el=>el.scrollWidth>el.clientWidth && el.scrollLeft>0")
    if OUT and not unavailable:
        OUT.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT/f'{engine}-{width}-detail.png'),scale='css')
    zoom.click()
    assert dialog.locator('.photo-frame').evaluate("el=>el.scrollLeft===0")
    if width == 390:
        page.keyboard.press('Escape')
    else:
        dialog.get_by_role('button', name='關閉晨舟近照').click()
    expect(dialog).not_to_be_visible()
    expect(link).to_be_focused()
    link.click()
    expect(dialog).to_be_visible()
    expect(zoom).to_be_enabled()
    assert img.evaluate("im=>im.currentSrc.endsWith('desk-boat.jpg')")
    assert zoom.get_attribute('aria-pressed')=='false'
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    print(engine, width, 'fallback' if unavailable else 'catalog', 'passed', flush=True)
    page.close()



def test_pending_catalog(browser, engine):
    page = browser.new_page(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
    pending = []
    page.goto(URL)
    page.route('**/plates-desk.json', lambda route: pending.append(route))
    page.locator('#boat-photos-open').click()
    photo = page.locator('.photo-frame img')
    zoom = page.locator('#photo-zoom')
    for name in ('boat', 'water'):
        if name == 'water':
            page.locator('#boat-photos [data-photo="water"]').click()
        expect(zoom).to_be_enabled(timeout=5000)
        assert photo.evaluate('im => new URL(im.currentSrc).pathname').endswith(f'/plates/desk-{name}.jpg')
    assert len(pending) == 1
    zoom.click()
    assert zoom.get_attribute('aria-pressed') == 'true'
    page.keyboard.press('Escape')
    pending[0].continue_()
    expect(page.locator('#boat-photos')).not_to_be_visible()
    expect(page.locator('#boat-photos-open')).to_be_focused()
    page.unroute('**/plates-desk.json')
    page.locator('#boat-photos-open').click()
    expect(zoom).to_be_enabled()
    assert photo.evaluate("im => im.currentSrc.endsWith('/desk-boat.jpg')")
    print(engine, 'both standalone photographs and zoom usable while the catalog is pending', flush=True)
    page.close()


def test_slow_switch(browser, engine):
    page = browser.new_page(viewport={'width': 390, 'height': 844})
    held = []
    page.route('**/desk-boat.jpg', lambda route: held.append(route))
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.on")
    with page.expect_request('**/desk-boat.jpg'):
        page.locator('#boat-photos-open').click()
    page.locator('#boat-photos [data-photo="water"]').click()
    expect(page.locator('#photo-zoom')).to_be_enabled()
    assert held
    for route in held:
        route.continue_()
    page.wait_for_timeout(220)
    assert page.locator('.photo-frame img').evaluate("im=>im.currentSrc.endsWith('desk-water.jpg')")
    frames = page.evaluate('__canal.stats.frames')
    page.wait_for_timeout(650)
    assert page.evaluate('__canal.stats.frames') == frames, 'Covered river kept drawing'
    page.keyboard.press('Escape')
    page.wait_for_function('f=>__canal.stats.frames>f+2', arg=frames,timeout=6000)
    print(engine, 'late first photo ignored, background paused and resumed', flush=True)
    page.close()


if __name__ == '__main__':
    with sync_playwright() as p:
        for engine in ('chromium','webkit'):
            options={'channel':'chrome','args':['--use-angle=metal']} if engine=='chromium' else {}
            browser=getattr(p,engine).launch(**options)
            for width in (320,390,1280):test_photos(browser,engine,width)
            test_photos(browser,engine,390,True)
            test_pending_catalog(browser,engine)
            test_slow_switch(browser, engine)
            browser.close()
