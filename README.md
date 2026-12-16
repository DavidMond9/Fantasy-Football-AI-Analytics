# Fantasy-Football-AI-Analytics
A fantasy football analytics platform that anyone can sign up for, connect their league to, and immediately start asking questions about their league's history.

## Local development

Use Node 22+ and Python 3.11+. Start both services from the repository root in separate terminals.

### API

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Check http://127.0.0.1:8000/docs for the health and league lookup endpoints.

### Web

```powershell
cd apps/web
npm ci
npm run dev
```

Open http://localhost:3000 and enter a numeric Sleeper league ID. To use another backend, set API_URL in apps/web/.env.local. Run npm run build to check production compilation.

## Scope

The preview reads public Sleeper league metadata and follows linked seasons. It does not save data or verify ownership. Chat questions are examples. Authentication, invitations, scoring analysis and AI answers are future work.

The optional Supabase migration defines leagues, memberships and per-season keeper rules. Row-level security starts with no client policies. Add membership policies before enabling client database access.
