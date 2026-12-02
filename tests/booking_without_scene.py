"""The local demo reservation must work even when the entire graphics module fails to load."""
import os

from playwright.sync_api import expect, sync_playwright


def main():
    url = os.environ.get("SITE_URL", "http://127.0.0.1:8765")
    with sync_playwright() as playwright:
        for engine in (playwright.chromium, playwright.webkit):
            browser = engine.launch(channel="chrome") if engine.name == "chromium" else engine.launch()
            page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
            page.route("**/vendor/three.module.min.js", lambda route: route.abort())
            navigations = []
            page.on("request", lambda req: navigations.append(req.url) if req.is_navigation_request() else None)
            page.goto(url)
            page.locator("[data-room='asamoya']").click()
            expect(page.locator("#f-room")).to_have_value("asamoya")
            submit = page.locator("#form [type='submit']")
            submit.click()
            expect(page.locator("#f-name")).to_be_focused()
            page.locator("#f-name").fill("林 測試")
            page.locator("#f-mail").fill("test@example.com")
            submit.click()
            expect(page.locator("#done")).to_be_visible()
            expect(page.locator("#done-list")).to_contain_text("朝靄 Asamoya")
            page.locator("#edit").click()
            expect(page.locator("#f-mail")).to_have_value("test@example.com")
            expect(page.locator("#dock")).to_be_hidden()
            assert len(navigations) == 1, navigations
            print(engine.name, "room choice, validation, local confirmation and edit passed without Three.js")
            browser.close()


if __name__ == "__main__":
    main()
