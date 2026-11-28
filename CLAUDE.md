# Project: JobPilot (AI Job-Hunting Agent)
## Stack & Constraints
- Backend: Python 3 + FastAPI + SQLAlchemy (SQLite `jobpilot_ruth.db`)
- Frontend: Lightweight HTML + Tailwind CSS (CDN) + HTMX (dark, minimalist terminal aesthetic)
- Target Hardware: Low-RAM Linux environment (avoid heavy Docker/Node builds; keep everything pure Python + lightweight HTML)
- Active Profile: `ruth_profile.json` (Ruth Michelle, Sociology graduate, Nairobi, Kenya)

## Strict Rules
1. Never invent experience, degrees, or skills not listed in `ruth_profile.json`.
2. Support Kenyan job workflows: direct HR email applications, web forms, and single merged PDF packets (CV + Cover Letter + ID + Degree).
3. Always include a human-in-the-loop approval queue before sending any external email or submitting a form.
