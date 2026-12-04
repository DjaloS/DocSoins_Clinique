from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

BASE_URL = "https://docsoins-preview--3xiep77t.preview.emergentagent.com"


def run():
    results = []
    console_errors = []
    page_errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True, viewport={"width": 1920, "height": 1080})
        page = context.new_page()
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))

        def login(email, password, expected_path):
            page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded")
            page.locator('[data-testid="login-email-input"]').wait_for(state="visible", timeout=15000)
            page.locator('[data-testid="login-email-input"]').fill(email)
            page.locator('[data-testid="login-password-input"]').fill(password)
            page.locator('[data-testid="login-submit-btn"]').click(force=True)
            page.wait_for_url(f"**{expected_path}", timeout=15000)
            results.append(f"login {email} -> {page.url}")

        def logout():
            logout_button = page.get_by_text("Déconnexion", exact=True)
            logout_button.wait_for(state="visible", timeout=10000)
            logout_button.click(force=True)
            page.wait_for_url("**/login", timeout=15000)
            results.append("logout -> /login")

        # Doctor comparative-period dashboard flow.
        login("dr.diallo@keneya.gn", "Passer123!", "/medecin")
        page.locator('[data-testid="tab-doctor-stats"]').click(force=True)
        page.locator('[data-testid="doctor-stats"]').wait_for(state="visible", timeout=15000)
        badges = page.locator('[data-testid="change-badge"]')
        assert badges.count() == 2, f"expected two change badges, got {badges.count()}"
        assert all("vs période précédente" in text for text in badges.all_text_contents())
        period_texts = {}
        for days in (7, 30, 90):
            with page.expect_response(
                lambda response, d=days: "/api/appointments/stats" in response.url
                and f"days={d}" in response.url and response.status == 200,
                timeout=15000,
            ):
                page.locator(f'[data-testid="period-{days}"]').click(force=True)
            page.wait_for_timeout(300)
            assert f"{days} derniers jours" in page.locator('[data-testid="doctor-stats"]').inner_text()
            period_texts[days] = badges.all_text_contents()
            assert len(period_texts[days]) == 2
            assert all("vs période précédente" in text for text in period_texts[days])
        results.append(f"doctor stats badges by period: {period_texts}")
        logout()

        # Secretary history table, date filtering, and real PDF downloads.
        login("secretariat@keneya.gn", "Passer123!", "/caisse")
        page.locator('[data-testid="tab-history"]').click(force=True)
        history = page.locator('[data-testid="bordereau-history"]')
        history.wait_for(state="visible", timeout=15000)
        rows = page.locator('[data-testid^="history-row-"]')
        row_count = rows.count()
        assert row_count >= 1, f"expected existing closed journals, got {row_count}"
        pdf_buttons = page.locator('[data-testid^="history-pdf-"]')
        assert pdf_buttons.count() == row_count
        for index in range(min(row_count, 4)):
            with page.expect_download(timeout=15000) as download_info:
                pdf_buttons.nth(index).click(force=True)
            download = download_info.value
            assert download.suggested_filename.endswith(".pdf")
            results.append(f"history PDF {index + 1}: {download.suggested_filename}")

        with page.expect_response(
            lambda response: "/api/billing/journals" in response.url
            and "date=2099-12-31" in response.url and response.status == 200,
            timeout=15000,
        ):
            page.locator('[data-testid="history-date-input"]').fill("2099-12-31")
        page.wait_for_timeout(300)
        assert "Aucun bordereau clôturé" in history.inner_text()
        page.locator('[data-testid="history-clear-btn"]').click(force=True)
        page.wait_for_timeout(500)
        assert rows.count() == row_count
        results.append(f"history rows restored after date clear: {row_count}")

        # Existing journal PDF button remains functional; don't close seeded data.
        page.locator('[data-testid="tab-journal"]').click(force=True)
        journal = page.locator('[data-testid="cash-journal"]')
        journal.wait_for(state="visible", timeout=15000)
        close_btn = page.locator('[data-testid="close-journal-btn"]')
        assert close_btn.is_disabled() or close_btn.is_enabled()
        with page.expect_download(timeout=15000) as download_info:
            page.locator('[data-testid="download-bordereau-pdf-btn"]').click(force=True)
        assert download_info.value.suggested_filename.endswith(".pdf")
        results.append(f"journal PDF: {download_info.value.suggested_filename}")
        logout()

        # Smoke-test the remaining seeded roles and UI logout.
        for email, password, route in (
            ("souleymaned441@gmail.com", "Keneya2026!", "/admin"),
            ("patient@keneya.gn", "Passer123!", "/patient"),
        ):
            login(email, password, route)
            logout()

        browser.close()
    print("RESULTS")
    for result in results:
        print(result)
    print("CONSOLE_ERRORS", console_errors)
    print("PAGE_ERRORS", page_errors)
    if console_errors or page_errors:
        raise AssertionError(f"frontend JS errors: console={console_errors}, page={page_errors}")
    print("FRONTEND_R2_PASS")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(f"FRONTEND_R2_FAIL {type(exc).__name__}: {exc}")
        raise
