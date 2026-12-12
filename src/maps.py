import json
from html import escape

from src.models import HikingTrail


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
