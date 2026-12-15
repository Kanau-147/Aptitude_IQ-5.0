# AptitudeIQ — Cross-Platform Setup, VS Code & Everywhere Access Guide

**AptitudeIQ** is an AI-powered Quantitative Aptitude, Logical Reasoning, Verbal Ability, and Class 9–12 Mathematics tutor with adaptive practice, timed mock exams, progress analytics, and curated study notes.

You can use AptitudeIQ in **three ways** depending on your device:
1. **Any Device (Phone, Tablet, Laptop) via Browser** — Open the published web app link anytime with zero installation.
2. **VS Code + Python Edition (Windows, macOS, Linux)** — Full offline SQLite + RAG + SymPy + Multi-LLM Desktop & Local Wi-Fi Web UI / Streamlit Studio.
3. **VS Code + Full-Stack Node.js Web App (Windows, macOS, Linux)** — Run the responsive mobile-and-desktop web interface locally.

---

## 1. Free Public Hosting ($0/Month — No Credit Card Required)

If you want a permanent public link that **anyone** can open for free on mobile, tablet, or desktop without paying for Google Cloud billing:

### Option A: Render.com Free Web Service (Full Mobile + Desktop Chat Web App)
1. Upload this repository to a free **GitHub** account.
2. Go to **[dashboard.render.com](https://dashboard.render.com)** (free, no credit card needed) → click **New → Blueprint** and select your GitHub repository. (`render.yaml` is already included and auto-configures Node 22, `npm run build`, and `node server.ts` on the Free plan!)
3. When asked for `GEMINI_API_KEY`, paste a free key from **[aistudio.google.com/apikey](https://aistudio.google.com/apikey)** and click **Deploy**.
4. Share the generated `https://<your-app>.onrender.com` link with anyone.

### Option B: Streamlit Community Cloud (Free Forever — Python Edition)
1. Upload the repository to **GitHub**.
2. Go to **[share.streamlit.io](https://share.streamlit.io)** (free, no credit card needed) → **Create app**.
3. Set **Main file path** to `rag_aptitude_solver/app.py`.
4. Open **Advanced settings → Secrets** and paste at least one free AI key:
   ```toml
   GROQ_API_KEY = "your_free_groq_key"
   # Optional free backups:
   GEMINI_API_KEY = "your_free_gemini_key"
   OPENROUTER_API_KEY = "your_free_openrouter_key"
   ```
5. Click **Deploy** and share the `https://<your-app>.streamlit.app` URL.

### Option C: Free Instant Link Straight from Your PC (Zero Cloud Setup)
Run `.\run_web.ps1` locally and run `npx cloudflared tunnel --url http://localhost:8000` in a second terminal to get a temporary free HTTPS URL anyone can open right away.

---

## 2. Open & Run in VS Code (Recommended for Developers)

### Prerequisites
- **[Visual Studio Code](https://code.visualstudio.com/)**
- **Python 3.11+** (with **Add Python to PATH** checked on Windows) — for the Python Web UI & Streamlit app
- **Node.js 22+** — optional, only if you want to run the Node.js + Vite cloud web portal locally
- **VS Code Extensions (Recommended):**
  - `ms-python.python` (Python by Microsoft)
  - `ms-python.vscode-pylance` (Pylance)

### Opening the Project in VS Code
1. Open VS Code → **File → Open Folder...** → select the root project folder (or `rag_aptitude_solver/` for the Python-only download).
2. Open the integrated terminal inside VS Code (**Terminal → New Terminal**, or press `` Ctrl + ` `` on Windows/Linux, `` Cmd + ` `` on macOS).
3. After creating `.venv` (below), select the virtual environment in VS Code:
   - Press **`Ctrl + Shift + P`** (Windows/Linux) or **`Cmd + Shift + P`** (macOS).
   - Type **`Python: Select Interpreter`** and pick `.venv\Scripts\python.exe` (Windows) or `.venv/bin/python` (macOS/Linux).

---

## 3. Running the Python Edition Across Platforms

All Python source files live inside `rag_aptitude_solver/`.

### A. Windows (PowerShell / VS Code Terminal)

**Quick One-Command Launch (Creates `.venv`, installs dependencies, sets up SQLite, and starts):**
```powershell
cd rag_aptitude_solver

# Option 1: ChatGPT/Gemini-style Web UI (also prints a Wi-Fi link for your phone)
.\run_web.ps1

# Option 2: Full Streamlit Analytics & Teacher Dashboard
.\run.ps1
```

**Manual Setup (Step-by-Step):**
```powershell
cd rag_aptitude_solver
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
copy .env.example .env
```
Edit `.env` to add at least one free AI key (`GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `CEREBRAS_API_KEY`, or `MISTRAL_API_KEY`), plus `PINECONE_API_KEY` / `PINECONE_HOST` if using Pinecone vector search.

Then start either UI:
```powershell
python scripts\migrate_db.py
python web_app.py --host 0.0.0.0 --port 8000     # Web UI (PC + Phone on Wi-Fi)
# OR:
streamlit run app.py --server.port 8501           # Streamlit Studio
```

### B. macOS & Linux (Terminal / VS Code Terminal)

```bash
cd rag_aptitude_solver
python3 -m venv .venv
source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
cp .env.example .env
```
Add your API keys in `.env`, initialize SQLite, and launch:
```bash
python3 scripts/migrate_db.py

# Option 1: Standalone Web UI (accessible on computer + phone over Wi-Fi)
python3 web_app.py --host 0.0.0.0 --port 8000

# Option 2: Streamlit Studio
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

### C. Opening the Local Python App from Mobile / Tablet on the Same Wi-Fi
When you run `.\run_web.ps1` or `python web_app.py --host 0.0.0.0 --port 8000`:
1. The terminal prints both `http://127.0.0.1:8000` and your local Wi-Fi address, e.g. `http://192.168.1.25:8000`.
2. Ensure your phone and PC are on the **same Wi-Fi network** (and allow Python through Windows Firewall if prompted).
3. Open `http://<your-pc-ip>:8000` in your phone's browser.
4. Click **Log in / Sign up → Sign up** once to create your local email account on that server.

---

## 4. Running the Node.js + React Full-Stack Web App Locally (Optional)

If you want to run the hosted Node.js + Vite + Gemini web app (`server.ts` + `src/`) locally inside VS Code on Windows, macOS, or Linux:

```bash
npm install
cp .env.example .env          # On Windows PowerShell: copy .env.example .env
# Add GEMINI_API_KEY=your_key inside .env
npm run dev                   # Runs Express + Vite on http://localhost:3000
```

For a production build:
```bash
npm run build
npm start                     # Serves dist/ + /api/* on port 3000 (Node 22+)
```

---

## 5. Email Login Note (Important for First-Time Users)

- AptitudeIQ runs its own private user database (SQLite), **not** automatic Gmail/Google sign-in.
- Your first time on a new server or computer, click **Sign up**, enter your name, email, password (8+ characters), and a 4–6 digit recovery PIN, accept the Terms, and submit.
- Afterwards, use **Log in** with that email and password (or **Reset PIN** if you forget your password).

---

## 6. Verification & Automated Tests

**Python Suite (15 modules, 80 tests):**
```bash
cd rag_aptitude_solver
PYTHONPATH=. python3 -m unittest discover -s tests -t . -v
```
*(Note: On Linux/macOS without `sympy` installed globally, install `requirements.txt` inside `.venv` to run the symbolic math test as well.)*

**Web App Typecheck & Build:**
```bash
npm run lint
npm run build
```
