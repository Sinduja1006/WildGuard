# WildGuard v2 (React + FastAPI)

Needs Python 3.12 and Node.js 20 or newer.

Window 1 (backend):

    cd backend
    py -3.12 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python -m uvicorn main:app

Window 2 (frontend):

    cd frontend
    npm.cmd install
    npm.cmd run dev

Optional: put your own wildlife photo at frontend/public/hero.jpg.
Database: SQLite by default; set DATABASE_URL=postgresql+psycopg://user:password@host/db for PostgreSQL (untested).
Not built yet: health observations, alerts, rover, analytics, login, migrations, pgvector, Docker.
Local use only: there is no authentication. MegaDescriptor is CC BY-NC 4.0 (non-commercial).
