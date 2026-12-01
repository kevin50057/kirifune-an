# 技術展示的補充證據：沒有 WebGL 時的備援畫面、第一次進站的提示、兩站之間的過場
import asyncio
from playwright.async_api import async_playwright
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
URL="http://127.0.0.1:8765/index.html"
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=ARGS)
        for name,w,h,dpr in (("desk",1440,900,1),("m390",390,844,2)):
            ctx=await b.new_context(viewport={"width":w,"height":h},device_scale_factor=dpr,locale="zh-TW")
            await ctx.add_init_script("const g=HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext=function(t,...a){ if(String(t).startsWith('webgl')) return null; return g.call(this,t,...a); };")
            pg=await ctx.new_page(); await pg.goto(URL); await pg.wait_for_timeout(2500)
            print(name, 'no-gl class', await pg.evaluate("document.documentElement.classList.contains('no-gl')"), 'dock hidden', await pg.evaluate("getComputedStyle(document.querySelector('#dock')).display"))
            await pg.screenshot(path=f"out/lt-{name}-fallback-no-webgl-ui.png"); await ctx.close()
        ctx=await b.new_context(viewport={"width":1440,"height":900},locale="zh-TW"); await ctx.add_init_script("window.CANAL_QUALITY=\"high\""); pg=await ctx.new_page()
        await pg.goto(URL); await pg.wait_for_function('window.__canal && document.querySelector("#canal").classList.contains("ready")',timeout=60000)
        await pg.wait_for_function("__canal.light.on && __canal.light.relit>0 && !document.querySelector('#dock-tip').hidden", timeout=60000); await pg.wait_for_timeout(2500)
        await pg.screenshot(path="out/lt-desk-hint-first-visit-ui.png"); print('tip', await pg.evaluate("document.querySelector('#dock-tip').textContent"))
        await pg.add_style_tag(content="main,header,footer,.sound,.dock{visibility:hidden!important}")
        await pg.evaluate("()=>{__canal.noSnap=true;let k=0;window.__hold=setInterval(()=>__canal.setProgress({a:1,b:0.205+1e-6*(k++%2),c:0}),50)}"); await pg.wait_for_timeout(26000)
        print('mid', await pg.evaluate("JSON.stringify({leg:__canal.info().leg, blend:__canal.info().blend, st:__canal.info().station})"))
        await pg.screenshot(path="out/lt-desk-scroll-transition-mid-scene.png")
        await b.close()
asyncio.run(main())
