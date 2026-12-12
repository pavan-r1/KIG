# Krishi Intelligence Grid (KIG)

**Krishi Intelligence Grid (KIG)** is a full-stack agricultural intelligence, crop insurance risk assessment, and multilingual farmer assistance platform built for Indian farming ecosystems (with localized support for Karnataka, including Kannada voice interaction and Kharif/Rabi cropping logic).

---

## Core Features

* **Role-Based Authentication & Farmer SMS OTP Login**
  * **Farmers:** Password verification followed by a 6-digit SMS OTP (`POST /api/v1/auth/login` → `POST /api/v1/auth/verify-otp`) via **Fast2SMS** (`route=q`) or local console fallback (`SMS_PROVIDER=console`).
  * **Field Officers & Admins:** Role-based access control for claim verification, risk auditing, and administrative oversight.
* **Farmer Profile, Land & Crop Management**
  * Manage farmer profiles, land parcels (`/api/v1/farmer/lands`), and seasonal crop records (`/api/v1/farmer/crops`) calibrated for **Kharif** (monsoon crops such as Ragi and Paddy) and **Rabi** (winter crops such as Wheat and Gram) seasons.
  * Upload and manage land documents (RTC/Pahani, mutation extracts, ID proofs) backed by PostgreSQL metadata (`land_documents`) and local binary storage (`storage_key`).
* **Crop Insurance & ML Fraud Risk Scoring**
  * Draft, submit, and track crop insurance claims (`/api/v1/insurance/claim-draft`, `/api/v1/insurance/claims`).
  * Automated claim risk evaluation powered by a trained **Scikit-learn** model (`claim_risk_model.joblib`) combined with seasonal cropping benchmarks and weather anomalies.
* **Live Mandi Market Prices & Price Forecasting**
  * District-level mandi market price search (`/api/v1/market-price-search`), live mandi sync, and commodity price forecasting (including tomato price prediction).
* **Government Scheme Recommendations**
  * Personalized agricultural scheme matching (`/api/v1/schemes/recommended`) tailored to farmer landholding, crop type, and regional eligibility.
* **Multilingual Voice & AI Assistant**
  * Interactive agricultural query assistant (`/api/v1/assistant/query`) integrated with the **Web Speech API** for hands-free voice input/output in Kannada and English.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React, TypeScript, Vite, Tailwind CSS, Web Speech API |
| **Backend** | Python 3.12, FastAPI, Uvicorn, SQLAlchemy (Async), AsyncPG |
| **Database** | Neon PostgreSQL |
| **Machine Learning** | Scikit-learn (`claim_risk_model.joblib`, price prediction models), Pandas, NumPy |
| **External Integrations** | Fast2SMS BulkV2 API (`route=q`), Data.gov.in Mandi API, Weather API |

---

## Repository Structure

```text
KIG/
├── apps/
│   └── web/                        # React + TypeScript + Vite frontend
├── services/
│   └── api/                        # FastAPI backend
│       ├── app/
│       │   ├── api/v1/             # Route handlers (auth, farmer, insurance, assistant, mandi, schemes, weather)
│       │   ├── core/               # Config, security, JWT dependencies
│       │   ├── database/           # Async PostgreSQL engine & SQLAlchemy Base
│       │   ├── ml/                 # Claim risk assessment & price forecasting training/inference
│       │   ├── models/             # SQLAlchemy ORM models (User, Farmer, Land, LandDocument, Crop, Insurance, OtpChallenge)
│       │   ├── schemas/            # Pydantic request/response schemas
│       │   ├── services/           # Business logic (auth_service, otp_service, sms_service, mandi_sync_service)
│       │   ├── tests/              # API & service test suites
│       │   └── main.py             # FastAPI application entrypoint
│       └── .env                    # Backend environment variables
└── .venv/                          # Python virtual environment
```

## How to Run the Project

### 1. Prerequisites and `.env` Configuration

Install **Python 3.12**, **Node.js 18+** with **npm**, and have a **Neon PostgreSQL** database URL ready. Use **Google Chrome** or **Microsoft Edge** for Web Speech API voice support.

Create `services/api/.env` (this file is excluded from Git):

```env
DATABASE_URL=postgresql://user:password@your-neon-host.neon.tech/kig_db?sslmode=require
JWT_SECRET_KEY=replace_with_a_strong_secret_key
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# Use "console" for local terminal OTPs, or "fast2sms" for real mobile SMS delivery
SMS_PROVIDER=console
FAST2SMS_API_KEY=your_fast2sms_api_key
FAST2SMS_ROUTE=q
OTP_EXPIRY_MINUTES=5
```

### 2. First-Time Setup and Database Initialization

Run these commands from the repository root in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r services\api\requirements.txt

Set-Location services\api
$env:PYTHONPATH = "."
@'
import asyncio
import app.models
from app.database.base import Base
from app.database import postgres as pg

async def init():
    pg.initialize_database()
    async with pg.engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await pg.close_database()

asyncio.run(init())
'@ | ..\..\.venv\Scripts\python.exe -

Set-Location ..\..
Set-Location apps\web
npm install
Set-Location ..\..
```

### 3. Run Both Servers

#### Option A: Single Terminal

Start Uvicorn in a separate process, then run Vite in the foreground:

```powershell
Set-Location "C:\Users\Pavan R\OneDrive\Documents\KIG"
Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "-m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --app-dir services/api" -WorkingDirectory "C:\Users\Pavan R\OneDrive\Documents\KIG"
Set-Location apps\web
npm run dev
```

To stop the background Uvicorn process when finished:

```powershell
Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -like "*uvicorn*app.main:app*8000*" } |
    Invoke-CimMethod -MethodName Terminate
```

#### Option B: Two Terminals (Recommended for Backend Logs)

In Terminal 1, start the backend (available at `http://localhost:8000`, with API docs at `/docs`):

```powershell
Set-Location "C:\Users\Pavan R\OneDrive\Documents\KIG"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --app-dir services/api
```

In Terminal 2, start the frontend (available at `http://localhost:5173`):

```powershell
Set-Location "C:\Users\Pavan R\OneDrive\Documents\KIG\apps\web"
npm run dev
```

### End-to-End Walkthrough

#### SMS OTP Setup

- **Console mode** (`SMS_PROVIDER=console`): Read the six-digit OTP in the Uvicorn terminal output, for example `FARMER LOGIN SMS OTP phone=... otp=XXXXXX`.
- **Fast2SMS mode** (`SMS_PROVIDER=fast2sms`, `FAST2SMS_ROUTE=q`): Complete at least a ₹100 base wallet recharge in Fast2SMS, then enable **API Access** and **Quick API Access** under **UTILITY → API Key**. For local testing, turn off API Security's IP whitelist; use appropriate IP restrictions in deployed environments. Add `FAST2SMS_API_KEY` to `services/api/.env` and restart Uvicorn.

#### Farmer Login and Dashboard

Open `http://localhost:5173`, select **Farmer Login**, and enter a mobile number and password. Login uses `POST /api/v1/auth/login`; verify the six-digit OTP with `POST /api/v1/auth/verify-otp`, then open `/farmer/dashboard`.

#### Lands, Crops, and Documents

Add land parcels through `/api/v1/farmer/lands` and Kharif/Rabi crops through `/api/v1/farmer/crops`. Land document metadata is stored in the `land_documents` table in Neon PostgreSQL, and the uploaded file is saved using its `storage_key`.

#### Insurance Risk Scoring

Save a draft with `PUT /api/v1/insurance/claim-draft`, then submit a claim through `/api/v1/insurance/claims` to evaluate ML fraud risk using `claim_risk_model.joblib`.

#### Mandi Prices, Schemes, and Voice Assistant

Search district mandi rates at `/api/v1/market-price-search`, view recommended schemes at `/api/v1/schemes/recommended`, and try the Kannada/English voice assistant at `/api/v1/assistant/query` in Chrome or Edge.

#### Officer and Admin Login

Officer and Admin accounts use password-only login. The two-step SMS OTP flow applies to farmer accounts. Officers and admins can review claims and risk flags.

### Key API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/auth/login` | Authenticates credentials and triggers a six-digit SMS OTP for farmer accounts. |
| `POST` | `/api/v1/auth/verify-otp` | Verifies a farmer's six-digit OTP and issues a JWT access token. |
| `GET` | `/api/v1/auth/me` | Returns the authenticated user's profile and active role. |
| `GET` | `/api/v1/farmer/profile` | Fetches farmer profile details. |
| `GET` | `/api/v1/farmer/lands` | Lists farmer land parcels and attached `land_documents`. |
| `GET` | `/api/v1/farmer/crops` | Lists the farmer's registered seasonal Kharif/Rabi crops. |
| `PUT` | `/api/v1/insurance/claim-draft` | Saves or updates an in-progress crop insurance claim draft. |
| `GET` | `/api/v1/insurance/claims` | Lists submitted claims and ML fraud risk assessments. |
| `GET` | `/api/v1/market-price-search` | Queries live/historical mandi prices by district and commodity. |
| `GET` | `/api/v1/schemes/recommended` | Returns eligible government agricultural schemes. |
| `POST` | `/api/v1/assistant/query` | Handles multilingual text/voice agricultural queries. |

### Troubleshooting

| Issue | Cause | Solution |
| :--- | :--- | :--- |
| An Application Control policy has blocked this file | Windows blocks `.exe` shims inside `.venv\Scripts` (such as `uvicorn.exe` or `alembic.exe`). | Invoke tools as Python modules, for example `.\.venv\Scripts\python.exe -m uvicorn ...`. |
| `relation "land_documents" does not exist` | SQLAlchemy models have not yet been initialized in Neon PostgreSQL. | Run the `Base.metadata.create_all` command in Section 2. |
| `401 Unauthorized` after code edits | Uvicorn `--reload` restarted or the JWT expired. | Log in again through the UI to issue a fresh JWT. |
| OTP SMS not received | `SMS_PROVIDER` is still `console`, Quick API Access is off, or Uvicorn was not restarted after editing `.env`. | Set `SMS_PROVIDER=fast2sms` in `services/api/.env`, confirm Fast2SMS Quick API Access, and restart Uvicorn. |
| Voice input button not responding | Microphone permission is blocked or the browser is unsupported. | Open `http://localhost:5173` in Chrome or Edge and allow microphone access. |
