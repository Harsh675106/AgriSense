# Start AgriSense

AgriSense runs as two programs: a **backend** (port 8000) and a **website** (port 5173). You start each one in its own PowerShell window.

> **macOS/Linux:** use `.venv/bin/python` wherever this guide says `.venv\Scripts\python.exe`, and `cp` instead of `Copy-Item`.

---

## Quick start (already set up)

Open PowerShell in the AgriSense folder (on this PC: `C:\Projects\AgriSense`).

**Window 1, backend:**
```powershell
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload --reload-dir app
```

**Window 2, website:**
```powershell
cd frontend
npm run dev
```

Then open **http://localhost:5173**.

To stop, press **Ctrl+C** in both windows.

Never set up on this computer? Do [First-time setup](#first-time-setup) first.

---

## First-time setup

You need:
- **Python** 3.11 to 3.14, 64-bit. Check with `python --version`.
- **Node.js** 20.19+ or 22.12+. Check with `node --version`.
- An internet connection.

### 1. Get the code

Skip this if you already have the folder.
```powershell
git clone https://github.com/Harsh675106/AgriSense.git
cd AgriSense
```

### 2. Install the backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Add the backend settings

If `backend\.env` already exists, skip the first line: copying would overwrite your settings.
```powershell
Copy-Item .env.example .env
notepad .env
```

Fill in these values, then save:

| Setting | What it's for |
|---|---|
| `JWT_SECRET` | Any long random text. Used to sign logins. |
| `GEE_PROJECT_ID` | Your Google Earth Engine project. Needed for crop and moisture analysis. |
| `OPENAI_API_KEY` | Needed to **save a field**: the AI checks that the drawn area is farmland. |
| `BHOONIDHI_USER_ID` / `BHOONIDHI_PASSWORD` | Optional extra satellite check. You can leave them empty. |

Leave everything else as it is. Never share or upload `.env`: it holds your passwords and keys.

### 4. Sign in to Google Earth Engine

Still in the `backend` folder:
```powershell
.venv\Scripts\earthengine.exe authenticate --force
```

A browser opens. Sign in with the Google account that **has access to your `GEE_PROJECT_ID` project**. You only do this once per computer.

**On a server, use a service account instead.** A personal sign-in is tied to one computer and one Google account, so it won't work after deployment. Instead:
1. In Google Cloud Console, open your `GEE_PROJECT_ID` project and go to **IAM & Admin → Service accounts → Create service account**.
2. Give the service account two roles: **Earth Engine Resource Viewer** and **Service Usage Consumer**.
3. Open the service account, go to **Keys → Add key → Create new key → JSON**, and download the file.
4. Point the backend at the key, in one of two ways:
   - Save it as `backend\secrets\gee-service-account.json` (git-ignored) and set `GEE_SERVICE_ACCOUNT_KEY_FILE="secrets/gee-service-account.json"` in `backend\.env`.
   - Or paste the whole JSON as one line into the host's `GEE_SERVICE_ACCOUNT_KEY_JSON` environment variable.

On Cloud Run or Compute Engine you can skip the key: attach the service account to the server and leave both settings unset.
The backend status report shows which credentials it used (`Credentials: service account ...`).

### 5. Install the website

```powershell
cd ..\frontend
npm install
Copy-Item .env.example .env
```
(The last line creates `frontend\.env`. It only holds the backend address, so overwriting it is harmless.)

Setup is done. Now use the [Quick start](#quick-start-already-set-up).

---

## Is it working?

1. **Backend window:** after 10 to 30 seconds it prints a status report ending in `Application startup complete.`
   - `GOOGLE EARTH ENGINE ... Status: READY` means analysis will work.
   - `NOT READY` means you can still log in, draw fields and see weather, but analysis fails. See [Earth Engine errors](#earth-engine-errors).
   - Bhoonidhi `NOT READY` is fine; it's optional.
2. **http://localhost:8000** shows `"status":"healthy"`.
3. **Website window** shows `Local: http://localhost:5173/`.

---

## Using the app

1. Open http://localhost:5173, click **Get started** and create an account. Then sign in.
2. Go to **Field Analysis** and find your field: search a village, use GPS, or zoom the map.
3. Draw the field: click the polygon tool (top right of the map), click each corner, then click the first corner again.
4. Click **Confirm Field**. AgriSense checks the field is in Punjab, the AI checks it is farmland (10 to 20 seconds), then the field is saved.
   Fields outside Punjab are refused with "AgriSense currently supports fields in Punjab, India".
5. **Crop & Growth Stage** starts by itself and usually takes 20 to 60 seconds. It shows the crop with its basis
   (district statistics, satellite signs, or "confirmed by you"), the growth stage and the crop cycle.
   **Confirm the crop and sowing date** on this page: stage and irrigation then use your values instead of estimates.
6. Click **Next** for **Water & Irrigation**: water stress compared with the field's own past years, and FAO-56
   irrigation advice. Enter your **irrigation method** and **last irrigation date** there to get the date and amount of the next irrigation.
7. **Field History** lists your saved fields. **Weather** shows a 10-day forecast for the selected field.

**Tips for testing:**
- Use an email like `name@agrisense-demo.com`. Emails ending in `.test` are rejected.
- Passwords need at least 6 characters.
- A known farmland area (about 3.8 ha, between Sangrur and Barnala) has these corners (longitude, latitude):
  `75.650, 30.2450` · `75.652, 30.2450` · `75.652, 30.2468` · `75.650, 30.2468`

---

## Something wrong?

Find the message you see, then follow the fix.

### Backend won't start

- **`error while attempting to bind on address ... 8000`**
  Another backend is already running. Close that window, or run:
  `Stop-Process -Id (Get-NetTCPConnection -LocalPort 8000 -State Listen).OwningProcess`
- **`No module named uvicorn`** (or `fastapi`, `ee`, ...)
  Packages aren't installed. Redo [step 2](#2-install-the-backend).
- **`Could not import module "app.main"`**
  You're in the wrong folder. Run `cd backend` first.
- **`.venv\Scripts\python.exe is not recognized`**
  The `.venv` folder is missing or was copied from another computer. Delete `backend\.venv` and redo [step 2](#2-install-the-backend).
- **`running scripts is disabled on this system`**
  Don't activate the venv. Use the `.venv\Scripts\python.exe ...` command exactly as shown.
- **`pip install` fails**
  Use 64-bit Python 3.11 to 3.14, run `.venv\Scripts\python.exe -m pip install --upgrade pip`, then try again.
- **The backend uses a lot of CPU**
  You left out `--reload-dir app`. Restart with the full command.

### Earth Engine errors

They appear in the backend window, or on the crop page as "GEE authentication failed".

- **`Caller does not have required permission to use project ...`**
  You're signed in with the wrong Google account. Sign in again with the right one:
  `.venv\Scripts\earthengine.exe authenticate --force`
  Or ask the project owner to give your account the **Service Usage Consumer** role in Google Cloud.
  If the status report says `Credentials: service account ...`, give that service account the
  **Service Usage Consumer** and **Earth Engine Resource Viewer** roles in the project instead.
- **`Please authorize access to your Earth Engine account`**
  You haven't signed in on this computer yet. Do [step 4](#4-sign-in-to-google-earth-engine).
- **`not registered to use Earth Engine`**
  Register the project at https://code.earthengine.google.com/register (free for noncommercial use).
- **`GEE_PROJECT_ID missing in environment`**
  `backend\.env` is missing or has no project ID. Do [step 3](#3-add-the-backend-settings).
- **The browser sign-in never finishes**
  Run `.venv\Scripts\earthengine.exe authenticate --force --auth_mode=notebook` and paste the code the browser shows.
- **`CERTIFICATE_VERIFY_FAILED` (macOS only)**
  Run "Install Certificates.command" from your Python folder in Applications.

After fixing any of these, restart the backend.

### Can't save a field

- **"AI Field Verification service is currently unavailable"**
  `OPENAI_API_KEY` is empty. Add it to `backend\.env`, then restart the backend.
- **"AI validation service encountered an unexpected error"**
  The OpenAI key is wrong, or the account is out of credit. The backend window shows error `401` or `429`.
- **"AI field validation timed out"**
  The internet is slow. Try again.
- **"Selected Region Is Not a Field"**
  The AI saw buildings, roads or water. Draw over farmland.
- **"Boundary is self-intersecting"**
  The lines cross. Click **Redraw** and click the corners in order around the field.
- **"Field is too small / too large"**
  Fields must be between 100 m² and 1000 hectares.
- **Village shows "—"**
  The address lookup was slow. It's looked up again when you save, so you can continue.
- **The button says "Field Confirmed ✓" and is greyed out**
  This field is already saved. Click **Next** to analyse it, or **Redraw** to draw a new one.

### Analysis problems

- **"Fewer than 3 clear images; crop cycles cannot be determined"**
  Not enough cloud-free Sentinel-2 images in the last 8 months (common in the monsoon). This isn't a bug. Try again later.
- **Crop says "District statistics only. Please confirm"**
  The crop is young, and young Rabi (or Kharif) crops look alike from space, so the crop comes from the district's official crop shares.
  Confirm the crop and sowing date on the Crop page.
- **"No crop on the field at present"**
  The field was harvested or is fallow. Water stress and irrigation are not applicable until a new crop grows (or you confirm a newly sown crop).
- **Irrigation shows only "Estimated crop water use"**
  Enter your last irrigation date (and confirm the crop and sowing date). Without them the current soil water is unknown, so no irrigation date is given.
- **It seems stuck**
  A run usually takes 20 to 60 seconds, longer when Earth Engine is busy. Watch the backend window and don't refresh the page.

### Website problems

- **"Failed to fetch"**
  The backend isn't running. Start it and check that http://localhost:8000 opens.
- **Vite says `Port 5173 is in use`, then nothing loads (CORS error)**
  The backend only accepts port 5173. Close the old `npm run dev` window, then start the website again.
- **http://127.0.0.1:5173 doesn't open**
  Use http://localhost:5173 instead.
- **`npm.ps1 cannot be loaded`**
  Use `npm.cmd` instead: `npm.cmd install` and `npm.cmd run dev`.
- **`Cannot find module` or `vite is not recognized`**
  Run `npm install` in the `frontend` folder.
- **The map is grey**
  Check your internet connection, or click **Switch to Map**.
- **You're sent back to the login page**
  Your login expired (after 7 days). Sign in again.

### Account messages

- **"A user with this email address already exists."** Sign in instead, or use another email.
- **"not a valid email address ... special-use or reserved name"** Don't use `.test` emails.
- **"Incorrect email or password."** There's no password reset; create a new account if needed.

---

## Extras

**Database.** On this PC the data is in a cloud PostgreSQL database (Neon), set by `DATABASE_URL` in `backend\.env`;
the website and the deployed app share it. `backend\agrisense.db` is only the old SQLite backup.

**Run the backend tests** (no internet needed):
```powershell
cd backend
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest tests
```

**Reinstall everything** (broken packages, or a folder copied from another PC):
```powershell
cd backend
Remove-Item -Recurse -Force .venv
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..\frontend
Remove-Item -Recurse -Force node_modules
npm install
```

**Use PostgreSQL instead of SQLite (optional).** Start Docker Desktop and run `docker compose up -d` in the project folder. Then set this in `backend\.env`:
`DATABASE_URL="postgresql://postgres:postgres@localhost:5432/agrisense"`

**Editor shows "unresolved import" (Pyrefly).** Make sure `backend\.venv` exists, then restart your editor's language server.
