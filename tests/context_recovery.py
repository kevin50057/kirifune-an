"""Suspend the real WebGL context while initial images or layout changes are pending."""
import os

from playwright.sync_api import expect, sync_playwright

URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8769')
BASELINE = os.environ.get('MEASURE_BASELINE') == '1'
FULL = "window.__canal?.light.resolution === 'full' && document.querySelector('#canal').classList.contains('ready')"

def lose(page):
    page.evaluate("""() => {
        const gl = document.querySelector('#canal').getContext('webgl2');
        window.lossControl = gl.getExtension('WEBGL_lose_context');
        if (!lossControl) throw Error('WEBGL_lose_context unavailable');
        lossControl.loseContext();
    }""")
    page.wait_for_function("document.querySelector('#canal').getContext('webgl2').isContextLost() && document.querySelector('#dock').hidden")

def state(page):
    return page.evaluate("""() => ({
        ready:document.querySelector('#canal').classList.contains('ready'),
        controls:!document.querySelector('#dock').hidden,
        frames:__canal.stats.frames,
        simSteps:__canal.stats.simSteps
    })""")

def check(browser, engine, at_start):
    page = browser.new_page(viewport={'width':390, 'height':844})
    page.set_default_timeout(45000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    held = []
    if at_start:
        page.route('**/plates-m390.json', lambda route: held.append(route))
    page.goto(URL, wait_until='domcontentloaded')
    page.wait_for_function("window.__canal != null")
    if at_start:
        assert held
    else:
        page.wait_for_function(FULL)
        page.locator('#tod-btn').click()
        page.locator('#tod-range').fill('90')
        page.keyboard.press('Escape')
    lose(page)
    first = state(page)
    if at_start:
        held[0].continue_()
        page.wait_for_function("__canal.info().set === 'm390'")
    else:
        page.set_viewport_size({'width':1024, 'height':640})
    page.locator('#f-name').fill('青柳')
    page.emulate_media(reduced_motion='reduce')
    page.wait_for_function("!__canal.info().moving")
    page.emulate_media(reduced_motion='no-preference')
    page.wait_for_function("__canal.info().moving")
    page.wait_for_timeout(400)
    during = state(page)
    print(engine, 'startup' if at_start else 'rotation', 'lost',first,'after changes',during,flush=True)
    if not BASELINE:
        assert during == first and not during['ready'] and not during['controls'], (first, during)
    page.evaluate('lossControl.restoreContext()')
    dev = 'm390' if at_start else 'desk'
    page.wait_for_function(FULL + " && __canal.info().set === '" + dev + "'")
    expect(page.locator('#f-name')).to_have_value('青柳')
    page.evaluate("scrollTo({top:0,behavior:'instant'})")
    page.wait_for_function("__canal.info().displayStation === 'hero'")
    page.locator('#tod-btn').click()
    if not at_start:
        expect(page.locator('#tod-range')).to_have_value('90')
    page.locator('#tod-range').fill('100')
    page.wait_for_function('__canal.light.tod > .98')
    print(engine,dev,'restored form, full light and working slider',flush=True)
    assert not errors, errors
    page.close()

if __name__ == '__main__':
    with sync_playwright() as pw:
        for engine in (pw.chromium, pw.webkit):
            if os.environ.get('BROWSER', engine.name) != engine.name:
                continue
            b = engine.launch(channel='chrome', args=['--use-angle=metal']) if engine.name == 'chromium' else engine.launch()
            try:
                for cold in (True, False):
                    check(b, engine.name, cold)
            finally:
                b.close()
