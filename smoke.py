from playwright.sync_api import sync_playwright
import shutil

with sync_playwright() as api:
    browser = api.chromium.launch(executable_path=shutil.which("chromium"))
    for w in [360, 1280]:
        page = browser.new_page(viewport={"width": w, "height": 860})
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto("http://127.0.0.1:8088/local.html")
        assert page.request.get("http://127.0.0.1:8088/proof/testnet.txt").ok
        for path in ["handoff", "gift"]:
            page.click("#" + path)
            for step in range(5):
                assert page.inner_text("#total") == "$1,000"
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                if step == 1:
                    assert (
                        "Exit rejected" if path == "handoff" else "$250 reaches"
                    ) in page.inner_text("#headline")
                if step < 4:
                    page.click("#next")
            assert "Grant paid" in page.inner_text("#headline")
            page.click("#back")
            assert "fully released" in page.inner_text("#headline")
            page.click("#reset")
            assert "A backs" in page.inner_text("#headline")
            print(w, path, "passed")
        assert not errors, errors
    browser.close()
