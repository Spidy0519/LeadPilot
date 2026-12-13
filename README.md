# LeadPilot

AI-powered lead scoring and WhatsApp follow-up system for coaching centres (Problem Statement 02).

LeadPilot captures student enquiries, scores conversion likelihood with a scikit-learn Logistic Regression model, explains the top 3 scoring reasons, generates concise follow-up messages in **English**, **Tamil**, or **Tanglish** via the Gemini API, and ranks leads on an admin-protected counsellor dashboard with one-click WhatsApp outreach.

**Live Demo:**
- **Enquiry Form:** https://leadpilot-zmwx.onrender.com/
- **Counsellor Dashboard:** https://leadpilot-zmwx.onrender.com/dashboard (Temporary access code: `admin123`)

---

## Architecture

```text
Enquiry Form (frontend/index.html)
        │  POST /api/leads (+ JS engagement tracking)
        ▼
FastAPI Backend (backend/main.py)
   ├──▶ ML Pipeline (backend/scoring.py + ml/model.joblib) ──▶ Score (0–100), Hot/Warm/Cold, Top 3 Reasons
   ├──▶ Supabase PostgreSQL (backend/db.py via PostgREST)   ──▶ Row-Level Security enabled
   └──▶ Gemini API (backend/gemini.py)                      ──▶ Follow-up in Tanglish / English / Tamil
        ▲
        │  GET /api/leads, POST /api/leads/{id}/message, PATCH /api/leads/{id} (x-admin-key)
Counsellor Dashboard (frontend/dashboard.html) ──▶ wa.me WhatsApp link + QR Code
```

---

## Key Features

- **Mobile-First Enquiry Page (`/`)**: Captures name, phone (10–15 digit validation), course, occupation, lead source, and required consent, while tracking `total_visits`, `time_spent`, and `pages_per_visit` in the browser.
- **ML Lead Scoring & Explainability**: Predicts conversion probability (`0–100`), assigns `Hot` (≥ 70), `Warm` (40–69), or `Cold` (< 40), and extracts the top 3 feature contributions raising or lowering the score.
- **Counsellor Priority Dashboard (`/dashboard`)**:
  - Protected by `x-admin-key` (never persisted across page loads).
  - Shows all leads sorted highest score to lowest by default, with a **Top 5** toggle and 5-second auto-refresh.
  - Generates `< 60`-word follow-up messages in **Tanglish**, **English**, or **Tamil** (with automatic template fallback if Gemini is unavailable).
  - Opens pre-filled WhatsApp chats via `wa.me` links, updates lead status (`new`, `contacted`, `enrolled`, `closed`), and includes a shareable **QR Code** for the enquiry page.

---

## Tech Stack

- **Frontend:** HTML, CSS, Vanilla JavaScript
- **Backend:** Python, FastAPI, Uvicorn, `httpx`
- **ML:** `pandas`, `scikit-learn` (Logistic Regression + `ColumnTransformer`), `joblib`
- **AI:** `google-genai` (Gemini API, default `gemini-3.5-flash-lite`)
- **Database:** Supabase (PostgreSQL via PostgREST with RLS enabled)
- **Deployment:** Render

---

## Project Structure

```text
LeadPilot/
├── backend/
│   ├── __init__.py       # Optional JSON backend safety guard
│   ├── db.py             # Supabase PostgREST queries
│   ├── gemini.py         # Gemini follow-up generator + fallback templates
│   ├── main.py           # FastAPI routes & static frontend serving
│   ├── scoring.py        # ML model loader, scorer & top-3 reasons
│   └── test_api.py       # FastAPI unit & route tests
├── frontend/
│   ├── index.html        # Student enquiry page
│   ├── dashboard.html    # Counsellor priority dashboard
│   ├── form.js           # Engagement tracking & form submission
│   ├── dashboard.js      # Admin auth, 5s polling, Gemini & wa.me actions
│   └── style.css         # Responsive UI styles
├── ml/
│   ├── __init__.py
│   ├── Leads X Education.csv  # Kaggle Lead Scoring dataset (9,240 rows)
│   ├── train.py          # Data cleaning, training & evaluation
│   ├── model.joblib      # Trained scikit-learn pipeline
│   ├── metadata.json     # Dropdown categories, thresholds & metrics
│   └── test_scoring.py   # Scoring & threshold unit tests
├── render.yaml           # Render deployment config
├── requirements.txt
├── supabase_schema.sql   # SQL schema + RLS setup for Supabase
└── .env.example          # Environment variable template
```

---

## ML Model Details

- **Dataset:** `ml/Leads X Education.csv` (9,240 rows; stratified 80/20 split: 7,392 train / 1,848 test).
- **Features:**
  - Categorical: `Lead Source`, `What is your current occupation` (`"Select"` and missing values mapped to `"Unknown"`, one-hot encoded).
  - Numeric: `TotalVisits`, `Total Time Spent on Website`, `Page Views Per Visit` (median imputed + standardized).
  - Leakage columns (`Tags`, `Lead Quality`, `Lead Profile`, `Asymmetrique*`, activity columns) are excluded.
- **Test Metrics (from `ml/metadata.json`):**
  - **ROC-AUC:** `0.8462`
  - **Accuracy:** `0.783`
  - **Converted Precision / Recall / F1:** `0.7631` / `0.6334` / `0.6922`

---

## Local Setup

1. **Install dependencies:**
   ```powershell
   python -m pip install -r requirements.txt
   ```

2. **Create the Supabase table:**
   Run [supabase_schema.sql](supabase_schema.sql) in your Supabase **SQL Editor**.

3. **Configure environment variables:**
   Copy `.env.example` to `.env` and fill in your values:
   ```env
   SUPABASE_URL=https://<your-project-ref>.supabase.co
   SUPABASE_SECRET_KEY=<your-supabase-service-role-or-secret-key>
   GEMINI_API_KEY=<your-gemini-api-key>
   GEMINI_MODEL=gemini-3.5-flash-lite
   ADMIN_KEY=<your-dashboard-admin-key>
   ```

4. **Train the ML model (optional, `ml/model.joblib` is already included):**
   ```powershell
   python ml/train.py
   ```

5. **Start the application:**
   ```powershell
   python -m uvicorn backend.main:app
   ```
   - Enquiry Form: `http://127.0.0.1:8000`
   - Counsellor Dashboard: `http://127.0.0.1:8000/dashboard`

---

## Running Tests

```powershell
python backend/test_api.py
python ml/test_scoring.py
```

---

## API Endpoints

| Method | Path | Purpose | Auth |
|---|---|---|---|
| `GET` / `HEAD` | `/api/health` | Health check | Public |
| `GET` | `/api/meta` | Model metrics & form categories | Public |
| `POST` | `/api/leads` | Score & store a new enquiry | Public |
| `GET` | `/api/leads` | List leads sorted by score (`?limit=5`) | `x-admin-key` |
| `POST` | `/api/leads/{id}/message` | Generate follow-up (`?lang=tanglish\|english\|tamil`) | `x-admin-key` |
| `PATCH` | `/api/leads/{id}` | Update lead status (`new`, `contacted`, `enrolled`, `closed`) | `x-admin-key` |

---

## Deployment on Render

Use [render.yaml](render.yaml) or configure a Python Web Service with:
- **Build Command:** `pip install -r requirements.txt && python ml/train.py`
- **Start Command:** `python -m uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
- **Environment Variables:** `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `ADMIN_KEY`

---

## Security & Privacy

- All Supabase and Gemini credentials remain strictly on the backend.
- Supabase Row Level Security (RLS) is enabled on `leads` with no public policies.
- Phone numbers are never sent to the Gemini API.
- All user-supplied values in the frontend are rendered via `textContent` (no `innerHTML`).
