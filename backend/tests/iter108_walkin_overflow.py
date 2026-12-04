# Iteration 108 : dialogue « Sans RDV » à 320 (iPhone SE WebKit), 360 (Android Chromium) et 390 px (iPhone 13 WebKit) : pas de débordement horizontal.
# `PLAYWRIGHT_BROWSERS_PATH=/pw-browsers python tests/iter108_walkin_overflow.py`
import asyncio
import json
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
import iter105_seed as S  # noqa: E402
TOK = S.tok(str(S.db.users.find_one({"email": "dr.diallo@keneya.gn"})["_id"]))
BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
DLG = "(()=>{const d=document.querySelector('[data-testid=walkin-dialog]');const r=d.getBoundingClientRect();return {sw:d.scrollWidth,cw:d.clientWidth,l:Math.round(r.left),r:Math.round(r.right),vw:innerWidth,doc:document.documentElement.scrollWidth}})()"


async def box_ok(page, tid):
    loc = page.locator(f'[data-testid="{tid}"]').first
    if not await loc.count():
        return f"{tid}: MISSING"
    await loc.scroll_into_view_if_needed()
    b = await loc.bounding_box()
    d = await page.evaluate("(()=>{const r=document.querySelector('[data-testid=walkin-dialog]').getBoundingClientRect();return [r.left,r.right]})()")
    ok = b and b["x"] >= d[0] - 0.5 and b["x"] + b["width"] <= d[1] + 0.5 and b["width"] > 0
    return f"{tid}: {'OK' if ok else 'CUT'} x={round(b['x'])} w={round(b['width'])} dlg={[round(v) for v in d]}"


async def run(btype, name, device):
    b = await btype.launch()
    ctx = await b.new_context(**device)
    page = await ctx.new_page()
    T = lambda s: page.locator(f'[data-testid="{s}"]')  # noqa: E731
    out = {"device": name}
    try:
        await ctx.add_cookies([{"name": k, "value": v, "url": BASE, "secure": True, "httpOnly": True, "sameSite": "None"} for k, v in zip(("access_token", "refresh_token"), TOK)])
        await page.goto(f"{BASE}/medecin")
        await page.wait_for_timeout(3000)
        await T("doctor-walkin-btn").tap()
        await page.wait_for_timeout(1000)
        out["phone_step"] = await page.evaluate(DLG)
        out["phone_boxes"] = [await box_ok(page, t) for t in ("walkin-lookup-phone-input", "walkin-lookup-submit", "walkin-skip-lookup")]
        await page.screenshot(path=f"/app/test_reports/i108_{name}_phone.jpeg", quality=40, type="jpeg")
        await T("walkin-skip-lookup").tap()
        await page.wait_for_timeout(700)
        out["new_step"] = await page.evaluate(DLG)
        inp = T("walkin-birth-input")
        await inp.tap()
        await page.keyboard.type("14031992", delay=40)
        await page.wait_for_timeout(300)
        out["typed"] = [await inp.input_value(), await T("walkin-birth-age").inner_text() if await T("walkin-birth-age").count() else None]
        out["new_boxes"] = [await box_ok(page, t) for t in ("walkin-first-name", "walkin-last-name", "walkin-birth-input", "walkin-birth-calendar-btn", "walkin-birth-age", "walkin-birth-unknown", "walkin-submit")]
        out["new_step_after_type"] = await page.evaluate(DLG)
        await page.screenshot(path=f"/app/test_reports/i108_{name}_new.jpeg", quality=40, type="jpeg")
        await T("walkin-birth-unknown").tap()
        await page.wait_for_timeout(300)
        await T("walkin-birth-approx-input").tap()
        await page.keyboard.type("1974", delay=40)
        await page.wait_for_timeout(300)
        out["approx_boxes"] = [await box_ok(page, t) for t in ("walkin-birth-approx-input", "walkin-birth-age", "walkin-submit")]
        out["approx_age"] = await T("walkin-birth-age").inner_text() if await T("walkin-birth-age").count() else None
        out["approx_step"] = await page.evaluate(DLG)
        await page.screenshot(path=f"/app/test_reports/i108_{name}_approx.jpeg", quality=40, type="jpeg")
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:200]
        await page.screenshot(path=f"/app/test_reports/i108_{name}_err.jpeg", quality=40, type="jpeg")
    await b.close()
    return out


async def main():
    async with async_playwright() as p:
        android = {**p.devices["Galaxy S9+"], "viewport": {"width": 360, "height": 740}}
        for name, bt, dev in (("iphoneSE320_webkit", p.webkit, p.devices["iPhone SE"]), ("android360_chromium", p.chromium, android), ("iphone13_390_webkit", p.webkit, p.devices["iPhone 13"])):
            print(json.dumps(await run(bt, name, dev), ensure_ascii=False))


asyncio.run(main())
