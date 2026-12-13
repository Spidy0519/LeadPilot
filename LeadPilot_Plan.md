# LeadPilot: 24-Hour Build Plan

AI lead scoring and follow-up system for coaching centres (Problem Statement 02).

## 1. Problem and Solution

**Problem:** Coaching centres get many enquiries, follow up late or in random order, and lose admissions.

**Solution:** Enquiry page → ML lead score → reason → Gemini follow-up message → priority dashboard.

## 2. Scope

| Must have | Only if time remains | Skip |
|---|---|---|
| Enquiry form with QR code | Campaign post generator | Full login system |
| Hot / Warm / Cold score with reasons | Charts by lead source | Payments |
| Follow-up in English, Tamil, Tanglish | Status filter | WhatsApp Business API |
| Dashboard with top 5 leads | | Mobile app |

## 3. Tech Stack

| Layer | Tool |
|---|---|
| Frontend | HTML, CSS, JavaScript (no framework) |
| Backend | Python, FastAPI, Uvicorn |
| ML | pandas, scikit-learn (Logistic Regression), joblib |
| Generative AI | Gemini API |
| Database | Supabase (PostgreSQL) |
| Messaging | `wa.me` link |
| Deployment | Render (FastAPI also serves the frontend) |

## 4. Architecture

```mermaid
flowchart LR
  A[Enquiry page] --> B[FastAPI]
  B --> C[ML model]
  B --> D[(Supabase)]
  B --> E[Gemini API]
  F[Dashboard] --> B
  F --> G[WhatsApp link]
```

The frontend never talks to Supabase or Gemini directly, so keys stay on the server.

## 5. Folder Structure

```
leadpilot/
├── backend/
│   ├── main.py          # API routes
│   ├── scoring.py       # load model, score, reasons
│   ├── gemini.py        # message generation
│   └── db.py            # Supabase queries
├── ml/
│   ├── train.py
│   ├── Lead_Scoring.csv
│   └── model.joblib
├── frontend/
│   ├── index.html       # enquiry page
│   ├── dashboard.html
│   ├── style.css
│   ├── form.js
│   └── dashboard.js
├── .env                 # never push to GitHub
├── .gitignore
└── requirements.txt
```

## 6. Database (run in Supabase SQL Editor)

```sql
create table leads (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz default now(),
  name text not null,
  phone text not null,
  course text,
  occupation text,
  lead_source text,
  total_visits int default 1,
  time_spent int default 0,
  pages_per_visit float default 1,
  consent boolean not null default false,
  score int,
  label text,
  reasons jsonb,
  message text,
  status text default 'new'
);

alter table leads enable row level security;
```

No public policies are added. Only the backend, using the secret (service_role) key, can read or write.

## 7. API Endpoints

| Method | Path | Purpose | Access |
|---|---|---|---|
| POST | `/api/leads` | Save and score an enquiry | Public |
| GET | `/api/leads` | List leads, highest score first | Admin key |
| POST | `/api/leads/{id}/message?lang=tanglish` | Generate follow-up | Admin key |
| PATCH | `/api/leads/{id}` | Update status | Admin key |

The dashboard sends the admin key in an `x-admin-key` header. Without this, anyone could read phone numbers.

## 8. ML Model

**Dataset:** Kaggle "Lead Scoring" (X Education), about 9,000 rows. Target column: `Converted`.

| Dataset column | Comes from |
|---|---|
| Lead Source | "How did you hear about us?" |
| What is your current occupation | Form dropdown |
| TotalVisits | Counted by JavaScript |
| Total Time Spent on Website | Timed by JavaScript (seconds) |
| Page Views Per Visit | Counted by JavaScript |

- Keep the form dropdown values identical to the dataset values.
- Treat `Select` as a missing value.
- Do not use `Tags`, `Lead Quality`, `Lead Profile`, the `Asymmetrique` columns or the activity columns. They leak information gathered later.
- Course is used for the message, not for the score.

```python
# ml/train.py
import pandas as pd, joblib
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

cat = ["Lead Source", "What is your current occupation"]
num = ["TotalVisits", "Total Time Spent on Website", "Page Views Per Visit"]

df = pd.read_csv("Lead_Scoring.csv")
df[cat] = df[cat].replace("Select", None).fillna("Unknown")
X, y = df[cat + num], df["Converted"]
Xtr, Xte, ytr, yte = train_test_split(
    X, y, test_size=0.2, stratify=y, random_state=42)

prep = ColumnTransformer([
    ("cat", OneHotEncoder(handle_unknown="ignore"), cat),
    ("num", make_pipeline(SimpleImputer(strategy="median"),
                          StandardScaler()), num),
])
model = make_pipeline(prep, LogisticRegression(max_iter=1000))
model.fit(Xtr, ytr)

p = model.predict_proba(Xte)[:, 1]
print(classification_report(yte, p >= 0.5))
print("ROC-AUC:", roc_auc_score(yte, p))
joblib.dump(model, "model.joblib")
```

- **Score:** probability × 100
- **Label:** Hot ≥ 70, Warm 40 to 69, Cold < 40
- **Reasons:** multiply each transformed feature by its coefficient and show the top 3 by size, marked as raising or lowering the score

## 9. Gemini Prompt

```
You are an admission counsellor at a coaching centre.
Write a WhatsApp follow-up in {language}, under 60 words.
Student first name: {name}. Course: {course}. Lead level: {label}.
Do not invent fees, discounts, dates or placement promises.
End with one simple question.
```

- Do not send the phone number to Gemini.
- Keep the model name in `.env`; pick a current free-tier model in Google AI Studio.
- If the call fails, return a fixed template message.

## 10. Setup

```
pip install fastapi uvicorn pandas scikit-learn joblib supabase google-genai python-dotenv
```

`.env`:

```
SUPABASE_URL=
SUPABASE_SECRET_KEY=
GEMINI_API_KEY=
GEMINI_MODEL=
ADMIN_KEY=
```

Run: `uvicorn backend.main:app --reload`

## 11. Build Steps

| Hour | Task | Done when |
|---|---|---|
| 0–1 | Repo, folders, Supabase project, API keys | Keys are in `.env` |
| 1–4 | Clean data, train model | `model.joblib` saved, metrics noted |
| 4–8 | FastAPI, database, scoring | A test enquiry is saved with a score |
| 8–11 | Enquiry page and visit tracking | Form works on a phone |
| 11–15 | Dashboard | Top 5 visible, refreshes every 5 seconds |
| 15–17 | Gemini messages and WhatsApp button | Message opens in WhatsApp |
| 17–19 | Deploy, QR code | QR works on mobile data |
| 19–21 | Screenshots, PDF document | All 12 sections filled |
| 21–22 | PPT and demo practice | Demo done twice without errors |
| 22–24 | Buffer and rest | |

Commit after every step. Take a screenshot as each screen is finished.

## 12. Testing Checklist

- [ ] Empty or wrong phone number is rejected
- [ ] Consent checkbox is required
- [ ] Names are shown with `textContent`, not `innerHTML`
- [ ] Dashboard fails without the admin key
- [ ] App still works if Gemini fails
- [ ] Demo data is fake

## 13. Demo Script (3 minutes)

1. State the problem (20 seconds).
2. Judge scans the QR code and submits the form.
3. The lead appears on the dashboard with score and reasons.
4. Generate a Tanglish message and open WhatsApp.
5. Show model metrics and future plans.

Open the deployed site a few minutes early, since free hosting can sleep.

**If asked about the data:** "It is public data from an online education company, used as a proxy. We would retrain on each centre's own admissions data."

## 14. Documentation Sections

| Required section | Source in this plan |
|---|---|
| Project Overview, Problem, Solution | Sections 1 and 2 |
| System Architecture | Section 4 |
| Technologies and Tools | Section 3 |
| Implementation Methodology | Section 11 |
| AI/ML Model, Dataset | Sections 8 and 9 |
| API Integrations | Sections 7 and 9 |
| Screenshots | Taken during the build |
| Challenges Faced | Write what actually happened |
| Future Enhancements | WhatsApp Business API, retraining, voice calls, CRM |
