import asyncio, sys, json
from playwright.async_api import async_playwright
from PIL import Image, ImageChops
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
async def main():
    spec=sys.argv[1]; a,b_,c=[float(v) for v in spec.split(",")]
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=ARGS)
        ctx=await b.new_context(viewport={"width":1538,"height":744},device_scale_factor=1); pg=await ctx.new_page()
        await pg.goto("http://127.0.0.1:8765/index.html"); await pg.wait_for_function('window.__canal && document.querySelector("#canal").classList.contains("ready")',timeout=60000)
        await pg.add_style_tag(content="main,header,footer,.sound,.dock{visibility:hidden!important}")
        await pg.wait_for_function("__canal.info().plates >= 6", timeout=120000)
        await pg.evaluate("([p])=>{__canal.noSnap=true;let k=0;window.__hold=setInterval(()=>__canal.setProgress({a:p.a,b:p.b+1e-6*(k++%2),c:p.c}),50)}",[{"a":a,"b":b_,"c":c}])
        await pg.wait_for_timeout(7000)
        for n,v in (("A",1),("B",2),("AB",0)):
            await pg.evaluate(f"__canal.solo={v}"); await pg.wait_for_timeout(1500); await pg.screenshot(path=f"out/solo-{n}.png")
        print(json.dumps(await pg.evaluate("__canal.info()")))
        await b.close()
    A=Image.open("out/solo-A.png").convert('RGB'); B=Image.open("out/solo-B.png").convert('RGB'); AB=Image.open("out/solo-AB.png").convert('RGB')
    W=Image.new('RGB',(1538,744*3+20)); W.paste(A,(0,0)); W.paste(B,(0,754)); W.paste(AB,(0,1508)); W.resize((1026,1502)).save(sys.argv[2],quality=90)
asyncio.run(main())
