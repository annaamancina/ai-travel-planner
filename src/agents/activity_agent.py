from src.agents.llm_client import generate_structured
from src.models import (
    ActivityOption,
    DestinationActivities,
    DestinationOption,
    TripPreferences,
)


def build_activity_prompt(
    prefs: TripPreferences,
    destination: DestinationOption,
) -> str:
    """Create the prompt for Agent 2 (Local Options & Budget Estimator)."""
    kids_note = (
        f"Travelling with child/children (ages: {prefs.children_ages or 'unspecified'}) — include fun, safe, child-friendly options!"
        if prefs.travelling_with_kids
        else "No children specified"
    )

    pets_note = (
        f"Travelling with pet(s) ({prefs.pet_details or 'pet/dog'}) — prioritize pet-friendly beaches, parks, trails, and outdoor terraces!"
        if prefs.travelling_with_pets
        else "No pets"
    )

    road_trip_note = (
        "ROAD TRIP MODE: The user has a rental car and will drive across multiple stops along this route/region. Propose highlights, national parks, viewpoints, and experiences spread across different stops of the road trip!"
        if prefs.is_road_trip
        else "Standard single-base trip."
    )

    return f"""
You are an expert local travel curator (Agent 2: Location Activities & Budget Estimator).
The user selected **{destination.city}, {destination.country}** for their trip.
Propose 8 to 10 diverse, realistic, location-specific activities and experiences with accurate estimated costs.

TRIP CONTEXT:
- Destination / Route: {destination.city}, {destination.country}
- Road trip mode: {road_trip_note}
- Travellers: {prefs.num_travellers} ({prefs.travel_group})
- Children: {kids_note}
- Pets / Animals: {pets_note}
- Duration: {prefs.trip_days} days ({prefs.start_date.isoformat()} to {prefs.end_date.isoformat()})
- Total group budget: {prefs.total_budget:.2f} {prefs.currency}
- Trip style: {', '.join(prefs.trip_types)}
- User's own custom trip idea: {prefs.custom_trip_idea or 'None'}
- Personal interests: {prefs.interests or 'General mix of top highlights and local gems'}

RULES:
1. Include a healthy mix of FREE experiences (cost = 0), affordable local experiences, and 1-2 memorable paid tours or day trips.
2. Every `estimated_cost_group` MUST be in {prefs.currency} and represent the TOTAL cost for all {prefs.num_travellers} traveller(s).
3. Make every activity specific to {destination.city}, {destination.country} (use real places, neighborhoods, dishes, and landmarks).
""".strip()


def propose_activities(
    prefs: TripPreferences,
    destination: DestinationOption,
) -> DestinationActivities:
    """Call Gemini to propose location-specific activities with estimated costs."""
    prompt = build_activity_prompt(prefs, destination)
    return generate_structured(prompt, DestinationActivities, temperature=0.7)


def get_demo_activities(
    prefs: TripPreferences,
    destination: DestinationOption,
) -> DestinationActivities:
    """Sample activities for Demo Mode."""
    n = prefs.num_travellers
    city = destination.city
    return DestinationActivities(
        destination_summary=(
            f"Demo Mode: A balanced mix of free walks, local food tastings, and guided "
            f"experiences in {city} for {n} traveller(s)."
        ),
        activities=[
            ActivityOption(
                title=f"Historic Old Town Walking Tour in {city}",
                category="Culture & History",
                description=f"Explore the iconic squares, architecture, and hidden alleys of {city}.",
                duration_hours=2.5,
                estimated_cost_group=0.0,
                recommended_time="Morning",
            ),
            ActivityOption(
                title=f"Local Food Market & Street Food Tasting",
                category="Food & Drink",
                description="Sample regional specialties and seasonal produce at the main central market.",
                duration_hours=2.0,
                estimated_cost_group=round(18.0 * n, 0),
                recommended_time="Afternoon",
            ),
            ActivityOption(
                title=f"Top Museum & Cultural Landmark Entry",
                category="Culture & History",
                description=f"Skip-the-line tickets to {city}'s premier museum and cultural complex.",
                duration_hours=3.0,
                estimated_cost_group=round(22.0 * n, 0),
                recommended_time="Morning",
            ),
            ActivityOption(
                title=f"Guided Bike or Scenic Park Ride",
                category="Nature & Outdoors",
                description="Rent bicycles and cruise through the city's green parks and scenic waterfront.",
                duration_hours=2.5,
                estimated_cost_group=round(15.0 * n, 0),
                recommended_time="Afternoon",
            ),
            ActivityOption(
                title=f"Sunset Viewpoint & Aperitivo",
                category="Relaxation",
                description="Watch the sunset from a beloved local panoramic spot with drinks and snacks.",
                duration_hours=2.0,
                estimated_cost_group=round(16.0 * n, 0),
                recommended_time="Evening",
            ),
            ActivityOption(
                title=f"Half-Day Coastal or Countryside Excursion",
                category="Day Trip",
                description=f"Take a short local train or bus to a nearby scenic town outside {city}.",
                duration_hours=5.0,
                estimated_cost_group=round(35.0 * n, 0),
                recommended_time="Full Day",
            ),
            ActivityOption(
                title=f"Traditional Cooking Class or Wine Tasting",
                category="Food & Drink",
                description="Hands-on evening session with a local chef preparing a signature dish.",
                duration_hours=3.0,
                estimated_cost_group=round(55.0 * n, 0),
                recommended_time="Evening",
            ),
            ActivityOption(
                title=f"Hidden Neighborhood Coffee & Artisan Walk",
                category="Local Gem",
                description="Wander a creative, less-touristy district filled with independent shops and cafés.",
                duration_hours=2.0,
                estimated_cost_group=round(10.0 * n, 0),
                recommended_time="Afternoon",
            ),
        ],
    )
