# Wayfinder Field Guide: Software Development, Python & AI Agents from Scratch

*A compact, beginner-friendly handbook covering every concept, architecture pattern, and real-world engineering lesson we used to design, build, debug, and deploy **Wayfinder**—plus a practical guide to working with AI coding agents.*

---

## Chapter 1: How a Modern Web App Works

When you use an app in your browser, you are usually looking at several layers working together like a restaurant:

- **Frontend (User Interface / UI):** Everything the user sees and clicks—forms, tabs, maps, buttons, and typography. In Wayfinder, **Streamlit** (`app.py`) and custom CSS (`src/ui_theme.py`) handle the frontend in pure Python.
- **Backend (Server Logic):** The "kitchen" behind the scenes that validates inputs, protects secret API keys, talks to databases, and calls AI models.
- **Localhost (`http://localhost:8501`):** A private web address that exists *only on your own computer* while you are developing and testing.
- **Cloud Deployment:** Copying your app onto a remote server (like **Streamlit Community Cloud**) so anyone in the world can open it via a public HTTPS link (`https://...streamlit.app`).
- **MVP (Minimum Viable Product):** The smallest working version of an idea that delivers real value. Starting with an MVP lets you test, learn, and iterate instead of getting stuck trying to build everything on Day 1.
- **Separation of Concerns:** Organizing code into focused files by responsibility—data blueprints in `src/models.py`, database logic in `src/database.py`, maps in `src/maps.py`, AI agents in `src/agents/`, and UI in `app.py`. When one part changes, the rest stays clean.

---

## Chapter 2: Your Python Developer Environment

Before writing features, every developer sets up a clean workspace:

- **Terminal / Shell (PowerShell):** A text interface for running commands directly on your computer.
- **Working Directory (`cd`):** The folder your terminal is currently "standing" in. Commands starting with `.\` look inside the current folder—which is why running `cd <project-folder>` first matters.
- **Virtual Environment (`.venv`):** An isolated "bubble" containing a copy of Python and only the libraries *this* project needs, so different projects never conflict with each other.
- **`pip` & `requirements.txt`:** `pip` is Python's package installer. `requirements.txt` is the project's "shopping list" of dependencies (`streamlit`, `pydantic`, `google-genai`, `python-dotenv`) so anyone—or Streamlit Cloud—can recreate the exact same setup automatically.
- **Environment Variables & `.env`:** Secret configuration values (like `GEMINI_API_KEY`) stored outside your source code. On your laptop, `python-dotenv` loads them from `.env`; on Streamlit Cloud, `st.secrets` provides them securely.
- **`.gitignore`:** A list of files and folders Git must *never* track or upload—especially `.env` (secrets!), `.venv/` (huge installed libraries), `__pycache__/`, and local `data/`.
- **Git & GitHub (Version Control):**
  - **Git** runs locally on your computer and saves permanent snapshots (**commits**) of your code so you can always roll back mistakes.
  - **GitHub** is the cloud website that hosts a copy (**remote**, nicknamed `origin`) of your Git repository.
  - The everyday 4-command workflow:
    1. `git status` — see what changed
    2. `git add .` — stage files for your next snapshot
    3. `git commit -m "Describe what changed"` — save the snapshot locally
    4. `git push` — upload your commits to GitHub

---

## Chapter 3: Python Fundamentals You Used Today

- **Modules & Packages (`src/`, `__init__.py`):** Any `.py` file is a *module*. A folder containing `__init__.py` is a *package* that lets you write clean imports like `from src.models import TripPreferences`.
- **Classes & Type Hints:** A `class` is a blueprint for creating structured objects (like a `TripPreferences` or `HikingTrail`). Type hints (`city: str`, `distance_km: float`, `days: list[DayPlan]`) document what kind of data each field expects.
- **Pydantic (`BaseModel`, `Field`, `@model_validator`):** One of the most important libraries in modern Python & AI. Pydantic automatically checks that data matches your blueprint, enforces constraints (e.g., `ge=1` means "greater than or equal to 1"), and runs custom business rules (like checking that the return date is after the start date).
- **Computed Properties (`@property`):** Methods on a class that behave like read-only attributes—for example, `prefs.total_budget` automatically multiplies `budget_amount * num_travellers` when the user enters a per-person budget.
- **JSON & Serialization:** **JSON** (JavaScript Object Notation) is the universal text format for exchanging structured data between apps, APIs, and AI models. Converting a Python object into JSON is **serialization** (`model_dump_json()`); turning JSON back into a validated Python object is **deserialization** (`model_validate_json()`).
- **DRY ("Don't Repeat Yourself") & Refactoring:** Reorganizing duplicated code into one shared helper—like moving Gemini client setup into `src/agents/llm_client.py`. When we later added automatic retries and a Model Fallback Chain in that *one* file, all 5 structured agents instantly gained it.
- **Backwards-Compatible Schema Evolution:** When adding new fields to a data model (like `route_waypoints`, `accessibility_needs`, or `pet_travel`), giving them default values (`False`, `""`, `None`, or `default_factory=list`) ensures older saved trips in your database still open without crashing.

---

## Chapter 4: Memory, Persistence & Databases

- **RAM (`st.session_state`):** Temporary memory that lives only while the app is running. Streamlit re-runs `app.py` top-to-bottom on every click, so `st.session_state` remembers values between clicks—but gets wiped if you restart the server.
- **Disk Persistence (`src/storage.py`):** Saving data to a file on your hard drive (like `data/last_preferences.json`) so it survives restarts.
- **Module Caching:** Python caches imported helper files in memory for speed. That's why editing `app.py` hot-reloads immediately in Streamlit, while editing files inside `src/` or `.streamlit/config.toml` requires a quick server restart (`Ctrl + C` → rerun).
- **Database & SQLite (`src/database.py`):** **SQLite** is a real, file-based relational database built directly into Python (`sqlite3`). It stores structured tables (`saved_trips`) and supports **CRUD**—the four core database operations:
  - **C**reate (`INSERT INTO ...`)
  - **R**ead (`SELECT ... FROM ...`)
  - **U**pdate (`UPDATE ... SET ...`)
  - **D**elete (`DELETE FROM ... WHERE ...`)

---

## Chapter 5: APIs, HTTP & Production Reliability

- **API (Application Programming Interface):** A structured contract allowing two programs to talk over the internet. In Wayfinder, your Python code calls four different APIs: **Google Gemini** (AI reasoning), **Open-Meteo** (live & historical weather), **Frankfurter** (live currency exchange), and **OpenStreetMap Nominatim** (GPS geocoding).
- **API Key:** A private digital badge/password identifying your app to an API provider so it can authenticate requests and track usage quotas.
- **HTTP Status Codes (Reading Real Errors!):**
  - `200 OK` — Request succeeded.
  - `404 Not Found` — The requested resource or model name doesn't exist (e.g., when `gemini-2.5-flash` was retired and replaced by `gemini-3.5-flash-lite`).
  - `429 Too Many Requests / RESOURCE_EXHAUSTED` — You hit a rate limit or free-tier quota.
  - `503 Service Unavailable` — The remote server is temporarily overloaded (a traffic spike).
- **Automatic Retry with Backoff:** Waiting briefly and retrying automatically when a remote server returns a temporary `503` error.
- **Model Fallback Chain (`src/agents/llm_client.py`):** Automatically switching to the next healthy AI model (`gemini-3.5-flash-lite` → `gemini-3.5-flash` → `gemini-3.6-flash` → `gemini-3.1-flash-lite`) if the primary model is busy.
- **Graceful Degradation (Fallback):** When an optional feature fails (such as Google Search grounding hitting a `429` free-tier limit), falling back cleanly to a standard model with a transparent note to the user instead of crashing.
- **Concurrency (`ThreadPoolExecutor`) & HTTP Keep-Alive (`requests.Session`):** Running multiple slow network requests *in parallel* while reusing the same network connection. In `src/maps.py`, fixing a timing-out endpoint and parallelizing OpenStreetMap lookups sped up map grounding from **10.85s down to 0.67s** (16x faster!).

---

## Chapter 6: From LLMs to True AI Agents

Understanding the difference between a basic chatbot and a real **AI Agent** is the heart of modern AI engineering:

- **LLM (Large Language Model):** The underlying AI brain (like Gemini) trained to understand language, reason, and generate text or structured data.
- **Temperature & Non-Determinism:** A parameter (typically `0.0` to `1.0`) controlling creativity. Lower values (`0.3–0.4`) make answers more consistent and factual; higher values (`0.7`) encourage variety—which is why asking twice can return destinations in a slightly different order.
- **Prompt Engineering:** Designing clear, structured instructions that give the LLM role, context, constraints, and rules (like passing exact calendar days of the week so it avoids scheduling museums on Monday closures).
- **Structured Outputs (`response_schema`):** Forcing the LLM to return strict JSON matching a Pydantic schema instead of free-form paragraphs. This is what lets your app calculate live budgets, draw maps, render cards, and export `.gpx` files reliably.
- **Multi-Agent Architecture:** Instead of one giant prompt trying to do everything poorly, splitting work across focused specialists:
  1. **Agent 1 (`destination_agent.py`):** Destination Discovery & Cost Comparison
  2. **Agent 2 (`activity_agent.py`):** Local Activities & Budget Estimator
  3. **Agent 3 (`itinerary_agent.py`):** Day-by-Day Schedule, Refinement, Map Spots & Hiking Trails
  4. **Agent 4 (`research_agent.py`):** Live Tool Calling, Museum Hours & Custom Dining
  5. **Agent 5 (`guide_agent.py`):** Priority Packing Checklist & Local Culture Guide
  6. **Agent 6 (`safety_agent.py`):** Accessibility, Hospitals, Health Insurance, Pets & Geopolitical Safety
- **Human-in-the-Loop Workflow:** Designing pauses where the *human* makes key choices (selecting the destination, toggling activities against the budget, typing itinerary edits) before the next agent runs.
- **Tool / Function Calling & The Agent Loop (`src/agents/research_agent.py`):** What turns an LLM into a true **Agent**:
  ```text
  1. User asks a question
  2. LLM decides WHICH Python tool(s) to call and WITH WHAT arguments
  3. Your Python code executes the real tool (e.g. live weather / currency API)
  4. Real JSON result is sent back to the LLM
  5. LLM reads the real data and writes a grounded answer (repeating up to N steps)
  ```
- **Grounding (Never Trust LLM Memorization for Exact Facts):** LLMs are great at reasoning and writing, but terrible at memorizing exact 4-decimal GPS coordinates (which is why island pins initially landed in the ocean!). **Grounding** means verifying AI outputs against a real source of truth—like snapping every pin and hospital onto **OpenStreetMap**.

---

## Chapter 7: Working Effectively with AI Coding Agents

A **Coding Agent** (like the assistant you worked with today) is itself an AI Agent—an LLM equipped with **tools** to read your files, edit code, run terminal commands, inspect screenshots, and verify its own work.

### What Makes a Coding Agent Different from a Chat Window
- **Context Window:** The agent's working memory—everything in the conversation plus the files it has read. Keeping projects cleanly modular (`src/models.py`, `src/maps.py`, etc.) helps coding agents read only the exact files they need.
- **Verification Loop:** Good coding agents don't just guess code—they write code, run Python checks or tests in the terminal, read real error tracebacks, and fix bugs before handing it back to you.

### 6 Habits That Make You Great at Building with Coding Agents
1. **Start with a roadmap & MVP:** Align on architecture and Scope V1 before generating hundreds of lines of code.
2. **Build in small, testable slices:** Add one feature at a time, run it in your browser, and verify it works before stacking the next feature on top.
3. **Give concrete feedback & screenshots:** Exact error screenshots, real observations (*"pins are in the sea"*, *"building the itinerary feels slow"*, *"I want a less AI-made aesthetic"*) give the agent everything it needs to diagnose root causes.
4. **Understand the boundaries:** You don't have to memorize every library syntax on Day 1, *but* understanding concepts (RAM vs. disk, `.env` security, Pydantic schemas, Git commits, why an API returns `429` or `503`) lets you steer the agent like a real software architect.
5. **Commit working milestones to Git:** Always save a clean Git commit whenever a phase works—it's your safety net.
6. **Protect your secrets:** Never paste API keys or passwords into source code or public repositories; keep them in `.env` (local) and platform Secrets (cloud).

---

## Chapter 8: Quick-Reference Glossary (A–Z)

| Term | Plain-English Meaning |
| :--- | :--- |
| **AI Agent** | An LLM equipped with a goal, a loop, and external **tools** it can decide to call. |
| **API / REST API** | A structured way for two programs to exchange data over HTTP. |
| **API Key** | A secret token identifying your app to an external service. |
| **Backwards Compatibility** | Updating code/schemas so older saved data still works without breaking. |
| **Commit** | A permanent saved snapshot of your project in Git. |
| **CRUD** | Create, Read, Update, Delete—the four basic database operations. |
| **DRY** | *Don't Repeat Yourself*—extracting shared logic into one reusable function/module. |
| **`.env`** | Local private file storing secret environment variables (ignored by Git). |
| **Frontend / Backend** | Frontend = user interface in the browser; Backend = server logic, AI, and database. |
| **Geocoding** | Converting a place name (*"Pico de la Zarza"*) into exact GPS coordinates (`lat`, `lon`). |
| **GPX** | Standard GPS Exchange XML file format used by hiking apps like Komoot and AllTrails. |
| **Grounding** | Anchoring AI answers in real external data (maps, live APIs, web search) instead of guessing. |
| **JSON** | Lightweight text format (`{"key": "value"}`) for structured data. |
| **LLM** | Large Language Model—the AI engine behind text and structured reasoning. |
| **MVP** | Minimum Viable Product—the simplest working version that delivers real value. |
| **Pydantic** | Python library for defining and validating structured data blueprints. |
| **Rate Limit (`429`)** | A cap on how many API requests you can send per minute or per day. |
| **Refactoring** | Reorganizing existing code to be cleaner without changing what it does. |
| **Session State** | Short-term RAM memory inside a web app for one user's current session. |
| **SQLite** | Lightweight, file-based SQL database built right into Python. |
| **Structured Output** | Forcing an LLM to reply in strict JSON matching a predefined schema. |
| **Tool / Function Calling** | Letting an LLM invoke real Python functions to fetch live data or perform actions. |
| **Virtual Environment (`.venv`)** | Isolated Python installation keeping one project's packages separate from others. |

---

## Where to Go Next on Your Learning Journey

1. **Read Your Own Code:** Open [src/models.py](src/models.py) and [src/agents/research_agent.py](src/agents/research_agent.py)—now that you know every concept in this guide, you'll be amazed how much of the Python you can read directly!
2. **Try a Small Edit Yourself:** Add a new currency (like `CHF`) or a new country palette in `src/ui_theme.py`, test it locally, and push it with `git add` → `git commit` → `git push`.
3. **Learn Automated Testing (`pytest`):** Writing small Python tests that automatically verify your models and functions is the single biggest leap from beginner to confident developer.
4. **Explore Agent Frameworks:** Once you're comfortable with raw tool-calling loops like `research_agent.py`, explore Python agent libraries such as **PydanticAI** or **LangGraph**—you'll immediately recognize every building block underneath them!
