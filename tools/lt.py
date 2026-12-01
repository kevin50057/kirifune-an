# usage: lt.py <dev> <name>:<a,b,c>:<tod|auto>[:ui][:js=...] ...  → out/lt-<dev>-<name>.png
# 光線與拆解的截圖：tod 是 0..1 或 auto；加 ui 就保留頁面介面；js= 之後接要先執行的指令
import asyncio, sys, json
from playwright.async_api import async_playwright
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
URL="http://127.0.0.1:8765/index.html"
READY='window.__canal && document.querySelector("#canal").classList.contains("ready")'
async def main():
    dev=sys.argv[1]; w,h,dpr={"desk":(1440,900,1),"m390":(390,844,2),"wide":(1920,1080,1),"win":(1538,744,1)}[dev]
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=ARGS)
        ctx=await b.new_context(viewport={"width":w,"height":h},device_scale_factor=dpr, locale="zh-TW"); await ctx.add_init_script("window.CANAL_QUALITY=\"high\""); pg=await ctx.new_page(); logs=[]
        pg.on("console", lambda m: logs.append(m.type+": "+m.text[:300]) if "GL Driver" not in m.text else None)
        pg.on("pageerror", lambda e: logs.append("PAGEERROR: "+str(e)[:300]))
        await pg.goto(URL); await pg.wait_for_function(READY,timeout=60000)
        hide = await pg.add_style_tag(content="main,header,footer,.sound,.dock{visibility:hidden!important}")
        for spec in sys.argv[2:]:
            parts=spec.split(":"); name=parts[0]; a,b_,c=[float(v) for v in parts[1].split(",")]; tod=parts[2]; ui="ui" in parts[3:]; js=[q[3:] for q in parts[3:] if q.startswith("js=")]
            await pg.evaluate("(v)=>{document.querySelectorAll('style').forEach(s=>{if(s.textContent.includes('.dock{visibility'))s.disabled=v})}", ui)
            await pg.evaluate("([p,t])=>{clearInterval(window.__hold);window.__hold=setInterval(()=>__canal.setProgress(p),50);__canal.setTod(t)}",[{"a":a,"b":b_,"c":c}, None if tod=="auto" else float(tod)])
            for j in js: await pg.evaluate(j)
            await pg.wait_for_timeout(2500)
            try: await pg.wait_for_function("(()=>{const i=__canal.info(),L=__canal.light; return __canal.speed<0.003 && (i.leg<0.004||i.leg>0.996) && Math.abs(L.tod-L.want)<0.002 && (!L.on || L.relit>0)})()", timeout=60000)
            except Exception as e: print("no-settle", name)
            await pg.wait_for_timeout(2500)
            await pg.screenshot(path=f"out/lt-{dev}-{name}.png"); print(name, json.dumps(await pg.evaluate("({...__canal.info(), light: __canal.light, ri: __canal.renderInfo})")))
        print(json.dumps(await pg.evaluate("__canal.stats")), logs[:8])
        await b.close()
asyncio.run(main())
