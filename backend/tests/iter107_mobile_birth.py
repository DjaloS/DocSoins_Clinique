# Iteration 107 : champ date de naissance dans le panneau « Sans RDV » en émulation iPhone 13 (WebKit) et Android (Chromium, 360 px).
# Émulation Playwright seulement (pas d'appareil réel). `PLAYWRIGHT_BROWSERS_PATH=/pw-browsers python tests/iter107_mobile_birth.py`
import asyncio
import json

from playwright.async_api import async_playwright

import sys
sys.path.insert(0, "/app/backend/tests")
import iter105_seed as S  # noqa: E402
TOK = S.tok(str(S.db.users.find_one({"email": "dr.diallo@keneya.gn"})["_id"]))
BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")


async def run(p, name, btype, device):
    b = await btype.launch()
    ctx = await b.new_context(**device)
    page = await ctx.new_page()
    T = lambda s: page.locator(f'[data-testid="{s}"]')  # noqa: E731
    out = {"device": name}
    try:
        await ctx.add_cookies([{"name": k, "value": v, "url": BASE, "secure": True, "httpOnly": True, "sameSite": "None"} for k, v in zip(("access_token", "refresh_token"), TOK)])
        await page.goto(f"{BASE}/medecin")
        await page.wait_for_timeout(2500)
        await T("doctor-walkin-btn").tap()
        await page.wait_for_timeout(1000)
        dlg = "(()=>{const d=document.querySelector('[data-testid=walkin-dialog]');return [d.scrollWidth,d.clientWidth,Math.round(d.getBoundingClientRect().left),Math.round(d.getBoundingClientRect().right)]})()"
        out["phone_step_overflow"] = await page.evaluate(dlg)
        await T("walkin-skip-lookup").tap()
        await page.wait_for_timeout(600)
        inp = T("walkin-birth-input")
        out["inputmode"] = await inp.get_attribute("inputmode")
        await inp.tap()
        await page.keyboard.type("14031992", delay=50)
        await page.wait_for_timeout(300)
        out["typed"] = [await inp.input_value(), await T("walkin-birth-age").inner_text() if await T("walkin-birth-age").count() else None]
        await inp.fill("")
        await page.keyboard.type("", delay=10)
        await T("walkin-birth-calendar-btn").tap()
        await page.wait_for_timeout(400)
        for _ in range(3):
            if await T("walkin-birth-year-1992").count():
                break
            await T("walkin-birth-years-prev").tap()
            await page.wait_for_timeout(200)
        await T("walkin-birth-year-1992").tap()
        await T("walkin-birth-month-3").tap()
        await T("walkin-birth-day-14").tap()
        await T("walkin-birth-validate").tap()
        await page.wait_for_timeout(300)
        out["picked"] = [await inp.input_value(), await T("walkin-birth-age").inner_text()]
        out["new_step_overflow"] = await page.evaluate(dlg)
        await T("walkin-birth-unknown").tap()
        await T("walkin-birth-approx-input").tap()
        await page.keyboard.type("1974", delay=40)
        await page.wait_for_timeout(200)
        out["approx"] = await T("walkin-birth-age").inner_text() if await T("walkin-birth-age").count() else None
        out["viewport"] = page.viewport_size
        await page.screenshot(path=f"/app/test_reports/i107_{name}_walkin.jpeg", quality=40, type="jpeg")
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:120]
        out["url"] = page.url
        await page.screenshot(path=f"/app/test_reports/i107_{name}_err.jpeg", quality=40, type="jpeg")
    await b.close()
    return out


async def main():
    async with async_playwright() as p:
        ip = p.devices["iPhone 13"]
        android = {**p.devices["Galaxy S9+"], "viewport": {"width": 360, "height": 740}}
        for name, bt, dev in (("android360_chromium", p.chromium, android), ("iphone13_webkit", p.webkit, ip), ("iphoneSE_webkit", p.webkit, p.devices["iPhone SE"])):
            print(json.dumps(await run(p, name, bt, dev), ensure_ascii=False))


asyncio.run(main())
