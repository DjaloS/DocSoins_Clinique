"""Captures complémentaires : annulation par le cabinet (secrétariat)."""
import asyncio, json
from lib import ROOT, BASE, ctx, shot, tryc, async_playwright

S = json.load(open(f"{ROOT}/seed_state.json"))


async def main():
    async with async_playwright() as p:
        b, c, page = await ctx(p, "doctor")
        for url in ["/medecin?v=agenda"]:
            await page.goto(BASE + url); await page.wait_for_timeout(3500)
            if await tryc(page, f'[data-testid="staff-cancel-{S["appts"][4]}"]', t=3000):
                await tryc(page, '[data-testid="staff-cancel-reason-Médecin absent"]')
                await shot(page, "sec_cancel_dialog", wait=500)
                await tryc(page, '[data-testid="staff-cancel-confirm"]'); await page.wait_for_timeout(2500)
                break
        await shot(page, "sec_today_after", "/medecin?v=agenda", wait=3500)
        await b.close()

asyncio.run(main())
