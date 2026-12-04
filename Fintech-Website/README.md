# 🏦 CreditFlow - AI-Powered SME Credit Assessment & Cash Flow Intelligence Platform

CreditFlow is an enterprise-grade fintech web application designed for **Small & Medium Enterprises (SMEs)** and **Bank Loan Officers**. It leverages Machine Learning models to provide real-time cash flow forecasting, explainable credit scoring using SHAP marginal values, automated loan underwriting, and a live financial transaction ledger.

---

## 🌟 Key Features

### 💼 Business Owner Portal
- **Dynamic ML Credit Scoring & SHAP Explainer**:
  - Calculates multi-factor credit scores (300–850 scale and 0–100 percentage rating).
  - Breaks down exact SHAP marginal impacts (Payment History, GST Compliance, Credit Age, Debt-to-Income, Volatility, Inquiries).
- **Time-Series Cash Flow Forecasting**:
  - Predictive ML engine (Scikit-Learn Ridge Regressor) forecasting 30, 60, and 90-day cash positions.
  - Interactive confidence bounds (upper/lower bounds) and automated liquidity shortage alerts.
- **Financial Transactions Ledger**:
  - Full audit trail of business income (credits) and expenses (debits).
  - Search, category filter, status toggle, and CSV export.
  - **"+ Add Transaction" Feature**: Add new transactions on the fly to dynamically update financial metrics and recalculate credit scores in real time.
- **Automated Onboarding & Bank Statement Parsing**:
  - GSTIN / Tax Identification checksum verification.
  - Financial statement document parsing and turnover calculation.
- **Loan Applications**:
  - Submit working capital loan requests with instant automated ML underwriting feedback.

### 🛡️ Loan Officer Portal
- **Loan Application Review Dashboard**:
  - View all submitted loan applications from business applicants.
  - Inspect calculated applicant credit scores, risk tiers, and **Debt Service Coverage Ratios (DSCR)**.
- **Officer Policy Assistant**:
  - Ask grounded internal-policy questions from the dedicated page or application-context slide-over.
  - Expand clause citations, similarity scores, and confidence details.
  - Responses are suggestions only; the officer and scoring model make the decision.
- **Officer navigation**:
  - Pipeline, Policy Assistant, Policy Library, and AI Audit Log routes are available.
  - Policy Library and AI Audit Log currently show coming-soon placeholders.
- **Underwriting Management**:
  - Approve, pre-approve with adjusted limits/interest rates, or reject applications with custom underwriter notes.

---

## 🛠️ Technology Stack

| Domain | Technology / Framework |
| :--- | :--- |
| **Frontend** | React 18, Vite, Tailwind CSS, Lucide Icons, Recharts, Axios, React Router v6, `@react-oauth/google` |
| **Backend** | Python 3.11+, Django 5.x, Django REST Framework (DRF), SimpleJWT |
| **Machine Learning** | Scikit-Learn (Ridge Regression, Polynomial Features), NumPy |
| **Database** | SQLite (Default Local) / Supabase PostgreSQL |

---

## 📁 Repository Structure

```text
Fintech-Website/
├── Fintech-backend/         # Django REST Framework Backend
│   ├── analytics/           # Credit scoring, forecasting, transactions, & loan APIs
│   ├── authentication/      # JWT authentication, user profiles, & Google OAuth endpoints
│   ├── core/                # Django project configuration & settings
│   ├── manage.py            # Django management script
│   └── venv/                # Python virtual environment
│
├── Fintech-frontend/        # React + Vite + Tailwind CSS Frontend
│   ├── src/
│   │   ├── components/      # Sidebar, Header, UI widgets
│   │   ├── pages/           # Dashboard, Transactions, Score, Forecast, Loan, Login, Onboarding
│   │   ├── App.jsx          # Main routing table
│   │   └── main.jsx         # React DOM entrypoint & OAuth provider
│   ├── package.json         # Node dependencies & scripts
│   └── vite.config.js       # Vite configuration
│
└── README.md                # Root project documentation (this file)
```

---

## 🚀 Step-by-Step Setup & Run Instructions

### Prerequisites
Make sure you have the following installed on your machine:
- **Node.js** (v18.0 or higher) & **npm**
- **Python** (v3.11 or higher) & **pip**

---

### 1️⃣ Setting Up & Running the Backend (Django)

1. Open your terminal and navigate to the `Fintech-backend` directory:
   ```bash
   cd "Fintech-backend"
   ```

2. Activate the virtual environment (if not already activated):
   - **Windows (PowerShell)**:
     ```powershell
     .\venv\Scripts\Activate.ps1
     ```
   - **Windows (CMD)**:
     ```cmd
     .\venv\Scripts\activate.bat
     ```
   - **Linux / macOS**:
     ```bash
     source venv/bin/activate
     ```

3. Install required Python packages (if running in a new environment):
   ```bash
   pip install django djangorestframework djangorestframework-simplejwt django-cors-headers scikit-learn numpy requests google-auth
   ```

4. Apply database migrations:
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```

5. Start the Django backend server:
   ```bash
   python manage.py runserver
   ```
   The backend API will be live at: `http://localhost:8000/`

---

### 2️⃣ Setting Up & Running the Frontend (React + Vite)

1. Open a new terminal window and navigate to the `Fintech-frontend` directory:
   ```bash
   cd "Fintech-frontend"
   ```

2. Install Node dependencies:
   ```bash
   npm install
   ```

3. *(Optional)* Configure Google OAuth Client ID:
   Create a `.env` file in `Fintech-frontend/`:
   ```env
   VITE_GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com
   ```

4. Start the Vite development server:
   ```bash
   npm run dev
   ```
   The frontend web app will be live at: `http://localhost:5173/`

---

## 🔑 Access Portals & Credentials

When logging in from the landing page (`http://localhost:5173/login`), you can choose either portal role:

1. **Business Owner Portal**:
   - Use standard login or click **⚡ Quick Demo Sign In (Business Owner)**.
   - Accesses dashboard, cash flow forecast, credit score breakdown, transactions ledger, and loan applications.

2. **Loan Officer Portal**:
   - Switch role tab to **Loan Officer** and click **⚡ Quick Demo Sign In (Loan Officer)**.
   - Accesses officer underwriting dashboard to review, approve, or adjust applicant loan applications.

---

## 📡 API Endpoint Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/auth/login/` | Standard email/password authentication & JWT session token generation |
| `POST` | `/api/auth/google/` | Google OAuth ID token verification & profile mapping |
| `GET` | `/api/analytics/overview/` | Financial overview metrics, credit score, & cash flow forecast summary |
| `GET` | `/api/analytics/score/` | Detailed credit score breakdown & SHAP feature drivers |
| `GET` | `/api/analytics/forecast/` | Time-series cash flow forecasting (30, 60, 90-day timeframes) |
| `GET` | `/api/analytics/transactions/` | Fetch transaction history, net cashflow, & account balances |
| `POST` | `/api/analytics/transactions/` | Post new transaction & trigger dynamic credit score recalculation |
| `GET` | `/api/analytics/officer/applications/` | Fetch all loan applications for Loan Officer review |
| `PATCH` | `/api/analytics/officer/applications/<id>/` | Update loan application status, approved amount, & notes |

---

## 📜 License
This project is created for demonstration and educational purposes.

## AI credit explanations and voice extraction

Set these backend environment variables before using the explanation/localization APIs:

```env
GEMINI_API_KEY=your-gemini-key
GEMINI_MODEL=gemini-3-flash-preview
SARVAM_API_KEY=your-sarvam-key
AI_REQUEST_TIMEOUT_SECONDS=15
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
GEMINI_EMBEDDING_DIMENSION=1536
RAG_MIN_SIMILARITY=0.35
```

The authenticated endpoints are:

- `POST/GET /api/applications/<id>/explanation/`
- `GET /api/applications/<id>/explanation/localized?lang=hi-IN|mr-IN`
- `GET /api/applications/<id>/explanation/audio?lang=hi-IN|mr-IN`
- `POST /api/voice/application/extract` with a browser-generated 16-bit mono WAV (OGG/WebM are also accepted)
- `POST /api/officer/policy-assistant` (loan-officer role only)
- `POST /api/officer/applications/<id>/policy-check` (loan-officer role only)

The score, decisions, AI memos, AI audit records, and audio cache are stored in Supabase PostgreSQL. The score and decision remain PostgreSQL-owned and are never changed by these endpoints. Raw audio is read in memory and is not persisted outside the generated audio cache. Sarvam currently documents `saaras:v4` for REST transcription (30 seconds), `mayura:v1` for text translation, and `bulbul:v4-flash` for TTS; the client uses a compatible `aayan_hi_conversational` speaker and keeps these model names in one module for upgrades.

### Officer RAG manual verification

1. Sign in with a loan-officer account and open `/loan-officer-dashboard`. Confirm the responsive navigation shows Pipeline, Policy Assistant, Policy Library, and AI Audit Log.
2. Select **Policy Assistant**, ask each suggested question, and expand a citation to verify the clause text and similarity score. Repeat from the pipeline button to verify the slide-over.
3. Open an application with **Review & Underwrite**, select **Policy Assistant**, and verify the context chip includes the company and application ID. Remove the context by closing the panel.
4. On the application overview, generate/regenerate the **AI credit memo**, switch English/Hindi/Marathi, and verify loading, errors, policy citations, and number-check status do not block the rest of the page.
5. Select **Run policy check** and verify matched clauses, clearly labeled suggested flags, and the officer-decision disclaimer.
6. Sign out and sign in as a business owner. Navigating to `/loan-officer-dashboard` must redirect to the owner dashboard; direct officer API calls must return `403`.-flash` for TTS; the client uses a compatible `aayan_hi_conversational` speaker and keeps these model names in one module for upgrades.

Because the existing Supabase host is a transaction pooler, Django sets `DISABLE_SERVER_SIDE_CURSORS=True`. Run migrations using a direct/session connection if the pooler rejects migration operations. Legacy document-store data was development-only and is intentionally not migrated. Frontend repository lint currently reports unrelated pre-existing errors.

### Policy RAG for loan officers

Install `pgvector` in the backend environment, run `python manage.py migrate`, and ingest the synthetic clause-based policy pack with `python manage.py ingest_policies`. Re-embed existing clauses after changing the embedding model with `python manage.py ingest_policies --reembed`. Supabase enables the `vector` extension (the migration uses `VectorExtension`) and stores 1536-dimensional Gemini embeddings with an HNSW cosine index. The ingestion command is idempotent by document version and clause ID; use `--no-embed` only for local schema fixtures.

Run `python manage.py rag_healthcheck` to verify the extension, row counts, non-null embeddings, configured Gemini models via ListModels, live embedding/generation, and six sample retrievals. RAG responses include a `reason` (`ok`, `kb_empty`, `no_relevant_policy`, `embedding_error`, `llm_error`, or `validation_failed`) and a friendly `message`; debug responses additionally include similarity scores.

Authenticated officer-only endpoints are `POST /api/officer/policy-assistant` and `POST /api/officer/applications/<id>/policy-check`. Retrieval applies the officer/owner audience filter in SQL, and policy answers are advisory only. Gemini and Sarvam key checks should be run without printing key values; the application loads matching `GEMINI_API_KEY` and `SARVAM_API_KEY` entries from `Fintech-backend/.env`.
