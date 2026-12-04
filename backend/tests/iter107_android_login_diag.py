# Iteration 107 : diagnostic connexion rapide en émulation Android (Chromium).
import asyncio

from playwright.async_api import async_playwright

BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")


async def main():
    async with async_playwright() as p:
        for name, dev in (("galaxy", {**p.devices["Galaxy S9+"], "viewport": {"width": 360, "height": 740}}), ("plain360", {"viewport": {"width": 360, "height": 740}})):
            b = await p.chromium.launch()
            ctx = await b.new_context(**dev)
            page = await ctx.new_page()
            log = []
            page.on("response", lambda r: log.append((r.status, r.url.split("/api")[-1][:60])) if "/api/" in r.url else None)
            await page.goto(f"{BASE}/login?email=1")
            await page.wait_for_timeout(3000)
            await page.locator('[data-testid="quick-login-médecin"]').click()
            await page.wait_for_timeout(6000)
            print(name, page.url, [x for x in log if "auth" in x[1]][-5:])
            await b.close()


asyncio.run(main())
