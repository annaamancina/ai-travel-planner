from datetime import date, timedelta

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from pydantic import ValidationError

from src.agents.activity_agent import get_demo_activities, propose_activities
from src.agents.destination_agent import (
    discover_destinations,
    get_demo_destinations,
    has_valid_api_key,
)
from src.agents.guide_agent import (
    generate_guide_and_packing,
    get_demo_guide_and_packing,
)
from src.agents.itinerary_agent import (
    build_itinerary,
    get_demo_itinerary,
    itinerary_to_markdown,
    itinerary_to_printable_html,
    refine_itinerary,
)
from src.agents.research_agent import (
    ask_travel_research_agent,
    search_live_web_info,
)
from src.database import delete_saved_trip, list_saved_trips, save_trip
from src.maps import build_trail_gpx, build_trail_map_html, waymarked_trails_url
from src.models import (
    DestinationActivities,
    DestinationOption,
    DestinationRecommendations,
    TripGuideAndPacking,
    TripItinerary,
    TripPreferences,
)
from src.storage import (
    clear_last_preferences,
    load_last_preferences,
    save_last_preferences,
)

# Page setup
st.set_page_config(
    page_title="AI Travel Planner",
    page_icon="🌍",
    layout="wide",
)

# Auto-load the last saved preferences from disk on startup
if "trip_preferences" not in st.session_state:
    saved_prefs = load_last_preferences()
    if saved_prefs is not None:
        st.session_state["trip_preferences"] = saved_prefs

# --- Sidebar: AI Settings, Demo Mode & Saved Trips Library ---
with st.sidebar:
    st.header("⚙️ AI Settings")
    api_key_ready = has_valid_api_key()
    if api_key_ready:
        st.success("Gemini API key detected in `.env`")
    else:
        st.warning("No `GEMINI_API_KEY` found in `.env` yet.")
        st.caption(
            "You can test right away with **Demo Mode**, or add your free Google AI Studio key to `.env`."
        )

    use_demo_mode = st.toggle(
        "Demo Mode (sample data, no API key)",
        value=not api_key_ready,
    )

    if st.button("🔄 Reset Saved Form", use_container_width=True):
        clear_last_preferences()
        for key in (
            "trip_preferences",
            "destination_results",
            "selected_destination",
            "activity_options",
            "final_itinerary",
            "guide_pack",
            "research_reply",
        ):
            st.session_state.pop(key, None)
        st.rerun()

    st.divider()
    st.header("📚 Saved Trips Library")
    saved_trips = list_saved_trips()
    if not saved_trips:
        st.caption("No saved trips yet. Generate an itinerary in Tab 4 and click Save!")
    else:
        for trip in saved_trips:
            with st.container(border=True):
                st.markdown(f"**{trip.destination_city}, {trip.destination_country}**")
                st.caption(
                    f"{trip.start_date} → {trip.end_date} • {trip.currency} {trip.estimated_total:,.0f}"
                )
                t_col1, t_col2 = st.columns([3, 1])
                with t_col1:
                    if st.button("Open", key=f"load_trip_{trip.id}", use_container_width=True):
                        st.session_state["trip_preferences"] = trip.preferences
                        st.session_state["selected_destination"] = trip.destination
                        st.session_state["final_itinerary"] = trip.itinerary
                        st.session_state.pop("guide_pack", None)
                        save_last_preferences(trip.preferences)
                        st.toast(f"Loaded {trip.destination_city}! Open Tab 4 to view it.")
                        st.rerun()
                with t_col2:
                    if st.button("🗑️", key=f"del_trip_{trip.id}", use_container_width=True):
                        delete_saved_trip(trip.id)
                        st.rerun()

# --- Header & Compact Status Bar ---
st.title("🌍 AI Travel Planner")

active_prefs: TripPreferences | None = st.session_state.get("trip_preferences")
active_dest: DestinationOption | None = st.session_state.get("selected_destination")

if active_prefs:
    dest_badge = f" • 📍 **{active_dest.city}, {active_dest.country}**" if active_dest else ""
    st.caption(
        f"Active Trip: **{active_prefs.departure_city}** • {active_prefs.num_travellers} traveller(s) • "
        f"{active_prefs.start_date.strftime('%b %d')} → {active_prefs.end_date.strftime('%b %d')} ({active_prefs.trip_days} days) • "
        f"Budget: **{active_prefs.currency} {active_prefs.total_budget:,.0f}**{dest_badge}"
    )
else:
    st.caption("Start in **Tab 1** to enter your travel preferences, then move across the tabs!")

# Constants for dropdowns
TRIP_TYPE_OPTIONS = [
    "City Break",
    "Beach",
    "Nature",
    "Adventure",
    "Cultural",
    "Relaxing",
    "Food & Wine",
    "Family",
]
ACCOMMODATION_OPTIONS = [
    "Hostel / Budget",
    "3-Star Hotel / B&B",
    "4-Star Hotel / Boutique",
    "Luxury / Resort",
    "Apartment / Airbnb",
    "Camping / Eco-lodge",
]
TRANSPORT_OPTIONS = [
    "Flight",
    "Train",
    "Car Rental",
    "Bus",
    "Public Transit",
    "Ferry",
]
DATE_FLEXIBILITY_OPTIONS = [
    "Exact dates",
    "+/- 2 days",
    "+/- 1 week",
    "Flexible month",
]


def render_itinerary_view(
    prefs: TripPreferences,
    selected_dest: DestinationOption,
    itinerary: TripItinerary,
    demo_mode: bool,
) -> None:
    """Render the itinerary, edit box, interactive map, Komoot GPX trails, packing & local guide."""
    st.markdown(f"## {itinerary.title}")
    st.write(itinerary.overview)

    info_c1, info_c2 = st.columns(2)
    with info_c1:
        st.info(f"**🏨 Accommodation:** {itinerary.accommodation_recommendation}")
    with info_c2:
        st.info(f"**🚆 Transport Plan:** {itinerary.transport_plan}")

    for day in itinerary.days:
        day_date = prefs.start_date + timedelta(days=day.day_number - 1)
        day_label = day_date.strftime("%A, %b %d")
        with st.expander(
            f"Day {day.day_number} ({day_label}): {day.theme}  —  Est. Spend: {prefs.currency} {day.estimated_day_cost:,.0f}",
            expanded=True,
        ):
            st.markdown(f"**☀️ Morning:** {day.morning}")
            st.markdown(f"**🌤️ Afternoon:** {day.afternoon}")
            st.markdown(f"**🌙 Evening:** {day.evening}")
            st.markdown(f"**🍽️ Meals:** {day.meal_suggestions}")

    # --- Modify / Refine Itinerary ---
    st.markdown("### ✏️ Want to Change This Itinerary?")
    change_request = st.text_input(
        "Tell the AI what you'd like to adjust:",
        placeholder="e.g., Make Day 2 more relaxing, move the museum off Monday, or add a coastal hike on Day 3...",
        key="itinerary_change_input",
    )
    if st.button("✨ Update Itinerary", key="update_itinerary_btn"):
        if not change_request.strip():
            st.warning("Please type what you'd like to change first.")
        elif demo_mode or not has_valid_api_key():
            st.warning("Turn off Demo Mode (with a valid Gemini API key) to refine itineraries with AI.")
        else:
            try:
                with st.spinner("Agent 3 is updating your itinerary..."):
                    updated = refine_itinerary(
                        prefs=prefs,
                        destination=selected_dest,
                        current_itinerary=itinerary,
                        change_request=change_request.strip(),
                    )
                st.session_state["final_itinerary"] = updated
                st.success("Itinerary updated!")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not update itinerary: {exc}")

    # --- Interactive Map of the City / Island & Trailheads ---
    map_rows = []
    for spot in itinerary.map_spots:
        color = "#16a34a" if spot.spot_type == "Trailhead" else "#2563eb"
        map_rows.append(
            {
                "Name": spot.name,
                "Type": spot.spot_type,
                "Notes": spot.note,
                "lat": spot.latitude,
                "lon": spot.longitude,
                "color": color,
            }
        )
    for trail in itinerary.hiking_trails:
        map_rows.append(
            {
                "Name": f"🥾 {trail.name}",
                "Type": f"Hiking ({trail.difficulty})",
                "Notes": f"{trail.distance_km} km • ~{trail.duration_hours:g}h • +{trail.elevation_gain_m}m",
                "lat": trail.latitude,
                "lon": trail.longitude,
                "color": "#16a34a",
            }
        )

    if map_rows:
        st.markdown(f"### 🗺️ Map of {selected_dest.city} & Hiking Trailheads")
        st.caption("🔵 Blue pins = towns, beaches & landmarks  |  🟢 Green pins = trekking & hiking trailheads")
        map_df = pd.DataFrame(map_rows)
        st.map(map_df, latitude="lat", longitude="lon", color="color", size=60)

        with st.expander("📍 View All Pinned Locations & Open in Google Maps"):
            for row in map_rows:
                gmaps = f"https://www.google.com/maps/search/?api=1&query={row['lat']},{row['lon']}"
                st.markdown(
                    f"- **{row['Name']}** (*{row['Type']}*) — {row['Notes']} ([Open in Maps]({gmaps}))"
                )

    # --- Trekkings & Hiking Paths (Topographic Map + Offline Komoot GPX!) ---
    if itinerary.hiking_trails:
        st.markdown("### 🥾 Trekkings & Hiking Paths (Topographic Maps & Komoot GPX)")
        st.caption(
            "🟢 1 = Start  |  🔴 Red dashed line = Trail route & waypoints  |  🔵 Last = Finish  |  Download `.gpx` to import offline into Komoot, Organic Maps, or AllTrails!"
        )
        for idx, trail in enumerate(itinerary.hiking_trails):
            gmaps = f"https://www.google.com/maps/search/?api=1&query={trail.latitude},{trail.longitude}"
            wm_url = waymarked_trails_url(trail)
            gpx_data = build_trail_gpx(trail)
            safe_trail_name = "".join(
                c if c.isalnum() or c in ("-", "_") else "_" for c in trail.name.lower()
            ).strip("_")

            with st.container(border=True):
                st.markdown(f"#### 🥾 {trail.name}")
                st.caption(
                    f"**{trail.difficulty}** • {trail.distance_km} km • ~{trail.duration_hours:g}h • +{trail.elevation_gain_m}m elevation"
                )
                t_info_col, t_map_col = st.columns([1, 1.3])
                with t_info_col:
                    st.markdown(
                        f"**Start point:** {trail.start_point}\n\n"
                        f"[📍 Google Maps]({gmaps}) &nbsp;|&nbsp; [🧭 Official Hiking Map]({wm_url})"
                    )
                    st.write(trail.highlights)
                    waypoints = getattr(trail, "route_waypoints", None) or []
                    if waypoints:
                        st.markdown("**Route Waypoints:**")
                        for wp_i, wp in enumerate(waypoints, start=1):
                            st.write(f"{wp_i}. {wp.label}")
                    st.info(f"🎒 **Gear & Safety:** {trail.gear_and_safety_tip}")
                    st.download_button(
                        label="📍 Download .GPX (Komoot / Offline GPS)",
                        data=gpx_data,
                        file_name=f"trail_{safe_trail_name}.gpx",
                        mime="application/gpx+xml",
                        key=f"dl_gpx_{idx}",
                        use_container_width=True,
                        help="In Komoot: Profile → '+' → Import GPS file → select this .gpx file for offline turn-by-turn navigation!",
                    )
                with t_map_col:
                    trail_html = build_trail_map_html(
                        trail,
                        map_id=f"trail_map_{idx}",
                        height_px=310,
                    )
                    components.html(trail_html, height=325)

    # --- Agent 5: Smart Packing Checklist & Local Culture Guide ---
    st.divider()
    st.markdown(f"### 🧳 Smart Packing List & Local Culture Guide — {selected_dest.city}")
    st.caption(
        "Generate a priority packing checklist (Essential → Optional) plus local curiosities, typical food, and authentic souvenirs—automatically included in your printable guide!"
    )

    if st.button(
        f"✨ Generate Packing List & Local Guide for {selected_dest.city}",
        key="generate_guide_btn",
    ):
        try:
            with st.spinner(
                f"Agent 5 is preparing your packing list & cultural guide for {selected_dest.city}..."
            ):
                if demo_mode:
                    guide_pack = get_demo_guide_and_packing(prefs, selected_dest)
                else:
                    guide_pack = generate_guide_and_packing(
                        prefs, selected_dest, itinerary
                    )
            st.session_state["guide_pack"] = guide_pack
        except Exception as exc:
            st.error(f"Could not generate packing list & guide: {exc}")

    guide_pack: TripGuideAndPacking | None = st.session_state.get("guide_pack")
    if guide_pack is not None:
        st.markdown("#### 🎒 Packing Checklist (By Priority)")
        p_col1, p_col2, p_col3 = st.columns(3)
        with p_col1:
            with st.container(border=True):
                st.markdown("##### 🔴 Essential (Must-Have)")
                for i, item in enumerate(guide_pack.packing.essential):
                    st.checkbox(item, key=f"pack_ess_{selected_dest.city}_{i}")
        with p_col2:
            with st.container(border=True):
                st.markdown("##### 🟡 Very Useful")
                for i, item in enumerate(guide_pack.packing.useful):
                    st.checkbox(item, key=f"pack_use_{selected_dest.city}_{i}")
        with p_col3:
            with st.container(border=True):
                st.markdown("##### 🟢 Optional / Nice-to-Have")
                for i, item in enumerate(guide_pack.packing.optional):
                    st.checkbox(item, key=f"pack_opt_{selected_dest.city}_{i}")

        st.markdown(f"#### 📖 Local Discovery Guide: {guide_pack.destination_label}")
        gtab1, gtab2, gtab3, gtab4 = st.tabs(
            [
                "✨ Curiosities",
                "🍽️ Typical Food & Drinks",
                "🎁 Authentic Souvenirs",
                "🤝 Local Etiquette",
            ]
        )
        with gtab1:
            for fact in guide_pack.guide.curiosities:
                st.markdown(f"- {fact}")
        with gtab2:
            for food in guide_pack.guide.typical_food_and_drinks:
                st.markdown(f"- **{food.name}:** {food.description}")
        with gtab3:
            for suv in guide_pack.guide.typical_souvenirs:
                st.markdown(f"- **{suv.name}:** {suv.why_special}")
        with gtab4:
            for habit in guide_pack.guide.local_etiquette_and_tips:
                st.markdown(f"- {habit}")

    st.markdown("### 💡 Quick Trip Tips")
    for tip in itinerary.packing_and_local_tips:
        st.write(f"- {tip}")

    # --- Save & Printable Export Buttons ---
    st.divider()
    md_text = itinerary_to_markdown(prefs, selected_dest, itinerary, guide_pack)
    html_text = itinerary_to_printable_html(prefs, selected_dest, itinerary, guide_pack)
    safe_city = selected_dest.city.lower().replace(" ", "_")

    btn1, btn2, btn3 = st.columns(3)
    with btn1:
        if st.button("💾 Save Trip to Library (SQLite)", use_container_width=True):
            trip_id = save_trip(prefs, selected_dest, itinerary)
            st.success(f"Saved to your library! (Trip #{trip_id})")
            st.rerun()
    with btn2:
        st.download_button(
            label="🖨️ Download Printable Guide & Hikes (.html)",
            data=html_text,
            file_name=f"printable_trip_{safe_city}.html",
            mime="text/html",
            use_container_width=True,
            help="Double-click the downloaded file to open in your browser, then press Print / Save as PDF!",
        )
    with btn3:
        st.download_button(
            label="⬇️ Download Markdown (.md)",
            data=md_text,
            file_name=f"itinerary_{safe_city}.md",
            mime="text/markdown",
            use_container_width=True,
        )


# ==============================================================================
# MAIN 5-TAB NAVIGATION
# ==============================================================================
tab_prefs, tab_dest, tab_acts, tab_itin, tab_research = st.tabs(
    [
        "1️⃣ Trip Preferences",
        "2️⃣ Destinations",
        "3️⃣ Activities & Budget",
        "4️⃣ Itinerary, Maps & Guide",
        "5️⃣ Live Research & Museum Hours",
    ]
)

# --- TAB 1: TRIP PREFERENCES ---
with tab_prefs:
    saved: TripPreferences | None = st.session_state.get("trip_preferences")
    default_start = saved.start_date if saved else (date.today() + timedelta(days=30))
    default_end = saved.end_date if saved else (default_start + timedelta(days=5))
    default_departure = saved.departure_city if saved else ""
    default_travellers = saved.num_travellers if saved else 2
    default_budget = float(saved.budget_amount) if saved else 1500.0
    default_budget_type_idx = 1 if (saved and saved.budget_type == "per_person") else 0
    currency_options = ["EUR", "USD", "GBP"]
    default_currency_idx = currency_options.index(saved.currency) if saved else 0
    default_flex_idx = (
        DATE_FLEXIBILITY_OPTIONS.index(saved.date_flexibility) if saved else 0
    )
    default_discover = saved.discover_affordable if saved else True
    default_destinations_str = ", ".join(saved.destinations) if saved else ""
    default_trip_types = saved.trip_types if saved else ["Cultural", "Food & Wine"]
    default_accomm_idx = (
        ACCOMMODATION_OPTIONS.index(saved.accommodation_preference) if saved else 1
    )
    default_transport = (
        saved.transport_preferences if saved else ["Flight", "Public Transit"]
    )
    default_interests = saved.interests if saved else ""

    with st.form("trip_preferences_form"):
        st.subheader("1. Basics & Departure")
        col1, col2 = st.columns(2)
        with col1:
            departure_city = st.text_input(
                "Departure city or airport",
                value=default_departure,
                placeholder="e.g., Milan (MXP), Rome, London...",
            )
        with col2:
            num_travellers = st.number_input(
                "Number of travellers",
                min_value=1,
                max_value=20,
                value=default_travellers,
                step=1,
            )

        st.subheader("2. Budget")
        b_col1, b_col2, b_col3 = st.columns([2, 2, 1])
        with b_col1:
            budget_amount = st.number_input(
                "Budget amount",
                min_value=50.0,
                max_value=100000.0,
                value=default_budget,
                step=50.0,
            )
        with b_col2:
            budget_type_label = st.radio(
                "Budget applies to",
                options=["Total trip (all travellers)", "Per person"],
                index=default_budget_type_idx,
                horizontal=True,
            )
        with b_col3:
            currency = st.selectbox(
                "Currency",
                options=currency_options,
                index=default_currency_idx,
            )

        st.subheader("3. Travel Dates & Flexibility")
        d_col1, d_col2, d_col3 = st.columns(3)
        with d_col1:
            start_date = st.date_input("Start date", value=default_start)
        with d_col2:
            end_date = st.date_input("Return date", value=default_end)
        with d_col3:
            date_flexibility = st.selectbox(
                "Date flexibility",
                options=DATE_FLEXIBILITY_OPTIONS,
                index=default_flex_idx,
            )

        st.subheader("4. Destinations")
        discover_affordable = st.toggle(
            "Discover affordable destinations automatically",
            value=default_discover,
            help="Let the AI suggest budget-friendly destinations that match your style.",
        )
        destinations_raw = st.text_input(
            "Possible destinations (optional, comma-separated)",
            value=default_destinations_str,
            placeholder="e.g., Lisbon, Valencia, Crete",
        )

        st.subheader("5. Style, Accommodation, Transport & Interests")
        s_col1, s_col2 = st.columns(2)
        with s_col1:
            trip_types = st.multiselect(
                "Type of trip",
                options=TRIP_TYPE_OPTIONS,
                default=default_trip_types,
            )
            accommodation_preference = st.selectbox(
                "Accommodation preference",
                options=ACCOMMODATION_OPTIONS,
                index=default_accomm_idx,
            )
        with s_col2:
            transport_preferences = st.multiselect(
                "Preferred means of transportation",
                options=TRANSPORT_OPTIONS,
                default=default_transport,
            )
            interests = st.text_area(
                "Personal interests & activities",
                value=default_interests,
                placeholder="e.g., hiking, street food, museums, snorkeling, hidden local spots...",
                height=100,
            )

        submitted = st.form_submit_button(
            "Save & Validate Trip Preferences",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        destinations_list = [
            item.strip() for item in destinations_raw.split(",") if item.strip()
        ]
        budget_type = "per_person" if budget_type_label == "Per person" else "total"
        try:
            prefs = TripPreferences(
                num_travellers=int(num_travellers),
                departure_city=departure_city,
                budget_amount=float(budget_amount),
                budget_type=budget_type,
                currency=currency,
                start_date=start_date,
                end_date=end_date,
                date_flexibility=date_flexibility,
                discover_affordable=discover_affordable,
                destinations=destinations_list,
                trip_types=trip_types,
                accommodation_preference=accommodation_preference,
                transport_preferences=transport_preferences,
                interests=interests.strip(),
            )
            st.session_state["trip_preferences"] = prefs
            save_last_preferences(prefs)
            for key in (
                "destination_results",
                "selected_destination",
                "activity_options",
                "final_itinerary",
                "guide_pack",
            ):
                st.session_state.pop(key, None)
            st.success("Trip preferences saved! Now open **Tab 2️⃣ Destinations**.")
        except ValidationError as exc:
            st.error("Please fix the following issues:")
            for err in exc.errors():
                field_name = " -> ".join(str(loc) for loc in err["loc"])
                message = err["msg"]
                st.write(f"- **{field_name}**: {message}" if field_name else f"- {message}")

    if "trip_preferences" in st.session_state:
        prefs: TripPreferences = st.session_state["trip_preferences"]
        st.divider()
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Duration", f"{prefs.trip_days} days")
        m2.metric("Total Budget", f"{prefs.currency} {prefs.total_budget:,.0f}")
        m3.metric("Per Person", f"{prefs.currency} {prefs.budget_per_person:,.0f}")
        m4.metric("Per Day (Group)", f"{prefs.currency} {prefs.budget_per_day_total:,.0f}")
        with st.expander("Inspect Structured JSON"):
            st.json(prefs.model_dump(mode="json"))

# --- TAB 2: DESTINATIONS ---
with tab_dest:
    if "trip_preferences" not in st.session_state:
        st.info("Please fill out and save your preferences in **Tab 1️⃣ Trip Preferences** first.")
    else:
        prefs = st.session_state["trip_preferences"]
        st.subheader("Discover & Compare 3 Tailored Destinations")

        if st.button("✨ Recommend 3 Destinations", type="primary"):
            try:
                with st.spinner("Agent 1 is comparing destinations and estimating costs..."):
                    results = (
                        get_demo_destinations(prefs)
                        if use_demo_mode
                        else discover_destinations(prefs)
                    )
                st.session_state["destination_results"] = results
                for key in (
                    "selected_destination",
                    "activity_options",
                    "final_itinerary",
                    "guide_pack",
                ):
                    st.session_state.pop(key, None)
            except Exception as exc:
                st.error(f"Could not get AI recommendations: {exc}")

        if "destination_results" in st.session_state:
            results: DestinationRecommendations = st.session_state["destination_results"]
            st.info(results.summary_note)

            cols = st.columns(3)
            for idx, (col, option) in enumerate(zip(cols, results.recommendations)):
                with col:
                    with st.container(border=True):
                        st.markdown(f"### {option.city}, {option.country}")
                        st.caption(option.tagline)

                        est_total = option.estimated_costs.total
                        diff = prefs.total_budget - est_total
                        delta_label = (
                            f"{prefs.currency} {diff:,.0f} under budget"
                            if diff >= 0
                            else f"{prefs.currency} {abs(diff):,.0f} over budget"
                        )
                        st.metric(
                            label="Estimated Group Total",
                            value=f"{prefs.currency} {est_total:,.0f}",
                            delta=delta_label,
                            delta_color="normal" if diff >= 0 else "inverse",
                        )

                        st.markdown(f"**Transport:** {option.best_transport_option}")
                        st.write(option.why_it_fits)

                        costs = option.estimated_costs
                        st.markdown("**Estimated Cost Breakdown:**")
                        st.write(
                            f"- Transport: {prefs.currency} {costs.transport:,.0f}\n"
                            f"- Accommodation: {prefs.currency} {costs.accommodation:,.0f}\n"
                            f"- Food: {prefs.currency} {costs.food:,.0f}\n"
                            f"- Activities: {prefs.currency} {costs.activities:,.0f}"
                        )

                        st.markdown("**Top Highlights:**")
                        for item in option.highlights:
                            st.write(f"- {item}")

                        st.success(f"💡 **Budget tip:** {option.budget_tip}")

                        if st.button(
                            f"📍 Plan {option.city}",
                            key=f"select_dest_{idx}",
                            use_container_width=True,
                        ):
                            try:
                                with st.spinner(
                                    f"Agent 2 is finding local activities & budgets in {option.city}..."
                                ):
                                    activities = (
                                        get_demo_activities(prefs, option)
                                        if use_demo_mode
                                        else propose_activities(prefs, option)
                                    )
                                st.session_state["selected_destination"] = option
                                st.session_state["activity_options"] = activities
                                st.session_state.pop("final_itinerary", None)
                                st.session_state.pop("guide_pack", None)
                                st.toast(
                                    f"Selected {option.city}! Open Tab 3️⃣ Activities & Budget."
                                )
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Could not load activities for {option.city}: {exc}")

# --- TAB 3: ACTIVITIES & LIVE BUDGET ---
with tab_acts:
    if (
        "trip_preferences" not in st.session_state
        or "selected_destination" not in st.session_state
        or "activity_options" not in st.session_state
    ):
        st.info("Pick a destination in **Tab 2️⃣ Destinations** (click **📍 Plan <City>**) to explore local activities and build your budget.")
    else:
        prefs = st.session_state["trip_preferences"]
        selected_dest: DestinationOption = st.session_state["selected_destination"]
        activity_data: DestinationActivities = st.session_state["activity_options"]

        st.subheader(f"Choose Activities & Check Budget — {selected_dest.city}, {selected_dest.country}")
        st.write(activity_data.destination_summary)

        selected_activities = []
        act_cols = st.columns(2)
        for i, act in enumerate(activity_data.activities):
            cost_tag = (
                "FREE"
                if act.estimated_cost_group == 0
                else f"{prefs.currency} {act.estimated_cost_group:,.0f} (group)"
            )
            with act_cols[i % 2]:
                with st.container(border=True):
                    checked = st.checkbox(
                        f"**{act.title}** — `{cost_tag}`",
                        value=(i < 4),
                        key=f"act_{selected_dest.city}_{i}",
                    )
                    st.caption(
                        f"{act.category} • {act.recommended_time} • ~{act.duration_hours:g}h"
                    )
                    st.write(act.description)
                    if checked:
                        selected_activities.append(act)

        base_costs = (
            selected_dest.estimated_costs.transport
            + selected_dest.estimated_costs.accommodation
            + selected_dest.estimated_costs.food
        )
        activities_cost = sum(a.estimated_cost_group for a in selected_activities)
        projected_total = base_costs + activities_cost
        remaining = prefs.total_budget - projected_total

        st.divider()
        st.markdown("#### Live Budget Meter")
        bm1, bm2, bm3, bm4 = st.columns(4)
        bm1.metric("Base (Transport + Stay + Food)", f"{prefs.currency} {base_costs:,.0f}")
        bm2.metric(
            f"Selected Activities ({len(selected_activities)})",
            f"{prefs.currency} {activities_cost:,.0f}",
        )
        bm3.metric(
            "Projected Total",
            f"{prefs.currency} {projected_total:,.0f}",
            delta=(
                f"{prefs.currency} {remaining:,.0f} left"
                if remaining >= 0
                else f"{prefs.currency} {abs(remaining):,.0f} over budget"
            ),
            delta_color="normal" if remaining >= 0 else "inverse",
        )
        bm4.metric("Your Target Budget", f"{prefs.currency} {prefs.total_budget:,.0f}")

        usage_ratio = min(projected_total / max(prefs.total_budget, 1.0), 1.0)
        st.progress(
            usage_ratio,
            text=f"Budget used: {(projected_total / max(prefs.total_budget, 1.0)) * 100:.0f}%",
        )

        st.divider()
        if st.button(
            f"🗺️ Generate {prefs.trip_days}-Day Itinerary for {selected_dest.city}",
            type="primary",
            use_container_width=True,
        ):
            try:
                with st.spinner(
                    f"Agent 3 is crafting your itinerary, museum-aware schedule & trail maps for {selected_dest.city}..."
                ):
                    itinerary = (
                        get_demo_itinerary(prefs, selected_dest, selected_activities)
                        if use_demo_mode
                        else build_itinerary(prefs, selected_dest, selected_activities)
                    )
                st.session_state["final_itinerary"] = itinerary
                st.toast("Itinerary ready! Open Tab 4️⃣ Itinerary, Maps & Guide.")
                st.success("Itinerary generated! Open **Tab 4️⃣ Itinerary, Maps & Guide** to explore, edit, or download.")
            except Exception as exc:
                st.error(f"Could not generate itinerary: {exc}")

# --- TAB 4: ITINERARY, MAPS, HIKES & GUIDE ---
with tab_itin:
    if (
        "trip_preferences" not in st.session_state
        or "selected_destination" not in st.session_state
        or "final_itinerary" not in st.session_state
    ):
        st.info(
            "Generate an itinerary in **Tab 3️⃣ Activities & Budget** (or open a saved trip from the left sidebar) to view your full plan, maps, Komoot `.gpx` trails, and packing guide."
        )
    else:
        render_itinerary_view(
            prefs=st.session_state["trip_preferences"],
            selected_dest=st.session_state["selected_destination"],
            itinerary=st.session_state["final_itinerary"],
            demo_mode=use_demo_mode,
        )

# --- TAB 5: LIVE RESEARCH & MUSEUM OPENING HOURS ---
with tab_research:
    if "trip_preferences" not in st.session_state:
        st.info("Save your trip preferences in **Tab 1️⃣** first so the Live Research Agent knows your dates and budget.")
    else:
        prefs = st.session_state["trip_preferences"]
        sample_city = active_dest.city if active_dest else "Valencia"
        alt_currency = "USD" if prefs.currency != "USD" else "EUR"

        st.subheader(f"🛠️ Live Travel Research & Museum Opening Hours — {sample_city}")
        st.caption(
            "Uses **live Google Search grounding** for real museum opening days/closures, plus **Python API tools** for historical trip-date weather and live currency rates."
        )

        q_col1, q_col2, q_col3 = st.columns(3)
        quick_mode = None
        quick_question = None

        with q_col1:
            if st.button(
                f"🏛️ Museum Opening Hours & Closures in {sample_city}",
                use_container_width=True,
                type="primary",
            ):
                quick_mode = "web"
                quick_question = (
                    f"What are the current opening hours and weekly closing days (e.g. closed Mondays/Tuesdays) "
                    f"of the top museums and main cultural attractions in {sample_city}? "
                    f"Highlight any closures during {prefs.start_date.strftime('%A %Y-%m-%d')} to {prefs.end_date.strftime('%A %Y-%m-%d')}."
                )
        with q_col2:
            if st.button(
                f"🌤️ Typical Weather in {sample_city} for My Dates",
                use_container_width=True,
            ):
                quick_mode = "tools"
                quick_question = (
                    f"What is the typical weather in {sample_city} for my travel dates "
                    f"({prefs.start_date.isoformat()} to {prefs.end_date.isoformat()})? "
                    "Give me short packing advice based on those historical conditions."
                )
        with q_col3:
            if st.button(
                f"💱 Convert {prefs.total_budget:,.0f} {prefs.currency} to {alt_currency}",
                use_container_width=True,
            ):
                quick_mode = "tools"
                quick_question = (
                    f"Convert my total budget of {prefs.total_budget:.0f} {prefs.currency} "
                    f"and per-person budget of {prefs.budget_per_person:.0f} {prefs.currency} "
                    f"into {alt_currency} using live exchange rates."
                )

        st.divider()
        search_mode = st.radio(
            "Research Mode for Custom Question:",
            options=[
                "🌐 Live Web Search (museums, closures, ferries, local events)",
                "🛠️ Python API Tools (weather & currency conversion)",
            ],
            horizontal=True,
        )
        user_question = st.text_input(
            "Ask your own live question:",
            placeholder=f"e.g., Are museums in {sample_city} open on Mondays? Or what ferries run on Sundays?",
        )
        ask_clicked = st.button("🔎 Ask Live Research Agent")

        question_to_run = quick_question or (user_question.strip() if ask_clicked else None)
        mode_to_run = quick_mode or (
            "web" if search_mode.startswith("🌐") else "tools"
        )

        if question_to_run:
            if use_demo_mode or not has_valid_api_key():
                st.warning(
                    "Turn off Demo Mode in the sidebar (with a valid Gemini API key in `.env`) to run live research."
                )
            else:
                try:
                    spinner_msg = (
                        "Agent 4 is searching the live web for up-to-date hours & info..."
                        if mode_to_run == "web"
                        else "Agent 4 is calling live Python weather/currency tools..."
                    )
                    with st.spinner(spinner_msg):
                        if mode_to_run == "web":
                            reply = search_live_web_info(
                                question=question_to_run,
                                prefs=prefs,
                                destination=active_dest,
                            )
                        else:
                            reply = ask_travel_research_agent(
                                question=question_to_run,
                                prefs=prefs,
                                destination=active_dest,
                            )
                    st.session_state["research_reply"] = reply
                except Exception as exc:
                    st.error(f"Research Agent error: {exc}")

        if "research_reply" in st.session_state:
            reply = st.session_state["research_reply"]
            st.markdown(reply.answer)

            with st.expander(
                f"🛠️ Behind the Scenes: Tools & Sources Used ({len(reply.tool_trace)})",
                expanded=False,
            ):
                if not reply.tool_trace:
                    st.write("The AI answered directly without needing external tools.")
                else:
                    for step_idx, trace in enumerate(reply.tool_trace, start=1):
                        st.markdown(
                            f"**Step {step_idx}:** `{trace['tool_name']}` with `{trace['arguments']}`"
                        )
                        st.json(trace["result"])
