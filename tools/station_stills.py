# Same-camera stills for A/B comparisons: each shot holds a scroll position until the intended station is displayed.
#   SITE_URL=http://127.0.0.1:8765/index.html python3 tools/station_stills.py OUT desk:b3:1,0.5,0:b3 m390:c4:1,1,1:c4:1.0
# A shot is DEVICE:NAME:a,b,c:STATION[:TOD]; TOD (0 night .. 1 sunrise) is optional, default is the route's own light.
import asyncio, os, sys
from playwright.async_api import async_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from review_capture import ARGS, READY, hold, tod
URL = os.environ.get("SITE_URL", "http://127.0.0.1:8765/index.html")
HIDE = "main,header,footer,.sound,.dock,.scene-toggle{visibility:hidden!important}"
SIZES = {"desk": (1440, 900, 1), "m390": (390, 844, 2)}

def parse(spec):
    dev, name, prog, want, *rest = spec.split(":")
    a, b, c = (float(v) for v in prog.split(","))
    return dev, name, {"a": a, "b": b, "c": c}, want, (float(rest[0]) if rest else None)

async def main():
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    shots = [parse(s) for s in sys.argv[2:]]
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", args=ARGS)
        for dev in dict.fromkeys(s[0] for s in shots):
            w, h, dpr = SIZES[dev]
            ctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=dpr, locale="zh-TW")
            await ctx.add_init_script('window.CANAL_QUALITY="high"')
            pg = await ctx.new_page(); pg.on("pageerror", lambda e: print("PAGEERROR", e))
            await pg.goto(URL); await pg.wait_for_function(READY, timeout=60000)
            await pg.wait_for_function("__canal.info().station==='hero'&&__canal.info().time>4.2", timeout=300000)
            await pg.add_style_tag(content=HIDE)
            for d, name, prog, want, t in shots:
                if d != dev: continue
                await pg.evaluate("__canal.setTod(null)")
                await hold(pg, prog, want)
                if t is not None: await tod(pg, t)
                got = await pg.evaluate("__canal.info().displayStation")
                print(dev, name, got, "OK" if got == want else "WRONG", await pg.evaluate("JSON.stringify(__canal.light)"), flush=True)
                await pg.screenshot(path=f"{out}/{dev}-{name}.png")
            await ctx.close()
        await browser.close()

asyncio.run(main())
