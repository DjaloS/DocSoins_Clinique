"""Outils communs : connexion rapide (aperçu), captures, base de données de l'aperçu."""
import asyncio, os, re
from playwright.async_api import async_playwright  # noqa: F401
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
ROOT = "/app/docs-source"
SHOTS = f"{ROOT}/shots"
BASE = re.search(r"REACT_APP_BACKEND_URL=(.*)", open("/app/frontend/.env").read()).group(1).strip()
API = BASE + "/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
LABEL = {"doctor": "médecin", "secretary": "secrétariat", "patient": "patient"}
HIDE_JS = """() => {
  document.querySelectorAll('div,p,span').forEach(e => { const t=(e.textContent||'').trim();
    if (e.children.length < 4 && t.length < 90 && /^(Compte de démonstration|Mode test)/.test(t)) e.style.display='none'; });
  const q = document.querySelector('[data-testid=quick-login-block]'); if (q) q.style.display='none';
}"""


async def ctx(p, role, mobile=False, ios=False, scale=None):
    b = await p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
    vp = {"width": 390, "height": 844} if mobile else {"width": 1440, "height": 900}
    ua = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1") if ios else None
    c = await b.new_context(viewport=vp, device_scale_factor=scale or (2 if mobile else 1.5), locale="fr-FR", is_mobile=mobile,
                            has_touch=mobile, timezone_id="Africa/Conakry", **({"user_agent": ua} if ua else {}))
    page = await c.new_page()
    page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    if role:
        await page.goto(BASE + "/login", wait_until="domcontentloaded")
        await page.wait_for_selector(f'[data-testid="quick-login-{LABEL[role]}"]', timeout=20000)
        await page.click(f'[data-testid="quick-login-{LABEL[role]}"]')
        await page.wait_for_timeout(3500)
    return b, c, page


async def shot(page, name, url=None, wait=2500, full=False):
    if url:
        await page.goto(BASE + url, wait_until="domcontentloaded")
    await page.wait_for_timeout(wait)
    await page.evaluate(HIDE_JS)
    await page.screenshot(path=f"{SHOTS}/{name}.png", full_page=full)
    print("shot", name)


async def tryc(page, sel, t=5000):
    try:
        await page.click(sel, timeout=t)
        await page.wait_for_timeout(1000)
        return True
    except Exception as e:
        print("miss", sel, str(e)[:70])
        return False
