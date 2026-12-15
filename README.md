# KenMD Employee Self-Service Portal

Staff portal for KenMD, built with FastAPI, Jinja templates, Tailwind, and MySQL. The layout follows a typical employee self-service desk: dashboard, human resource, procurement, finance, and payroll downloads.

## Run locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./dev
```

Open http://127.0.0.1:8000

Demo sign-in:

- Employee: `joseph.gakumo@kenmd.local` / `KenMD@2026`
- Super user: `admin@kenmd.local` / `Admin@2026`

The super user creates staff accounts from Staff accounts. Employees only see their own self-service pages.

MySQL runs in Docker on port `3308`. Connection settings live in `.env`.
# KenMD
# KenMD
