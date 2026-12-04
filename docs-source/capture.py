"""Captures réelles de l'aperçu (données fictives de seed.py). Usage : python capture.py doctor|secretary|mobile|video"""
import asyncio, json, sys
from lib import ROOT, BASE, db, ctx, shot, tryc, async_playwright

S = json.load(open(f"{ROOT}/seed_state.json"))
A = S["appts"]
HIDE_ESSAI = """() => document.querySelectorAll('span,div,p').forEach(e => { const t=(e.textContent||'').trim();
  if (e.children.length < 3 && /^(Essai|Essai gratuit|Mode test)/.test(t) && t.length < 60) e.style.visibility='hidden'; })"""


async def open_consult(page, appt):
    await page.goto(BASE + "/medecin?v=today"); await page.wait_for_timeout(3500)
    await tryc(page, f'[data-testid="today-start-{appt}"]')
    await page.wait_for_selector('[data-testid="consult-step-link-2"]', timeout=25000)
    await page.wait_for_timeout(2000)


async def step(page, n):
    await tryc(page, f'[data-testid="consult-step-link-{n}"]')


async def consult(page, appt, p, video=False, term="artem"):
    await open_consult(page, appt)
    await shot(page, p + "dossier")
    await step(page, "2")
    for k, v in {"tension": "12/8", "pouls": "88", "temperature": "38.2", "spo2": "98", "poids": "64", "taille": "165"}.items():
        await page.fill(f'[data-testid="dmp-vital-{k}"]', v)
    await shot(page, p + "vitals", wait=600)
    await step(page, "3")
    await page.fill('[data-testid="consult-motif"]', "Fièvre depuis 3 jours, maux de tête")
    await page.fill('[data-testid="dmp-note-input"]', "Fièvre à 38,2. Pas de raideur de nuque. Test rapide du paludisme positif.")
    await shot(page, p + "notes", wait=600)
    await step(page, "4")
    await page.fill('[data-testid="dmp-diagnosis-input"]', "Paludisme simple")
    await shot(page, p + "diag", wait=600)
    await step(page, "5")
    await page.type('[data-testid="rx-drug-search-0"]', term, delay=120)
    await page.wait_for_timeout(2500)
    await shot(page, p + "rx_search", wait=300)
    await tryc(page, '[data-testid^="rx-drug-option-"] >> nth=0')
    await shot(page, p + "rx_chosen", wait=800)
    await tryc(page, '[data-testid="rx-prises-1-0"]')
    await tryc(page, '[data-testid="rx-duration-3-0"]')
    await shot(page, p + "rx_line", wait=800)
    await tryc(page, '[data-testid="rx-line-done-0"]')
    await tryc(page, '[data-testid="rx-add-item-btn"]')
    await page.fill('[data-testid="rx-drug-search-1"]', "paracetamol"); await page.wait_for_timeout(2500)
    await tryc(page, '[data-testid^="rx-drug-option-"] >> nth=0')
    await tryc(page, '[data-testid="rx-prises-2-1"]'); await tryc(page, '[data-testid="rx-duration-3-1"]')
    await tryc(page, '[data-testid="rx-line-done-1"]')
    await shot(page, p + "rx_lines", wait=800)
    await tryc(page, '[data-testid="rx-save-btn"]'); await page.wait_for_timeout(3000)
    await shot(page, p + "rx_saved")
    if video:
        return
    await step(page, "7"); await page.wait_for_timeout(3500)
    tas = page.locator('textarea')
    texts = ["Fièvre depuis 3 jours avec maux de tête.", "Température 38,2. Examen sans particularité en dehors de la fièvre.",
             "Paludisme simple, test rapide positif.", "Artéméther-luméfantrine et paracétamol, voir ordonnance.", "Contrôle dans 3 jours si la fièvre persiste."]
    for i in range(await tas.count()):
        if "[À compléter]" in (await tas.nth(i).input_value()):
            await tas.nth(i).fill(texts[min(i, len(texts) - 1)])
    await shot(page, p + "report", wait=800)
    await tryc(page, '[data-testid="report-validate"]'); await page.wait_for_timeout(2500)
    await shot(page, p + "report_ok")
    await step(page, "8"); await page.wait_for_timeout(1500)
    try:
        await page.fill('[data-testid="cashier-received-input"]', "200000", timeout=3000)
    except Exception:
        pass
    await shot(page, p + "cash", wait=800)
    await tryc(page, '[data-testid="cashier-pay-cash-btn"]'); await page.wait_for_timeout(2500)
    await tryc(page, '[data-testid="consult-finish-btn"]'); await page.wait_for_timeout(5000)


async def doctor(p):
    b, c, page = await ctx(p, None)
    await shot(page, "login", "/login", wait=3000)
    await b.close()
    b, c, page = await ctx(p, "doctor")
    await shot(page, "doc_today_before", "/medecin?v=today", wait=3500)
    await consult(page, A[0], "c_")
    await shot(page, "doc_today", "/medecin?v=today", wait=3500)
    await shot(page, "doc_agenda", "/medecin?v=agenda", wait=3000)
    await page.goto(BASE + "/medecin?v=today"); await page.wait_for_timeout(3500)
    if await tryc(page, 'button:has-text("Voir / Envoyer") >> nth=0'):
        await page.wait_for_timeout(2500)
        await shot(page, "send_dialog", wait=500)
        await tryc(page, '[data-testid="send-submit"]'); await page.wait_for_timeout(3500)
        await shot(page, "send_after", wait=500)
        await page.keyboard.press("Escape")
    await page.goto(BASE + "/medecin?v=today"); await page.wait_for_timeout(3500)
    if await tryc(page, 'button:has-text("Voir / Envoyer") >> nth=0'):
        await page.wait_for_timeout(2500); await shot(page, "send_history", wait=500); await page.keyboard.press("Escape")
    await page.goto(BASE + "/medecin?v=today"); await page.wait_for_timeout(3500)
    if await tryc(page, 'button:has-text("Modifier la consultation") >> nth=0'):
        await page.wait_for_selector('[data-testid="consult-step-link-3"]', timeout=25000); await page.wait_for_timeout(2500)
        await step(page, "3")
        await page.fill('[data-testid="dmp-note-input"]', "Fièvre à 38,2. Pas de raideur de nuque. Test rapide du paludisme positif. Contrôle dans 3 jours.")
        await shot(page, "edit_banner", wait=500)
        await step(page, "8"); await tryc(page, '[data-testid="consult-finish-btn"]')
        await shot(page, "revise_dialog", wait=1200)
        await tryc(page, '[data-testid^="revise-reason-"] >> nth=0')
        try:
            await page.fill('[data-testid="revise-reason-text"]', "Précision ajoutée aux notes", timeout=2000)
        except Exception:
            pass
        await tryc(page, '[data-testid="revise-confirm"]'); await page.wait_for_timeout(3500)
        if await tryc(page, '[data-testid^="version-history-"] >> nth=0'):
            await shot(page, "versions", wait=1500); await page.keyboard.press("Escape")
    await open_consult(page, A[1])
    await step(page, "3"); await tryc(page, 'button:has-text("Dicter") >> nth=0')
    await shot(page, "dictation", wait=2500)
    await page.goto(BASE + "/medecin?v=today"); await page.wait_for_timeout(3000)
    await shot(page, "doc_caisse", "/medecin?v=caisse", wait=3500)
    await shot(page, "doc_messages", "/medecin?v=messages", wait=3000)
    await shot(page, "doc_cabinet", "/medecin?v=cabinet", wait=3500)
    await page.mouse.wheel(0, 1800); await shot(page, "doc_cabinet_low", wait=1200)
    await page.goto(BASE + "/medecin?v=forfait"); await page.wait_for_timeout(3500); await page.evaluate(HIDE_ESSAI)
    await shot(page, "doc_forfait", wait=300)
    if await tryc(page, 'button:has-text("S\'abonner") >> nth=1'):
        await page.wait_for_timeout(2000); await page.evaluate(HIDE_ESSAI); await shot(page, "pay_dialog", wait=300)
    await b.close()


async def secretary(p):
    db.record_shares.delete_many({"patient_id": S["patients"][0]})
    b, c, page = await ctx(p, "secretary")
    await shot(page, "sec_today", "/caisse", wait=3500)
    if await tryc(page, '[data-testid="sec-new-appt-btn"]'):
        await shot(page, "sec_booking", wait=2000); await page.keyboard.press("Escape")
    if await tryc(page, '[data-testid="sec-walkin-btn"]'):
        await page.wait_for_timeout(1200)
        await page.locator('[role="dialog"] input').first.fill("620991001"); await page.keyboard.press("Enter")
        await page.wait_for_timeout(3000)
        await shot(page, "sec_walkin_oral", wait=500); await page.keyboard.press("Escape")
    await tryc(page, f'[data-testid="sec-arrived-{A[2]}"]'); await page.wait_for_timeout(2000)
    await shot(page, "sec_waiting")
    if await tryc(page, f'[data-testid="sec-pay-{A[2]}"]'):
        await page.wait_for_timeout(1500); await tryc(page, '[data-testid="encaisser-quick-200000"]')
        await shot(page, "sec_encaisser", wait=800)
        await tryc(page, '[data-testid="encaisser-confirm"]'); await page.wait_for_timeout(3000)
        await shot(page, "sec_receipt", wait=300); await page.keyboard.press("Escape")
    await page.goto(BASE + "/caisse"); await page.wait_for_timeout(3500)
    if await tryc(page, f'[data-testid="staff-cancel-{A[4]}"]'):
        await tryc(page, '[data-testid="staff-cancel-reason-Médecin absent"]')
        await shot(page, "sec_cancel_dialog", wait=500)
        await tryc(page, '[data-testid="staff-cancel-confirm"]'); await page.wait_for_timeout(2500)
    await shot(page, "sec_today_after", "/caisse", wait=3500)
    await shot(page, "sec_caisse", "/caisse?tab=caisse", wait=3500)
    if await tryc(page, 'button:has-text("Voir le reçu") >> nth=0'):
        await shot(page, "receipt_window", wait=2000); await page.keyboard.press("Escape")
    await shot(page, "sec_journal", "/caisse?tab=journal", wait=3500)
    try:
        await page.fill('[data-testid="cash-count-input"]', "350000", timeout=3000)
    except Exception:
        pass
    if await tryc(page, '[data-testid="close-journal-btn"]'):
        await shot(page, "sec_close_confirm", wait=1500); await tryc(page, '[data-testid="close-confirm-ok"]')
    await shot(page, "sec_messages", "/caisse?tab=messages", wait=3000)
    await shot(page, "sec_patients", "/caisse?tab=patients", wait=3000)
    await b.close()


async def mobile(p):
    b, c, page = await ctx(p, "doctor", mobile=True)
    await shot(page, "m_doc_today", "/medecin?v=today", wait=4000)
    await shot(page, "m_doc_caisse", "/medecin?v=caisse", wait=3000)
    await b.close()
    b, c, page = await ctx(p, "secretary", mobile=True)
    await shot(page, "m_sec_today", "/caisse", wait=4000)
    await b.close()
    b, c, page = await ctx(p, "patient", mobile=True)
    await shot(page, "m_patient", "/patient", wait=4000)
    await b.close()
    b, c, page = await ctx(p, None, mobile=True, ios=True)
    await shot(page, "m_login", "/login", wait=3000)
    await page.goto(BASE + "/"); await page.wait_for_timeout(3000)
    btn = page.locator('button:has-text("Installer")').first
    try:
        await btn.scroll_into_view_if_needed(timeout=4000); await btn.click(timeout=4000)
        await shot(page, "m_ios_install", wait=1500)
    except Exception as e:
        print("ios", str(e)[:80])
    await b.close()


async def video(p):
    db.appointments.update_one({"id": A[3]}, {"$set": {"status": "ARRIVED"}})
    b, c, page = await ctx(p, "doctor", scale=2)
    await consult(page, A[3], "v_", video=True, term="amoxi")
    if await tryc(page, 'button:has-text("Voir") >> nth=0', t=3000):
        await shot(page, "v_pdf", wait=2500)
    await b.close()


async def report(p):
    b, c, page = await ctx(p, "doctor")
    await consult(page, A[1], "r_")
    await b.close()


async def main():
    async with async_playwright() as p:
        for name in sys.argv[1:]:
            try:
                await {"doctor": doctor, "secretary": secretary, "mobile": mobile, "report": report, "video": video}[name](p)
            except Exception as e:
                print("FAIL", name, str(e)[:300])

asyncio.run(main())
