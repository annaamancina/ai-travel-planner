# Wayfinder — AI Travel Planner (Python + Multi-Agent AI)

An editorial, AI-powered travel planning application built in pure Python with **Streamlit**, **Pydantic**, **Google Gemini**, **Leaflet/OpenTopoMap**, and **SQLite**.

## Features

- **Editorial UI & Dynamic Country Themes:** Clean **Fraunces + Plus Jakarta Sans** typography that automatically adapts its accent palette and translucent masthead flag backdrop to the chosen destination's country.
- **6-Tab Guided Workflow:**
  1. **Preferences:** Validated form (travel group/friends/solo/family, mum & child mode with kids' ages, pet-friendly mode, reduced-mobility accessibility toggle, custom trip ideas, budget, dates & flexibility) with automatic local persistence.
  2. **Destinations (Agent 1):** Recommends 3 tailored destinations with itemized cost estimates and budget comparisons.
  3. **Activities & Budget (Agent 2):** Proposes location-specific activities (free to paid) + option to add your own custom activity ideas, paired with a live interactive Budget Meter.
  4. **Itinerary (Agent 3 & Agent 5):** Organized into 4 sub-tabs (**Schedule & Edit**, **Map & Hiking Trails**, **Packing List**, **Local Guide**) with exact calendar days & museum closing-day awareness, plain-English itinerary refinement, fast parallel OpenStreetMap land-snapping, **topographic hiking trail maps** with **Komoot-ready `.gpx` downloads**, and **Printable HTML (`Ctrl + P`)** / Markdown export.
  5. **Dining & Research (Agent 4):** Split into **Where to Eat** (custom per-person meal budget & free-text restaurant style, filterable by price & typology) and **Weather, Currency & Museum Hours** (Open-Meteo historical trip-date weather, Frankfurter live exchange rates, and museum opening-day checks).
  6. **Accessibility & Safety (Agent 6):** Reduced-mobility & wheelchair guide, nearby hospitals pinned on OpenStreetMap, recommended health insurance (TEAM/EHIC & private coverage), dedicated **Pet Travel & Veterinary Guide** (rules, dog-friendly spots, 24h vets on OSM), and geopolitical safety overview with official advisory links.
- **Resilient AI Client:** Shared Gemini client with automatic **Model Fallback Chain** to handle temporary `503`/`429` spikes.
- **Saved Trips Library:** Local **SQLite** database to save, reload, and manage completed trips.

## Project Structure

```text
├── app.py                          # Main Streamlit 6-tab UI
├── .streamlit/config.toml          # Warm editorial Streamlit theme
├── requirements.txt                # Python dependencies
├── .env.example                    # Template for GEMINI_API_KEY
├── .gitignore                      # Keeps .env, .venv, and local data private
└── src/
    ├── models.py                   # Pydantic data blueprints & validation
    ├── ui_theme.py                 # Editorial CSS & dynamic country flag themes
    ├── storage.py                  # Auto-save last form preferences (JSON)
    ├── database.py                 # Local SQLite Saved Trips Library
    ├── maps.py                     # Parallel OSM geocoding, topo trail maps & GPX 1.1
    ├── tools/
    │   └── travel_tools.py         # Live Weather & Currency API tools
    └── agents/
        ├── llm_client.py           # Shared Gemini client + Model Fallback Chain
        ├── destination_agent.py    # Agent 1: Destination Discovery
        ├── activity_agent.py       # Agent 2: Local Activities & Budget
        ├── itinerary_agent.py      # Agent 3: Itinerary, Maps & Refinement
        ├── research_agent.py       # Agent 4: Dining, Live Tools & Museum Hours
        ├── guide_agent.py          # Agent 5: Packing List & Local Guide
        └── safety_agent.py         # Agent 6: Accessibility, Health, Pets & Safety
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
