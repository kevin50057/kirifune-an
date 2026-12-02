"""Keep the detail under a visitor's finger or mouse when an actual gallery photograph is enlarged."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = os.environ.get("SITE_URL", "http://127.0.0.1:8769")
OUT = Path(os.environ["PHOTO_OUT"]) if os.environ.get("PHOTO_OUT") else None


def visit(browser, name, width, height, touch):
    page = browser.new_page(viewport={"width": width, "height": height}, has_touch=touch,
                            device_scale_factor=2 if touch else 1, reduced_motion="reduce")
    page.goto(URL)
    page.locator("#boat-photos-open").click()
    zoom = page.locator("#photo-zoom")
    frame = page.locator(".photo-frame")
    expect(zoom).to_be_enabled()
    target = frame.evaluate("""f => {
        const image = f.querySelector('img'), r = image.getBoundingClientRect();
        const scale = Math.min(r.width/image.naturalWidth, r.height/image.naturalHeight);
        const w = image.naturalWidth * scale, h = image.naturalHeight * scale;
        const left = r.left+(r.width-w)/2, top = r.top+(r.height-h)/2;
        return {x:left+w*.63,y:top+h*.76,margin:left-r.left,blankX:r.left+4};
    }""")
    tap = page.touchscreen.tap if touch else page.mouse.click
    if target["margin"] > 6:
        tap(round(target["blankX"]), round(target["y"]))
        expect(zoom).to_have_attribute("aria-pressed", "false")
    tap(round(target["x"]), round(target["y"]))
    expect(zoom).to_have_attribute("aria-pressed", "true")
    delta = frame.evaluate("""(f,p) => {
        const r=f.querySelector('img').getBoundingClientRect();
        return [r.left+.63*r.width-p.x,r.top+.76*r.height-p.y];
    }""", target)
    assert max(map(abs, delta)) < 3, (name, width, height, delta)
    if OUT:
        OUT.mkdir(exist_ok=True, parents=True)
        frame.screenshot(path=OUT / f"{name}-{width}-aimed.png", scale="css")
    if not touch:
        before = frame.evaluate("f=>[f.scrollLeft,f.scrollTop]")
        page.mouse.move(target["x"], target["y"])
        page.mouse.down()
        page.mouse.move(target["x"] - 54, target["y"] - 22, steps=6)
        page.mouse.up()
        after = frame.evaluate("f=>[f.scrollLeft,f.scrollTop]")
        expect(zoom).to_have_attribute("aria-pressed", "true")
        assert after[0] - before[0] > 40, (before, after)
    tap(round(target["x"]), round(target["y"]))
    expect(zoom).to_have_attribute("aria-pressed", "false")
    assert frame.evaluate("f=>f.scrollLeft===0 && f.scrollTop===0")
    zoom.focus()
    page.keyboard.press("Enter")
    expect(zoom).to_have_attribute("aria-pressed", "true")
    page.locator('[data-photo="water"]').click()
    expect(zoom).to_be_enabled()
    expect(zoom).to_have_attribute("aria-pressed", "false")
    page.keyboard.press("Escape")
    expect(page.locator("#boat-photos-open")).to_be_focused()
    page.close()
    print(name, (width,height), "pointer anchor drift", [round(i,2) for i in delta],
          "letterbox", round(target["margin"]), "mouse" if not touch else "touch", flush=True)


if __name__ == "__main__":
    with sync_playwright() as pw:
        for engine in (pw.chromium, pw.webkit):
            browser = engine.launch(channel="chrome", args=["--use-angle=metal"]) if engine.name == "chromium" else engine.launch()
            for w, h, touch in ((390,844,True),(1280,800,False),(844,390,True)):
                visit(browser, engine.name, w, h, touch)
            browser.close()
