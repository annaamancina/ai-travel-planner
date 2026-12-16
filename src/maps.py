import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from html import escape
from urllib.parse import quote_plus

import requests

from src.models import (
    AccessibilityHealthSafetyReport,
    HikingTrail,
    HospitalInfo,
    MapSpot,
    RoadTripLeg,
    TrailWaypoint,
    TripItinerary,
)

HTTP_HEADERS = {"User-Agent": "AITravelPlannerLearningApp/1.0"}


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in km between two GPS coordinates (Haversine)."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(a, 1.0)))


def _clean_place_query(label: str) -> str:
    """Strip prefixes like 'Start:' or 'Finish:' so geocoders match the real place name."""
    cleaned = re.sub(
        r"^(start|finish|end|trailhead|waypoint\s*\d*)\s*[:\-–]\s*",
        "",
        label.strip(),
        flags=re.IGNORECASE,
    )
    return cleaned.strip()


def _geocode_with_nominatim(
    query: str,
    ref_lat: float | None = None,
    ref_lon: float | None = None,
    max_km: float | None = None,
    session: requests.Session | None = None,
) -> tuple[float, float] | None:
    """Fast OpenStreetMap Nominatim geocoder bounded near the destination."""
    params: dict[str, object] = {"q": query, "format": "json", "limit": 3}
    if ref_lat is not None and ref_lon is not None:
        delta = 0.75
        params["viewbox"] = (
            f"{ref_lon - delta},{ref_lat + delta},{ref_lon + delta},{ref_lat - delta}"
        )
        params["bounded"] = 1

    client = session or requests
    try:
        resp = client.get(
            "https://nominatim.openstreetmap.org/search",
            params=params,
            headers=HTTP_HEADERS,
            timeout=3.0,
        )
        resp.raise_for_status()
        items = resp.json() or []
    except Exception:
        return None

    for item in items:
        lat, lon = float(item["lat"]), float(item["lon"])
        if (
            max_km is not None
            and ref_lat is not None
            and ref_lon is not None
            and _distance_km(ref_lat, ref_lon, lat, lon) > max_km
        ):
            continue
        return (lat, lon)
    return None


def geocode_near(
    place_name: str,
    city: str,
    country: str,
    ref_lat: float,
    ref_lon: float,
    max_km: float = 80.0,
    session: requests.Session | None = None,
) -> tuple[float, float] | None:
    """Resolve a place name to verified OpenStreetMap land coordinates quickly (~0.3s)."""
    clean = _clean_place_query(place_name)
    if len(clean) < 2:
        return None

    hit = _geocode_with_nominatim(
        clean, ref_lat, ref_lon, max_km=max_km, session=session
    )
    if hit is not None:
        return hit

    if city.lower() not in clean.lower():
        return _geocode_with_nominatim(
            f"{clean}, {city}", ref_lat, ref_lon, max_km=max_km, session=session
        )
    return None


def ground_itinerary_coordinates(
    itinerary: TripItinerary,
    city: str,
    country: str,
) -> TripItinerary:
    """Replace LLM-guessed GPS coordinates with real OpenStreetMap land coordinates fast."""
    session = requests.Session()
    session.headers.update(HTTP_HEADERS)

    center = _geocode_with_nominatim(f"{city}, {country}", session=session)
    if center is None:
        return itinerary

    ref_lat, ref_lon = center

    # Collect unique place names to geocode cleanly in parallel
    queries_to_resolve: set[str] = set()
    for spot in itinerary.map_spots:
        queries_to_resolve.add(spot.name)
    for trail in itinerary.hiking_trails:
        queries_to_resolve.add(trail.start_point)
        queries_to_resolve.add(trail.name)
        for wp in getattr(trail, "route_waypoints", None) or []:
            queries_to_resolve.add(wp.label)
    for leg in getattr(itinerary, "road_trip_legs", None) or []:
        queries_to_resolve.add(leg.to_place)

    resolved: dict[str, tuple[float, float] | None] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            name: pool.submit(
                geocode_near, name, city, country, ref_lat, ref_lon, 900.0, session
            )
            for name in queries_to_resolve
        }
        for name, fut in futures.items():
            try:
                resolved[name] = fut.result(timeout=4)
            except Exception:
                resolved[name] = None

    # 1. Ground all MapSpots onto real land coordinates
    grounded_spots: list[MapSpot] = []
    for spot in itinerary.map_spots:
        hit = resolved.get(spot.name)
        if hit is not None:
            grounded_spots.append(
                spot.model_copy(update={"latitude": hit[0], "longitude": hit[1]})
            )
    if not grounded_spots:
        grounded_spots.append(
            MapSpot(
                name=f"{city}, {country}",
                spot_type="Town / Stay",
                latitude=ref_lat,
                longitude=ref_lon,
                note=f"Verified center of {city}.",
            )
        )

    # 2. Ground each HikingTrail trailhead and its ordered waypoints
    grounded_trails: list[HikingTrail] = []
    for trail in itinerary.hiking_trails:
        trail_hit = resolved.get(trail.start_point) or resolved.get(trail.name)
        t_lat, t_lon = trail_hit if trail_hit is not None else (ref_lat, ref_lon)

        grounded_wps: list[TrailWaypoint] = []
        for wp in getattr(trail, "route_waypoints", None) or []:
            wp_hit = resolved.get(wp.label)
            if wp_hit is not None and _distance_km(t_lat, t_lon, wp_hit[0], wp_hit[1]) <= 45.0:
                grounded_wps.append(
                    wp.model_copy(update={"latitude": wp_hit[0], "longitude": wp_hit[1]})
                )

        if not grounded_wps:
            grounded_wps.append(
                TrailWaypoint(
                    label=f"Start: {trail.start_point}",
                    latitude=t_lat,
                    longitude=t_lon,
                )
            )
        else:
            t_lat, t_lon = grounded_wps[0].latitude, grounded_wps[0].longitude

        grounded_trails.append(
            trail.model_copy(
                update={
                    "latitude": t_lat,
                    "longitude": t_lon,
                    "route_waypoints": grounded_wps,
                }
            )
        )

    # 3. Ground Road Trip Legs onto real town coordinates
    grounded_legs: list[RoadTripLeg] = []
    for leg in getattr(itinerary, "road_trip_legs", None) or []:
        leg_hit = resolved.get(leg.to_place)
        if leg_hit is not None:
            grounded_legs.append(
                leg.model_copy(update={"latitude": leg_hit[0], "longitude": leg_hit[1]})
            )
        else:
            grounded_legs.append(leg)

    return itinerary.model_copy(
        update={
            "map_spots": grounded_spots,
            "hiking_trails": grounded_trails,
            "road_trip_legs": grounded_legs,
        }
    )


def ground_hospital_coordinates(
    report: AccessibilityHealthSafetyReport,
    city: str,
    country: str,
) -> AccessibilityHealthSafetyReport:
    """Snap hospital & clinic pins in the Health & Safety report to real OpenStreetMap land coordinates."""
    session = requests.Session()
    session.headers.update(HTTP_HEADERS)
    center = _geocode_with_nominatim(f"{city}, {country}", session=session)
    if center is None:
        return report

    ref_lat, ref_lon = center
    grounded_hospitals: list[HospitalInfo] = []
    for hosp in report.health_and_insurance.hospitals_and_clinics:
        hit = geocode_near(
            hosp.name, city, country, ref_lat, ref_lon, max_km=90.0, session=session
        )
        if hit is not None:
            grounded_hospitals.append(
                hosp.model_copy(update={"latitude": hit[0], "longitude": hit[1]})
            )
        else:
            # Keep the entry if its coordinate is reasonably close; otherwise snap to town center
            if _distance_km(ref_lat, ref_lon, hosp.latitude, hosp.longitude) <= 90.0:
                grounded_hospitals.append(hosp)
            else:
                grounded_hospitals.append(
                    hosp.model_copy(update={"latitude": ref_lat, "longitude": ref_lon})
                )

    updated_health = report.health_and_insurance.model_copy(
        update={"hospitals_and_clinics": grounded_hospitals}
    )

    updated_pet = report.pet_travel
    if updated_pet is not None and updated_pet.nearby_vets:
        grounded_vets: list[HospitalInfo] = []
        for vet in updated_pet.nearby_vets:
            vhit = geocode_near(
                vet.name, city, country, ref_lat, ref_lon, max_km=90.0, session=session
            )
            if vhit is not None:
                grounded_vets.append(
                    vet.model_copy(update={"latitude": vhit[0], "longitude": vhit[1]})
                )
            elif _distance_km(ref_lat, ref_lon, vet.latitude, vet.longitude) <= 90.0:
                grounded_vets.append(vet)
            else:
                grounded_vets.append(
                    vet.model_copy(update={"latitude": ref_lat, "longitude": ref_lon})
                )
        updated_pet = updated_pet.model_copy(update={"nearby_vets": grounded_vets})

    return report.model_copy(
        update={
            "health_and_insurance": updated_health,
            "pet_travel": updated_pet,
        }
    )


def _trail_points(trail: HikingTrail) -> list[dict]:
    """Return ordered waypoint dicts, falling back to the trailhead if none exist."""
    waypoints = getattr(trail, "route_waypoints", None) or []
    if waypoints:
        return [
            {
                "label": wp.label,
                "lat": wp.latitude,
                "lon": wp.longitude,
            }
            for wp in waypoints
        ]
    return [
        {
            "label": f"Start: {trail.start_point}",
            "lat": trail.latitude,
            "lon": trail.longitude,
        }
    ]


def build_trail_map_html(
    trail: HikingTrail,
    map_id: str = "trail_map",
    height_px: int = 320,
) -> str:
    """Build a standalone interactive Leaflet + OpenTopoMap trail route map (no API key needed)."""
    points = _trail_points(trail)
    points_json = json.dumps(points)
    safe_id = escape(map_id)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  html, body {{ margin: 0; padding: 0; font-family: sans-serif; }}
  #{safe_id} {{ width: 100%; height: {height_px}px; border-radius: 8px; border: 1px solid #cbd5e1; }}
  .wp-badge {{
    background: #dc2626;
    color: #fff;
    border: 2px solid #fff;
    border-radius: 50%;
    width: 22px;
    height: 22px;
    line-height: 18px;
    text-align: center;
    font-weight: 700;
    font-size: 11px;
    box-shadow: 0 1px 4px rgba(0,0,0,0.4);
  }}
  .wp-start {{ background: #16a34a; }}
  .wp-end {{ background: #1d4ed8; }}
</style>
</head>
<body>
<div id="{safe_id}"></div>
<script>
  const points = {points_json};
  const map = L.map('{safe_id}', {{ scrollWheelZoom: false }});

  // Topographic hiking map tiles with contour lines (fallback to standard OSM if needed)
  const topo = L.tileLayer('https://{{s}}.tile.opentopomap.org/{{z}}/{{x}}/{{y}}.png', {{
    maxZoom: 17,
    attribution: 'Map data: &copy; OpenStreetMap contributors, SRTM | Style: &copy; OpenTopoMap'
  }});
  const osm = L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
    maxZoom: 19,
    attribution: '&copy; OpenStreetMap contributors'
  }});
  // Official Waymarked Trails hiking path overlay!
  const hikingOverlay = L.tileLayer('https://tile.waymarkedtrails.org/hiking/{{z}}/{{x}}/{{y}}.png', {{
    maxZoom: 18,
    opacity: 0.75,
    attribution: 'Trails: &copy; Waymarked Trails'
  }});

  topo.addTo(map);
  hikingOverlay.addTo(map);
  L.control.layers({{ 'Topo Map': topo, 'Street Map': osm }}, {{ 'Official Hiking Paths': hikingOverlay }}).addTo(map);

  const latlngs = points.map(p => [p.lat, p.lon]);

  if (latlngs.length > 1) {{
    L.polyline(latlngs, {{
      color: '#dc2626',
      weight: 4,
      opacity: 0.9,
      dashArray: '8, 6'
    }}).addTo(map);
  }}

  points.forEach((p, idx) => {{
    const isStart = idx === 0;
    const isEnd = idx === points.length - 1 && points.length > 1;
    const cls = isStart ? 'wp-badge wp-start' : (isEnd ? 'wp-badge wp-end' : 'wp-badge');
    const icon = L.divIcon({{
      className: '',
      html: `<div class="${{cls}}">${{idx + 1}}</div>`,
      iconSize: [22, 22],
      iconAnchor: [11, 11]
    }});
    L.marker([p.lat, p.lon], {{ icon }})
      .bindPopup(`<strong>${{idx + 1}}. ${{p.label}}</strong><br/>${{p.lat.toFixed(4)}}, ${{p.lon.toFixed(4)}}`)
      .addTo(map);
  }});

  if (latlngs.length > 1) {{
    map.fitBounds(latlngs, {{ padding: [28, 28] }});
  }} else {{
    map.setView(latlngs[0], 14);
  }}
</script>
</body>
</html>
"""


def waymarked_trails_url(trail: HikingTrail) -> str:
    """Return a direct link to the official OpenStreetMap Waymarked Hiking Trails map."""
    return f"https://hiking.waymarkedtrails.org/#?map=13.0/{trail.latitude:.4f}/{trail.longitude:.4f}"


def build_trail_gpx(trail: HikingTrail) -> str:
    """Generate a standard GPX 1.1 XML file ready to import into Komoot, AllTrails, or Organic Maps."""
    points = _trail_points(trail)
    wpt_lines = []
    trkpt_lines = []

    for idx, p in enumerate(points, start=1):
        label = escape(f"{idx}. {p['label']}")
        lat = f"{p['lat']:.6f}"
        lon = f"{p['lon']:.6f}"
        wpt_lines.append(
            f'  <wpt lat="{lat}" lon="{lon}">\n'
            f"    <name>{label}</name>\n"
            f"  </wpt>"
        )
        trkpt_lines.append(f'      <trkpt lat="{lat}" lon="{lon}"></trkpt>')

    trail_name = escape(trail.name)
    trail_desc = escape(
        f"{trail.difficulty} | {trail.distance_km} km | ~{trail.duration_hours:g}h | +{trail.elevation_gain_m}m"
    )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<gpx version="1.1" creator="AI Travel Planner" '
        'xmlns="http://www.topografix.com/GPX/1/1">\n'
        "  <metadata>\n"
        f"    <name>{trail_name}</name>\n"
        f"    <desc>{trail_desc}</desc>\n"
        "  </metadata>\n"
        + "\n".join(wpt_lines)
        + "\n  <trk>\n"
        f"    <name>{trail_name}</name>\n"
        f"    <desc>{trail_desc}</desc>\n"
        "    <trkseg>\n"
        + "\n".join(trkpt_lines)
        + "\n    </trkseg>\n"
        "  </trk>\n"
        "</gpx>\n"
    )


def google_maps_route_url(legs: list[RoadTripLeg], country: str = "") -> str:
    """Build a 1-click Google Maps multi-stop driving directions URL."""
    if not legs:
        return "https://www.google.com/maps"
    suffix = f", {country}" if country else ""
    stops = [legs[0].from_place + suffix]
    for leg in legs:
        dest_name = leg.to_place + suffix
        if dest_name != stops[-1]:
            stops.append(dest_name)
    origin = quote_plus(stops[0])
    destination = quote_plus(stops[-1])
    if len(stops) > 2:
        waypoints = "|".join(quote_plus(s) for s in stops[1:-1][:9])
        return f"https://www.google.com/maps/dir/?api=1&origin={origin}&destination={destination}&waypoints={waypoints}&travelmode=driving"
    return f"https://www.google.com/maps/dir/?api=1&origin={origin}&destination={destination}&travelmode=driving"


def build_road_trip_map_html(
    legs: list[RoadTripLeg],
    map_id: str = "road_trip_map",
    height_px: int = 380,
) -> str:
    """Render an interactive Leaflet road-trip map connecting all overnight stops in order."""
    points = [
        {
            "day": leg.day_number,
            "label": f"Day {leg.day_number}: {leg.to_place}",
            "detail": f"{leg.from_place} → {leg.to_place} ({leg.driving_km:.0f} km, ~{leg.driving_hours:g}h)",
            "lat": leg.latitude,
            "lon": leg.longitude,
        }
        for leg in legs
    ]
    points_json = json.dumps(points)
    safe_id = escape(map_id)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  html, body {{ margin: 0; padding: 0; font-family: sans-serif; }}
  #{safe_id} {{ width: 100%; height: {height_px}px; border-radius: 10px; border: 1px solid #cbd5e1; }}
  .rt-badge {{
    background: #1d4ed8;
    color: #fff;
    border: 2px solid #fff;
    border-radius: 50%;
    width: 24px;
    height: 24px;
    line-height: 20px;
    text-align: center;
    font-weight: 700;
    font-size: 11px;
    box-shadow: 0 2px 5px rgba(0,0,0,0.35);
  }}
  .rt-start {{ background: #16a34a; }}
  .rt-end {{ background: #9b2c2c; }}
</style>
</head>
<body>
<div id="{safe_id}"></div>
<script>
  const points = {points_json};
  const map = L.map('{safe_id}', {{ scrollWheelZoom: false }});
  L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
    maxZoom: 18,
    attribution: '&copy; OpenStreetMap contributors'
  }}).addTo(map);

  const latlngs = points.map(p => [p.lat, p.lon]);
  if (latlngs.length > 1) {{
    L.polyline(latlngs, {{ color: '#1d4ed8', weight: 4, opacity: 0.85 }}).addTo(map);
  }}
  points.forEach((p, idx) => {{
    const cls = idx === 0 ? 'rt-badge rt-start' : (idx === points.length - 1 && points.length > 1 ? 'rt-badge rt-end' : 'rt-badge');
    const icon = L.divIcon({{
      className: '',
      html: `<div class="${{cls}}">${{p.day}}</div>`,
      iconSize: [24, 24],
      iconAnchor: [12, 12]
    }});
    L.marker([p.lat, p.lon], {{ icon }})
      .bindPopup(`<strong>${{p.label}}</strong><br/>${{p.detail}}`)
      .addTo(map);
  }});
  if (latlngs.length > 1) {{
    map.fitBounds(latlngs, {{ padding: [32, 32] }});
  }} else if (latlngs.length === 1) {{
    map.setView(latlngs[0], 9);
  }}
</script>
</body>
</html>
"""
