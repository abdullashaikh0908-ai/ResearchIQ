# ResearchIQ — AI Research Paper Workspace

A full-stack research workspace with account registration and login, private per-user paper libraries, PDF text extraction, Gemini-powered analysis, research-gap discovery, paper Q&A, citation extraction, paper comparison and literature-review drafting.

## Stack
- Frontend: React 18, TypeScript, Vite, custom responsive CSS
- Backend: Python, FastAPI
- Database: MongoDB (local Community Server or Atlas; manage with Compass)
- Authentication: JWT bearer sessions and salted scrypt password hashing
- AI: Gemini API (server-side only)
- PDF extraction: PyMuPDF

## Requirements
- Node.js 20+
- Python 3.12 recommended
- MongoDB Community Server running locally, or a MongoDB Atlas URI
- Gemini API key from https://aistudio.google.com/apikey

## 1. Backend setup (Windows PowerShell)
Open a terminal in the `ResearchIQ` folder:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

If PowerShell blocks environment activation, run this for the current terminal only, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Open `backend/.env` and set your own values:

```env
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB=researchiq
GEMINI_API_KEY=PASTE_YOUR_GEMINI_KEY_HERE
GEMINI_MODEL=gemini-3.8-flash
JWT_SECRET=replace_this_with_a_long_random_secret
JWT_EXPIRE_MINUTES=10080
FRONTEND_ORIGIN=http://localhost:5173
MAX_UPLOAD_MB=20
```

Keep `.env` private. Never commit it or paste your Gemini key into frontend code. For deployment, generate a long random `JWT_SECRET` and use HTTPS.

Start the backend:

```powershell
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

## 2. Frontend setup
Open a second terminal in the project root:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open http://localhost:5173. Create your account, then upload a PDF.

## Existing installation / upgrade
If you already have the previous ResearchIQ running, stop both servers first. Extract this updated ZIP into a **new folder**. Copy the values from your old `backend/.env` into the new `backend/.env` (especially `GEMINI_API_KEY` and `MONGODB_URI`). Keep the same `MONGODB_DB=researchiq` to continue using your existing MongoDB database. Then install the updated backend dependencies and frontend dependencies using the commands above.

**Important data note:** the upgraded app adds an account boundary. Existing papers uploaded before this upgrade have no `owner_id`, so they will not appear in a newly signed-in user's library. They remain in MongoDB; do not delete the old database. New uploads are assigned to the account that uploads them. If you need to migrate old papers, back up the database first and assign ownership deliberately.

## Features
- Signup, login, logout and JWT-protected API routes
- User-specific paper lists, details, downloads, deletes and AI insight requests
- PDF upload (selectable-text PDFs, maximum 20 MB by default)
- Gemini analysis: summary, objectives, methods, findings, limitations, future work, keywords and research gaps
- Ask questions grounded in extracted paper text
- Citation extraction
- Compare 2–5 analysed papers
- Draft literature review from 1–8 analysed papers
- Responsive warm ivory, burnt-orange and charcoal editorial interface

## MongoDB Compass
Start MongoDB Community Server and connect Compass to `mongodb://localhost:27017`. The app uses database `researchiq`, with `users` and `papers` collections. Collections/indexes are initialized when the backend starts.

## Deployment notes
- Use MongoDB Atlas and set the connection string as `MONGODB_URI`.
- Deploy backend as a Render Web Service from `backend`, build command `pip install -r requirements.txt`, start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Deploy frontend on Vercel from `frontend`, build `npm run build`, output `dist`; set `VITE_API_URL` to the deployed backend URL.
- Set `FRONTEND_ORIGIN` to the deployed frontend origin.
- Local PDF storage is ephemeral on many hosts. Use a persistent disk or private object storage for production.
- Configure rate limits, email verification, password reset, account deletion, backups, malware scanning, upload quotas and monitoring before operating as a public multi-user service.

## Security and academic-use notes
Passwords are salted and hashed with scrypt; the API issues signed JWTs. All paper and insight routes enforce ownership. This is a portfolio project starter, not a security-audited service. Add rate limiting, email verification, password reset and stronger operational controls before public launch. Scanned/image-only PDFs need OCR. AI output can be inaccurate: verify every claim and citation against the original paper. Literature-review output is a draft, not a submission-ready document.
