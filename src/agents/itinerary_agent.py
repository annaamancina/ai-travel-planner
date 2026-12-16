import json
from datetime import timedelta
from html import escape

from src.agents.llm_client import generate_structured
from src.maps import _trail_points, ground_itinerary_coordinates, waymarked_trails_url
from src.models import (
    ActivityOption,
    DayPlan,
    DestinationOption,
    HikingTrail,
    MapSpot,
    TrailWaypoint,
    TripGuideAndPacking,
    TripItinerary,
    TripPreferences,
)


def build_itinerary_prompt(
    prefs: TripPreferences,
    destination: DestinationOption,
    selected_activities: list[ActivityOption],
) -> str:
    """Create the prompt for Agent 3 (Personalized Day-by-Day Itinerary Builder)."""
    activities_text = "\n".join(
        f"- {a.title} ({a.category}, {a.recommended_time}, ~{a.duration_hours}h, "
        f"{prefs.currency} {a.estimated_cost_group:.0f})"
        for a in selected_activities
    ) or "- No specific activities pre-selected; choose the best highlights within budget."

    fixed_base = (
        destination.estimated_costs.transport
        + destination.estimated_costs.accommodation
        + destination.estimated_costs.food
    )
    activities_total = sum(a.estimated_cost_group for a in selected_activities)
    expected_total = fixed_base + activities_total

    calendar_days = "\n".join(
        f"- Day {i + 1}: {(prefs.start_date + timedelta(days=i)).strftime('%A, %Y-%m-%d')}"
        for i in range(prefs.trip_days)
    )

    if prefs.is_road_trip:
        pacing_rule = (
            f"3. TRUE JOURNEY ON THE ROAD (MANDATORY — DO NOT STAY IN ONLY 1 CITY): "
            f"You MUST move progressively across at least 3 to {min(prefs.trip_days, 6)} DIFFERENT towns, cities, and regions of {destination.country}! "
            f"Change overnight stays along the journey—do NOT base the user in a single city. "
            f"In `accommodation_recommendation`, list the sequence of overnight towns (e.g., 'Nights 1–2: Town A, Night 3: Town B, Nights 4–5: Town C')."
        )
        road_trip_instruction = (
            f"9. MULTI-STOP DRIVING LEGS (MANDATORY): Populate `road_trip_legs` with ONE entry per day (day_number 1 to {prefs.trip_days}) "
            f"showing a real continuous road-trip journey across {destination.country} (comfortable driving ~1.5 to 4.5h/day). "
            f"Every leg must have real towns for `from_place`, `to_place`, and `overnight_stay`, realistic `driving_km`, `driving_hours`, "
            f"`scenic_stops_on_the_way`, and GPS coordinates of `to_place`. Include car rental pickup/drop-off & fuel tips in `transport_plan`!"
        )
    else:
        pacing_rule = "3. Group nearby neighborhoods together so the schedule is realistic and not rushed."
        road_trip_instruction = "9. Leave `road_trip_legs` empty (`[]`) unless this is a multi-stop driving road trip."

    return f"""
You are an expert travel itinerary architect (Agent 3: Itinerary Builder).
Create a realistic, well-paced **{prefs.trip_days}-day {'multi-city journey on the road (car road trip across multiple towns & regions)' if prefs.is_road_trip else 'itinerary'}** for **{destination.city}, {destination.country}**.

EXACT TRAVEL CALENDAR (USE THESE REAL DAYS OF THE WEEK):
{calendar_days}

TRIP DETAILS:
- Travellers: {prefs.num_travellers} ({prefs.travel_group})
- Travelling with child/kids: {'YES (ages: ' + (prefs.children_ages or 'unspecified') + ') — pace days for a child (kid-friendly meals, breaks, manageable walks, stroller/family-friendly hikes)!' if prefs.travelling_with_kids else 'No'}
- Travelling with pets/animals: {'YES (' + (prefs.pet_details or 'pet/dog') + ') — prioritize pet-friendly stays, dog-friendly beaches/trails, outdoor restaurants, and pet transport rules!' if prefs.travelling_with_pets else 'No'}
- Departure city/airport: {prefs.departure_city}
- Dates: {prefs.start_date.isoformat()} to {prefs.end_date.isoformat()} ({prefs.trip_days} days)
- Total budget: {prefs.total_budget:.2f} {prefs.currency}
- Expected total with selected activities: ~{expected_total:.2f} {prefs.currency}
- Accommodation preference: {prefs.accommodation_preference}
- Transport preferences: {', '.join(prefs.transport_preferences)}
- Trip style: {', '.join(prefs.trip_types)}
- User's own custom trip idea: {prefs.custom_trip_idea or 'None'}
- Personal interests: {prefs.interests or 'Balanced experience'}
- Mobility / Accessibility needs: {'YES — prioritize step-free routes, wheelchair/reduced-mobility accessible attractions, minimal walking strain, and flat accessible paths instead of steep hikes!' if prefs.accessibility_needs else 'Standard mobility'}

USER'S SELECTED ACTIVITIES (MUST include all of these across the days):
{activities_text}

RULES:
1. Generate exactly {prefs.trip_days} day(s) in `days` (day_number 1 to {prefs.trip_days}). Include the day of the week in each day's `theme` (e.g., 'Monday: Historic Center & Sunset').
2. MUSEUM & ATTRACTION OPENING DAYS: Pay strict attention to the exact days of the week above! Never schedule a museum or landmark on its weekly closing day (for instance, many European museums close on Mondays or Tuesdays). Explicitly mention key opening/closing-day notes when recommending museums.
{pacing_rule}
4. Account for arrival on Day 1 and departure on Day {prefs.trip_days}.
5. Include specific local meal suggestions each day that fit the user's budget.
6. All cost numbers MUST be in {prefs.currency} for the whole group of {prefs.num_travellers} traveller(s).
7. Populate `map_spots` with 5 to 8 real, official OpenStreetMap-searchable place names in/around {destination.city}, {destination.country} (exact town names, beaches, miradors, plazas, or landmarks—never generic labels).
8. Populate `hiking_trails` with 2 to 4 real local trekking, coastal walk, or hiking paths near {destination.city}, {destination.country}. For EACH trail, provide a real searchable `start_point`, distance in km, duration, elevation gain, practical safety/gear tips, AND 4 to 7 ordered `route_waypoints` where EVERY waypoint `label` is a real, named, searchable local landmark, beach, peak, mirador, or village along the path (so our OpenStreetMap geocoder can snap every point accurately onto land).
{road_trip_instruction}
""".strip()


def build_itinerary(
    prefs: TripPreferences,
    destination: DestinationOption,
    selected_activities: list[ActivityOption],
) -> TripItinerary:
    """Call Gemini to assemble the itinerary, then snap all GPS points to real OpenStreetMap land coordinates."""
    prompt = build_itinerary_prompt(prefs, destination, selected_activities)
    itinerary = generate_structured(prompt, TripItinerary, temperature=0.6)
    return ground_itinerary_coordinates(itinerary, destination.city, destination.country)


def refine_itinerary(
    prefs: TripPreferences,
    destination: DestinationOption,
    current_itinerary: TripItinerary,
    change_request: str,
) -> TripItinerary:
    """Update an existing itinerary based on the user's requested changes."""
    prompt = f"""
You are an expert travel itinerary editor (Agent 3: Itinerary Refiner).
The user wants to modify their existing itinerary for **{destination.city}, {destination.country}**.

USER'S REQUESTED CHANGE:
"{change_request}"

TRIP CONSTRAINTS:
- Travellers: {prefs.num_travellers}
- Duration: {prefs.trip_days} days ({prefs.start_date.isoformat()} to {prefs.end_date.isoformat()})
- Total group budget: {prefs.total_budget:.2f} {prefs.currency}
- Accommodation: {prefs.accommodation_preference}
- Transport: {', '.join(prefs.transport_preferences)}

CURRENT ITINERARY (JSON):
{current_itinerary.model_dump_json(indent=2)}

RULES:
1. Apply the user's requested change faithfully while keeping the rest of the itinerary coherent.
2. Keep exactly {prefs.trip_days} days unless the user explicitly asked otherwise.
3. Update `map_spots`, `hiking_trails` (including 5-8 ordered `route_waypoints` per trail), and `estimated_final_total` if the change adds or removes locations/hikes/costs.
4. Keep all costs in {prefs.currency} for all {prefs.num_travellers} traveller(s).
""".strip()
    itinerary = generate_structured(prompt, TripItinerary, temperature=0.5)
    return ground_itinerary_coordinates(itinerary, destination.city, destination.country)


def get_demo_itinerary(
    prefs: TripPreferences,
    destination: DestinationOption,
    selected_activities: list[ActivityOption],
) -> TripItinerary:
    """Sample itinerary with map spots and hiking trails for Demo Mode."""
    city = destination.city
    days: list[DayPlan] = []
    for i in range(1, prefs.trip_days + 1):
        picked = (
            selected_activities[(i - 1) % len(selected_activities)].title
            if selected_activities
            else f"Explore {city}"
        )
        days.append(
            DayPlan(
                day_number=i,
                theme=f"Day {i}: {picked}",
                morning=f"Arrive / coffee & breakfast, then enjoy {picked}.",
                afternoon=f"Leisurely stroll through {city}'s historic center and local shops.",
                evening="Relaxed dinner at a neighborhood trattoria/bistro and evening walk.",
                meal_suggestions="Local bakery for breakfast, market lunch, authentic regional dinner.",
                estimated_day_cost=round(prefs.budget_per_day_total * 0.45, 0),
            )
        )

    final_total = (
        destination.estimated_costs.transport
        + destination.estimated_costs.accommodation
        + destination.estimated_costs.food
        + sum(a.estimated_cost_group for a in selected_activities)
    )

    return TripItinerary(
        title=f"{prefs.trip_days} Days in {city}, {destination.country}",
        overview=(
            f"Demo Mode: A relaxed {prefs.trip_days}-day itinerary for {prefs.num_travellers} "
            f"traveller(s) departing from {prefs.departure_city}, built around your selected activities."
        ),
        accommodation_recommendation=(
            f"Stay in a central, walkable neighborhood in a {prefs.accommodation_preference}."
        ),
        transport_plan=f"{destination.best_transport_option}; use local transit and walking once there.",
        days=days,
        packing_and_local_tips=[
            "Book top attractions online a few days ahead to skip queues.",
            "Wear comfortable walking shoes for cobblestone streets and coastal trails.",
            "Carry a reusable water bottle and check local transit passes.",
        ],
        estimated_final_total=round(final_total, 2),
        map_spots=[
            MapSpot(
                name=f"{city} Center",
                spot_type="Town / Stay",
                latitude=39.4699,
                longitude=-0.3763,
                note="Central base close to dining and transit.",
            ),
            MapSpot(
                name="Main Historic Landmark",
                spot_type="Landmark",
                latitude=39.4753,
                longitude=-0.3756,
                note="Iconic historic quarter and plazas.",
            ),
            MapSpot(
                name="Scenic Waterfront / Beach",
                spot_type="Beach / Nature",
                latitude=39.4765,
                longitude=-0.3230,
                note="Wide sandy promenade ideal for sunset.",
            ),
        ],
        hiking_trails=[
            HikingTrail(
                name=f"{city} Coastal & Park Loop",
                difficulty="Easy",
                distance_km=6.5,
                duration_hours=2.0,
                elevation_gain_m=80,
                start_point="Central Park / Waterfront entrance",
                highlights="Flat scenic path passing gardens, viewpoints, and the coast.",
                gear_and_safety_tip="Bring sun protection and at least 1L of water.",
                latitude=39.4620,
                longitude=-0.3550,
                route_waypoints=[
                    TrailWaypoint(label="Start: Park Entrance", latitude=39.4620, longitude=-0.3550),
                    TrailWaypoint(label="Garden Footbridge", latitude=39.4648, longitude=-0.3465),
                    TrailWaypoint(label="Harbor Overlook", latitude=39.4685, longitude=-0.3350),
                    TrailWaypoint(label="Beachfront Promenade", latitude=39.4740, longitude=-0.3245),
                    TrailWaypoint(label="Finish: Coastal Plaza", latitude=39.4770, longitude=-0.3290),
                ],
            ),
            HikingTrail(
                name="Panoramic Ridge Trail",
                difficulty="Moderate",
                distance_km=10.2,
                duration_hours=3.5,
                elevation_gain_m=340,
                start_point="Regional bus stop at the ridge trailhead",
                highlights="Sweeping panoramic views over the surrounding coastline and hills.",
                gear_and_safety_tip="Wear trail shoes with grip; start early to avoid midday heat.",
                latitude=39.5100,
                longitude=-0.4100,
                route_waypoints=[
                    TrailWaypoint(label="Start: Ridge Trailhead", latitude=39.5100, longitude=-0.4100),
                    TrailWaypoint(label="Pine Forest Saddle", latitude=39.5165, longitude=-0.4170),
                    TrailWaypoint(label="Lower Mirador", latitude=39.5230, longitude=-0.4220),
                    TrailWaypoint(label="Summit Cross", latitude=39.5290, longitude=-0.4190),
                    TrailWaypoint(label="Finish: Valley Loop Return", latitude=39.5140, longitude=-0.4080),
                ],
            ),
        ],
    )


def itinerary_to_markdown(
    prefs: TripPreferences,
    destination: DestinationOption,
    itinerary: TripItinerary,
    guide_pack: TripGuideAndPacking | None = None,
) -> str:
    """Format the TripItinerary (including hiking trails, packing & local guide) as Markdown."""
    lines = [
        f"# {itinerary.title}",
        "",
        f"**Travellers:** {prefs.num_travellers} | **Dates:** {prefs.start_date} to {prefs.end_date} ({prefs.trip_days} days)",
        f"**Departure:** {prefs.departure_city} | **Estimated Total:** {prefs.currency} {itinerary.estimated_final_total:,.0f} (Budget: {prefs.currency} {prefs.total_budget:,.0f})",
        "",
        "## Overview",
        itinerary.overview,
        "",
        "## Accommodation & Transport",
        f"- **Stay:** {itinerary.accommodation_recommendation}",
        f"- **Transport:** {itinerary.transport_plan}",
        "",
        "## Day-by-Day Schedule",
    ]
    for day in itinerary.days:
        lines.extend(
            [
                f"### Day {day.day_number}: {day.theme}",
                f"- **Morning:** {day.morning}",
                f"- **Afternoon:** {day.afternoon}",
                f"- **Evening:** {day.evening}",
                f"- **Meals:** {day.meal_suggestions}",
                f"- **Est. Day Spend:** {prefs.currency} {day.estimated_day_cost:,.0f}",
                "",
            ]
        )

    if itinerary.hiking_trails:
        lines.append("## Trekkings & Hiking Paths")
        for trail in itinerary.hiking_trails:
            maps_url = f"https://www.google.com/maps/search/?api=1&query={trail.latitude},{trail.longitude}"
            lines.extend(
                [
                    f"### {trail.name} ({trail.difficulty})",
                    f"- **Stats:** {trail.distance_km} km | ~{trail.duration_hours:g}h | +{trail.elevation_gain_m}m elevation",
                    f"- **Start Point:** {trail.start_point} ([Trailhead Map]({maps_url}))",
                    f"- **Highlights:** {trail.highlights}",
                    f"- **Gear & Safety:** {trail.gear_and_safety_tip}",
                    "",
                ]
            )

    lines.append("## Local Tips & Packing")
    for tip in itinerary.packing_and_local_tips:
        lines.append(f"- {tip}")

    if guide_pack is not None:
        lines.extend(["", "## Packing Checklist (By Priority)", "### Essential (Must-Have)"])
        for item in guide_pack.packing.essential:
            lines.append(f"- [ ] {item}")
        lines.append("### Very Useful")
        for item in guide_pack.packing.useful:
            lines.append(f"- [ ] {item}")
        lines.append("### Optional / Nice-to-Have")
        for item in guide_pack.packing.optional:
            lines.append(f"- [ ] {item}")

        lines.extend(["", f"## Local Culture Guide: {guide_pack.destination_label}", "### Curiosities & Fun Facts"])
        for fact in guide_pack.guide.curiosities:
            lines.append(f"- {fact}")
        lines.append("### Typical Food & Drinks")
        for food in guide_pack.guide.typical_food_and_drinks:
            lines.append(f"- **{food.name}:** {food.description}")
        lines.append("### Authentic Souvenirs")
        for suv in guide_pack.guide.typical_souvenirs:
            lines.append(f"- **{suv.name}:** {suv.why_special}")
        lines.append("### Local Etiquette & Habits")
        for habit in guide_pack.guide.local_etiquette_and_tips:
            lines.append(f"- {habit}")

    return "\n".join(lines)


def itinerary_to_printable_html(
    prefs: TripPreferences,
    destination: DestinationOption,
    itinerary: TripItinerary,
    guide_pack: TripGuideAndPacking | None = None,
) -> str:
    """Create a clean, print-ready HTML guide (open in browser and press Ctrl+P to print)."""
    days_html = []
    for day in itinerary.days:
        days_html.append(
            f"""
            <div class="card">
                <h3>Day {day.day_number}: {escape(day.theme)} <span class="badge">{escape(prefs.currency)} {day.estimated_day_cost:,.0f}</span></h3>
                <p><strong>Morning:</strong> {escape(day.morning)}</p>
                <p><strong>Afternoon:</strong> {escape(day.afternoon)}</p>
                <p><strong>Evening:</strong> {escape(day.evening)}</p>
                <p><strong>Meals:</strong> {escape(day.meal_suggestions)}</p>
            </div>
            """
        )

    trails_html = []
    trail_map_scripts = []
    for t_idx, trail in enumerate(itinerary.hiking_trails):
        maps_url = f"https://www.google.com/maps/search/?api=1&query={trail.latitude},{trail.longitude}"
        wm_url = waymarked_trails_url(trail)
        pts = _trail_points(trail)
        map_div_id = f"print_trail_map_{t_idx}"
        wp_legend = " → ".join(
            f"<strong>{i + 1}.</strong> {escape(p['label'])}"
            for i, p in enumerate(pts)
        )
        trails_html.append(
            f"""
            <div class="card trail-card">
                <h3>🥾 {escape(trail.name)} <span class="badge">{escape(trail.difficulty)}</span></h3>
                <p><strong>Distance:</strong> {trail.distance_km} km &nbsp;|&nbsp; <strong>Duration:</strong> ~{trail.duration_hours:g}h &nbsp;|&nbsp; <strong>Elevation Gain:</strong> +{trail.elevation_gain_m} m</p>
                <p><strong>Start Point:</strong> {escape(trail.start_point)} (<a href="{maps_url}">Google Maps</a> &bull; <a href="{wm_url}">Official Hiking Map</a>)</p>
                <div id="{map_div_id}" class="trail-map"></div>
                <p class="wp-legend"><strong>Route Waypoints:</strong> {wp_legend}</p>
                <p><strong>Highlights:</strong> {escape(trail.highlights)}</p>
                <p><strong>Gear & Safety:</strong> {escape(trail.gear_and_safety_tip)}</p>
            </div>
            """
        )
        trail_map_scripts.append(f"renderTrailMap('{map_div_id}', {json.dumps(pts)});")

    spots_rows = []
    for spot in itinerary.map_spots:
        maps_url = f"https://www.google.com/maps/search/?api=1&query={spot.latitude},{spot.longitude}"
        spots_rows.append(
            f"<tr><td>{escape(spot.name)}</td><td>{escape(spot.spot_type)}</td><td>{escape(spot.note)}</td><td><a href='{maps_url}'>{spot.latitude:.4f}, {spot.longitude:.4f}</a></td></tr>"
        )

    tips_html = "".join(f"<li>{escape(tip)}</li>" for tip in itinerary.packing_and_local_tips)

    guide_section_html = ""
    if guide_pack is not None:
        ess_li = "".join(f"<li>☐ {escape(x)}</li>" for x in guide_pack.packing.essential)
        use_li = "".join(f"<li>☐ {escape(x)}</li>" for x in guide_pack.packing.useful)
        opt_li = "".join(f"<li>☐ {escape(x)}</li>" for x in guide_pack.packing.optional)
        cur_li = "".join(f"<li>{escape(x)}</li>" for x in guide_pack.guide.curiosities)
        food_li = "".join(
            f"<li><strong>{escape(f.name)}:</strong> {escape(f.description)}</li>"
            for f in guide_pack.guide.typical_food_and_drinks
        )
        suv_li = "".join(
            f"<li><strong>{escape(s.name)}:</strong> {escape(s.why_special)}</li>"
            for s in guide_pack.guide.typical_souvenirs
        )
        eti_li = "".join(
            f"<li>{escape(x)}</li>" for x in guide_pack.guide.local_etiquette_and_tips
        )
        guide_section_html = f"""
  <h2>🎒 Printable Packing Checklist (By Priority)</h2>
  <div class="card">
    <h3>🔴 Essential (Must-Have)</h3>
    <ul class="checklist">{ess_li}</ul>
    <h3>🟡 Very Useful</h3>
    <ul class="checklist">{use_li}</ul>
    <h3>🟢 Optional / Nice-to-Have</h3>
    <ul class="checklist">{opt_li}</ul>
  </div>

  <h2>📖 Local Culture & Discovery Guide — {escape(guide_pack.destination_label)}</h2>
  <div class="card">
    <h3>✨ Curiosities & Fun Facts</h3>
    <ul>{cur_li}</ul>
    <h3>🍽️ Typical Food & Drinks</h3>
    <ul>{food_li}</ul>
    <h3>🎁 Authentic Souvenirs</h3>
    <ul>{suv_li}</ul>
    <h3>🤝 Local Etiquette & Tips</h3>
    <ul>{eti_li}</ul>
  </div>
"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{escape(itinerary.title)}</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #1e293b; max-width: 850px; margin: 24px auto; padding: 0 20px; line-height: 1.5; }}
  h1 {{ margin-bottom: 4px; color: #0f172a; }}
  h2 {{ margin-top: 28px; border-bottom: 2px solid #e2e8f0; padding-bottom: 6px; color: #0f172a; }}
  .meta {{ color: #475569; font-size: 0.95rem; margin-bottom: 18px; }}
  .card {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px 16px; margin-bottom: 14px; page-break-inside: avoid; }}
  .trail-card {{ border-left: 4px solid #16a34a; background: #f8fafc; }}
  .trail-map {{ width: 100%; height: 300px; border-radius: 6px; border: 1px solid #94a3b8; margin: 10px 0; }}
  .wp-legend {{ font-size: 0.9rem; color: #334155; }}
  .wp-badge {{ background: #dc2626; color: #fff; border: 2px solid #fff; border-radius: 50%; width: 22px; height: 22px; line-height: 18px; text-align: center; font-weight: 700; font-size: 11px; }}
  .wp-start {{ background: #16a34a; }}
  .wp-end {{ background: #1d4ed8; }}
  .badge {{ float: right; background: #e2e8f0; color: #0f172a; padding: 2px 8px; border-radius: 12px; font-size: 0.85rem; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 0.92rem; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; }}
  th {{ background: #f1f5f9; }}
  .checklist {{ list-style: none; padding-left: 4px; }}
  .checklist li {{ margin-bottom: 4px; }}
  .print-btn {{ background: #2563eb; color: white; border: none; padding: 10px 16px; border-radius: 6px; cursor: pointer; font-size: 1rem; margin-bottom: 16px; }}
  @media print {{
    .print-btn {{ display: none; }}
    body {{ margin: 0; max-width: 100%; }}
  }}
</style>
</head>
<body>
  <button class="print-btn" onclick="window.print()">🖨️ Print This Guide / Save as PDF</button>
  <h1>{escape(itinerary.title)}</h1>
  <div class="meta">
    <strong>Destination:</strong> {escape(destination.city)}, {escape(destination.country)} &nbsp;|&nbsp;
    <strong>Dates:</strong> {prefs.start_date} to {prefs.end_date} ({prefs.trip_days} days) &nbsp;|&nbsp;
    <strong>Travellers:</strong> {prefs.num_travellers} &nbsp;|&nbsp;
    <strong>Est. Total:</strong> {escape(prefs.currency)} {itinerary.estimated_final_total:,.0f}
  </div>
  <p>{escape(itinerary.overview)}</p>
  <div class="card">
    <p><strong>🏨 Accommodation:</strong> {escape(itinerary.accommodation_recommendation)}</p>
    <p><strong>🚆 Transport Plan:</strong> {escape(itinerary.transport_plan)}</p>
  </div>

  <h2>📅 Day-by-Day Itinerary</h2>
  {''.join(days_html)}

  {f"<h2>🥾 Trekkings & Hiking Paths (Printable Field Guide)</h2>{''.join(trails_html)}" if trails_html else ""}

  {f"<h2>🗺️ Key Map Spots & GPS Coordinates</h2><table><thead><tr><th>Spot</th><th>Type</th><th>Notes</th><th>GPS / Maps</th></tr></thead><tbody>{''.join(spots_rows)}</tbody></table>" if spots_rows else ""}

  {guide_section_html}

  <h2>🎒 Quick Trip Tips</h2>
  <ul>{tips_html}</ul>

  <script>
    function renderTrailMap(divId, points) {{
      const map = L.map(divId, {{ scrollWheelZoom: false }});
      L.tileLayer('https://{{s}}.tile.opentopomap.org/{{z}}/{{x}}/{{y}}.png', {{
        maxZoom: 17,
        attribution: '&copy; OpenStreetMap | OpenTopoMap'
      }}).addTo(map);
      L.tileLayer('https://tile.waymarkedtrails.org/hiking/{{z}}/{{x}}/{{y}}.png', {{
        maxZoom: 18,
        opacity: 0.75
      }}).addTo(map);
      const latlngs = points.map(p => [p.lat, p.lon]);
      if (latlngs.length > 1) {{
        L.polyline(latlngs, {{ color: '#dc2626', weight: 4, opacity: 0.9, dashArray: '8, 6' }}).addTo(map);
      }}
      points.forEach((p, idx) => {{
        const cls = idx === 0 ? 'wp-badge wp-start' : (idx === points.length - 1 && points.length > 1 ? 'wp-badge wp-end' : 'wp-badge');
        const icon = L.divIcon({{ className: '', html: `<div class="${{cls}}">${{idx + 1}}</div>`, iconSize: [22, 22], iconAnchor: [11, 11] }});
        L.marker([p.lat, p.lon], {{ icon }}).bindPopup(`<strong>${{idx + 1}}. ${{p.label}}</strong>`).addTo(map);
      }});
      if (latlngs.length > 1) {{ map.fitBounds(latlngs, {{ padding: [24, 24] }}); }}
      else {{ map.setView(latlngs[0], 14); }}
    }}
    {' '.join(trail_map_scripts)}
  </script>
</body>
</html>
"""
