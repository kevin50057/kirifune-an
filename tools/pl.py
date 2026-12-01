# usage: pl.py desk|m390 name:a,b,c[:nosnap] ...   → out/p-<dev>-<name>.png （UI 隱藏）
import asyncio, sys, json
from playwright.async_api import async_playwright
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
URL="http://127.0.0.1:8765/index.html"
READY='window.__canal && document.querySelector("#canal").classList.contains("ready")'
async def main():
    dev=sys.argv[1]; w,h,dpr={"desk":(1440,900,1),"m390":(390,844,2),"wide":(1920,1080,1),"win":(1538,744,1),"tab":(820,1180,1)}[dev]
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=ARGS)
        ctx=await b.new_context(viewport={"width":w,"height":h},device_scale_factor=dpr, locale="zh-TW"); await ctx.add_init_script("window.CANAL_QUALITY=\"high\""); pg=await ctx.new_page(); logs=[]
        pg.on("console", lambda m: logs.append(m.type+": "+m.text[:300]) if "GL Driver" not in m.text else None)
        pg.on("pageerror", lambda e: logs.append("PAGEERROR: "+str(e)[:300]))
        await pg.goto(URL); await pg.wait_for_function(READY,timeout=60000)
        await pg.add_style_tag(content="main,header,footer,.sound,.dock{visibility:hidden!important}")
        await pg.wait_for_function("__canal.info().plates >= 4", timeout=120000)
        for spec in sys.argv[2:]:
            parts=spec.split(":"); name=parts[0]; a,b_,c=[float(v) for v in parts[1].split(",")]; nos=len(parts)>2
            await pg.evaluate("([p,n])=>{__canal.noSnap=n;clearInterval(window.__hold);let k=0;window.__hold=setInterval(()=>__canal.setProgress(n?{a:p.a,b:p.b+1e-6*(k++%2),c:p.c}:p),50)}",[{"a":a,"b":b_,"c":c},nos])
            await pg.wait_for_timeout(3000)
            if not nos:
                try: await pg.wait_for_function("(()=>{const b=__canal.info().leg; return __canal.speed<0.003 && (b<0.004||b>0.996)})()", timeout=60000)
                except Exception as e: print("no-settle", name)
            await pg.wait_for_timeout(2500)
            await pg.screenshot(path=f"out/p-{dev}-{name}.png"); print(name, json.dumps(await pg.evaluate("__canal.info()")))
        print(json.dumps(await pg.evaluate("__canal.stats")), logs[:6])
        await b.close()
asyncio.run(main())
