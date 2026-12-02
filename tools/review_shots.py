import asyncio, os
from pathlib import Path
from playwright.async_api import async_playwright
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
URL=os.environ.get("SITE_URL", "http://127.0.0.1:8765/index.html")
READY='window.__canal && document.querySelector("#canal").classList.contains("ready")'
async def main():
    Path("review").mkdir(exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome", args=ARGS)
        for name,w,h,dpr in (("desk",1440,900,1),("m390",390,844,2)):
            ctx=await b.new_context(viewport={"width":w,"height":h},device_scale_factor=dpr, locale="zh-TW"); await ctx.add_init_script("window.CANAL_QUALITY=\"high\""); pg=await ctx.new_page()
            await pg.goto(URL); await pg.wait_for_function(READY,timeout=40000); await pg.wait_for_function("__canal.info().station === 'hero' && __canal.info().time > 4.2", timeout=300000)
            try: await pg.wait_for_function("!__canal.light.on || __canal.light.relit>0", timeout=120000)
            except Exception: print("no-relight", name)
            await pg.wait_for_timeout(1500)
            await pg.screenshot(path=f"review/{name}-hero-ui.png")
            await pg.add_style_tag(content="main,header,footer,.sound,.dock{visibility:hidden!important}")
            await pg.screenshot(path=f"review/{name}-hero-scene.png")
            if True:
                for tag,prog in ((("pass-boat",{"a":1,"b":0.12,"c":0}),("mid-canal",{"a":1,"b":0.62,"c":0}),("bridge",{"a":1,"b":1,"c":1})) if name=="desk" else (("pass-boat",{"a":1,"b":0.12,"c":0}),("bridge",{"a":1,"b":1,"c":1}))):
                    await pg.evaluate("p=>{window.__hold=setInterval(()=>__canal.setProgress(p),50)}",prog)
                    await pg.wait_for_timeout(4000)
                    try: await pg.wait_for_function("(()=>{const b=__canal.info().leg,L=__canal.light; return __canal.speed<0.003 && (b<0.004||b>0.996) && Math.abs(L.tod-L.want)<0.002 && (!L.on||L.relit>0)})()", timeout=90000)   # 停下來之後鏡頭會靠到最近一站：等它到了再拍（軟體算圖的幀率很低，固定等幾秒不夠）
                    except Exception: print("no-settle", name, tag)
                    await pg.wait_for_timeout(2500)
                    await pg.screenshot(path=f"review/{name}-{tag}-scene.png")
                    await pg.evaluate("clearInterval(window.__hold)")
            await ctx.close()
        await b.close()
asyncio.run(main())
