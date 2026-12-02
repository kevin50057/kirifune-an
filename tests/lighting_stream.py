"""Exercise actual Cycles light images under a stalled download and a transient HTTP error."""
import asyncio
import os
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

from playwright.async_api import async_playwright, expect

URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8765')
OUT = os.environ.get('LIGHT_CAPTURES')
HERO_LIGHT = re.compile(r'/m390-hero-(sky|sun|lan|win)\.jpg(?:\?|$)')


async def mobile(browser, engine):
    page = await browser.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                                  has_touch=True, reduced_motion='reduce')
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('console', lambda msg: errors.append(msg.text) if 'shader error' in msg.text.lower() else None)
    release = asyncio.Event()
    attempts = Counter()

    async def light_request(route):
        name = HERO_LIGHT.search(route.request.url)[1]
        attempts[name] += 1
        await release.wait()
        if name == 'sun' and attempts[name] == 1:
            await route.fulfill(status=503, headers={'Cache-Control': 'no-store'}, body='Retry')
        else:
            await route.continue_()

    async def check(mode):
        await page.wait_for_function('mode => window.__canal?.light.resolution === mode', arg=mode)
        for label, tod, solo in [('dawn', 0.35, None), ('night', 0, None), ('sunrise', 1, None),
                                 *((g, 0.35, g) for g in ('sky', 'sun', 'lan', 'win'))]:
            await page.evaluate('([tod, solo]) => {__canal.setTod(tod); __canal.setView({solo})}', [tod, solo])
            state = await page.evaluate('__canal.light')
            assert (state['resolution'], state['tod'], state['solo']) == (mode, tod, solo), state
            if solo == 'sky':
                # Isolate the same Cycles pass with both extremes of the composite
                # lighting controls. A leftover screen-space glow changes the pixels.
                stills = []
                for endpoint in (0, 1):
                    await page.evaluate('t => __canal.setTod(t)', endpoint)
                    stills.append(await page.screenshot(scale='css', style='main, header, footer, .dock {visibility:hidden!important}'))
                assert stills[0] == stills[1], f'{engine} {mode}: other light appears in the isolated sky'
                await page.evaluate('t => __canal.setTod(t)', tod)
            if OUT:
                folder = Path(OUT)
                folder.mkdir(exist_ok=True, parents=True)
                await page.screenshot(path=str(folder / f'{engine}-{mode}-{label}.png'), scale='css')

    await page.route(HERO_LIGHT, light_request)
    await page.goto(URL)
    await page.wait_for_function('window.__canal?.light.resolution === "preview"')
    await page.locator('#tod-btn').click()
    await page.locator('#tod-range').fill('100')
    await expect(page.locator('#tod')).to_be_visible()
    assert (await page.evaluate('__canal.light'))['tod'] == 1
    # Capture the rendered art at the same static camera with the page furniture hidden.
    if OUT:
        await page.add_style_tag(content='body *:not(#canal):not(:has(#canal)){visibility:hidden!important}')
    await check('preview')
    release.set()
    await check('full')
    assert attempts['sun'] >= 2 and set(attempts) == {'sky', 'sun', 'lan', 'win'}, attempts
    assert not errors, errors
    print(engine, 'portrait: four-light preview, seven lighting states, HTTP 503 recovery, full detail', dict(attempts), flush=True)
    await page.close()


async def rotate(browser):
    page = await browser.new_page(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
    release = asyncio.Event()

    async def wait_for_rotation(route):
        await release.wait()
        await route.continue_()

    await page.route(HERO_LIGHT, wait_for_rotation)
    await page.goto(URL)
    await page.wait_for_function('window.__canal?.light.resolution === "preview"')
    await page.set_viewport_size({'width': 1024, 'height': 640})
    await page.wait_for_function('__canal.info().set === "desk" && __canal.light.resolution === "full"')
    release.set()
    await page.wait_for_timeout(400)
    assert await page.evaluate('__canal.info().set === "desk" && __canal.light.resolution === "full"')
    await page.set_viewport_size({'width': 390, 'height': 844})
    await page.wait_for_function('__canal.info().set === "m390" && __canal.light.resolution === "full"')
    print('Rotation during a pending light request: portrait / landscape / portrait OK', flush=True)
    await page.close()


async def travel(browser):
    page = await browser.new_page(viewport={'width': 864, 'height': 540})
    release = asyncio.Event()
    async def delay(route):
        await release.wait()
        await route.continue_()

    await page.route(re.compile(r'/desk-a1-(sky|sun|lan|win)\.jpg'), delay)
    await page.goto(URL)
    await page.wait_for_function('window.__canal?.light.resolution === "full"')
    await page.locator('#tod-btn').click()
    await page.locator('#tod-range').fill('100')
    await page.wait_for_function('__canal.light.tod === 1')
    await page.evaluate("scrollTo({top: innerHeight * 0.495, behavior: 'instant'})")
    await page.wait_for_function('__canal.light.resolution === "preview" && __canal.info().blend > 0.99')
    await page.wait_for_timeout(500)
    await expect(page.locator('#tod')).to_be_visible()
    assert await page.evaluate('__canal.light.tod === 1 && __canal.light.resolution === "preview"')
    release.set()
    await page.wait_for_function('__canal.light.resolution === "full"')
    await expect(page.locator('#tod')).to_be_visible()
    print('Desk route: sunrise and its open controls survive a delayed camera change', flush=True)
    await page.close()


async def missing_preview(browser):
    page = await browser.new_page(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
    release = asyncio.Event()

    async def delay(route):
        await release.wait()
        await route.continue_()

    await page.route('**/lighting-v1.jpg', lambda route: route.fulfill(status=404))
    await page.route(HERO_LIGHT, delay)
    await page.goto(URL)
    await page.wait_for_function('window.__canal?.light.available && !__canal.light.on')
    await page.locator('#tod-btn').click()
    await page.locator('#tod-range').fill('100')
    release.set()
    await page.wait_for_function('__canal.light.resolution === "full" && __canal.light.tod === 1')
    await expect(page.locator('#tod')).to_be_visible()
    print('Missing preview: the base frame, controls, and independent full-light download recover', flush=True)
    await page.close()


async def main():
    async with async_playwright() as playwright:
        for engine in ('chromium', 'webkit'):
            browser = (await playwright.chromium.launch(channel='chrome', args=['--use-angle=metal'])
                       if engine == 'chromium' else await playwright.webkit.launch())
            await mobile(browser, engine)
            if engine == 'chromium':
                await rotate(browser)
                await missing_preview(browser)
                # A partial art preview may have only the portrait bundle installed.
                # Run the route case on a site with a packed desktop approach camera.
                probe = await browser.new_page()
                response = await probe.request.get(urljoin(URL, 'assets/plates/plates-desk.json'))
                desk = await response.json()
                await probe.close()
                if desk['stations']['a1'].get('lightPreview'):
                    await travel(browser)
                else:
                    print('Desk route case skipped: this staged site has no a1 light preview', flush=True)
            await browser.close()


if __name__ == '__main__':
    asyncio.run(main())
