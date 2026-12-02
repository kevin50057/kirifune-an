"""Arrival and departure use the inn's calendar wherever the guest is browsing."""
import os

from playwright.sync_api import expect, sync_playwright


def open_form(browser, zone, instant):
    page = browser.new_page(timezone_id=zone, viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    page.route("**/vendor/three.module.min.js", lambda route: route.abort())
    page.clock.set_fixed_time(instant)
    page.goto(os.environ.get("SITE_URL", "http://127.0.0.1:8765"))
    expect(page.locator("#form [type=submit]")).to_be_enabled()
    page.locator("#f-name").fill("旅客")
    page.locator("#f-mail").fill("guest@example.com")
    return page


with sync_playwright() as pw:
    for engine in (pw.chromium, pw.webkit):
        browser = engine.launch(channel="chrome") if engine.name == "chromium" else engine.launch()
        # Auckland is already into Jan 1 while Kyoto is still on Dec 31.
        page = open_form(browser, "Pacific/Auckland", "2026-12-31T11:30:00Z")
        date = page.locator("#f-date")
        expect(date).to_have_attribute("min", "2026-12-31")
        expect(date).to_have_value("2027-01-14")
        date.fill("2026-12-31")
        page.locator("#f-nights").select_option("2")
        page.locator("#form [type=submit]").click()
        expect(page.locator("#done-list")).to_contain_text("2026-12-31 → 2027-01-02")
        page.close()

        # Keep a selected day and the form open across midnight at the property.
        page = open_form(browser, "America/Los_Angeles", "2028-02-28T14:59:00Z")
        date = page.locator("#f-date")
        date.fill("2028-02-28")
        page.clock.set_fixed_time("2028-02-28T15:01:00Z")
        page.locator("#form [type=submit]").click()
        expect(date).to_have_attribute("min", "2028-02-29")
        expect(date).to_be_focused()
        expect(date).to_have_value("2028-02-28")
        expect(page.locator("#e-date")).to_contain_text("京都")
        date.fill("2028-02-29")
        page.locator("#form [type=submit]").click()
        expect(page.locator("#done-list")).to_contain_text("2028-02-29 → 2028-03-01")
        page.locator("#edit").click()
        expect(date).to_have_value("2028-02-29")
        expect(page.locator("#f-mail")).to_have_value("guest@example.com")
        browser.close()
        print(engine.name, "Kyoto arrival, midnight rollover, leap day and cross-year checkout passed", flush=True)
