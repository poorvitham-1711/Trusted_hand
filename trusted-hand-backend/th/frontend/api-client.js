// Drop-in API layer for the Trusted Hand frontend (ES module, works in React + Vite).
// .env:  VITE_API_BASE_URL=http://localhost:8000/api/v1    VITE_USE_MOCK_API=false
const BASE = (typeof import.meta !== 'undefined' && import.meta.env?.VITE_API_BASE_URL) || 'http://localhost:8000/api/v1';
const KEY = 'th_token';

export const token = {
  get: () => { try { return sessionStorage.getItem(KEY); } catch { return null; } },
  set: (t) => { try { sessionStorage.setItem(KEY, t); } catch {} },
  clear: () => { try { sessionStorage.removeItem(KEY); } catch {} },
};

export class ApiError extends Error {
  constructor(status, message, fields = {}) { super(message); this.status = status; this.fields = fields; }
}

async function call(method, path, body, isForm = false) {
  const headers = {};
  if (token.get()) headers.Authorization = `Bearer ${token.get()}`;
  if (body && !isForm) headers['Content-Type'] = 'application/json';
  let res;
  try {
    res = await fetch(BASE + path, { method, headers, body: body ? (isForm ? body : JSON.stringify(body)) : undefined });
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check that the backend is running.');
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && token.get()) token.clear();      // expired or signed-out session
  if (!res.ok) throw new ApiError(res.status, typeof data.detail === 'string' ? data.detail : 'Something went wrong.', data.fields);
  return data;
}
const get = (p) => call('GET', p), post = (p, b) => call('POST', p, b || {});

// ---- auth (replaces the mock `auth` object) ----
export const auth = {
  async register({ fullName, email, password, confirmPassword }) {
    const r = await post('/auth/register', { full_name: fullName, email, password, confirm_password: confirmPassword });
    token.set(r.access_token); return r;                       // r.onboarding.step tells the wizard where to be
  },
  async login(name, password) { const r = await post('/auth/login', { name, password }); token.set(r.access_token); return r; },
  me: () => get('/auth/me'),
  async logout() { try { await post('/auth/logout'); } finally { token.clear(); } },
  forgotPassword: (email) => post('/auth/forgot-password', { email }),
};

// ---- onboarding wizard (steps 2 to 6) ----
export const onboarding = {
  state: () => get('/onboarding'),
  sendPanOtp: (pan) => post('/onboarding/pan/send-otp', { pan }),   // also used for "Resend OTP"
  verifyPan: (otp) => post('/onboarding/pan/verify', { otp }),
  verifyAadhaar: () => post('/onboarding/aadhaar/verify'),          // simulated
  saveProfile: (f) => call('PUT', '/onboarding/financial-profile', {
    profession: f.profession, detail_1: f.x1 || null, detail_2: f.x2 || null,
    monthly_income: +f.income, income_source: f.incomeSource, employment_years: +f.years,
    monthly_expenses: +f.expenses, existing_obligations: +(f.obligations || 0), loan_purpose: f.purpose,
    requested_amount: +f.amount, tenure_months: parseInt(f.tenure, 10), description: f.description || null }),
  verifyFace: () => post('/onboarding/face/verify'),                // simulated
  complete: () => post('/onboarding/complete'),
};

// ---- borrower portal ----
export const borrower = {
  dashboard: () => get('/borrower/dashboard'),
  applications: () => get('/borrower/applications'),
  apply: ({ amount, tenureMonths, purpose }) => post('/borrower/applications', { amount, tenure_months: tenureMonths, purpose }),
  loans: () => get('/borrower/loans'),
  eligibility: () => get('/borrower/eligibility'),
  creditScore: () => get('/borrower/credit-score'),
  riskAssessment: () => get('/borrower/risk-assessment'),
  financialProfile: () => get('/borrower/financial-profile'),
  repayments: () => get('/borrower/repayments'),
  payEmi: (installmentId, mode = 'UPI') => post(`/borrower/repayments/${installmentId}/pay`, { mode }),
  payments: () => get('/borrower/payments'),
  documents: () => get('/borrower/documents'),
  uploadDocument(name, file) { const f = new FormData(); f.append('name', name); f.append('file', file); return call('POST', '/borrower/documents', f, true); },
  verification: () => get('/borrower/verification'),
  agreements: () => get('/borrower/agreements'),
  notifications: () => get('/borrower/notifications'),
  readAllNotifications: () => post('/borrower/notifications/read-all'),
  profile: () => get('/borrower/profile'),
  updateProfile: (fullName) => call('PATCH', '/borrower/profile', { full_name: fullName }),
  settings: () => get('/borrower/settings'),
  saveSettings: (s) => call('PUT', '/borrower/settings', s),
};
export const tools = { emi: (amount, months) => get(`/tools/emi?amount=${amount}&months=${months}`) };
export const demo = { approve: (applicationId) => post(`/dev/applications/${applicationId}/approve`) };  // DEMO_MODE only
