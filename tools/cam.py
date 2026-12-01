# usage: cam.py name:px,py,pz:tx,ty,tz[:fov[:focus]] ...   (desk 1440x900; prefix m: for 390x844@2)
import asyncio, sys
from playwright.async_api import async_playwright
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
URL="http://127.0.0.1:8765/index.html"
READY='window.__canal && document.querySelector("#canal").classList.contains("ready")'
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=ARGS)
        for dev,(w,h,dpr) in {"d":(1440,900,1),"m":(390,844,2)}.items():
            shots=[a for a in sys.argv[1:] if (a.startswith("m:") ) == (dev=="m")]
            if not shots: continue
            ctx=await b.new_context(viewport={"width":w,"height":h},device_scale_factor=dpr, locale="zh-TW"); await ctx.add_init_script("window.CANAL_QUALITY=\"high\""); pg=await ctx.new_page()
            pg.on("pageerror", lambda e: print("PAGEERROR", str(e)[:300]))
            await pg.goto(URL); await pg.wait_for_function(READY,timeout=60000)
            await pg.wait_for_function("__canal.info().plates >= 11 && __canal.info().time > 4.2", timeout=300000)
            await pg.add_style_tag(content="main,header,footer,.sound,.dock{visibility:hidden!important}")
            for a in shots:
                f=a[2:].split(":") if a.startswith("m:") else a.split(":")
                name=f[0]; P=[float(v) for v in f[1].split(",")]; T=[float(v) for v in f[2].split(",")]; fov=float(f[3]) if len(f)>3 else 40; foc=float(f[4]) if len(f)>4 else 0
                await pg.evaluate("([p,t,f,c])=>__canal.debugCam(p,t,f,c)",[P,T,fov,foc]); await pg.wait_for_timeout(5000)
                await pg.screenshot(path=f"out/cam-{name}.png")
            await ctx.close()
        await b.close()
asyncio.run(main())
