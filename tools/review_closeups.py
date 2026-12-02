import asyncio, sys, json
from playwright.async_api import async_playwright
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
OUT=sys.argv[1]; M=json.load(open('/home/claude/kr-next/assets/plates/plates-desk.json'))['stations']
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(channel="chrome",args=ARGS)
        ctx=await b.new_context(viewport={"width":1700,"height":1063},device_scale_factor=1,locale="zh-TW"); await ctx.add_init_script('window.CANAL_QUALITY="high"'); pg=await ctx.new_page()
        pg.on("pageerror",lambda e: print("PAGEERROR",e))
        await pg.goto("http://127.0.0.1:8766/index.html"); await pg.wait_for_function('window.__canal && document.querySelector("#canal").classList.contains("ready")',timeout=60000); await pg.wait_for_function("__canal.info().time>4.2",timeout=300000)
        await pg.add_style_tag(content="main,header,footer,.sound,.dock,.scene-toggle{visibility:hidden!important}")
        for n in ("boat","water"):
            s=M[n]; await pg.evaluate("s=>__canal.debugCam(s.pos,s.tgt,s.fov,s.focus)",s); await pg.wait_for_timeout(16000)
            await pg.screenshot(path=f"{OUT}/desk-{n}-closeup.png"); print(n, await pg.evaluate("JSON.stringify([__canal.info().station,__canal.info().displayStation,__canal.light.relit])"),flush=True)
        await b.close()
asyncio.run(main())
