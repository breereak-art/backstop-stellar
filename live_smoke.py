from playwright.sync_api import sync_playwright
import shutil, json

with sync_playwright() as api:
    browser = api.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page(viewport={"width": 360, "height": 840})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto("http://127.0.0.1:8088/")
    for path, expected in [
        ("create", [1000, 0, 0]),
        ("exit", [1000, 0, 0]),
        ("b", [400, 600, 0]),
        ("c", [0, 600, 400]),
        ("claim", [0, 0, 0]),
    ]:
        if path == "c":
            page.set_viewport_size({"width": 1280, "height": 880})
        page.wait_for_function(
            "x=>action===x&&!busy&&!document.querySelector('#next').disabled",
            arg=path,
            timeout=150000,
        )
        with page.expect_response(
            lambda res: res.url.endswith("/" + path), timeout=180000
        ) as info:
            page.click("#next")
        data = info.value.json()
        print(json.dumps(data), flush=True)
        assert not data["error"] and data["state"]["stakes"] == expected
        page.wait_for_function("()=>!busy")
        assert page.inner_text("#total") == "1,000"
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert all(r["ledger"] and len(r["hash"]) == 64 for r in data["receipts"])
        assert page.locator("#list a").count() == len(data["receipts"])
        assert (
            page.locator("#list a")
            .last.get_attribute("href")
            .endswith(data["receipts"][-1]["hash"])
        )
        assert not errors, errors
    assert data["state"]["paid"] == 1000
    assert data["state"]["balances"] == [1200, 600, 800, 2200, 0]
    assert len(data["receipts"]) == 6
    page.click("#sync")
    page.wait_for_function("()=>!busy")
    assert "SETTLED" in page.inner_text("#verified").upper()
    print("PASS")
    browser.close()
