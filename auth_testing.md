# Auth testing (DocSoins)
- Admin owner: souleymaned441@gmail.com (Souleymane Diallo), NO password until the setup link is used; MFA enrolled at first login. Never set a password or MFA on this account in tests.
- POST /api/auth/admin/setup-link {email} → always same generic 200; sends 72 h link /reset-password?token=…&admin=1 only for admin accounts (max 3 per 15 min).
- Admin login page: /admin/connexion (Turnstile + password + MFA). 5 failed attempts → 429 lockout 15 min. Each admin login → email_log kind "security".
- Tests: mint sessions with `python /app/backend/tests/shot_cookies.py` (no Turnstile/MFA). Test password reset with a TEST admin created in DB (role admin + admin_users entry), delete after.
