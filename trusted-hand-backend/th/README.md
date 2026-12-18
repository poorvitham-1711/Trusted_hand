# Trusted Hand API (FastAPI)

REST backend for the Trusted Hand borrower app.

## Run
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # set SECRET_KEY
uvicorn app.main:app --reload --port 8000
```
Docs: http://localhost:8000/docs. Tests: `pytest`. Demo borrower: **Priya Sharma / Demo@123**; demo lender: **Arjun Mehta / Demo@123** (both seeded when `SEED_DEMO_DATA=true`).

Admin users are never publicly registered or seeded. Provision one from this directory with `python -m app.provision_admin --name "Admin Name" --email admin@example.com`; the command prompts for a strong password. Sign in through the Admin role on the frontend.

## Connect the frontend
The standalone `trusted-hand-user.html` talks directly to this API; no build step or API-client copy is needed.

1. Start the API as shown above. The default frontend API URL is `http://localhost:8000/api/v1`.
2. In a second terminal, serve the folder containing `trusted-hand-user.html` at an allowed CORS origin. From that folder run `python -m http.server 5173`, then open `http://localhost:5173/trusted-hand-user.html`. Do not open the HTML as a `file://` URL.
3. If the API uses a different address, add it as a query parameter, for example `http://localhost:5173/trusted-hand-user.html?api=http://localhost:8000/api/v1`. Add the frontend origin to `CORS_ORIGINS` if it is not already listed.

The entry page lets users select Borrower, Lender, or Admin. Borrower login and registration use the API; lender and admin login are role-checked against backend accounts. The lender/admin views are clearly labeled demo previews backed by sample frontend data, not live lending or administration features. The bearer token is stored for the current browser session and is revoked on logout. Borrower dashboard, applications, repayments, documents, notifications, profile, settings, onboarding and EMI calculator are loaded from API endpoints.

All requests after sign-in send `Authorization: Bearer <token>`. Errors are `{"detail": "message"}`; validation errors (422) also include `"fields": {"email": "..."}`.

## Endpoints (prefix `/api/v1`)
| Frontend action | Endpoint |
|---|---|
| Register (step 1) | `POST /auth/register` (409 if email exists; sends email verification code, does not issue a token) |
| Resend / Verify email code | `POST /auth/email/send-otp`, `POST /auth/email/verify` (successful verification issues the session token) |
| Sign in with name and password | `POST /auth/login` (unverified accounts are denied; returns `onboarding.step` and `done` for verified accounts) |
| Restore session / Logout / Forgot password | `GET /auth/me`, `POST /auth/logout`, `POST /auth/forgot-password` |
| Resume wizard | `GET /onboarding` |
| PAN: Send / Resend OTP, Verify | `POST /onboarding/pan/send-otp`, `POST /onboarding/pan/verify` |
| Aadhaar (simulated) | `POST /onboarding/aadhaar/verify` |
| Financial profile | `PUT /onboarding/financial-profile` |
| Face check (simulated) | `POST /onboarding/face/verify` |
| Continue to Dashboard | `POST /onboarding/complete` |
| Dashboard | `GET /borrower/dashboard` |
| Apply for Loan / My Applications | `POST` and `GET /borrower/applications` |
| Active Loans, Eligibility | `GET /borrower/loans`, `GET /borrower/eligibility` |
| EMI Calculator | `GET /tools/emi?amount=&months=` |
| Credit Score, AI Risk | `GET /borrower/credit-score`, `GET /borrower/risk-assessment` |
| Financial Profile | `GET /borrower/financial-profile` |
| Repayments, Pay now | `GET /borrower/repayments`, `POST /borrower/repayments/{id}/pay` |
| Payment History | `GET /borrower/payments` |
| Documents, Upload | `GET /borrower/documents`, `POST /borrower/documents` (multipart: `name`, `file`) |
| Verification Status, Loan Agreements | `GET /borrower/verification`, `GET /borrower/agreements` |
| Notifications | `GET /borrower/notifications`, `POST /borrower/notifications/read-all` |
| Profile, Settings | `GET/PATCH /borrower/profile`, `GET/PUT /borrower/settings` |
| Demo approval | `POST /dev/applications/{id}/approve` (only when `DEMO_MODE=true`) |

Field mapping from the prototype's wizard: `x1`/`x2` → `detail_1`/`detail_2`, `in` → `monthly_income`, `is` → `income_source`, `ed` → `employment_years`, `ex` → `monthly_expenses`, `ob` → `existing_obligations`, `lp2` → `loan_purpose`, `la` → `requested_amount`, `lt` ("12 months") → `tenure_months` (12), `fd` → `description`. Amounts are numbers in rupees; format them in the UI. Status values (`Paid`, `Upcoming`, `Under review`, `Verified`, `In review`, `Missing`...) match the badge labels the UI already uses.

## What is simulated
- Email codes are simulated in demo mode and returned as `demo_otp`. In production, configure `EMAIL_SMTP_HOST`, `EMAIL_SMTP_PORT`, `EMAIL_SMTP_USERNAME`, `EMAIL_SMTP_PASSWORD`, `EMAIL_FROM`, and `EMAIL_SMTP_STARTTLS`; registrations cannot proceed if email delivery is unavailable. Codes expire in 10 minutes and allow five attempts before a resend is required.
- PAN OTP is simulated as `123456` when `DEMO_MODE=true` or `PAN_DEMO_MODE=true` (returned as `demo_otp`). `PAN_DEMO_MODE` allows local PAN-flow testing without enabling demo accounts or demo approval. It does not check PAN records; use a licensed KYC provider for real verification. Aadhaar and face checks take no real data and call no government or biometric service.
- The credit score in `app/services.py → assess()` is a simple rule-based placeholder. Replace its body with a call to your Python AI/ML service.
- Approval of applications is a demo endpoint. Lender/admin screens are static previews; there is no live lender or admin backend yet.

## Before going live
Set `DEMO_MODE=false` and `SEED_DEMO_DATA=false`; use a long random `SECRET_KEY`, HTTPS and MySQL (`DATABASE_URL=mysql+pymysql://...`, `pip install pymysql`); add Alembic migrations, login rate limiting, encryption for stored PAN, a real KYC provider, and IPFS storage in place of local uploads.
