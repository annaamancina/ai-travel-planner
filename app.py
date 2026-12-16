from datetime import date, timedelta
from urllib.parse import quote_plus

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
    get_demo_restaurants,
    recommend_restaurants,
    search_live_web_info,
)
from src.agents.safety_agent import (
    generate_safety_and_accessibility_report,
    get_demo_safety_report,
)
from src.database import delete_saved_trip, list_saved_trips, save_trip
from src.maps import (
    build_road_trip_map_html,
    build_trail_gpx,
    build_trail_map_html,
    google_maps_route_url,
    ground_itinerary_coordinates,
    waymarked_trails_url,
)
from src.models import (
    AccessibilityHealthSafetyReport,
    ActivityOption,
    DestinationActivities,
    DestinationOption,
    DestinationRecommendations,
    DiningRecommendations,
    TripGuideAndPacking,
    TripItinerary,
    TripPreferences,
)
from src.storage import (
    clear_last_preferences,
    load_last_preferences,
    save_last_preferences,
)
from src.ui_theme import inject_modern_theme, render_masthead

# Page setup
st.set_page_config(
    page_title="Wayfinder — Travel Planner",
    page_icon="W",
    layout="wide",
)

# Auto-load the last saved preferences from disk on startup
if "trip_preferences" not in st.session_state:
    saved_prefs = load_last_preferences()
    if saved_prefs is not None:
        st.session_state["trip_preferences"] = saved_prefs

# Apply warm editorial theme dynamically adapted to the chosen destination's country
inject_modern_theme(st.session_state.get("selected_destination"))

# --- Sidebar: Settings & Saved Trips Library ---
with st.sidebar:
    st.markdown("#### Settings")
    api_key_ready = has_valid_api_key()
    if api_key_ready:
        st.caption("Status: Gemini API connected")
    else:
        st.warning("No GEMINI_API_KEY in `.env` — Demo Mode enabled.")

    use_demo_mode = st.toggle(
        "Demo mode (sample data)",
        value=not api_key_ready,
    )

    if st.button("Reset form", use_container_width=True):
        clear_last_preferences()
        for key in (
            "trip_preferences",
            "destination_results",
            "selected_destination",
            "activity_options",
            "final_itinerary",
            "guide_pack",
            "research_reply",
            "dining_recommendations",
            "safety_report",
        ):
            st.session_state.pop(key, None)
        st.rerun()

    st.divider()
    st.markdown("#### Saved trips")
    saved_trips = list_saved_trips()
    if not saved_trips:
        st.caption("No saved trips yet. Save any itinerary from the Itinerary tab.")
    else:
        for trip in saved_trips:
            with st.container(border=True):
                st.markdown(f"**{trip.destination_city}, {trip.destination_country}**")
                st.caption(
                    f"{trip.start_date} – {trip.end_date} · {trip.currency} {trip.estimated_total:,.0f}"
                )
                t_col1, t_col2 = st.columns([3, 1])
                with t_col1:
                    if st.button("Open", key=f"load_trip_{trip.id}", use_container_width=True):
                        st.session_state["trip_preferences"] = trip.preferences
                        st.session_state["selected_destination"] = trip.destination
                        st.session_state["final_itinerary"] = trip.itinerary
                        st.session_state.pop("guide_pack", None)
                        save_last_preferences(trip.preferences)
                        st.toast(f"Loaded {trip.destination_city}. Open the Itinerary tab.")
                        st.rerun()
                with t_col2:
                    if st.button("Del", key=f"del_trip_{trip.id}", use_container_width=True):
                        delete_saved_trip(trip.id)
                        st.rerun()

# --- Masthead & Progress Strip ---
active_prefs: TripPreferences | None = st.session_state.get("trip_preferences")
active_dest: DestinationOption | None = st.session_state.get("selected_destination")
render_masthead(
    prefs=active_prefs,
    dest=active_dest,
    has_activities="activity_options" in st.session_state,
    has_itinerary="final_itinerary" in st.session_state,
)

# Constants for dropdowns
TRAVEL_GROUP_OPTIONS = [
    "Solo",
    "Couple",
    "Friends",
    "Mum / Parent with Child",
    "Family with Kids",
    "Multi-generational Family",
    "Work / Bleisure",
    "Other (write my own)",
]
TRIP_TYPE_OPTIONS = [
    "Road Trip",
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
    """Render the itinerary organized into 4 clean sub-tabs with a top export bar."""
    guide_pack: TripGuideAndPacking | None = st.session_state.get("guide_pack")
    md_text = itinerary_to_markdown(prefs, selected_dest, itinerary, guide_pack)
    html_text = itinerary_to_printable_html(prefs, selected_dest, itinerary, guide_pack)
    safe_city = selected_dest.city.lower().replace(" ", "_")

    # Top title + action bar
    head_left, head_right = st.columns([2.2, 2.3])
    with head_left:
        st.subheader(itinerary.title)
        st.caption(
            f"{selected_dest.city}, {selected_dest.country} · Estimated total: {prefs.currency} {itinerary.estimated_final_total:,.0f}"
        )
    with head_right:
        b1, b2, b3 = st.columns(3)
        with b1:
            if st.button("Save trip", use_container_width=True, key="save_trip_top"):
                trip_id = save_trip(prefs, selected_dest, itinerary)
                st.toast(f"Saved trip #{trip_id} to your library.")
                st.rerun()
        with b2:
            st.download_button(
                label="Printable guide",
                data=html_text,
                file_name=f"printable_trip_{safe_city}.html",
                mime="text/html",
                use_container_width=True,
                help="Open in browser and press Ctrl+P to print or save as PDF.",
            )
        with b3:
            st.download_button(
                label="Export .md",
                data=md_text,
                file_name=f"itinerary_{safe_city}.md",
                mime="text/markdown",
                use_container_width=True,
            )

    # 4 clean sub-tabs inside Itinerary
    sub_sched, sub_maps, sub_pack, sub_guide = st.tabs(
        ["Schedule & Edit", "Map & Hiking Trails", "Packing List", "Local Guide"]
    )

    # --- Sub-tab 1: Day-by-Day Schedule & Refinement ---
    with sub_sched:
        st.write(itinerary.overview)

        c1, c2 = st.columns(2)
        with c1:
            with st.container(border=True):
                st.caption("ACCOMMODATION")
                st.write(itinerary.accommodation_recommendation)
        with c2:
            with st.container(border=True):
                st.caption("TRANSPORT PLAN")
                st.write(itinerary.transport_plan)

        # Road Trip Driving Legs Table (if this is a multi-stop car road trip!)
        rt_legs = getattr(itinerary, "road_trip_legs", None) or []
        if rt_legs:
            total_km = sum(l.driving_km for l in rt_legs)
            total_hrs = sum(l.driving_hours for l in rt_legs)
            route_url = google_maps_route_url(rt_legs, selected_dest.country)
            st.markdown("#### Road trip driving route")
            rm1, rm2, rm3 = st.columns(3)
            rm1.metric("Total distance", f"{total_km:,.0f} km")
            rm2.metric("Total drive time", f"~{total_hrs:.1f} hrs")
            rm3.metric("Stops / Legs", f"{len(rt_legs)} days")
            st.markdown(f"[Open full multi-stop driving route in Google Maps]({route_url})")
            rt_df = pd.DataFrame(
                [
                    {
                        "Day": l.day_number,
                        "Route": f"{l.from_place} → {l.to_place}",
                        "Distance": f"{l.driving_km:.0f} km",
                        "Drive": f"~{l.driving_hours:g}h",
                        "Overnight": l.overnight_stay,
                        "Scenic stops": l.scenic_stops_on_the_way,
                    }
                    for l in rt_legs
                ]
            )
            st.dataframe(rt_df, use_container_width=True, hide_index=True)

        for day in itinerary.days:
            day_date = prefs.start_date + timedelta(days=day.day_number - 1)
            day_label = day_date.strftime("%A, %b %d")
            with st.expander(
                f"Day {day.day_number} ({day_label}) — {day.theme}  ·  {prefs.currency} {day.estimated_day_cost:,.0f}",
                expanded=True,
            ):
                d1, d2, d3 = st.columns(3)
                with d1:
                    st.markdown("**Morning**")
                    st.write(day.morning)
                with d2:
                    st.markdown("**Afternoon**")
                    st.write(day.afternoon)
                with d3:
                    st.markdown("**Evening**")
                    st.write(day.evening)
                st.caption(f"Meals: {day.meal_suggestions}")

        st.markdown("#### Refine this itinerary")
        e_col1, e_col2 = st.columns([4, 1])
        with e_col1:
            change_request = st.text_input(
                "Describe what you want to change",
                placeholder="e.g., Make Day 2 slower, move the museum off Monday, or add a coastal walk on Day 3...",
                key="itinerary_change_input",
                label_visibility="collapsed",
            )
        with e_col2:
            update_clicked = st.button(
                "Update plan",
                type="primary",
                key="update_itinerary_btn",
                use_container_width=True,
            )

        if update_clicked:
            if not change_request.strip():
                st.warning("Enter the change you would like to make.")
            elif demo_mode or not has_valid_api_key():
                st.warning("Disable Demo mode (with a valid API key) to refine itineraries.")
            else:
                try:
                    with st.spinner("Updating your itinerary..."):
                        updated = refine_itinerary(
                            prefs=prefs,
                            destination=selected_dest,
                            current_itinerary=itinerary,
                            change_request=change_request.strip(),
                        )
                    st.session_state["final_itinerary"] = updated
                    st.toast("Itinerary updated.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not update itinerary: {exc}")

        if itinerary.packing_and_local_tips:
            st.markdown("#### Practical notes")
            for tip in itinerary.packing_and_local_tips:
                st.write(f"- {tip}")

    # --- Sub-tab 2: Destination Map & Topographic Hiking Trails (Komoot GPX) ---
    with sub_maps:
        rt_legs = getattr(itinerary, "road_trip_legs", None) or []
        if rt_legs:
            route_url = google_maps_route_url(rt_legs, selected_dest.country)
            st.markdown(f"#### Road trip route map — {selected_dest.country}")
            st.caption(
                f"Green = Day 1 · Blue = Overnight stops · Red = Final stop · [Open full driving route in Google Maps]({route_url})"
            )
            rt_map_html = build_road_trip_map_html(rt_legs, height_px=380)
            components.html(rt_map_html, height=395)
            st.divider()
        map_rows = []
        for spot in itinerary.map_spots:
            color = "#16a34a" if spot.spot_type == "Trailhead" else "#111827"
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
                    "Name": trail.name,
                    "Type": f"Trail ({trail.difficulty})",
                    "Notes": f"{trail.distance_km} km · ~{trail.duration_hours:g}h · +{trail.elevation_gain_m}m",
                    "lat": trail.latitude,
                    "lon": trail.longitude,
                    "color": "#16a34a",
                }
            )

        if map_rows:
            m_head, m_btn = st.columns([3.2, 1.3])
            with m_head:
                st.markdown(f"#### {selected_dest.city} Overview Map")
                st.caption(
                    "Dark pins: towns, beaches & landmarks · Green pins: trailheads (verified via OpenStreetMap)"
                )
            with m_btn:
                if st.button(
                    "Re-verify pins (OSM)",
                    key="snap_osm_pins_btn",
                    use_container_width=True,
                ):
                    with st.spinner("Snapping pins to OpenStreetMap land coordinates..."):
                        fixed = ground_itinerary_coordinates(
                            itinerary, selected_dest.city, selected_dest.country
                        )
                    st.session_state["final_itinerary"] = fixed
                    st.toast("All coordinates verified on OpenStreetMap.")
                    st.rerun()

            st.map(
                pd.DataFrame(map_rows),
                latitude="lat",
                longitude="lon",
                color="color",
                size=60,
            )

            with st.expander("Pinned locations & Google Maps links"):
                for row in map_rows:
                    gmaps = f"https://www.google.com/maps/search/?api=1&query={row['lat']},{row['lon']}"
                    st.markdown(
                        f"- **{row['Name']}** ({row['Type']}) — {row['Notes']} · [Maps]({gmaps})"
                    )

        if itinerary.hiking_trails:
            st.markdown("#### Hiking & Trekking Paths")
            st.caption(
                "Topographic contour maps with official marked trail overlays. Download `.gpx` to import offline into Komoot, Organic Maps, or AllTrails."
            )
            for idx, trail in enumerate(itinerary.hiking_trails):
                gmaps = f"https://www.google.com/maps/search/?api=1&query={trail.latitude},{trail.longitude}"
                wm_url = waymarked_trails_url(trail)
                gpx_data = build_trail_gpx(trail)
                safe_trail_name = "".join(
                    c if c.isalnum() or c in ("-", "_") else "_"
                    for c in trail.name.lower()
                ).strip("_")

                with st.container(border=True):
                    st.markdown(f"**{trail.name}**")
                    st.caption(
                        f"{trail.difficulty} · {trail.distance_km} km · ~{trail.duration_hours:g}h · +{trail.elevation_gain_m}m elevation"
                    )
                    t_info_col, t_map_col = st.columns([1, 1.35])
                    with t_info_col:
                        st.markdown(
                            f"**Start:** {trail.start_point}  \n"
                            f"[Google Maps]({gmaps}) · [Official Hiking Map]({wm_url})"
                        )
                        st.write(trail.highlights)
                        waypoints = getattr(trail, "route_waypoints", None) or []
                        if waypoints:
                            st.caption("ROUTE WAYPOINTS")
                            for wp_i, wp in enumerate(waypoints, start=1):
                                st.write(f"{wp_i}. {wp.label}")
                        st.caption(f"Gear & safety: {trail.gear_and_safety_tip}")
                        st.download_button(
                            label="Download .GPX (Komoot)",
                            data=gpx_data,
                            file_name=f"trail_{safe_trail_name}.gpx",
                            mime="application/gpx+xml",
                            key=f"dl_gpx_{idx}",
                            use_container_width=True,
                        )
                    with t_map_col:
                        trail_html = build_trail_map_html(
                            trail,
                            map_id=f"trail_map_{idx}",
                            height_px=310,
                        )
                        components.html(trail_html, height=325)
        else:
            st.caption("No hiking trails listed for this itinerary.")

    # --- Sub-tab 3: Priority Packing Checklist ---
    with sub_pack:
        if guide_pack is None:
            st.write(
                f"Generate a tailored packing checklist (Essential, Very Useful, Optional) and local cultural guide for **{selected_dest.city}**."
            )
            if st.button(
                f"Generate packing list & local guide",
                type="primary",
                key="generate_guide_btn_pack",
            ):
                try:
                    with st.spinner(f"Preparing packing list & guide for {selected_dest.city}..."):
                        gp = (
                            get_demo_guide_and_packing(prefs, selected_dest)
                            if demo_mode
                            else generate_guide_and_packing(prefs, selected_dest, itinerary)
                        )
                    st.session_state["guide_pack"] = gp
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not generate packing list: {exc}")
        else:
            p_head, p_regen = st.columns([3.5, 1])
            with p_head:
                st.markdown(f"#### Packing checklist for {guide_pack.destination_label}")
                st.caption("Divided by priority. Also included automatically in your printable guide.")
            with p_regen:
                if st.button("Regenerate", key="regen_pack_btn", use_container_width=True):
                    with st.spinner("Refreshing packing list & guide..."):
                        gp = (
                            get_demo_guide_and_packing(prefs, selected_dest)
                            if demo_mode
                            else generate_guide_and_packing(prefs, selected_dest, itinerary)
                        )
                    st.session_state["guide_pack"] = gp
                    st.rerun()

            p_col1, p_col2, p_col3 = st.columns(3)
            with p_col1:
                with st.container(border=True):
                    st.markdown("**Essential**")
                    st.caption("Must-have items")
                    for i, item in enumerate(guide_pack.packing.essential):
                        st.checkbox(item, key=f"pack_ess_{selected_dest.city}_{i}")
            with p_col2:
                with st.container(border=True):
                    st.markdown("**Very Useful**")
                    st.caption("Recommended for this trip")
                    for i, item in enumerate(guide_pack.packing.useful):
                        st.checkbox(item, key=f"pack_use_{selected_dest.city}_{i}")
            with p_col3:
                with st.container(border=True):
                    st.markdown("**Optional**")
                    st.caption("Nice-to-have extras")
                    for i, item in enumerate(guide_pack.packing.optional):
                        st.checkbox(item, key=f"pack_opt_{selected_dest.city}_{i}")

    # --- Sub-tab 4: Local Culture Guide ---
    with sub_guide:
        if guide_pack is None:
            st.write(
                f"Generate local curiosities, typical dishes, authentic souvenirs, and cultural habits for **{selected_dest.city}**."
            )
            if st.button(
                "Generate local guide & packing list",
                type="primary",
                key="generate_guide_btn_culture",
            ):
                try:
                    with st.spinner(f"Preparing local guide for {selected_dest.city}..."):
                        gp = (
                            get_demo_guide_and_packing(prefs, selected_dest)
                            if demo_mode
                            else generate_guide_and_packing(prefs, selected_dest, itinerary)
                        )
                    st.session_state["guide_pack"] = gp
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not generate local guide: {exc}")
        else:
            g1, g2 = st.columns(2)
            with g1:
                with st.container(border=True):
                    st.markdown("#### Curiosities & History")
                    for fact in guide_pack.guide.curiosities:
                        st.markdown(f"- {fact}")
                with st.container(border=True):
                    st.markdown("#### Authentic Souvenirs")
                    for suv in guide_pack.guide.typical_souvenirs:
                        st.markdown(f"- **{suv.name}** — {suv.why_special}")
            with g2:
                with st.container(border=True):
                    st.markdown("#### Typical Food & Drinks")
                    for food in guide_pack.guide.typical_food_and_drinks:
                        st.markdown(f"- **{food.name}** — {food.description}")
                with st.container(border=True):
                    st.markdown("#### Local Etiquette & Habits")
                    for habit in guide_pack.guide.local_etiquette_and_tips:
                        st.markdown(f"- {habit}")


# ==============================================================================
# MAIN 6-TAB NAVIGATION
# ==============================================================================
tab_prefs, tab_dest, tab_acts, tab_itin, tab_research, tab_safety = st.tabs(
    [
        "Preferences",
        "Destinations",
        "Activities & Budget",
        "Itinerary",
        "Dining & Research",
        "Accessibility & Safety",
    ]
)

# --- TAB 1: PREFERENCES ---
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
    default_road_trip = getattr(saved, "is_road_trip", False) if saved else False
    default_trip_types = saved.trip_types if saved else ["Cultural", "Food & Wine"]
    default_accomm_idx = (
        ACCOMMODATION_OPTIONS.index(saved.accommodation_preference) if saved else 1
    )
    default_transport = (
        saved.transport_preferences if saved else ["Flight", "Public Transit"]
    )
    default_interests = saved.interests if saved else ""
    default_custom_idea = getattr(saved, "custom_trip_idea", "") if saved else ""
    default_accessibility = (
        getattr(saved, "accessibility_needs", False) if saved else False
    )
    saved_group = getattr(saved, "travel_group", "Couple") if saved else "Couple"
    if saved_group in TRAVEL_GROUP_OPTIONS:
        default_group_idx = TRAVEL_GROUP_OPTIONS.index(saved_group)
        default_custom_group = ""
    else:
        default_group_idx = TRAVEL_GROUP_OPTIONS.index("Other (write my own)")
        default_custom_group = saved_group
    default_with_kids = getattr(saved, "travelling_with_kids", False) if saved else False
    default_kids_ages = getattr(saved, "children_ages", "") if saved else ""
    default_with_pets = getattr(saved, "travelling_with_pets", False) if saved else False
    default_pet_details = getattr(saved, "pet_details", "") if saved else ""

    with st.form("trip_preferences_form"):
        st.markdown("#### Trip essentials")
        col1, col2, col3 = st.columns([1.4, 1.2, 0.8])
        with col1:
            departure_city = st.text_input(
                "Departure city or airport",
                value=default_departure,
                placeholder="e.g., Milan (MXP), Rome, London",
            )
        with col2:
            travel_group_choice = st.selectbox(
                "Who is travelling?",
                options=TRAVEL_GROUP_OPTIONS,
                index=default_group_idx,
            )
        with col3:
            num_travellers = st.number_input(
                "Travellers",
                min_value=1,
                max_value=20,
                value=default_travellers,
                step=1,
            )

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

        b_col1, b_col2, b_col3 = st.columns([1.4, 1.8, 0.8])
        with b_col1:
            budget_amount = st.number_input(
                "Budget",
                min_value=50.0,
                max_value=100000.0,
                value=default_budget,
                step=50.0,
            )
        with b_col2:
            budget_type_label = st.radio(
                "Budget scope",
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

        st.divider()
        st.markdown("#### Destination & style")
        dest_mode_options = [
            "I already have a destination (stay strictly in this country/city)",
            "I have no idea — suggest multiple destinations for me",
        ]
        default_mode_idx = 1 if (default_discover and not default_destinations_str) else 0
        dest_mode = st.radio(
            "Destination mode",
            options=dest_mode_options,
            index=default_mode_idx,
            horizontal=True,
        )
        destinations_raw = st.text_input(
            "Destination country or city (if you have one in mind)",
            value=default_destinations_str,
            placeholder="e.g., Finland, or Lisbon, Valencia, Crete",
            help="If you type a country (like Finland), the app will ONLY propose trip options inside Finland and will never change your destination.",
        )
        is_road_trip = st.toggle(
            "Road trip mode (rent a car & drive a multi-stop route across the country/region)",
            value=default_road_trip,
            help="Plans a multi-stop driving itinerary with overnight stops, daily km, route map, and Google Maps driving link.",
        )

        s_col1, s_col2 = st.columns(2)
        with s_col1:
            trip_types = st.multiselect(
                "Trip style",
                options=TRIP_TYPE_OPTIONS,
                default=default_trip_types,
            )
            accommodation_preference = st.selectbox(
                "Accommodation",
                options=ACCOMMODATION_OPTIONS,
                index=default_accomm_idx,
            )
        with s_col2:
            transport_preferences = st.multiselect(
                "Preferred transport",
                options=TRANSPORT_OPTIONS,
                default=default_transport,
            )
            interests = st.text_area(
                "Interests & activities",
                value=default_interests,
                placeholder="e.g., hiking, street food, museums, snorkeling, quiet neighborhoods",
                height=100,
            )

        # Keep optional special needs neatly organized
        with st.expander(
            "Family, pets, mobility & custom ideas (optional)",
            expanded=(
                default_with_kids
                or default_with_pets
                or default_accessibility
                or bool(default_custom_idea)
                or bool(default_custom_group)
            ),
        ):
            custom_travel_group = st.text_input(
                "Custom travel group / occasion",
                value=default_custom_group,
                placeholder="e.g., 4 university friends, mum & toddler, anniversary",
            )
            custom_trip_idea = st.text_input(
                "Your own trip idea (style, stay, or transport)",
                value=default_custom_idea,
                placeholder="e.g., Campervan road trip, surf & yoga retreat, agriturismo with pool",
            )

            k_col1, k_col2 = st.columns([1.2, 1])
            with k_col1:
                travelling_with_kids = st.toggle(
                    "Travelling with a child / kids",
                    value=default_with_kids,
                )
            with k_col2:
                children_ages = st.text_input(
                    "Child / children's age(s)",
                    value=default_kids_ages,
                    placeholder="e.g., 3 years old, or 6 and 10",
                )

            p_col1, p_col2 = st.columns([1.2, 1])
            with p_col1:
                travelling_with_pets = st.toggle(
                    "Travelling with a pet / animal",
                    value=default_with_pets,
                )
            with p_col2:
                pet_details = st.text_input(
                    "Pet type & size",
                    value=default_pet_details,
                    placeholder="e.g., Small dog (6 kg), large dog, cat",
                )

            accessibility_needs = st.toggle(
                "Reduced mobility / wheelchair accessibility needed",
                value=default_accessibility,
            )

        submitted = st.form_submit_button(
            "Save preferences",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        destinations_list = [
            item.strip() for item in destinations_raw.split(",") if item.strip()
        ]
        # If the user typed a destination, strictly lock to it unless they chose "I have no idea" AND left the box blank
        discover_affordable = (
            dest_mode.startswith("I have no idea") and len(destinations_list) == 0
        )
        budget_type = "per_person" if budget_type_label == "Per person" else "total"
        final_travel_group = (
            custom_travel_group.strip()
            if custom_travel_group.strip()
            else (
                "Custom group"
                if travel_group_choice == "Other (write my own)"
                else travel_group_choice
            )
        )
        has_kids = (
            travelling_with_kids
            or travel_group_choice in ("Mum / Parent with Child", "Family with Kids")
            or bool(children_ages.strip())
        )
        has_pets = travelling_with_pets or bool(pet_details.strip())
        final_is_road_trip = is_road_trip or ("Road Trip" in trip_types)
        final_transport = list(transport_preferences)
        if final_is_road_trip and "Car Rental" not in final_transport:
            final_transport.append("Car Rental")
        try:
            prefs = TripPreferences(
                num_travellers=int(num_travellers),
                departure_city=departure_city,
                travel_group=final_travel_group,
                travelling_with_kids=has_kids,
                children_ages=children_ages.strip(),
                travelling_with_pets=has_pets,
                pet_details=pet_details.strip(),
                budget_amount=float(budget_amount),
                budget_type=budget_type,
                currency=currency,
                start_date=start_date,
                end_date=end_date,
                date_flexibility=date_flexibility,
                discover_affordable=discover_affordable,
                destinations=destinations_list,
                is_road_trip=final_is_road_trip,
                trip_types=trip_types,
                accommodation_preference=accommodation_preference,
                transport_preferences=final_transport,
                interests=interests.strip(),
                custom_trip_idea=custom_trip_idea.strip(),
                accessibility_needs=accessibility_needs,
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
            st.toast("Preferences saved. Continue to Destinations.")
            st.rerun()
        except ValidationError as exc:
            st.error("Please fix the following fields:")
            for err in exc.errors():
                field_name = " -> ".join(str(loc) for loc in err["loc"])
                message = err["msg"]
                st.write(f"- **{field_name}**: {message}" if field_name else f"- {message}")

    if "trip_preferences" in st.session_state:
        prefs: TripPreferences = st.session_state["trip_preferences"]
        st.divider()
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Duration", f"{prefs.trip_days} days")
        m2.metric("Total budget", f"{prefs.currency} {prefs.total_budget:,.0f}")
        m3.metric("Per person", f"{prefs.currency} {prefs.budget_per_person:,.0f}")
        m4.metric("Per day (group)", f"{prefs.currency} {prefs.budget_per_day_total:,.0f}")

# --- TAB 2: DESTINATIONS ---
with tab_dest:
    if "trip_preferences" not in st.session_state:
        st.info("Save your trip details in **Preferences** first.")
    else:
        prefs = st.session_state["trip_preferences"]
        d_top1, d_top2 = st.columns([3, 1.4])
        locked_dests = ", ".join(prefs.destinations)
        with d_top1:
            if locked_dests and not prefs.discover_affordable:
                st.subheader(f"Trip options in {locked_dests}")
                st.caption(
                    f"Three feasible options strictly within {locked_dests} tailored to your budget and interests."
                )
            else:
                st.subheader("Discover destinations")
                st.caption(
                    "Three tailored destinations balanced against your budget and travel style."
                )
        with d_top2:
            btn_label = (
                f"Find options in {locked_dests}"
                if (locked_dests and not prefs.discover_affordable)
                else "Suggest destinations"
            )
            find_dest_clicked = st.button(
                btn_label,
                type="primary",
                use_container_width=True,
            )

        if find_dest_clicked:
            try:
                with st.spinner("Comparing destinations and estimating costs..."):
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
                st.error(f"Could not load recommendations: {exc}")

        if "destination_results" in st.session_state:
            results: DestinationRecommendations = st.session_state["destination_results"]
            st.write(results.summary_note)

            cols = st.columns(3)
            for idx, (col, option) in enumerate(zip(cols, results.recommendations)):
                with col:
                    with st.container(border=True):
                        st.markdown(f"#### {option.city}, {option.country}")
                        st.caption(option.tagline)

                        est_total = option.estimated_costs.total
                        diff = prefs.total_budget - est_total
                        delta_label = (
                            f"{prefs.currency} {diff:,.0f} under budget"
                            if diff >= 0
                            else f"{prefs.currency} {abs(diff):,.0f} over budget"
                        )
                        st.metric(
                            label="Estimated group total",
                            value=f"{prefs.currency} {est_total:,.0f}",
                            delta=delta_label,
                            delta_color="normal" if diff >= 0 else "inverse",
                        )

                        st.caption(f"Transport: {option.best_transport_option}")
                        st.write(option.why_it_fits)

                        costs = option.estimated_costs
                        st.caption("COST BREAKDOWN")
                        st.write(
                            f"Transport {prefs.currency} {costs.transport:,.0f} · "
                            f"Stay {prefs.currency} {costs.accommodation:,.0f} · "
                            f"Food {prefs.currency} {costs.food:,.0f} · "
                            f"Activities {prefs.currency} {costs.activities:,.0f}"
                        )

                        st.caption("HIGHLIGHTS")
                        for item in option.highlights:
                            st.write(f"- {item}")

                        st.caption(f"Tip: {option.budget_tip}")

                        if st.button(
                            f"Select {option.city}",
                            key=f"select_dest_{idx}",
                            type="primary",
                            use_container_width=True,
                        ):
                            try:
                                with st.spinner(
                                    f"Finding local activities & budgets in {option.city}..."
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
                                    f"Selected {option.city}. Open Activities & Budget."
                                )
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Could not load activities for {option.city}: {exc}")

# --- TAB 3: ACTIVITIES & BUDGET ---
with tab_acts:
    if (
        "trip_preferences" not in st.session_state
        or "selected_destination" not in st.session_state
        or "activity_options" not in st.session_state
    ):
        st.info("Select a destination in **Destinations** first to explore local activities and build your budget.")
    else:
        prefs = st.session_state["trip_preferences"]
        selected_dest: DestinationOption = st.session_state["selected_destination"]
        activity_data: DestinationActivities = st.session_state["activity_options"]

        st.subheader(f"Activities & budget — {selected_dest.city}")
        st.write(activity_data.destination_summary)

        selected_activities = []
        act_cols = st.columns(2)
        for i, act in enumerate(activity_data.activities):
            cost_tag = (
                "Free"
                if act.estimated_cost_group == 0
                else f"{prefs.currency} {act.estimated_cost_group:,.0f}"
            )
            with act_cols[i % 2]:
                with st.container(border=True):
                    checked = st.checkbox(
                        f"**{act.title}**  ·  {cost_tag}",
                        value=(i < 4),
                        key=f"act_{selected_dest.city}_{i}",
                    )
                    st.caption(
                        f"{act.category} · {act.recommended_time} · ~{act.duration_hours:g}h"
                    )
                    st.write(act.description)
                    if checked:
                        selected_activities.append(act)

        # Add custom activity
        st.markdown("#### Add your own activity")
        custom_acts_key = f"custom_activities_{selected_dest.city}"
        if custom_acts_key not in st.session_state:
            st.session_state[custom_acts_key] = []

        ca1, ca2, ca3 = st.columns([3, 1.2, 1])
        with ca1:
            custom_act_title = st.text_input(
                "Custom activity",
                placeholder="e.g., Sunset boat tour, local playground, ceramics workshop",
                key="custom_act_title_input",
                label_visibility="collapsed",
            )
        with ca2:
            custom_act_cost = st.number_input(
                f"Cost ({prefs.currency})",
                min_value=0.0,
                max_value=5000.0,
                value=0.0,
                step=10.0,
                key="custom_act_cost_input",
                label_visibility="collapsed",
            )
        with ca3:
            if st.button("Add", use_container_width=True):
                if custom_act_title.strip():
                    st.session_state[custom_acts_key].append(
                        ActivityOption(
                            title=custom_act_title.strip(),
                            category="Local Gem",
                            description="Custom activity added by traveller.",
                            duration_hours=2.0,
                            estimated_cost_group=float(custom_act_cost),
                            recommended_time="Afternoon",
                        )
                    )
                    st.rerun()

        for c_idx, c_act in enumerate(st.session_state[custom_acts_key]):
            c_col1, c_col2 = st.columns([5, 1])
            with c_col1:
                c_checked = st.checkbox(
                    f"**{c_act.title}** · {prefs.currency} {c_act.estimated_cost_group:,.0f} (custom)",
                    value=True,
                    key=f"custom_act_chk_{selected_dest.city}_{c_idx}",
                )
                if c_checked:
                    selected_activities.append(c_act)
            with c_col2:
                if st.button("Remove", key=f"del_custom_act_{c_idx}"):
                    st.session_state[custom_acts_key].pop(c_idx)
                    st.rerun()

        # Live budget summary
        base_costs = (
            selected_dest.estimated_costs.transport
            + selected_dest.estimated_costs.accommodation
            + selected_dest.estimated_costs.food
        )
        activities_cost = sum(a.estimated_cost_group for a in selected_activities)
        projected_total = base_costs + activities_cost
        remaining = prefs.total_budget - projected_total

        st.divider()
        bm1, bm2, bm3, bm4 = st.columns(4)
        bm1.metric("Base costs", f"{prefs.currency} {base_costs:,.0f}")
        bm2.metric(
            f"Activities ({len(selected_activities)})",
            f"{prefs.currency} {activities_cost:,.0f}",
        )
        bm3.metric(
            "Projected total",
            f"{prefs.currency} {projected_total:,.0f}",
            delta=(
                f"{prefs.currency} {remaining:,.0f} left"
                if remaining >= 0
                else f"{prefs.currency} {abs(remaining):,.0f} over"
            ),
            delta_color="normal" if remaining >= 0 else "inverse",
        )
        bm4.metric("Target budget", f"{prefs.currency} {prefs.total_budget:,.0f}")

        usage_ratio = min(projected_total / max(prefs.total_budget, 1.0), 1.0)
        st.progress(
            usage_ratio,
            text=f"Budget allocated: {(projected_total / max(prefs.total_budget, 1.0)) * 100:.0f}%",
        )

        st.divider()
        multi_city_road_trip = st.toggle(
            f"Multi-city journey on the road (drive across {selected_dest.country} & sleep in different towns, not just 1 city)",
            value=getattr(prefs, "is_road_trip", False),
            key="tab3_road_trip_toggle",
        )
        build_label = (
            f"Build {prefs.trip_days}-day road trip across {selected_dest.country}"
            if multi_city_road_trip
            else f"Build {prefs.trip_days}-day itinerary for {selected_dest.city}"
        )
        if st.button(
            build_label,
            type="primary",
            use_container_width=True,
        ):
            prefs_for_build = prefs.model_copy(update={"is_road_trip": multi_city_road_trip})
            st.session_state["trip_preferences"] = prefs_for_build
            try:
                with st.spinner(
                    f"Building your {'multi-city road trip across ' + selected_dest.country if multi_city_road_trip else 'itinerary for ' + selected_dest.city}..."
                ):
                    itinerary = (
                        get_demo_itinerary(prefs_for_build, selected_dest, selected_activities)
                        if use_demo_mode
                        else build_itinerary(prefs_for_build, selected_dest, selected_activities)
                    )
                st.session_state["final_itinerary"] = itinerary
                st.toast("Itinerary ready. Open the Itinerary tab.")
                st.success("Itinerary ready — open the **Itinerary** tab to view, edit, or print.")
            except Exception as exc:
                st.error(f"Could not generate itinerary: {exc}")

# --- TAB 4: ITINERARY ---
with tab_itin:
    if (
        "trip_preferences" not in st.session_state
        or "selected_destination" not in st.session_state
        or "final_itinerary" not in st.session_state
    ):
        st.info(
            "Build an itinerary in **Activities & Budget** (or open a saved trip from the sidebar) to view your schedule, maps, trails, and guides."
        )
    else:
        render_itinerary_view(
            prefs=st.session_state["trip_preferences"],
            selected_dest=st.session_state["selected_destination"],
            itinerary=st.session_state["final_itinerary"],
            demo_mode=use_demo_mode,
        )

# --- TAB 5: DINING & RESEARCH (2 Clean Sub-Tabs) ---
with tab_research:
    if "trip_preferences" not in st.session_state:
        st.info("Save your trip details in **Preferences** first.")
    else:
        prefs = st.session_state["trip_preferences"]
        sample_city = active_dest.city if active_dest else "Valencia"
        alt_currency = "USD" if prefs.currency != "USD" else "EUR"

        sub_eat, sub_live = st.tabs(["Where to Eat", "Weather, Currency & Museum Hours"])

        # --- Sub-tab A: Where to Eat ---
        with sub_eat:
            st.subheader(f"Where to eat in {sample_city}")
            st.caption("Specify your meal budget per person and the exact kind of place you're looking for.")

            d_in1, d_in2 = st.columns([2, 1.5])
            with d_in1:
                dining_city = st.text_input(
                    "City or area",
                    value=sample_city,
                    key="dining_city_input",
                )
            with d_in2:
                dining_country = st.text_input(
                    "Country (optional)",
                    value=(active_dest.country if active_dest else ""),
                    key="dining_country_input",
                )

            d_pref1, d_pref2 = st.columns([1.2, 2.3])
            with d_pref1:
                max_meal_budget = st.number_input(
                    f"Max per person per meal ({prefs.currency}, 0 = any)",
                    min_value=0.0,
                    max_value=500.0,
                    value=0.0,
                    step=5.0,
                    key="dining_max_budget_input",
                )
            with d_pref2:
                preferred_restaurant_style = st.text_input(
                    "Kind of restaurant or cuisine (optional)",
                    placeholder="e.g., pizzeria, local tavern, sushi, vegan, gluten-free, rooftop bar, street food",
                    key="dining_style_input",
                )

            if st.button(
                "Find places to eat",
                type="primary",
                key="find_restaurants_btn",
            ):
                if not dining_city.strip():
                    st.warning("Enter a city name first.")
                else:
                    try:
                        with st.spinner(f"Finding places to eat in {dining_city.strip()}..."):
                            dining_res = (
                                get_demo_restaurants(
                                    prefs, dining_city.strip(), dining_country.strip()
                                )
                                if use_demo_mode
                                else recommend_restaurants(
                                    prefs,
                                    dining_city.strip(),
                                    dining_country.strip(),
                                    max_meal_budget=(
                                        float(max_meal_budget) if max_meal_budget > 0 else None
                                    ),
                                    preferred_restaurant_style=preferred_restaurant_style.strip(),
                                )
                            )
                        st.session_state["dining_recommendations"] = dining_res
                    except Exception as exc:
                        st.error(f"Could not load dining recommendations: {exc}")

            if "dining_recommendations" in st.session_state:
                dining: DiningRecommendations = st.session_state["dining_recommendations"]
                st.divider()
                st.write(dining.dining_overview)

                all_prices = ["€ (Budget)", "€€ (Mid-Range)", "€€€ (Upscale)"]
                all_types = sorted({p.typology for p in dining.places})

                f_col1, f_col2 = st.columns(2)
                with f_col1:
                    selected_prices = st.multiselect(
                        "Price tier",
                        options=all_prices,
                        default=all_prices,
                        key="dining_price_filter",
                    )
                with f_col2:
                    selected_types = st.multiselect(
                        "Typology",
                        options=all_types,
                        default=all_types,
                        key="dining_type_filter",
                    )

                filtered_places = [
                    p
                    for p in dining.places
                    if p.price_tier in selected_prices and p.typology in selected_types
                ]

                if not filtered_places:
                    st.caption("No places match the current filters.")
                else:
                    grouped: dict[str, list] = {}
                    for place in filtered_places:
                        grouped.setdefault(place.typology, []).append(place)

                    for typology_name, spots in grouped.items():
                        st.markdown(f"#### {typology_name} ({len(spots)})")
                        r_cols = st.columns(2)
                        for r_idx, spot in enumerate(spots):
                            q = quote_plus(f"{spot.name} {dining.destination_label}")
                            maps_link = f"https://www.google.com/maps/search/?api=1&query={q}"
                            with r_cols[r_idx % 2]:
                                with st.container(border=True):
                                    st.markdown(
                                        f"**{spot.name}** · {spot.price_tier} · {spot.avg_cost_per_person}"
                                    )
                                    st.caption(f"{spot.neighborhood} · [Google Maps]({maps_link})")
                                    st.write(f"**Must-try:** {spot.must_try_dish}")
                                    st.write(spot.why_go)
                                    st.caption(spot.practical_note)

        # --- Sub-tab B: Weather, Currency & Museum Hours ---
        with sub_live:
            st.subheader(f"Live travel research — {sample_city}")
            st.caption("Check museum weekly closing days, historical weather for your travel dates, and live exchange rates.")

            q_col1, q_col2, q_col3 = st.columns(3)
            quick_mode = None
            quick_question = None

            with q_col1:
                if st.button(
                    f"Museum hours & closures ({sample_city})",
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
                    f"Typical weather ({sample_city})",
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
                    f"Convert {prefs.total_budget:,.0f} {prefs.currency} to {alt_currency}",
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
                "Source",
                options=[
                    "Web search (museum hours, ferries, local events)",
                    "Live APIs (historical weather & currency exchange)",
                ],
                horizontal=True,
            )
            c_q1, c_q2 = st.columns([4, 1])
            with c_q1:
                user_question = st.text_input(
                    "Ask a question",
                    placeholder=f"e.g., Are museums in {sample_city} open on Mondays? Or how much is 300 {prefs.currency} in JPY?",
                    label_visibility="collapsed",
                )
            with c_q2:
                ask_clicked = st.button("Search", use_container_width=True)

            question_to_run = quick_question or (user_question.strip() if ask_clicked else None)
            mode_to_run = quick_mode or (
                "web" if search_mode.startswith("Web") else "tools"
            )

            if question_to_run:
                if use_demo_mode or not has_valid_api_key():
                    st.warning("Disable Demo mode in the sidebar to run live research.")
                else:
                    try:
                        with st.spinner("Fetching live travel information..."):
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
                        st.error(f"Research error: {exc}")

            if "research_reply" in st.session_state:
                reply = st.session_state["research_reply"]
                with st.container(border=True):
                    st.markdown(reply.answer)

                with st.expander(f"Tools & sources used ({len(reply.tool_trace)})"):
                    if not reply.tool_trace:
                        st.caption("Answered directly without external tool calls.")
                    else:
                        for step_idx, trace in enumerate(reply.tool_trace, start=1):
                            st.markdown(
                                f"**Step {step_idx}:** `{trace['tool_name']}` · `{trace['arguments']}`"
                            )
                            st.json(trace["result"])

# --- TAB 6: ACCESSIBILITY, HEALTH & SAFETY ---
with tab_safety:
    if "trip_preferences" not in st.session_state:
        st.info("Save your trip details in **Preferences** first.")
    else:
        prefs = st.session_state["trip_preferences"]
        default_city_check = active_dest.city if active_dest else ""
        default_country_check = active_dest.country if active_dest else ""

        st.subheader("Accessibility, healthcare & safety")
        st.caption(
            "Mobility guidance for reduced walking ability, nearby hospitals on OpenStreetMap, recommended health insurance, and geopolitical context."
        )

        sc1, sc2, sc3 = st.columns([2, 1.5, 1.3])
        with sc1:
            check_city = st.text_input(
                "Destination city or island",
                value=default_city_check,
                placeholder="e.g., Costa Calma, Valencia, Tokyo",
                key="safety_city_input",
            )
        with sc2:
            check_country = st.text_input(
                "Country (optional)",
                value=default_country_check,
                placeholder="e.g., Spain, Japan, Croatia",
                key="safety_country_input",
            )
        with sc3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            gen_safety = st.button(
                "Generate report",
                type="primary",
                use_container_width=True,
            )

        if gen_safety:
            target_city = check_city.strip()
            if not target_city:
                st.warning("Enter a destination city first.")
            else:
                try:
                    with st.spinner(
                        f"Checking accessibility, hospitals & safety for {target_city}..."
                    ):
                        report = (
                            get_demo_safety_report(
                                prefs, active_dest, custom_city=target_city
                            )
                            if use_demo_mode
                            else generate_safety_and_accessibility_report(
                                prefs=prefs,
                                destination_name=target_city,
                                country_name=check_country.strip(),
                            )
                        )
                    st.session_state["safety_report"] = report
                except Exception as exc:
                    st.error(f"Could not generate report: {exc}")

        if "safety_report" in st.session_state:
            report: AccessibilityHealthSafetyReport = st.session_state["safety_report"]
            acc = report.accessibility
            health = report.health_and_insurance
            safe = report.safety_and_geopolitics

            st.divider()
            st.markdown(f"#### {report.destination_label}")

            b1, b2, b3 = st.columns(3)
            b1.metric("Accessibility", acc.overall_rating)
            b2.metric("Safety level", safe.safety_level)
            b3.metric("Emergency", health.emergency_numbers.split("(")[0].strip())

            # Mobility & Accessibility
            with st.container(border=True):
                st.markdown("#### Mobility & Accessibility")
                st.write(f"**Terrain & pavements:** {acc.terrain_and_pavement}")
                st.write(f"**Accessible transport:** {acc.accessible_transport}")
                a_col1, a_col2 = st.columns(2)
                with a_col1:
                    st.caption("STEP-FREE ATTRACTIONS & BEACHES")
                    for item in acc.accessible_attractions_and_beaches:
                        st.write(f"- {item}")
                with a_col2:
                    st.caption("PRACTICAL MOBILITY TIPS")
                    for tip in acc.practical_mobility_tips:
                        st.write(f"- {tip}")

            # Healthcare, Insurance & Hospitals
            h_col1, h_col2 = st.columns(2)
            with h_col1:
                with st.container(border=True):
                    st.markdown("#### Health Insurance & Care")
                    st.caption(f"EMERGENCY: {health.emergency_numbers}")
                    for ins in health.recommended_insurance:
                        st.write(f"- {ins}")
                    st.write(f"**Healthcare:** {health.healthcare_overview}")
                    st.caption(f"Pharmacies & meds: {health.pharmacy_and_medication_tips}")

            with h_col2:
                with st.container(border=True):
                    st.markdown("#### Nearby Hospitals & Clinics")
                    hosp_rows = []
                    for hosp in health.hospitals_and_clinics:
                        gmaps = f"https://www.google.com/maps/search/?api=1&query={hosp.latitude},{hosp.longitude}"
                        st.markdown(
                            f"- **{hosp.name}** ({hosp.facility_type}) — {hosp.note} · [Directions]({gmaps})"
                        )
                        hosp_rows.append(
                            {
                                "lat": hosp.latitude,
                                "lon": hosp.longitude,
                                "color": "#dc2626",
                            }
                        )
                    if hosp_rows:
                        st.map(
                            pd.DataFrame(hosp_rows),
                            latitude="lat",
                            longitude="lon",
                            color="color",
                            size=80,
                        )

            # Geopolitical & Safety
            with st.container(border=True):
                st.markdown("#### Geopolitical Situation & Safety")
                st.write(f"**Geopolitical overview:** {safe.geopolitical_summary}")
                st.write(f"**Street safety:** {safe.street_safety_and_scams}")
                st.write(f"**Environmental notes:** {safe.environmental_and_health_hazards}")
                st.caption(
                    "Verify official advisories before departure: "
                    "[Viaggiare Sicuri](https://www.viaggiaresicuri.it/) · "
                    "[UK FCDO](https://www.gov.uk/foreign-travel-advice) · "
                    "[US State Dept](https://travel.state.gov/content/travel/en/traveladvisories/traveladvisories.html)"
                )

            # Pet Travel & Veterinary Guide
            pet_info = getattr(report, "pet_travel", None)
            if pet_info is not None:
                st.markdown("#### Pet Travel & Veterinary Guide")
                pt_col1, pt_col2 = st.columns(2)
                with pt_col1:
                    with st.container(border=True):
                        st.markdown("**Entry, Transport & Pet-Friendly Spots**")
                        st.write(f"**Documents & vaccines:** {pet_info.entry_and_documents}")
                        st.write(f"**Transport rules:** {pet_info.local_transport_rules}")
                        st.caption("PET-FRIENDLY BEACHES, PARKS & WALKS")
                        for spot in pet_info.pet_friendly_spots:
                            st.write(f"- {spot}")
                        st.caption(f"Health & climate tip: {pet_info.vet_and_health_tips}")
                        q_vet = quote_plus(f"24h veterinary clinic {report.destination_label}")
                        q_fido = quote_plus(report.destination_label)
                        st.caption(
                            f"Helpful links: [EU Pet Travel Rules](https://europa.eu/youreurope/citizens/travel/carry/animal-plant/index_en.htm) · "
                            f"[BringFido](https://www.bringfido.com/search/?q={q_fido}) · "
                            f"[24h Vets on Google Maps](https://www.google.com/maps/search/?api=1&query={q_vet})"
                        )
                with pt_col2:
                    with st.container(border=True):
                        st.markdown("**Nearby Veterinary Clinics (OSM Verified)**")
                        vet_rows = []
                        for vet in pet_info.nearby_vets:
                            vmaps = f"https://www.google.com/maps/search/?api=1&query={vet.latitude},{vet.longitude}"
                            st.markdown(
                                f"- **{vet.name}** — {vet.note} · [Directions]({vmaps})"
                            )
                            vet_rows.append(
                                {
                                    "lat": vet.latitude,
                                    "lon": vet.longitude,
                                    "color": "#16a34a",
                                }
                            )
                        if vet_rows:
                            st.map(
                                pd.DataFrame(vet_rows),
                                latitude="lat",
                                longitude="lon",
                                color="color",
                                size=80,
                            )
