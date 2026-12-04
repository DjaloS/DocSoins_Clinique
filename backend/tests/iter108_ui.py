# Iteration 108 : retests UI (annuaire, caisse, agenda, CompleteProfileModal, régression 360) en Chromium. Cookies d'auth (démo + TEST pat1).
# `PLAYWRIGHT_BROWSERS_PATH=/pw-browsers python tests/iter108_ui.py`
import asyncio
import json
import sys

from bson import ObjectId
from playwright.async_api import async_playwright

sys.path.insert(0, "/app/backend/tests")
import iter105_seed as S  # noqa: E402
BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
uid = lambda e: str(S.db.users.find_one({"email": e})["_id"])  # noqa: E731
DOC, SEC = S.tok(uid("dr.diallo@keneya.gn")), S.tok(uid("secretariat@keneya.gn"))
O = S.load()
SLOTS = ["9b0fad8b-e0cd-4502-9d8b-99baea980454", "22b95d2b-d1f1-4e3f-8418-e1d377a29744"]
OVF = "(()=>({doc:document.documentElement.scrollWidth,vw:innerWidth}))()"
R = {}


async def ctx_for(b, tok, w, h=900, mobile=False):
    ctx = await b.new_context(viewport={"width": w, "height": h}, is_mobile=mobile, has_touch=mobile, device_scale_factor=1)
    await ctx.add_cookies([{"name": k, "value": v, "url": BASE, "secure": True, "httpOnly": True, "sameSite": "None"} for k, v in zip(("access_token", "refresh_token"), tok)])
    return ctx, await ctx.new_page()


async def bbox(page, tid):
    loc = page.locator(f'[data-testid="{tid}"]').first
    if not await loc.count():
        return None
    b = await loc.bounding_box()
    return b and [round(b["x"]), round(b["y"]), round(b["width"]), round(b["height"])]


async def vis(page, tid):
    loc = page.locator(f'[data-testid="{tid}"]').first
    return bool(await loc.count()) and await loc.is_visible()


async def step(name, fn):
    try:
        R[name] = await fn()
    except Exception as e:  # noqa: BLE001
        R[name] = {"error": str(e)[:200]}
    print(name, json.dumps(R[name], ensure_ascii=False))


async def annuaire(b, w):
    ctx, page = await ctx_for(b, DOC, w, mobile=w < 600)
    await page.goto(f"{BASE}/annuaire")
    await page.wait_for_timeout(3500)
    out = {"ovf": await page.evaluate(OVF), "header": await vis(page, "app-header"), "my_space": await vis(page, "header-my-space"),
           "bottom_nav": await page.evaluate("!!document.querySelector('[data-testid*=bottom-nav]') && getComputedStyle(document.querySelector('[data-testid*=bottom-nav]')).display!=='none'"),
           "public_footer": await page.evaluate("[...document.querySelectorAll('footer')].filter(f=>f.offsetParent).map(f=>f.dataset.testid||'footer')"),
           "my_space_box": await bbox(page, "header-my-space"), "wide": await page.evaluate("[...document.querySelectorAll('header *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,4).map(e=>(e.dataset.testid||e.tagName)+':'+Math.round(e.getBoundingClientRect().right))"),
           "main": await page.evaluate("(()=>{const m=document.querySelector('main');const r=m.getBoundingClientRect();return [Math.round(r.left),Math.round(r.right),getComputedStyle(m).paddingLeft]})()"),
           "logo": await page.evaluate("(()=>{const h=document.querySelector('[data-testid=app-header]');return !!h && !!h.querySelector('a svg, a img')})()"),
           "cut_right": await page.evaluate("[...document.querySelectorAll('main *')].filter(e=>e.offsetParent&&e.getBoundingClientRect().right>innerWidth+1).slice(0,5).map(e=>e.dataset.testid||e.tagName)")}
    await page.screenshot(path=f"/app/test_reports/i108_annuaire_{w}.jpeg", quality=40, type="jpeg")
    if w < 600:
        out["spec_tiles"] = await page.locator('[data-testid^="spec-tile"]').count()
        await page.locator('[data-testid="directory-filters-btn"]').first.click()
        await page.wait_for_timeout(600)
        out["sheet"] = await bbox(page, "directory-filters-sheet")
        out["sheet_apply"] = await bbox(page, "directory-filters-apply")
        await page.screenshot(path=f"/app/test_reports/i108_annuaire_filters_{w}.jpeg", quality=40, type="jpeg")
        await page.locator('[data-testid="directory-filters-apply"]').click()
        await page.wait_for_timeout(500)
    await page.locator('[data-testid="directory-back-space"]').click()
    await page.wait_for_timeout(1500)
    out["back_url"] = page.url.replace(BASE, "")
    await ctx.close()
    return out


async def caisse(b, w, who="sec"):
    ctx, page = await ctx_for(b, SEC if who == "sec" else DOC, w, mobile=w < 600)
    await page.goto(f"{BASE}/caisse?tab=caisse" if who == "sec" else f"{BASE}/medecin?v=caisse")
    await page.wait_for_timeout(3500)
    out = {"ovf": await page.evaluate(OVF), "subnav": await bbox(page, "cash-subnav")}
    for k in ("caisse", "journal", "history"):
        loc = page.locator(f'[data-testid="cash-subnav-{k}"]')
        if await loc.count():
            out[k] = [await loc.inner_text(), await loc.evaluate("e=>[e.scrollWidth,e.clientWidth,Math.round(e.getBoundingClientRect().right)]")]
    out["sidenav_visible"] = await page.evaluate("[...document.querySelectorAll('aside,nav')].some(n=>n.offsetParent&&n.getBoundingClientRect().left<5&&n.getBoundingClientRect().height>500)")
    await page.screenshot(path=f"/app/test_reports/i108_caisse_{who}_{w}.jpeg", quality=40, type="jpeg")
    await ctx.close()
    return out


async def agenda(b, w):
    ctx, page = await ctx_for(b, DOC, w, mobile=w < 600)
    await page.goto(f"{BASE}/medecin?v=agenda")
    await page.wait_for_timeout(4000)
    out = {"ovf": await page.evaluate(OVF), "walkin": await bbox(page, "agenda-walkin-btn"), "new": await bbox(page, "agenda-new-appt-btn")}
    pre = "day-slot" if w < 768 else "week-slot"
    for s in SLOTS:
        loc = page.locator(f'[data-testid="{pre}-{s}"]')
        out[s[:8]] = [await loc.count(), (await loc.first.inner_text()).replace("\n", " ") if await loc.count() else None, await loc.first.is_visible() if await loc.count() else None]
    await page.screenshot(path=f"/app/test_reports/i108_agenda_{w}.jpeg", quality=40, type="jpeg")
    await ctx.close()
    return out


async def regress360(b):
    ctx, page = await ctx_for(b, DOC, 360, 740, True)
    await page.goto(f"{BASE}/medecin")
    await page.wait_for_timeout(3500)
    out = {}
    ann = page.locator('[data-testid="doctor-live-announce"]')
    out["announce_present"] = await ann.count()
    if await ann.count():
        await ann.click()
        await page.wait_for_timeout(400)
        out["choices"] = await bbox(page, "doctor-live-choices")
        out["ovf_popup"] = await page.evaluate(OVF)
        await page.screenshot(path="/app/test_reports/i108_delay_360.jpeg", quality=40, type="jpeg")
        await ann.click()
    await page.goto(f"{BASE}/medecin?v=patients")
    await page.wait_for_timeout(3000)
    out["patients"] = {"list": await vis(page, "patient-list"), "count": await page.locator('[data-testid="patient-list-count"]').inner_text() if await page.locator('[data-testid="patient-list-count"]').count() else None,
                       "cards": await page.locator('[data-testid^="patient-ca"]').count(), "ovf": await page.evaluate(OVF)}
    await page.screenshot(path="/app/test_reports/i108_patients_360.jpeg", quality=40, type="jpeg")
    await ctx.close()
    return out


async def complete_profile(b, w):
    pid = O["pat1"]
    before = S.db.users.find_one({"_id": ObjectId(pid)})
    S.db.users.update_one({"_id": ObjectId(pid)}, {"$set": {"is_profile_incomplete": True}})
    ctx, page = await ctx_for(b, S.tok(pid), w, 800, w < 600)
    T = lambda s: page.locator(f'[data-testid="{s}"]')  # noqa: E731
    out = {}
    try:
        await page.goto(f"{BASE}/patient")
        await page.wait_for_timeout(3500)
        out["modal"] = await vis(page, "complete-profile-modal")
        inp = T("complete-profile-birth-input")
        out["birth_input"] = await inp.count()
        await inp.click()
        await page.keyboard.type("14031992", delay=40)
        await page.wait_for_timeout(300)
        out["typed"] = [await inp.input_value(), await T("complete-profile-birth-age").inner_text() if await T("complete-profile-birth-age").count() else None]
        await inp.fill("")
        await T("complete-profile-birth-calendar-btn").click()
        await page.wait_for_timeout(400)
        for _ in range(4):
            if await T("complete-profile-birth-year-1992").count():
                break
            await T("complete-profile-birth-years-prev").click()
            await page.wait_for_timeout(200)
        await T("complete-profile-birth-year-1992").click()
        await T("complete-profile-birth-month-3").click()
        await T("complete-profile-birth-day-14").click()
        await T("complete-profile-birth-validate").click()
        await page.wait_for_timeout(300)
        out["picked"] = [await inp.input_value(), await T("complete-profile-birth-age").inner_text()]
        await T("complete-profile-birth-unknown").click()
        await T("complete-profile-birth-approx-input").click()
        await page.keyboard.type("1974", delay=40)
        out["approx_age"] = await T("complete-profile-birth-age").inner_text() if await T("complete-profile-birth-age").count() else None
        out["ovf"] = await page.evaluate(OVF)
        await T("complete-profile-phone").click()
        await page.keyboard.type("621108109", delay=30)
        await page.screenshot(path=f"/app/test_reports/i108_complete_profile_{w}.jpeg", quality=40, type="jpeg")
        await T("complete-profile-submit").click()
        await page.wait_for_timeout(2500)
        u = S.db.users.find_one({"_id": ObjectId(pid)})
        out["db"] = [u.get("birth_date"), u.get("birth_date_approx"), u.get("is_profile_incomplete"), u.get("phone")]
        out["modal_after"] = await vis(page, "complete-profile-modal")
        out["err"] = await T("complete-profile-error").inner_text() if await T("complete-profile-error").count() else None
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:150]
        out["url"] = page.url
        await page.screenshot(path=f"/app/test_reports/i108_complete_profile_err_{w}.jpeg", quality=40, type="jpeg")
    finally:
        S.db.users.update_one({"_id": ObjectId(pid)}, {"$set": {"birth_date": before.get("birth_date")}, "$unset": {"is_profile_incomplete": "", "birth_date_approx": "", "phone": ""}})
        await ctx.close()
    return out


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        only = sys.argv[1:] or ["annuaire", "caisse", "agenda", "regress", "complete"]
        for w in (1440, 768, 360):
            "annuaire" in only and await step(f"annuaire_{w}", lambda w=w: annuaire(b, w))
        for who in ("sec", "doc"):
            for w in (768, 360):
                "caisse" in only and await step(f"caisse_{who}_{w}", lambda w=w, who=who: caisse(b, w, who))
        for w in (360, 1440):
            "agenda" in only and await step(f"agenda_{w}", lambda w=w: agenda(b, w))
        "regress" in only and await step("regress_360", lambda: regress360(b))
        "complete" in only and await step("complete_profile_360", lambda: complete_profile(b, 360))
        await b.close()


asyncio.run(main())
