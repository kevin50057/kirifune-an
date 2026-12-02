"""Test a real intermediate camera, compatible catalogs, and the two-camera fallback."""
import os

from playwright.sync_api import sync_playwright

URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8769')
DEVICE = os.environ.get('MIDPOINT_DEVICE', 'm390')
SAMPLE = os.environ.get('OPENING_SAMPLE', 'a00')
FRACTIONS = {'a00': .5, 'a75': .75}
VIEWPORTS = {'m390': {'width': 390, 'height': 844}, 'desk': {'width': 1024, 'height': 640}}


def scroll_to_fraction(page, fraction):
    page.evaluate("""async ([device, fraction]) => {
        const response = await fetch('assets/plates/plates-' + device + '.json');
        const {stations} = await response.json();
        const start = stations.hero.pos[2];
        const progress = fraction * (start - stations.a0.pos[2]) / (start - 1.2);
        let low = 0, high = 1;
        for (let i = 0; i < 20; i++) {
            const half = (low + high) / 2;
            if (half * half * (3 - 2 * half) < progress) low = half;
            else high = half;
        }
        scrollTo({top: high * innerHeight * .9, behavior: 'instant'});
    }""", [DEVICE, fraction])


def at_station(page, name):
    page.wait_for_function("""name => __canal.info().displayStation === name
        && __canal.light.resolution === 'full'""", arg=name)


def check(browser, engine, mode):
    page = browser.new_page(viewport=VIEWPORTS[DEVICE], has_touch=DEVICE == 'm390')
    requests, errors = [], []
    page.on('request', lambda request: requests.append(request.url))
    page.on('pageerror', lambda error: errors.append(str(error)))
    mask = f'{DEVICE}-{SAMPLE}-m.png'
    if mode == 'saver':
        page.add_init_script("Object.defineProperty(navigator,'connection',{value:{saveData:true,effectiveType:'4g'}})")
    if mode == 'low-memory':
        page.add_init_script("Object.defineProperty(navigator,'deviceMemory',{value:2})")
    if mode == 'missing':
        page.route('**/' + mask, lambda route: route.fulfill(status=503))
    if mode in ('stale', 'legacy'):
        def change_catalog(route):
            response = route.fetch()
            catalog = response.json()
            if mode == 'stale':
                catalog['midpoints'][SAMPLE]['parentSceneRevision'] = 'different scene'
            else:
                catalog.pop('midpoints')
            route.fulfill(response=response, json=catalog)
        page.route(f'**/plates-{DEVICE}.json', change_catalog)

    page.set_default_timeout(60000)
    page.goto(URL)
    if mode == 'low-memory':
        # The existing low-memory route uses baked photographs.
        page.wait_for_function("window.__canal?.info().displayStation==='hero'")
    else:
        page.wait_for_function("window.__canal?.light.resolution==='full'")
    scroll_to_fraction(page, FRACTIONS[SAMPLE])
    if mode == 'matching':
        at_station(page, SAMPLE)
        assert any(mask in url for url in requests)
        for group in ('sky', 'sun', 'lan', 'win'):
            page.evaluate('group => __canal.setView({solo:group})', group)
            page.wait_for_function("""group => __canal.light.solo === group
                && __canal.light.resolution === 'full'""", arg=group)
    elif mode == 'missing':
        page.wait_for_function("""name => performance.getEntriesByType('resource')
            .some(entry => entry.name.includes(name))""", arg=mask)
    else:
        available = ['hero', 'a0']
        if mode == 'stale':
            available.extend(name for name in FRACTIONS if name != SAMPLE)
        page.wait_for_function("""names => __canal.info().plates > 1 &&
            names.includes(__canal.info().displayStation)""", arg=available)

    for name, fraction in [('a0', 1), ('hero', 0)]:
        scroll_to_fraction(page, fraction)
        if mode == 'low-memory':
            page.wait_for_function("name => __canal.info().displayStation === name", arg=name)
        else:
            at_station(page, name)
    if mode == 'missing':
        assert sum(mask in url for url in requests) == 1, requests
    if mode not in ('matching', 'missing'):
        assert not any(f'{DEVICE}-{SAMPLE}-' in url for url in requests), requests
    assert not errors, errors
    print(engine, DEVICE, SAMPLE, mode, 'passed', flush=True)
    page.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        for engine in (pw.chromium, pw.webkit):
            options = {'channel': 'chrome', 'args': ['--use-angle=metal']} if engine == pw.chromium else {}
            browser = engine.launch(**options)
            for mode in ('matching', 'missing', 'stale', 'legacy', 'saver', 'low-memory'):
                check(browser, engine.name, mode)
            browser.close()
