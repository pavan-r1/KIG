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
