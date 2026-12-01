import sys, json, asyncio
from playwright.async_api import async_playwright
URL = "http://127.0.0.1:8765/index.html"
ARGS=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
SETTLE = "(()=>{const i=__canal.info(); if(!i.moving) return true; const b=i.leg; return __canal.speed<0.003 && (b<0.004||b>0.996)})()"
async def settle(pg):   # 停下來之後鏡頭會靠到最近一站。軟體繪製每秒只有幾格，固定等幾秒它還在半路上：等它到了再截圖
    await pg.wait_for_timeout(800)
    try: await pg.wait_for_function(SETTLE, timeout=90000)
    except Exception: print("no-settle")
    await pg.wait_for_timeout(1800)
async def run(b, name, w, h, dpr, reduced):
    ctx = await b.new_context(viewport={"width":w,"height":h}, device_scale_factor=dpr, locale="zh-TW", reduced_motion="reduce" if reduced else "no-preference", has_touch=(w<500))
    await ctx.add_init_script("window.CANAL_QUALITY=\"high\"")
    pg = await ctx.new_page(); logs=[]
    pg.set_default_timeout(180000)
    pg.on("console", lambda m: logs.append(m.type+": "+m.text) if "GL Driver" not in m.text else None)
    pg.on("pageerror", lambda e: logs.append("PAGEERROR: "+str(e)))
    await pg.goto(URL); await pg.wait_for_function("window.__canal && document.querySelector(\"#canal\").classList.contains(\"ready\")", timeout=30000); await pg.wait_for_function("__canal.info().moving ? __canal.info().time > 4.2 : true", timeout=300000); await pg.wait_for_timeout(1500)
    R={}
    R["idle"]=await pg.evaluate("__canal.probe()")
    await pg.screenshot(path=f"out/{name}-1hero.png")
    if not reduced:
        for i in range(14):
            await pg.mouse.move(w*0.3+i*w*0.03, h*0.62+ (i%3)*30); await pg.wait_for_timeout(120)
        await pg.wait_for_timeout(1200)
        R["afterPointer"]=await pg.evaluate("__canal.probe()")
        await pg.screenshot(path=f"out/{name}-1b-ripple.png")
    f0=await pg.evaluate("__canal.stats.frames"); await pg.wait_for_timeout(1500); f1=await pg.evaluate("__canal.stats.frames"); R["framesIn1.5s"]=f1-f0
    # hero secondary -> rooms
    await pg.click("text=沿水路看客房"); await pg.wait_for_timeout(2500)
    R["roomsTop"]=await pg.evaluate("Math.round(document.querySelector('#rooms').getBoundingClientRect().top)")
    await settle(pg)
    await pg.screenshot(path=f"out/{name}-2rooms-head.png")
    await pg.evaluate("document.querySelector('.room').scrollIntoView({block:'center'})"); await pg.wait_for_timeout(3500)
    await settle(pg)
    await pg.screenshot(path=f"out/{name}-2rooms.png")
    await pg.evaluate("document.querySelectorAll('.room')[2].scrollIntoView({block:'center'})"); await pg.wait_for_timeout(3000)
    await settle(pg)
    await pg.screenshot(path=f"out/{name}-2rooms-b.png")
    # nav -> stay
    await pg.click("header nav a[href='#stay']"); await pg.wait_for_timeout(2500)
    await pg.screenshot(path=f"out/{name}-3stay.png")
    await pg.click("text=晨舟需要另外預約嗎"); 
    R["faqOpen"]=await pg.evaluate("document.querySelector('.faq details').open")
    await pg.evaluate("window.scrollBy(0, innerHeight*0.6)"); await pg.wait_for_timeout(800)
    f0=await pg.evaluate("__canal.stats.frames"); await pg.wait_for_timeout(1000); R["framesWhileCovered"]=await pg.evaluate("__canal.stats.frames")-f0
    # room card -> reserve prefilled
    await pg.evaluate("document.querySelector('[data-room=asamoya]').scrollIntoView({block:'center'})"); await pg.wait_for_timeout(800)
    await pg.click("[data-room=asamoya]"); await pg.wait_for_timeout(3000)
    R["roomPrefill"]=await pg.evaluate("document.querySelector('#f-room').value")
    R["reserveTop"]=await pg.evaluate("Math.round(document.querySelector('#reserve').getBoundingClientRect().top)")
    f0=await pg.evaluate("__canal.stats.frames")
    if not reduced: await pg.wait_for_function("f=>__canal.stats.frames>=f+2", arg=f0, timeout=120000)   # 減少動態時畫面是靜止的，不會有新的一格
    await pg.wait_for_timeout(1500)   # 軟體繪製很慢：等畫面真的重畫過再截圖
    await settle(pg)
    await pg.screenshot(path=f"out/{name}-4reserve.png")
    # invalid submit
    await pg.select_option("#f-room","hokage"); await pg.select_option("#f-guests","3")
    await pg.click("#form button[type=submit]"); await pg.wait_for_timeout(300)
    R["errors"]=await pg.evaluate("[...document.querySelectorAll('.err')].map(e=>e.textContent).filter(Boolean)")
    R["focusAfterInvalid"]=await pg.evaluate("document.activeElement.id")
    await pg.evaluate("document.querySelector('#form').scrollIntoView({block:'start'})"); await pg.wait_for_timeout(600)
    await pg.screenshot(path=f"out/{name}-5errors.png")
    await pg.select_option("#f-room","asamoya"); await pg.select_option("#f-nights","2")
    await pg.fill("#f-name","林 測試"); await pg.fill("#f-mail","test@example.com"); await pg.fill("#f-note","素泊")
    R["total"]=await pg.evaluate("document.querySelector('#total').textContent")
    await pg.click("#form button[type=submit]"); await pg.wait_for_timeout(1500)
    R["doneVisible"]=await pg.evaluate("!document.querySelector('#done').hidden && document.querySelector('#form').hidden")
    R["doneText"]=await pg.evaluate("document.querySelector('#done-list').innerText.replace(/\\n/g,' | ')")
    await pg.screenshot(path=f"out/{name}-6done.png")
    await pg.click("#edit"); R["editBack"]=await pg.evaluate("!document.querySelector('#form').hidden")
    await pg.click("#form button[type=submit]"); await pg.wait_for_timeout(500)
    await pg.click("#done a[href='#top']"); await pg.wait_for_timeout(2500)
    R["backTopScrollY"]=await pg.evaluate("Math.round(scrollY)")
    R["overflowX"]=await pg.evaluate("document.documentElement.scrollWidth - innerWidth")
    # 每個頁內連結（頂欄、目錄、頁尾、各段的按鈕）點下去都要落在目標章節
    hrefs=await pg.evaluate("[...new Set([...document.querySelectorAll('a[href^=\"#\"]')].filter(a=>a.offsetParent).map(a=>a.getAttribute('href')))]")
    land={}
    for hf in hrefs:
        await pg.evaluate("h=>[...document.querySelectorAll('a[href=\"'+h+'\"]')].find(a=>a.offsetParent).click()", hf); await pg.wait_for_timeout(600 if reduced else 1200)
        # 平滑捲動要走完才量（軟體繪製時一格要半秒以上，固定等 2.6 秒不夠）：捲動位置連續 3 秒沒變才算到了，最多等 40 秒
        await pg.evaluate("()=>new Promise(r=>{let y=scrollY,t0=performance.now(),tS=t0;const f=()=>{const n=performance.now();if(scrollY!==y){y=scrollY;tS=n}if(n-tS>3000||n-t0>40000)r();else setTimeout(f,100)};f()})")
        land[hf]=await pg.evaluate("h=>Math.round(document.querySelector(h).getBoundingClientRect().top)", hf)
    R["links"]=land; R["linksOk"]=len(land)>=8 and all(-2<=v<=90 for v in land.values())
    await pg.evaluate("scrollTo(0,0)"); await pg.wait_for_timeout(800)
    # 光線與拆解：每顆鈕都要有反應
    D={}
    D["dockVisible"]=await pg.evaluate("!document.querySelector('#dock').hidden && getComputedStyle(document.querySelector('#dock')).display!=='none'")
    try: await pg.wait_for_function("__canal.light.on && __canal.light.relit>0", timeout=60000)
    except Exception: pass
    on = await pg.evaluate("__canal.light.on"); D["relight"]=on
    setr = "v=>{const r=document.querySelector('#tod-range');r.value=v;r.dispatchEvent(new Event('input',{bubbles:true}))}"
    if on:
        await pg.wait_for_timeout(400); await pg.click("#tod-btn"); D["todOpen"]=await pg.evaluate("!document.querySelector('#tod').hidden")
        await pg.evaluate(setr, 100); await pg.wait_for_timeout(600 if reduced else 3000)
        D["todSunrise"]=await pg.evaluate("__canal.light"); D["clock"]=await pg.evaluate("document.querySelector('#tod-clock').textContent")
        await pg.screenshot(path=f"out/{name}-7sunrise.png")
        await pg.evaluate(setr, 0); await pg.wait_for_timeout(600 if reduced else 3000)
        D["todNight"]=(await pg.evaluate("__canal.light"))["tod"]
        await pg.screenshot(path=f"out/{name}-7night.png")
        await pg.click("#tod-auto"); await pg.wait_for_timeout(600 if reduced else 3000); D["autoBack"]=await pg.evaluate("__canal.light.manual===null")
        await pg.keyboard.press("Escape"); D["todClosedByEsc"]=await pg.evaluate("document.querySelector('#tod').hidden")
    if reduced: D["rainHidden"]=await pg.evaluate("document.querySelector('#rain-btn').hidden")
    else:
        await pg.click("#rain-btn"); await pg.wait_for_timeout(3500); D["rainOn"]=await pg.evaluate("[__canal.rain, document.querySelector('#rain-btn').getAttribute('aria-pressed')]")
        await pg.screenshot(path=f"out/{name}-7rain.png"); D["rainProbe"]=(await pg.evaluate("__canal.probe()"))["ok"]
        await pg.click("#rain-btn"); D["rainOff"]=await pg.evaluate("document.querySelector('#rain-btn').getAttribute('aria-pressed')")
    await pg.click("#lab-btn"); D["labOpen"]=await pg.evaluate("!document.querySelector('#lab').hidden")
    views={}
    for v in ("4","1","2","3","0"):
        await pg.click(f"#lab [data-view='{v}']"); await pg.wait_for_timeout(1500); views[v]=await pg.evaluate("__canal._shared.uView.value")
        if v!="0": await pg.screenshot(path=f"out/{name}-8view{v}.png")
    D["views"]=views
    if on:
        solos={}
        for g in ("sky","sun","lan","win",""):
            await pg.click(f"#lab [data-solo='{g}']"); await pg.wait_for_timeout(900); solos[g or "all"]=await pg.evaluate("__canal.light.solo")
        D["solos"]=solos
    D["labStartsCollapsed"]=await pg.evaluate("document.querySelector('#lab').classList.contains('min')")
    if D["labStartsCollapsed"]: await pg.click("#lab-min"); await pg.wait_for_timeout(300)
    await pg.click("#lab .chk"); await pg.wait_for_timeout(700); D["wire"]=await pg.evaluate("__canal._shared.uWire.value")
    await pg.wait_for_timeout(700); D["hud"]=await pg.evaluate("[...document.querySelectorAll('#hud dd')].map(e=>e.textContent)")
    await pg.keyboard.press("Escape"); D["labClosedByEsc"]=await pg.evaluate("document.querySelector('#lab').hidden && __canal._shared.uView.value===0 && __canal._shared.uWire.value===0")
    D["overflowX"]=await pg.evaluate("document.documentElement.scrollWidth - innerWidth")
    R["dock"]=D
    R["finalProbe"]=await pg.evaluate("__canal.probe()"); R["stats"]=await pg.evaluate("__canal.stats"); R["info"]=await pg.evaluate("__canal.info()")
    R["fonts"]=await pg.evaluate("[...document.fonts].filter(f=>f.status=='loaded').map(f=>f.family+' '+f.weight+' '+f.style)")
    print("==",name, json.dumps(R, ensure_ascii=False, indent=1)); print("\n".join(logs[:10]))
    await ctx.close()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=ARGS)
        which = sys.argv[1:] or ["desk","m390","reduced"]
        if "desk" in which: await run(b,"desk",1440,900,1,False)
        if "m390" in which: await run(b,"m390",390,844,2,False)
        if "reduced" in which: await run(b,"reduced",390,844,2,True)
        await b.close()
asyncio.run(main())
