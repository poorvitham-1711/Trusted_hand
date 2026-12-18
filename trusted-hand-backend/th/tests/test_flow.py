from app.config import settings

P = "/api/v1"
PW = "Str0ng#Pass"


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


def register(c, name="Test User", email="test@x.com"):
    return c.post(f"{P}/auth/register", json={"full_name": name, "email": email, "password": PW, "confirm_password": PW})


def test_registration_to_dashboard_journey(client):
    c = client
    # validation messages
    r = c.post(f"{P}/auth/register", json={"full_name": "A B", "email": "bad", "password": "weak", "confirm_password": "weak"})
    assert r.status_code == 422 and "fields" in r.json()
    r = c.post(f"{P}/auth/register", json={"full_name": "A B", "email": "a@b.com", "password": PW, "confirm_password": "Other#Pass1"})
    assert r.status_code == 422 and "do not match" in r.json()["detail"]
    # register, duplicate email blocked (any case)
    r = c.post(f"{P}/auth/register", json={"full_name": "Test User", "email": "test@x.com",
                                          "password": PW, "confirm_password": PW, "role": "admin"})
    assert r.status_code == 201 and r.json()["email"] == "test@x.com"
    assert r.json()["demo_otp"] == "123456" and "access_token" not in r.json()
    assert register(c, "Other Name", "TEST@x.com").status_code == 409
    assert c.post(f"{P}/auth/login", json={"name": "Test User", "password": PW}).status_code == 403
    assert c.post(f"{P}/auth/email/verify", json={"email": "test@x.com", "otp": "000000"}).status_code == 400
    for _ in range(4):
        assert c.post(f"{P}/auth/email/verify", json={"email": "test@x.com", "otp": "000000"}).status_code == 400
    assert c.post(f"{P}/auth/email/verify", json={"email": "test@x.com", "otp": "000000"}).status_code == 429
    resent = c.post(f"{P}/auth/email/send-otp", json={"email": "test@x.com"})
    assert resent.status_code == 200 and resent.json()["demo_otp"] == "123456"
    r = c.post(f"{P}/auth/email/verify", json={"email": "test@x.com", "otp": resent.json()["demo_otp"]})
    assert r.status_code == 200 and r.json()["onboarding"]["step"] == 2
    assert r.json()["user"]["role"] == "borrower"
    tok = r.json()["access_token"]
    # step order is enforced
    assert c.post(f"{P}/onboarding/aadhaar/verify", headers=H(tok)).status_code == 409
    assert c.post(f"{P}/borrower/applications", headers=H(tok), json={"amount": 50000, "tenure_months": 12, "purpose": "Medical"}).status_code == 403
    # PAN
    assert c.post(f"{P}/onboarding/pan/send-otp", headers=H(tok), json={"pan": "ABC"}).status_code == 422
    r = c.post(f"{P}/onboarding/pan/send-otp", headers=H(tok), json={"pan": "abcde1234f"})
    assert r.status_code == 200 and r.json()["demo_otp"] == "123456" and r.json()["pan_status"] == "otp_sent"
    assert c.post(f"{P}/onboarding/pan/verify", headers=H(tok), json={"otp": "000000"}).status_code == 400
    r = c.post(f"{P}/onboarding/pan/verify", headers=H(tok), json={"otp": "123456"})
    assert r.json()["pan_status"] == "verified" and r.json()["step"] == 3
    # resume: logging in again returns the saved step
    r = c.post(f"{P}/auth/login", json={"name": "test user", "password": PW})
    assert r.status_code == 200 and r.json()["onboarding"]["step"] == 3 and not r.json()["onboarding"]["done"]
    tok = r.json()["access_token"]
    assert c.post(f"{P}/onboarding/aadhaar/verify", headers=H(tok)).json()["step"] == 4
    assert c.post(f"{P}/onboarding/face/verify", headers=H(tok)).status_code == 409  # profile first
    prof = {"profession": "Salaried", "detail_1": "Acme", "detail_2": "Analyst", "monthly_income": 60000, "income_source": "Salary",
            "employment_years": 3, "monthly_expenses": 20000, "existing_obligations": 2000, "loan_purpose": "Business",
            "requested_amount": 150000, "tenure_months": 12, "description": "Working capital"}
    assert c.put(f"{P}/onboarding/financial-profile", headers=H(tok), json={**prof, "monthly_income": 0}).status_code == 422
    assert c.put(f"{P}/onboarding/financial-profile", headers=H(tok), json=prof).json()["step"] == 5
    assert c.post(f"{P}/onboarding/complete", headers=H(tok)).status_code == 409  # face first
    assert c.post(f"{P}/onboarding/face/verify", headers=H(tok)).json()["step"] == 6
    r = c.post(f"{P}/onboarding/complete", headers=H(tok))
    assert r.json()["done"] is True
    # new borrower sees empty states
    d = c.get(f"{P}/borrower/dashboard", headers=H(tok)).json()
    assert d["greeting_name"] == "Test" and d["credit_score"] is None and d["kpis"]["active_loans"] == 0
    assert c.get(f"{P}/borrower/applications", headers=H(tok)).json() == []
    assert c.get(f"{P}/borrower/eligibility", headers=H(tok)).json()["max_amount"] > 0
    # apply -> AI score appears -> approve (demo) -> pay EMI
    r = c.post(f"{P}/borrower/applications", headers=H(tok), json={"amount": 100000, "tenure_months": 12, "purpose": "Business"})
    assert r.status_code == 201 and r.json()["status"] == "Under review" and r.json()["credit_score"]["score"] >= 300
    aid = r.json()["id"]
    assert c.post(f"{P}/dev/applications/{aid}/approve", headers=H(tok)).status_code == 200
    reps = c.get(f"{P}/borrower/repayments", headers=H(tok)).json()
    assert len(reps) == 12 and reps[0]["status"] == "Upcoming"
    assert c.post(f"{P}/borrower/repayments/{reps[1]['id']}/pay", headers=H(tok), json={}).status_code == 409
    assert c.post(f"{P}/borrower/repayments/{reps[0]['id']}/pay", headers=H(tok), json={"mode": "UPI"}).status_code == 200
    assert c.get(f"{P}/borrower/repayments", headers=H(tok)).json()[1]["status"] == "Upcoming"
    assert len(c.get(f"{P}/borrower/payments", headers=H(tok)).json()) == 1
    assert len(c.get(f"{P}/borrower/agreements", headers=H(tok)).json()) == 1
    # documents
    r = c.post(f"{P}/borrower/documents", headers=H(tok), data={"name": "Address proof"}, files={"file": ("a.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert r.status_code == 201 and r.json()["status"] == "In review"
    assert c.post(f"{P}/borrower/documents", headers=H(tok), data={"name": "x1"}, files={"file": ("a.exe", b"x", "application/octet-stream")}).status_code == 422
    # notifications, settings, profile
    n = c.get(f"{P}/borrower/notifications", headers=H(tok)).json()
    assert n["unread"] > 0 and c.post(f"{P}/borrower/notifications/read-all", headers=H(tok)).status_code == 204
    s = {"email_notifications": False, "emi_reminders": True, "two_factor": True}
    assert c.put(f"{P}/borrower/settings", headers=H(tok), json=s).json() == s
    assert c.get(f"{P}/borrower/profile", headers=H(tok)).json()["pan_masked"] == "AB•••••4F"
    # logout revokes the token
    assert c.post(f"{P}/auth/logout", headers=H(tok)).status_code == 204
    assert c.get(f"{P}/auth/me", headers=H(tok)).status_code == 401


def test_login_errors_and_seeded_user(client):
    c = client
    assert c.post(f"{P}/auth/login", json={"name": "Priya Sharma", "password": "bad"}).status_code == 401
    assert c.post(f"{P}/auth/login", json={"name": "Nobody", "password": "x"}).json()["detail"] == "Name or password is incorrect."
    assert c.get(f"{P}/borrower/dashboard").status_code == 401
    lender = c.post(f"{P}/auth/login", json={"name": "Arjun Mehta", "password": "Demo@123", "role": "lender"})
    assert lender.status_code == 200 and lender.json()["user"]["role"] == "lender"
    assert lender.json()["onboarding"]["done"] is True
    lender_headers = H(lender.json()["access_token"])
    assert c.get(f"{P}/auth/me", headers=lender_headers).json()["onboarding"]["done"] is True
    assert c.get(f"{P}/borrower/dashboard", headers=lender_headers).status_code == 403
    assert c.post(f"{P}/auth/login", json={"name": "Arjun Mehta", "password": "Demo@123", "role": "borrower"}).status_code == 401
    r = c.post(f"{P}/auth/login", json={"name": "Priya Sharma", "password": "Demo@123"})
    assert r.status_code == 200 and r.json()["onboarding"]["done"]
    tok = r.json()["access_token"]
    d = c.get(f"{P}/borrower/dashboard", headers=H(tok)).json()
    assert d["credit_score"]["score"] == 742 and d["kpis"]["active_loans"] == 1 and d["kpis"]["next_emi"]["amount"] > 0
    for ep in ["applications", "loans", "repayments", "payments", "documents", "verification", "agreements", "notifications",
               "credit-score", "risk-assessment", "financial-profile", "eligibility", "profile", "settings"]:
        assert c.get(f"{P}/borrower/{ep}", headers=H(tok)).status_code == 200, ep
    assert c.get(f"{P}/tools/emi?amount=200000&months=12").json()["emi"] > 0
    assert c.get("/health").json() == {"status": "ok"}
    assert c.post(f"{P}/auth/forgot-password", json={"email": "nobody@x.com"}).status_code == 202


def test_pan_demo_mode_does_not_require_global_demo_mode(client, monkeypatch):
    c = client
    r = register(c, "PAN Demo User", "pan-demo@example.com")
    assert r.status_code == 201
    verified = c.post(f"{P}/auth/email/verify", json={"email": "pan-demo@example.com", "otp": r.json()["demo_otp"]})
    assert verified.status_code == 200

    monkeypatch.setattr(settings, "demo_mode", False)
    monkeypatch.setattr(settings, "pan_demo_mode", True)
    response = c.post(f"{P}/onboarding/pan/send-otp", headers=H(verified.json()["access_token"]),
                      json={"pan": "ABCDE1234F"})
    assert response.status_code == 200 and response.json()["demo_otp"] == "123456"
