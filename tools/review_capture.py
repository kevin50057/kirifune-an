import asyncio, os, sys
from playwright.async_api import async_playwright
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
URL=os.environ.get("SITE_URL","http://127.0.0.1:8765/index.html"); OUT=sys.argv[1]; os.makedirs(OUT,exist_ok=True)
READY='window.__canal && document.querySelector("#canal").classList.contains("ready")'
HIDE="main,header,footer,.sound,.dock,.scene-toggle{visibility:hidden!important}"
async def hold(pg,prog,want,extra=2500):
    await pg.evaluate("p=>{clearInterval(window.__hold);window.__hold=setInterval(()=>__canal.setProgress(p),50)}",prog)
    await pg.wait_for_timeout(4000)
    # 先等鏡頭真的到了預定的那一站（displayStation），再等它停穩、光層到齊
    try: await pg.wait_for_function("w=>__canal.info().displayStation===w",arg=want,timeout=240000)
    except Exception: print("WRONG STATION",prog,want,await pg.evaluate("__canal.info().displayStation"))
    try: await pg.wait_for_function("(()=>{const b=__canal.info().leg,L=__canal.light;return __canal.speed<0.003&&(b<0.004||b>0.996)&&Math.abs(L.tod-L.want)<0.003&&(!L.on||L.resolution==='full')})()",timeout=120000)
    except Exception: print("nosettle",prog)
    await pg.wait_for_timeout(extra)
async def tod(pg,t,ms=3500):
    await pg.evaluate("t=>__canal.setTod(t)",t)
    try: await pg.wait_for_function("(()=>{const L=__canal.light;return Math.abs(L.tod-L.want)<0.003})()",timeout=120000)
    except Exception: print("nosettle tod")
    try: await pg.wait_for_function("!__canal.light.on || (__canal.light.resolution==='full' && !__canal.light.sunPending)",timeout=120000)
    except Exception: print("layers pending")
    await pg.wait_for_timeout(ms)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(channel="chrome",args=ARGS)
        for name,w,h,dpr in [d for d in (("desk",1440,900,1),("m390",390,844,2)) if d[0] in os.environ.get("ONLY","desk,m390")]:
            ctx=await b.new_context(viewport={"width":w,"height":h},device_scale_factor=dpr,locale="zh-TW"); await ctx.add_init_script('window.CANAL_QUALITY="high"'); pg=await ctx.new_page()
            pg.on("pageerror",lambda e: print("PAGEERROR",e))
            await pg.goto(URL); await pg.wait_for_function(READY,timeout=60000); await pg.wait_for_function("__canal.info().station==='hero'&&__canal.info().time>4.2",timeout=300000)
            try: await pg.wait_for_function("!__canal.light.on||__canal.light.relit>0",timeout=120000)
            except Exception: print("norelight")
            await pg.wait_for_timeout(2000); await pg.screenshot(path=f"{OUT}/{name}-hero-ui.png")
            await pg.evaluate("document.querySelector('#rooms')?.scrollIntoView()"); await pg.wait_for_timeout(6000)
            try: await pg.wait_for_function("(()=>{const b=__canal.info().leg,L=__canal.light;return __canal.speed<0.003&&(b<0.004||b>0.996)&&(!L.on||L.resolution==='full')})()",timeout=120000)
            except Exception: print("rooms nosettle")
            await pg.wait_for_timeout(3000); await pg.screenshot(path=f"{OUT}/{name}-rooms-ui.png")
            await pg.evaluate("scrollTo(0,0)"); await pg.wait_for_timeout(6000)
            await pg.add_style_tag(content=HIDE)
            await hold(pg,{"a":0,"b":0,"c":0},"hero"); print(name,"hero",await pg.evaluate("__canal.info().displayStation")); await pg.screenshot(path=f"{OUT}/{name}-hero-scene.png")
            await tod(pg,0.0); await pg.screenshot(path=f"{OUT}/tod-{name}-hero-night-scene.png")
            await tod(pg,1.0); await pg.screenshot(path=f"{OUT}/tod-{name}-hero-sunrise-scene.png")
            await pg.evaluate("__canal.setLanterns(true)"); await tod(pg,0.07,12000); await pg.screenshot(path=f"{OUT}/skylanterns-{name}-hero-scene.png")
            await pg.evaluate("__canal.setLanterns(false)"); await pg.evaluate("__canal.setTod(null)"); await pg.wait_for_function("__canal.lanterns===0",timeout=120000)
            for tag,prog,want in ((("pass-boat",{"a":1,"b":0.12,"c":0},"b1"),("mid-canal",{"a":1,"b":0.62,"c":0},"b4"),("bridge",{"a":1,"b":1,"c":1},"c2")) if name=="desk" else (("pass-boat",{"a":1,"b":0.12,"c":0},"b1"),("bridge",{"a":1,"b":1,"c":1},"c4"))):
                await hold(pg,prog,want); print(name,tag,await pg.evaluate("__canal.info().displayStation"),flush=True); await pg.screenshot(path=f"{OUT}/{name}-{tag}-scene.png")
            print(name,'bridge tod at',await pg.evaluate("__canal.info().displayStation"),flush=True)
            await tod(pg,0.0); await pg.screenshot(path=f"{OUT}/tod-{name}-bridge-night-scene.png")
            await tod(pg,1.0); await pg.screenshot(path=f"{OUT}/tod-{name}-bridge-sunrise-scene.png")
            await pg.evaluate("__canal.setLanterns(true)"); await tod(pg,0.07,12000); await pg.screenshot(path=f"{OUT}/skylanterns-{name}-bridge-scene.png")
            await ctx.close()
        await b.close()
if __name__ == "__main__":
    asyncio.run(main())
