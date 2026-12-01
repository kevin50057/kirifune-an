import asyncio, sys
from playwright.async_api import async_playwright
from PIL import Image, ImageEnhance
SECS=[(s,150) for s in sys.argv[2].split(",")]
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=ARGS)
        ctx=await b.new_context(viewport={"width":1538,"height":756},device_scale_factor=1, locale="zh-TW"); await ctx.add_init_script("window.CANAL_QUALITY=\"high\""); pg=await ctx.new_page()
        await pg.goto("http://127.0.0.1:8765/index.html"); await pg.wait_for_function('window.__canal && document.querySelector("#canal").classList.contains("ready")',timeout=60000)
        await pg.wait_for_function("__canal.info().plates >= 4", timeout=120000)
        for sec,off in SECS:
            await pg.evaluate("([s,o])=>{const r=document.getElementById(s).getBoundingClientRect(); window.scrollTo(0, window.scrollY + r.top - o)}",[sec,off]); await pg.wait_for_timeout(5000)
            await pg.screenshot(path=f"out/seam-{sec}.png")
        await b.close()
    secs=[s for s,_ in SECS]
    W=Image.new('RGB',(1538, 240*len(secs)))
    for i,s in enumerate(secs):
        im=Image.open(f"out/seam-{s}.png").convert('RGB').crop((0,30,1538,270)); im=ImageEnhance.Contrast(ImageEnhance.Brightness(im).enhance(1.6)).enhance(1.3); W.paste(im,(0,i*240))
    W.save(sys.argv[1],quality=90)
asyncio.run(main())
