# Running the BEA Servers Locally

All commands below assume PowerShell from the repository root (`c:\Users\btwist\Documents\bea`).

---

## 0. Reproducible Full Stack via Docker Compose

Start the FastAPI backend (`http://127.0.0.1:8000`) and the Staff Review Portal (`http://127.0.0.1:3000`) in one command:

```powershell
docker compose up --build -d
```

Seed an `ADMIN` staff account inside the running `backend` container (first time only):

```powershell
docker compose exec backend python -m app.cli.seed_staff --username admin_local --password "<choose-strong-password>" --role ADMIN
```

Generate a fresh 6-digit TOTP code anytime:

```powershell
docker compose exec backend python -c "from app.db.session import SessionLocal; from sqlalchemy import select; from app.models.staff_user import StaffUser; from app.security.staff_crypto import compute_totp; db=SessionLocal(); u=db.scalar(select(StaffUser).where(StaffUser.username=='admin_local')); print(compute_totp(u.totp_secret)); db.close()"
```

Stop the stack (keeps persisted SQLite database in the `bea_backend_data` volume):

```powershell
docker compose down
```

---

## 1. FastAPI Backend (`http://0.0.0.0:8000`)

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head

$env:BEA_APP_ENV = "development"
$env:BEA_DEV_AUTH_ENABLED = "true"
$env:BEA_JWT_SECRET_KEY = "local-dev-jwt-secret-key-at-least-32-bytes!"
$env:BEA_LIVENESS_POLICY = "active_challenge"
$env:BEA_ROUTE_REJECTIONS_TO_MANUAL_REVIEW = "true"

.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Health check: `http://127.0.0.1:8000/health`  
API docs: `http://127.0.0.1:8000/docs`

---

## 2. Staff Review Portal (`http://127.0.0.1:3000`)

### First-time setup (seed an `ADMIN` staff account)
```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli.seed_staff --username admin_local --password "<choose-strong-password>" --role ADMIN
```

Generate a fresh 6-digit TOTP code anytime from `backend/`:
```powershell
.\.venv\Scripts\python.exe -c "from app.db.session import SessionLocal; from sqlalchemy import select; from app.models.staff_user import StaffUser; from app.security.staff_crypto import compute_totp; db=SessionLocal(); u=db.scalar(select(StaffUser).where(StaffUser.username=='admin_local')); print(compute_totp(u.totp_secret)); db.close()"
```

### Start the Staff Portal dev server
```powershell
cd staff_portal
npm install   # first time only
npm run dev
```
Open **`http://127.0.0.1:3000`** in Chrome.

---

## 3. Flutter Client

### Option A — Flutter Web (`http://127.0.0.1:3001`)
```powershell
flutter run -d web-server --web-hostname=127.0.0.1 --web-port=3001 --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

### Option B — Physical Android/iOS Phone on LAN
Find your PC's Wi-Fi IPv4 address (`ipconfig`), then run:
```powershell
flutter run --dart-define=API_BASE_URL=http://<YOUR_PC_LAN_IP>:8000
```

---

## 4. Quick Verification Commands

```powershell
# AI tests
.\ai\.venv\Scripts\python.exe -m pytest ai/tests -q

# Backend tests
cd backend
.\.venv\Scripts\python.exe -m pytest tests -q

# Staff Portal production build
cd staff_portal
npm run build
```
