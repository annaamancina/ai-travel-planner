from html import escape

import streamlit as st

from src.models import DestinationOption, TripPreferences

# Tasteful editorial palettes + ISO codes for real flag backdrops (flagcdn.com)
COUNTRY_THEMES: dict[str, dict[str, str]] = {
    "spain": {"iso": "es", "accent": "#9B2C2C", "hover": "#7B2222", "tint": "#FDF5EB"},
    "italy": {"iso": "it", "accent": "#1E6B45", "hover": "#165134", "tint": "#F4F9F5"},
    "portugal": {"iso": "pt", "accent": "#166534", "hover": "#114D28", "tint": "#F3F8F4"},
    "croatia": {"iso": "hr", "accent": "#1D4ED8", "hover": "#1E3A8A", "tint": "#F3F6FD"},
    "greece": {"iso": "gr", "accent": "#0369A1", "hover": "#075985", "tint": "#F0F8FC"},
    "france": {"iso": "fr", "accent": "#1E3A8A", "hover": "#172554", "tint": "#F4F6FB"},
    "japan": {"iso": "jp", "accent": "#9F1239", "hover": "#881337", "tint": "#FDF4F6"},
    "united kingdom": {"iso": "gb", "accent": "#1E3A8A", "hover": "#172554", "tint": "#F4F6FA"},
    "uk": {"iso": "gb", "accent": "#1E3A8A", "hover": "#172554", "tint": "#F4F6FA"},
    "germany": {"iso": "de", "accent": "#92400E", "hover": "#78350F", "tint": "#FCF8F2"},
    "austria": {"iso": "at", "accent": "#991B1B", "hover": "#7F1D1D", "tint": "#FDF4F4"},
    "switzerland": {"iso": "ch", "accent": "#B91C1C", "hover": "#991B1B", "tint": "#FDF4F4"},
    "netherlands": {"iso": "nl", "accent": "#C2410C", "hover": "#9A3412", "tint": "#FDF6F0"},
    "poland": {"iso": "pl", "accent": "#9F1239", "hover": "#881337", "tint": "#FDF4F6"},
    "ireland": {"iso": "ie", "accent": "#15803D", "hover": "#166534", "tint": "#F3FAF5"},
    "morocco": {"iso": "ma", "accent": "#991B1B", "hover": "#7F1D1D", "tint": "#FCF4F0"},
    "iceland": {"iso": "is", "accent": "#0369A1", "hover": "#075985", "tint": "#F2F8FC"},
    "norway": {"iso": "no", "accent": "#1E40AF", "hover": "#1E3A8A", "tint": "#F4F6FC"},
    "sweden": {"iso": "se", "accent": "#1D4ED8", "hover": "#1E40AF", "tint": "#F4F8FD"},
    "denmark": {"iso": "dk", "accent": "#991B1B", "hover": "#7F1D1D", "tint": "#FDF4F4"},
    "finland": {"iso": "fi", "accent": "#1D4ED8", "hover": "#1E40AF", "tint": "#F4F8FD"},
    "czech republic": {"iso": "cz", "accent": "#1E40AF", "hover": "#1E3A8A", "tint": "#F4F6FC"},
    "czechia": {"iso": "cz", "accent": "#1E40AF", "hover": "#1E3A8A", "tint": "#F4F6FC"},
    "hungary": {"iso": "hu", "accent": "#166534", "hover": "#14532D", "tint": "#F4F9F5"},
    "turkey": {"iso": "tr", "accent": "#B91C1C", "hover": "#991B1B", "tint": "#FDF4F4"},
    "türkiye": {"iso": "tr", "accent": "#B91C1C", "hover": "#991B1B", "tint": "#FDF4F4"},
    "cyprus": {"iso": "cy", "accent": "#B45309", "hover": "#92400E", "tint": "#FCF8F1"},
    "malta": {"iso": "mt", "accent": "#991B1B", "hover": "#7F1D1D", "tint": "#FDF5F5"},
    "slovenia": {"iso": "si", "accent": "#1D4ED8", "hover": "#1E40AF", "tint": "#F3F7FC"},
    "montenegro": {"iso": "me", "accent": "#991B1B", "hover": "#7F1D1D", "tint": "#FCF5F2"},
    "albania": {"iso": "al", "accent": "#991B1B", "hover": "#7F1D1D", "tint": "#FDF4F4"},
    "usa": {"iso": "us", "accent": "#1E3A8A", "hover": "#172554", "tint": "#F4F6FB"},
    "united states": {"iso": "us", "accent": "#1E3A8A", "hover": "#172554", "tint": "#F4F6FB"},
    "canada": {"iso": "ca", "accent": "#B91C1C", "hover": "#991B1B", "tint": "#FDF4F4"},
    "thailand": {"iso": "th", "accent": "#1E40AF", "hover": "#1E3A8A", "tint": "#F4F6FC"},
    "vietnam": {"iso": "vn", "accent": "#B91C1C", "hover": "#991B1B", "tint": "#FDF6F2"},
    "indonesia": {"iso": "id", "accent": "#991B1B", "hover": "#7F1D1D", "tint": "#FDF5F4"},
    "australia": {"iso": "au", "accent": "#1E3A8A", "hover": "#172554", "tint": "#F4F7FC"},
    "mexico": {"iso": "mx", "accent": "#166534", "hover": "#14532D", "tint": "#F4F9F5"},
    "brazil": {"iso": "br", "accent": "#15803D", "hover": "#166534", "tint": "#F4FAF5"},
    "scotland": {"iso": "gb-sct", "accent": "#0369A1", "hover": "#075985", "tint": "#F2F8FC"},
}

DEFAULT_THEME = {
    "iso": "",
    "accent": "#2F5D50",
    "hover": "#244A3F",
    "tint": "#FBF8F3",
}


def get_country_theme(dest: DestinationOption | None) -> dict[str, str]:
    """Return the editorial color palette & flag ISO code for the selected destination's country."""
    if dest is None or not dest.country:
        return DEFAULT_THEME
    key = dest.country.strip().lower()
    if key in COUNTRY_THEMES:
        return COUNTRY_THEMES[key]
    for name, theme in COUNTRY_THEMES.items():
        if name in key or key in name:
            return theme
    return DEFAULT_THEME


def inject_modern_theme(dest: DestinationOption | None = None) -> None:
    """Apply warm editorial styling dynamically tinted to the selected destination's country."""
    theme = get_country_theme(dest)
    accent = theme["accent"]
    hover = theme["hover"]
    tint = theme["tint"]
    iso = theme["iso"]

    if iso:
        flag_url = f"https://flagcdn.com/w640/{iso}.png"
        masthead_bg = (
            f"background-image: linear-gradient(100deg, rgba(255,255,255,0.96) 0%, "
            f"rgba(251,248,243,0.90) 52%, rgba(251,248,243,0.42) 100%), url('{flag_url}'); "
            "background-size: cover; background-position: center right;"
        )
    else:
        masthead_bg = (
            "background: linear-gradient(135deg, #F4ECE0 0%, #FFFFFF 65%, #EDF3F0 100%);"
        )

    css = f"""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

  html, body, [class*="css"] {{
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    color: #1F2421;
  }}

  .stApp {{
    background-color: {tint};
  }}

  .block-container {{
    padding-top: 1.8rem;
    padding-bottom: 4rem;
    max-width: 1180px;
  }}

  #MainMenu {{ visibility: hidden; }}
  footer {{ visibility: hidden; }}

  h1, h2, h3 {{
    font-family: 'Fraunces', Georgia, serif !important;
    letter-spacing: -0.02em;
    font-weight: 600;
    color: #1F2421;
  }}
  h4 {{
    font-family: 'Plus Jakarta Sans', sans-serif !important;
    font-weight: 600;
    letter-spacing: -0.01em;
    color: #1F2421;
  }}

  .stTabs [data-baseweb="tab-list"] {{
    gap: 1.6rem;
    border-bottom: 1px solid #E6DDD0;
    padding-bottom: 0;
  }}
  .stTabs [data-baseweb="tab"] {{
    height: 46px;
    padding: 0 4px;
    background: transparent;
    color: #6B706B;
    font-weight: 500;
    font-size: 0.93rem;
  }}
  .stTabs [data-baseweb="tab"]:hover {{
    color: {accent};
  }}
  .stTabs [aria-selected="true"] {{
    color: {accent} !important;
    font-weight: 600 !important;
  }}
  .stTabs [data-baseweb="tab-highlight"] {{
    background-color: {accent} !important;
    height: 2.5px !important;
    border-radius: 2px;
  }}

  div[data-testid="stVerticalBlockBorderWrapper"] {{
    background-color: #FFFFFF;
    border: 1px solid #EAE2D6 !important;
    border-radius: 14px !important;
    padding: 0.4rem;
    box-shadow: 0 4px 16px rgba(31, 36, 33, 0.04);
  }}

  .stButton > button, .stDownloadButton > button {{
    border-radius: 10px;
    font-weight: 500;
    font-size: 0.9rem;
    padding: 0.52rem 1.05rem;
    transition: all 0.18s ease;
  }}
  .stButton > button[kind="primary"] {{
    background-color: {accent};
    color: #FFFFFF;
    border: 1px solid {accent};
    box-shadow: 0 2px 8px rgba(31, 36, 33, 0.14);
  }}
  .stButton > button[kind="primary"]:hover {{
    background-color: {hover};
    border-color: {hover};
    transform: translateY(-1px);
  }}
  .stButton > button[kind="secondary"], .stDownloadButton > button {{
    background-color: #FFFFFF;
    color: #1F2421;
    border: 1px solid #DCD2C3;
  }}
  .stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover {{
    background-color: #F6F0E6;
    border-color: {accent};
    color: {accent};
  }}

  div[data-testid="stMetric"] {{
    background: #FFFFFF;
    border: 1px solid #EAE2D6;
    border-radius: 12px;
    padding: 0.9rem 1.05rem;
    box-shadow: 0 2px 10px rgba(31, 36, 33, 0.03);
  }}
  div[data-testid="stMetricLabel"] {{
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #7A7F79;
  }}

  details[data-testid="stExpander"] {{
    background-color: #FFFFFF;
    border: 1px solid #EAE2D6 !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 8px rgba(31, 36, 33, 0.025);
  }}

  section[data-testid="stSidebar"] {{
    background-color: #F5EFE6;
    border-right: 1px solid #E6DDD0;
  }}

  .app-masthead {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 1.2rem;
    padding: 1.45rem 1.7rem;
    margin-bottom: 1.15rem;
    border-radius: 16px;
    {masthead_bg}
    border: 1px solid #E6DDD0;
    border-top: 3.5px solid {accent};
    box-shadow: 0 6px 22px rgba(31, 36, 33, 0.05);
  }}
  .app-kicker {{
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    color: {accent};
    margin-bottom: 4px;
  }}
  .app-brand {{
    font-family: 'Fraunces', Georgia, serif;
    font-size: 1.9rem;
    font-weight: 600;
    letter-spacing: -0.03em;
    color: #1F2421;
    line-height: 1.08;
  }}
  .app-tagline {{
    font-size: 0.88rem;
    color: #4B554E;
    margin-top: 5px;
  }}
  .trip-strip {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem;
    align-items: center;
    justify-content: flex-end;
  }}
  .trip-pill {{
    display: inline-flex;
    align-items: center;
    padding: 5px 12px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.92);
    border: 1px solid #E2D8C9;
    color: #2D332F;
    font-size: 0.8rem;
    font-weight: 500;
    backdrop-filter: blur(4px);
  }}
  .trip-pill-accent {{
    background: {accent};
    border-color: {accent};
    color: #FFFFFF;
  }}
  .trip-pill-warm {{
    background: rgba(255, 255, 255, 0.95);
    border-color: {accent};
    color: {accent};
    font-weight: 600;
  }}
  .stepper {{
    display: flex;
    gap: 0.55rem;
    margin-bottom: 1.25rem;
    flex-wrap: wrap;
  }}
  .step-item {{
    font-size: 0.78rem;
    font-weight: 500;
    color: #8C918B;
    padding: 5px 12px;
    border-radius: 999px;
    border: 1px solid #E6DDD0;
    background: #FFFFFF;
  }}
  .step-done {{
    color: {accent};
    background: #FFFFFF;
    border-color: {accent};
  }}
  .step-active {{
    color: #FFFFFF;
    background: {accent};
    border-color: {accent};
    font-weight: 600;
  }}
</style>
"""
    st.markdown(css, unsafe_allow_html=True)


def render_masthead(
    prefs: TripPreferences | None,
    dest: DestinationOption | None,
    has_activities: bool,
    has_itinerary: bool,
) -> None:
    """Render a warm editorial masthead with subtle destination country flag backdrop."""
    kicker_text = (
        f"Destination Edition · {escape(dest.country)}"
        if (dest and dest.country)
        else "Travel Journal & Planner"
    )
    pills_html = ""
    if prefs is not None:
        pills = []
        route = (
            f"{prefs.departure_city} → {dest.city}"
            if dest
            else f"From {prefs.departure_city}"
        )
        pills.append(f'<span class="trip-pill trip-pill-accent">{escape(route)}</span>')
        pills.append(
            f'<span class="trip-pill">{prefs.start_date.strftime("%b %d")} – {prefs.end_date.strftime("%b %d")} ({prefs.trip_days}d)</span>'
        )
        pills.append(
            f'<span class="trip-pill">{prefs.num_travellers} · {escape(prefs.travel_group)}</span>'
        )
        pills.append(
            f'<span class="trip-pill trip-pill-warm">{escape(prefs.currency)} {prefs.total_budget:,.0f}</span>'
        )
        if getattr(prefs, "travelling_with_kids", False):
            pills.append('<span class="trip-pill">Family / Kids</span>')
        if getattr(prefs, "travelling_with_pets", False):
            pills.append('<span class="trip-pill">Pet-friendly</span>')
        if getattr(prefs, "accessibility_needs", False):
            pills.append('<span class="trip-pill">Accessible</span>')
        pills_html = f'<div class="trip-strip">{"".join(pills)}</div>'

    st.markdown(
        f"""
        <div class="app-masthead">
          <div>
            <div class="app-kicker">{kicker_text}</div>
            <div class="app-brand">Wayfinder</div>
            <div class="app-tagline">Thoughtful itineraries, local budgets, trails &amp; cultural guides</div>
          </div>
          {pills_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    steps = [
        ("1. Preferences", prefs is not None),
        ("2. Destination", dest is not None),
        ("3. Activities", has_activities or has_itinerary),
        ("4. Itinerary", has_itinerary),
    ]
    step_html = []
    found_active = False
    for label, done in steps:
        if done:
            cls = "step-item step-done"
            prefix = "✓ "
        elif not found_active:
            cls = "step-item step-active"
            prefix = ""
            found_active = True
        else:
            cls = "step-item"
            prefix = ""
        step_html.append(f'<span class="{cls}">{prefix}{escape(label)}</span>')

    st.markdown(f'<div class="stepper">{"".join(step_html)}</div>', unsafe_allow_html=True)
