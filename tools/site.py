import asyncio, sys, json
from playwright.async_api import async_playwright
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
async def run(name, w, h, dpr):
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=ARGS)
        ctx = await b.new_context(viewport={"width":w,"height":h}, device_scale_factor=dpr, locale="zh-TW"); await ctx.add_init_script("window.CANAL_QUALITY=\"high\""); pg = await ctx.new_page(); errs=[]
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type=="error" else None)
        await pg.goto("http://127.0.0.1:8765/index.html"); await pg.wait_for_function('window.__canal && document.querySelector("#canal").classList.contains("ready")', timeout=90000)
        await pg.wait_for_function("__canal.info().plates >= 11", timeout=300000)
        res = {}
        for sec in ("story","rooms","boat","dining","stay","access","reserve"):
            await pg.evaluate(f'document.documentElement.style.scrollBehavior="auto"; document.getElementById("{sec}").scrollIntoView(); window.scrollBy(0, {0 if sec in ("stay","access") else int(h*0.12)})'); await pg.wait_for_timeout(4500)
            await pg.screenshot(path=f"out/site-{name}-{sec}.png")
            res[sec] = await pg.evaluate("({y: Math.round(scrollY), ox: document.documentElement.scrollWidth - innerWidth, st: __canal.info().station})")
        # every nav / footer link lands
        links = await pg.evaluate('[...document.querySelectorAll("a[href^=\\"#\\"]")].map(a => a.getAttribute("href")).filter((v,i,a)=>a.indexOf(v)===i)')
        miss = [l for l in links if not await pg.evaluate(f'!!document.querySelector("{l}")')]
        print(name, json.dumps(res, ensure_ascii=False), "links", len(links), "missing", miss, "errors", errs[:3])
        await b.close()
async def main():
    for a in sys.argv[1:]:
        if a == "desk": await run("desk", 1440, 900, 1)
        if a == "m390": await run("m390", 390, 844, 2)
asyncio.run(main())
