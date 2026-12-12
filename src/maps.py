import json
import math
import re
from html import escape

import requests

from src.models import (
    AccessibilityHealthSafetyReport,
    HikingTrail,
    HospitalInfo,
    MapSpot,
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


def _geocode_with_photon(
    query: str,
    ref_lat: float | None = None,
    ref_lon: float | None = None,
    max_km: float | None = None,
) -> tuple[float, float] | None:
    """Look up a real OpenStreetMap land coordinate using Komoot's Photon API."""
    params: dict[str, object] = {"q": query, "limit": 5}
    if ref_lat is not None and ref_lon is not None:
        params["lat"] = ref_lat
        params["lon"] = ref_lon

    try:
        resp = requests.get(
            "https://photon.komoot.io/api/",
            params=params,
            headers=HTTP_HEADERS,
            timeout=6,
        )
        resp.raise_for_status()
        features = resp.json().get("features") or []
    except Exception:
        return None

    for feat in features:
        coords = (feat.get("geometry") or {}).get("coordinates")
        if not coords or len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        if (
            max_km is not None
            and ref_lat is not None
            and ref_lon is not None
            and _distance_km(ref_lat, ref_lon, lat, lon) > max_km
        ):
            continue
        return (lat, lon)
    return None


def _geocode_with_nominatim(
    query: str,
    ref_lat: float | None = None,
    ref_lon: float | None = None,
    max_km: float | None = None,
) -> tuple[float, float] | None:
    """Fallback OpenStreetMap Nominatim geocoder bounded near the destination."""
    params: dict[str, object] = {"q": query, "format": "json", "limit": 3}
    if ref_lat is not None and ref_lon is not None:
        delta = 0.75
        params["viewbox"] = (
            f"{ref_lon - delta},{ref_lat + delta},{ref_lon + delta},{ref_lat - delta}"
        )
        params["bounded"] = 1

    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params=params,
            headers=HTTP_HEADERS,
            timeout=6,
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
) -> tuple[float, float] | None:
    """Resolve a place name to verified OpenStreetMap land coordinates near the destination."""
    clean = _clean_place_query(place_name)
    if len(clean) < 2:
        return None

    for query in (clean, f"{clean}, {city}", f"{clean}, {country}"):
        hit = _geocode_with_photon(query, ref_lat, ref_lon, max_km=max_km)
        if hit is not None:
            return hit

    return _geocode_with_nominatim(clean, ref_lat, ref_lon, max_km=max_km)


def ground_itinerary_coordinates(
    itinerary: TripItinerary,
    city: str,
    country: str,
) -> TripItinerary:
    """Replace LLM-guessed GPS coordinates with real OpenStreetMap land coordinates."""
    center = _geocode_with_photon(f"{city}, {country}") or _geocode_with_nominatim(
        f"{city}, {country}"
    )
    if center is None:
        return itinerary

    ref_lat, ref_lon = center

    # 1. Ground all MapSpots onto real land coordinates
    grounded_spots: list[MapSpot] = []
    for spot in itinerary.map_spots:
        hit = geocode_near(spot.name, city, country, ref_lat, ref_lon, max_km=80.0)
        if hit is not None:
            grounded_spots.append(
                spot.model_copy(update={"latitude": hit[0], "longitude": hit[1]})
            )
    # Always ensure at least the destination center pin exists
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
        trail_hit = (
            geocode_near(trail.start_point, city, country, ref_lat, ref_lon, max_km=80.0)
            or geocode_near(trail.name, city, country, ref_lat, ref_lon, max_km=80.0)
        )
        t_lat, t_lon = trail_hit if trail_hit is not None else (ref_lat, ref_lon)

        grounded_wps: list[TrailWaypoint] = []
        raw_wps = getattr(trail, "route_waypoints", None) or []
        for wp in raw_wps:
            wp_hit = geocode_near(wp.label, city, country, t_lat, t_lon, max_km=35.0)
            if wp_hit is not None:
                grounded_wps.append(
                    wp.model_copy(update={"latitude": wp_hit[0], "longitude": wp_hit[1]})
                )

        # Ensure the start point itself is always waypoint 1 if geocoded waypoints are sparse
        if not grounded_wps:
            grounded_wps.append(
                TrailWaypoint(
                    label=f"Start: {trail.start_point}",
                    latitude=t_lat,
                    longitude=t_lon,
                )
            )
        else:
            # Align trailhead to first verified waypoint so pins match cleanly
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

    return itinerary.model_copy(
        update={
            "map_spots": grounded_spots,
            "hiking_trails": grounded_trails,
        }
    )


def ground_hospital_coordinates(
    report: AccessibilityHealthSafetyReport,
    city: str,
    country: str,
) -> AccessibilityHealthSafetyReport:
    """Snap hospital & clinic pins in the Health & Safety report to real OpenStreetMap land coordinates."""
    center = _geocode_with_photon(f"{city}, {country}") or _geocode_with_nominatim(
        f"{city}, {country}"
    )
    if center is None:
        return report

    ref_lat, ref_lon = center
    grounded_hospitals: list[HospitalInfo] = []
    for hosp in report.health_and_insurance.hospitals_and_clinics:
        hit = geocode_near(hosp.name, city, country, ref_lat, ref_lon, max_km=90.0)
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
    return report.model_copy(update={"health_and_insurance": updated_health})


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
