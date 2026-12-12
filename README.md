# 🌍 AI Travel Planner (Python + Multi-Agent AI)

An interactive, AI-powered travel planning application built in pure Python with **Streamlit**, **Pydantic**, **Google Gemini**, **Leaflet/OpenTopoMap**, and **SQLite**.

## Features

- **6-Tab Guided Workflow:**
  1. **Trip Preferences:** Validated form (travel group/friends/solo/family, mum & child mode with kids' ages, pet-friendly mode, reduced-mobility accessibility toggle, custom trip ideas, budget, dates & flexibility) with automatic local persistence.
  2. **Destinations (Agent 1):** Recommends 3 tailored destinations with itemized cost estimates and budget comparisons.
  3. **Activities & Budget (Agent 2):** Proposes location-specific activities (free to paid) + option to add your own custom activity ideas, paired with a live interactive Budget Meter.
  4. **Itinerary, Maps & Guide (Agent 3 & Agent 5):**
     - Day-by-day schedule aware of exact calendar days of the week and museum closing days.
     - Iterative itinerary editing in plain English.
     - Interactive destination map + **topographic hiking trail maps** (OpenTopoMap + Waymarked Trails overlay) with **OpenStreetMap land-snapping** and **Komoot-ready `.gpx` downloads**.
     - Priority **Packing Checklist** (Essential / Very Useful / Optional — including kids & pet essentials) + **Local Culture Guide** (curiosities, typical food, authentic souvenirs, etiquette).
     - **Printable HTML guide** (`Ctrl + P` / Save as PDF) and Markdown export.
  5. **Live Research & Museum Hours (Agent 4):** Real-time Python tools for historical trip-date weather (**Open-Meteo**) and live currency conversion (**Frankfurter**), plus museum opening-day checks with graceful fallback.
  6. **Accessibility, Health & Safety (Agent 6):** Reduced-mobility & wheelchair guide, nearby hospitals pinned on OpenStreetMap, recommended health insurance (TEAM/EHIC & private coverage), veterinary/pediatric tips, and geopolitical safety overview with official advisory links.
- **Resilient AI Client:** Shared Gemini client with automatic **Model Fallback Chain** to handle temporary `503`/`429` spikes.
- **Saved Trips Library:** Local **SQLite** database to save, reload, and manage completed trips.

## Project Structure

```text
├── app.py                          # Main Streamlit 5-tab UI
├── requirements.txt                # Python dependencies
├── .env.example                    # Template for GEMINI_API_KEY
├── .gitignore                      # Keeps .env, .venv, and local data private
└── src/
    ├── models.py                   # Pydantic data blueprints & validation
    ├── storage.py                  # Auto-save last form preferences (JSON)
    ├── database.py                 # Local SQLite Saved Trips Library
    ├── maps.py                     # Leaflet topo trail maps & GPX 1.1 export
    ├── tools/
    │   └── travel_tools.py         # Live Weather & Currency API tools
    └── agents/
        ├── llm_client.py           # Shared Gemini client + auto-retry
        ├── destination_agent.py    # Agent 1: Destination Discovery
        ├── activity_agent.py       # Agent 2: Local Activities & Budget
        ├── itinerary_agent.py      # Agent 3: Itinerary, Maps & Refinement
        ├── research_agent.py       # Agent 4: Live Tools & Museum Hours
        ├── guide_agent.py          # Agent 5: Packing List & Local Guide
        └── safety_agent.py         # Agent 6: Accessibility, Health & Safety
```

## Quick Start (Windows PowerShell)

1. **Create and activate a virtual environment & install packages:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. **Add your free Google Gemini API key:**
   - Copy `.env.example` to `.env`
   - Paste your key from [Google AI Studio](https://aistudio.google.com/apikey):
     ```text
     GEMINI_API_KEY=your_real_key_here
     ```
3. **Run the app:**
   ```powershell
   .\.venv\Scripts\streamlit.exe run app.py
   ```
