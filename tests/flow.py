# 需要先在專案根目錄啟動：python3 -m http.server 8765
import sys, json, asyncio, os
from urllib.parse import urlsplit
os.makedirs("out", exist_ok=True)
from playwright.async_api import async_playwright
URL = os.environ.get("SITE_URL", "http://127.0.0.1:8765/index.html")
ARGS=["--no-sandbox"]
if os.environ.get("CANAL_TEST_GPU", "software") == "software":
    ARGS += ["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"]
SETTLE = "(()=>{const i=__canal.info(); if(!i.moving) return true; const b=i.leg; return __canal.speed<0.003 && (b<0.004||b>0.996)})()"
async def settle(pg):   # 停下來之後鏡頭會靠到最近一站。軟體繪製每秒只有幾格，固定等幾秒它還在半路上：等它到了再截圖
    await pg.wait_for_timeout(800)
    try: await pg.wait_for_function(SETTLE, timeout=90000)
    except Exception: print("no-settle")
    await pg.wait_for_timeout(1800)
async def run(b, name, w, h, dpr, reduced):
    ctx = await b.new_context(viewport={"width":w,"height":h}, device_scale_factor=dpr, locale="zh-TW", reduced_motion="reduce" if reduced else "no-preference", has_touch=(w<500))
    await ctx.add_init_script("window.CANAL_QUALITY=\"high\"")
    pg = await ctx.new_page(); logs=[]; failures=[]
    pg.set_default_timeout(180000)
    def console(message):
        if message.type == "error":
            failures.append(message.text)
        elif "GL Driver" not in message.text:
            logs.append(message.type + ": " + message.text)
    def response(result):
        if result.status >= 400 and urlsplit(result.url).netloc == urlsplit(URL).netloc:
            failures.append(f"HTTP {result.status} {result.url}")
    pg.on("console", console)
    pg.on("pageerror", lambda e: failures.append("Page error: " + str(e)))
    pg.on("response", response)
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
    await pg.wait_for_function("document.querySelector('#reserve-tools').contains(document.querySelector('#dock'))")
    assert await pg.evaluate("""() => {
        const tools = document.querySelector('#dock').getBoundingClientRect();
        const form = document.querySelector('#form').getBoundingClientRect();
        return tools.bottom <= form.top || tools.right <= form.left;
    }"""), 'Booking tools overlap the reservation form'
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
    for _ in range(12):   # 同上：等捲動真的停在頁首
        if await pg.evaluate("Math.round(scrollY)") <= 2: break
        await pg.wait_for_timeout(1000)
    R["backTopScrollY"]=await pg.evaluate("Math.round(scrollY)")
    R["overflowX"]=await pg.evaluate("document.documentElement.scrollWidth - innerWidth")
    # 每個頁內連結（頂欄、目錄、頁尾、各段的按鈕）點下去都要落在目標章節
    hrefs=await pg.evaluate("[...new Set([...document.querySelectorAll('a[href^=\"#\"]')].filter(a=>a.offsetParent).map(a=>a.getAttribute('href')))]")
    land={}
    for hf in hrefs:
        await pg.evaluate("h=>[...document.querySelectorAll('a[href=\"'+h+'\"]')].find(a=>a.offsetParent).click()", hf); await pg.wait_for_timeout(600 if reduced else 2600)
        top=await pg.evaluate("h=>Math.round(document.querySelector(h).getBoundingClientRect().top)", hf)
        for _ in range(12):   # 軟體繪製時捲動和章節進場動畫會拖到幾秒後才停：等位置不再變動再量
            if -2 <= top <= 90: break
            await pg.wait_for_timeout(1000); top=await pg.evaluate("h=>Math.round(document.querySelector(h).getBoundingClientRect().top)", hf)
        land[hf]=top
    R["links"]=land; R["linksOk"]=len(land)>=8 and all(-2<=v<=90 for v in land.values())
    await pg.evaluate("scrollTo(0,0)"); await pg.wait_for_timeout(800)
    # 光線與拆解：每顆鈕都要有反應
    D={}
    D["dockVisible"]=await pg.evaluate("!document.querySelector('#dock').hidden && getComputedStyle(document.querySelector('#dock')).display!=='none'")
    hero_has_layers = await pg.evaluate("""async () => {
        const response = await fetch('assets/plates/plates-' + __canal.info().set + '.json');
        const manifest = await response.json();
        return manifest.layerStations?.includes('hero') ?? Boolean(manifest.layers?.length);
    }""")
    if hero_has_layers:
        await pg.wait_for_function("__canal.light.on && __canal.light.relit>0", timeout=60000)
    on = await pg.evaluate("__canal.light.on"); D["relight"]=on
    setr = """async value => {
        const slider = document.querySelector('#tod-range');
        slider.value = value;
        slider.dispatchEvent(new Event('input', {bubbles: true}));
        await new Promise(requestAnimationFrame);
        return __canal.light.tod;
    }"""
    async def scene_tools():   # 手機上三顆場景鈕收在「場景選項」裡：先打開
        if await pg.evaluate("(()=>{const b=document.querySelector('.scene-toggle');return !!b&&getComputedStyle(b).display!=='none'&&!document.querySelector('#dock').classList.contains('scene-open')})()"):
            await pg.click(".scene-toggle"); await pg.wait_for_timeout(200)
    await scene_tools(); D["sceneMenu"]=await pg.evaluate("document.querySelector('#dock').classList.contains('scene-open')")
    if on:
        await pg.wait_for_timeout(400); await pg.click("#tod-btn"); D["todOpen"]=await pg.evaluate("!document.querySelector('#tod').hidden")
        assert await pg.evaluate(setr, 47) == 0.47, 'Slider did not reach the chosen time on its next frame'
        assert await pg.evaluate(setr, 100) == 1
        D["todSunrise"]=await pg.evaluate("__canal.light"); D["clock"]=await pg.evaluate("document.querySelector('#tod-clock').textContent")
        await pg.screenshot(path=f"out/{name}-7sunrise.png")
        assert await pg.evaluate(setr, 0) == 0
        D["todNight"]=(await pg.evaluate("__canal.light"))["tod"]
        await pg.screenshot(path=f"out/{name}-7night.png")
        await pg.click("#tod-auto"); await pg.wait_for_timeout(600 if reduced else 3000); D["autoBack"]=await pg.evaluate("__canal.light.manual===null")
        await pg.keyboard.press("Escape"); D["todClosedByEsc"]=await pg.evaluate("document.querySelector('#tod').hidden")
    await scene_tools()
    await pg.click("#lab-btn"); D["labOpen"]=await pg.evaluate("!document.querySelector('#lab').hidden")
    shift = pg.locator("#lab-shift")
    await shift.focus()
    await shift.press("Space")
    shifted = await shift.get_attribute("aria-pressed")
    await shift.press("Space")
    D["cameraComparison"] = shifted == "true" and await shift.get_attribute("aria-pressed") == "false"
    if name == 'desk':
        # The paper section normally suspends WebGL. An open inspector reveals
        # this station and must keep rendering while the visitor scrolls there.
        await pg.evaluate("scrollTo({top: document.querySelector('#stay').offsetTop + 4, behavior:'instant'})")
        await pg.wait_for_function("getComputedStyle(document.querySelector('#stay')).opacity < 0.2")
        first = await pg.evaluate('__canal.stats.frames')
        await pg.wait_for_function('f => __canal.stats.frames >= f + 3', arg=first, timeout=8000)
        D['inspectorAcrossStay'] = True
        await pg.evaluate("scrollTo({top:0, behavior:'instant'})")
        await pg.wait_for_function("__canal.info().displayStation === 'hero'")
    views={}
    for v in ("1","2","3","0"):
        await pg.click(f"#lab [data-view='{v}']"); await pg.wait_for_timeout(1500); views[v]=await pg.evaluate("__canal._shared.uView.value")
        if v!="0": await pg.screenshot(path=f"out/{name}-8view{v}.png")
    D["views"]=views
    if on:
        solos={}
        for g in ("sky","sun","lan","win",""):
            await pg.click(f"#lab [data-solo='{g}']"); await pg.wait_for_timeout(900); solos[g or "all"]=await pg.evaluate("__canal.light.solo")
        D["solos"]=solos
    await pg.click("#lab .chk"); await pg.wait_for_timeout(700); D["wire"]=await pg.evaluate("__canal._shared.uWire.value")
    await pg.wait_for_timeout(700); D["hud"]=await pg.evaluate("[...document.querySelectorAll('#hud dd')].map(e=>e.textContent)")
    await pg.keyboard.press("Escape"); D["labClosedByEsc"]=await pg.evaluate("document.querySelector('#lab').hidden && __canal._shared.uView.value===0 && __canal._shared.uWire.value===0")
    D["overflowX"]=await pg.evaluate("document.documentElement.scrollWidth - innerWidth")
    R["dock"]=D
    R["finalProbe"]=await pg.evaluate("__canal.probe()"); R["stats"]=await pg.evaluate("__canal.stats"); R["info"]=await pg.evaluate("__canal.info()")
    R["fonts"]=await pg.evaluate("[...document.fonts].filter(f=>f.status=='loaded').map(f=>f.family+' '+f.weight+' '+f.style)")
    print("==",name, json.dumps(R, ensure_ascii=False, indent=1)); print("\n".join(logs[:10]))
    await ctx.close()
    required = {
        "water simulation": R["idle"]["ok"] and R["finalProbe"]["ok"] and R["stats"]["resets"] == 0,
        "room prefill": R["roomPrefill"] == "asamoya",
        "form validation": len(R["errors"]) >= 3 and R["focusAfterInvalid"] == "f-guests",
        "reservation confirmation": R["doneVisible"] and R["editBack"] and "¥164,000" in R["doneText"],
        "navigation": R["faqOpen"] and R["linksOk"] and abs(R["backTopScrollY"]) <= 2,
        "viewport": R["overflowX"] == D["overflowX"] == 0,
        "diagnostic views": D["dockVisible"] and D["labOpen"] and D["labClosedByEsc"] and D["cameraComparison"]
                            and D["views"] == {"1": 1, "2": 2, "3": 3, "0": 0} and D["wire"] == 1,
    }
    if on:
        required["light controls"] = (D["todOpen"] and D["todSunrise"]["tod"] == 1 and D["todNight"] == 0
                                      and D["autoBack"] and D["todClosedByEsc"]
                                      and D["solos"] == {"sky": "sky", "sun": "sun", "lan": "lan", "win": "win", "all": None})
    failures += [key for key, passed in required.items() if not passed]
    if failures:
        raise AssertionError(f"{name}: " + "\n".join(dict.fromkeys(failures)))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome", args=ARGS)
        which = sys.argv[1:] or ["desk","m390","reduced"]
        if "desk" in which: await run(b,"desk",1440,900,1,False)
        if "m390" in which: await run(b,"m390",390,844,2,False)
        if "reduced" in which: await run(b,"reduced",390,844,2,True)
        await b.close()
asyncio.run(main())
