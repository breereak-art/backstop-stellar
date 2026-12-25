import json, shutil
from playwright.sync_api import sync_playwright
from pathlib import Path

with sync_playwright() as api:
    browser = api.chromium.launch(executable_path=shutil.which("chromium"))
    for width in [360, 1440]:
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.goto("http://127.0.0.1:8090/")
        assert page.evaluate("data") == json.loads(
            Path("proof/live-ui.json").read_text()
        )
        for i in range(5):
            assert page.inner_text("strong") == "1,000"
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert (
                page.locator("#tx")
                .get_attribute("href")
                .endswith(page.evaluate(f"data[{i}].receipts.at(-1).hash"))
            )
            if i == 1:
                assert "blocked" in page.inner_text("h2")
            if i == 4:
                assert "2,200" in page.inner_text("tbody")
            page.click("#next")
        print(width, "passed")
    browser.close()
