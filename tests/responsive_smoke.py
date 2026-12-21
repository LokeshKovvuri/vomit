"""Local, consent-preserving UI smoke tests. Run with server on 127.0.0.1:8092.
No screen capture or remote input is requested.
"""
import os
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8092"

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(
        executable_path=os.environ.get("CHROMIUM_PATH"),
        args=["--no-sandbox"],
    )
    for width, height in ((320, 740), (390, 844), (768, 1024), (1024, 800), (1440, 900)):
        page = browser.new_page(viewport={"width": width, "height": height})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        assert page.goto(BASE).status == 200
        assert page.get_by_role("heading", name="Choose a session").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("link", name="Share my screen").click()
        assert page.get_by_role("button", name="Start sharing").is_disabled()
        assert page.get_by_role("button", name="Stop sharing").is_disabled()
        page.get_by_role("checkbox").check()
        assert page.get_by_role("button", name="Start sharing").is_enabled()
        page.get_by_role("checkbox").uncheck()
        assert page.get_by_role("button", name="Start sharing").is_disabled()
        assert len(page.locator("#sid").inner_text()) == 36
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.get_by_role("link", name="vomit").is_visible()
        page.get_by_role("link", name="vomit").click()
        page.get_by_role("link", name="Join as viewer").click()
        assert page.get_by_role("textbox", name="Session ID").is_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.get_by_role("button", name="Connect").is_disabled()
        page.get_by_role("checkbox").check()
        page.get_by_role("button", name="Connect").click()
        assert page.locator("#toast").inner_text() == "Enter a session ID"
        page.get_by_role("textbox",name="Session ID").fill("invalid&role=agent")
        page.get_by_role("button",name="Connect").click()
        assert "valid browser session ID" in page.locator("#toast").inner_text()
        page.goto(BASE + "/viewer.html?session=sample")
        assert page.locator("#sid").input_value() == "sample"
        assert not errors, errors
        page.close()
        print(f"PASS: landing, agent and viewer at {width}x{height}")
    browser.close()
