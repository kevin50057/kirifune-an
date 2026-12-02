"""Exercise the live frame statistics, including long frames and interruptions."""
import os

from playwright.sync_api import sync_playwright


def visit(browser, name):
    page = browser.new_page(viewport={'width': 390, 'height': 844}, has_touch=True)
    page.set_default_timeout(60000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(os.environ.get('SITE_URL', 'http://127.0.0.1:8769'))
    page.wait_for_function("window.__canal?.light.resolution === 'full'")
    page.locator('#lab-btn').click()
    assert page.locator('#hud').is_hidden()
    assert page.evaluate('__canal.frameTimes') is None
    hidden_writes = page.locator('#hud').evaluate("""hud => new Promise(resolve => {
        let changes = 0;
        const observer = new MutationObserver(records => { changes += records.length; });
        observer.observe(hud, {subtree: true, childList: true, attributes: true, characterData: true});
        setTimeout(() => { observer.disconnect(); resolve(changes); }, 750);
    })""")
    assert hidden_writes == 0, hidden_writes
    page.locator('#lab-details').click()
    page.wait_for_function("__canal.frameTimes?.count >= 24 && document.querySelector('#hud-ms').textContent.includes('ms')")
    timing = page.evaluate("""async () => {
        for (let i = 0; i < 60; i++) {
            await new Promise(requestAnimationFrame);
            if (i % 5 === 0) {
                const end = performance.now() + 145;
                while (performance.now() < end) { /* deliberate long frame */ }
            }
        }
        return __canal.frameTimes;
    }""")
    assert 20 <= timing['count'] <= 120 and timing['p95'] >= 120 and timing['fps'] > 0, timing
    page.wait_for_function("parseFloat(document.querySelector('#hud-ms').textContent) >= 120")
    page.evaluate('__canal.setCovered(true)')
    page.wait_for_timeout(600)
    assert page.evaluate('__canal.frameTimes') is None
    assert page.locator('#hud-ms').inner_text() == '—'
    page.evaluate('__canal.setCovered(false)')
    page.wait_for_function('__canal.frameTimes?.count >= 20')
    page.evaluate('__canal.setReducedMotion(true)')
    page.wait_for_function("document.querySelector('#hud-fps').textContent === '靜止'")
    assert page.evaluate('__canal.frameTimes') is None
    page.evaluate('__canal.setReducedMotion(false)')
    page.wait_for_function('__canal.frameTimes?.count >= 20')
    page.locator('#lab-details').click()
    page.wait_for_timeout(600)
    assert page.evaluate('__canal.frameTimes') is None
    page.locator('#lab-details').click()
    page.wait_for_function('__canal.frameTimes?.count >= 20')
    page.keyboard.press('Escape')
    assert page.evaluate('__canal.frameTimes') is None
    assert not errors, errors
    print(name, 'long frame, covered, static, collapsed and closed states passed', timing, flush=True)
    page.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        for engine in (pw.chromium, pw.webkit):
            options = {'channel': 'chrome', 'args': ['--use-angle=metal']} if engine == pw.chromium else {}
            browser = engine.launch(**options)
            visit(browser, engine.name)
            browser.close()
