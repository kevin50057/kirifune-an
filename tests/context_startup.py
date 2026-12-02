"""Lose the canvas context inside Three.js construction, before the scene API exists."""
import os
from playwright.sync_api import expect, sync_playwright

URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8769')
BASELINE = os.environ.get('MEASURE_BASELINE') == '1'

def visit(browser, engine, failures):
    page = browser.new_page(viewport={'width':390,'height':844}, reduced_motion='reduce')
    page.set_default_timeout(45000)
    page.add_init_script("""(() => {
        const make = HTMLCanvasElement.prototype.getContext;
        const contexts = new WeakSet();
        window.starts = 0;
        window.seenLosses = 0;
        window.lastLoss = null;
        document.addEventListener('webglcontextlost', e => {
            if (e.target.id === 'canal') window.seenLosses++;
        }, true);
        HTMLCanvasElement.prototype.getContext = function (kind, ...rest) {
            const gl = make.call(this, kind, ...rest);
            if (kind !== 'webgl2' || this.id !== 'canal' || !gl || contexts.has(gl)) return gl;
            contexts.add(gl);
            window.starts++;
            if (window.starts <= FAILURES) {
                window.lastLoss = gl.getExtension('WEBGL_lose_context');
                lastLoss.loseContext();
            }
            return gl;
        };
    })()""".replace('FAILURES',str(failures)))
    errors = []
    page.on('pageerror',lambda error: errors.append(str(error)))
    page.goto(URL, wait_until='commit')
    page.wait_for_function('window.seenLosses >= 1')
    expect(page.locator('#dock')).to_be_hidden()
    page.locator('#f-name').fill('林舟')
    if BASELINE:
        page.wait_for_timeout(3400)
        assert page.evaluate("window.starts === 1 && !window.__canal && document.documentElement.classList.contains('no-gl')")
        print(engine,'first lost context remained on the poster',flush=True)
    else:
        if failures >= 3:
            page.wait_for_function('starts === 3 && seenLosses === 3')
            page.wait_for_timeout(700)
            assert page.evaluate('starts === 3 && !window.__canal')
            page.evaluate('lastLoss.restoreContext()')
        page.wait_for_function("window.__canal?.light.resolution === 'full' && document.querySelector('#canal').classList.contains('ready')")
        expect(page.locator('#f-name')).to_have_value('林舟')
        expected = failures+1
        assert page.evaluate('starts') == expected
        page.locator('#lab-btn').click()
        page.locator('#lab [data-solo="lan"]').click()
        page.wait_for_function("__canal.light.solo === 'lan'")
        print(engine,failures,'losses, recovered on canvas',expected,'form and lantern control retained',flush=True)
    assert not errors, errors
    page.close()

if __name__ == '__main__':
    with sync_playwright() as pw:
        for engine in (pw.chromium, pw.webkit):
            b = engine.launch(channel='chrome',args=['--use-angle=metal']) if engine.name=='chromium' else engine.launch()
            try:
                for losses in ((1,) if BASELINE else (1,3)):
                    visit(b,engine.name,losses)
            finally:
                b.close()
