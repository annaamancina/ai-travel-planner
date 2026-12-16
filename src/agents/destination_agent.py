from src.agents.llm_client import generate_structured, has_valid_api_key
from src.models import (
    CostBreakdown,
    DestinationOption,
    DestinationRecommendations,
    TripPreferences,
)


def build_destination_prompt(prefs: TripPreferences) -> str:
    """Turn the structured TripPreferences object into clear instructions for Agent 1."""
    if prefs.destinations and not prefs.discover_affordable:
        chosen = ", ".join(prefs.destinations)
        destination_instruction = (
            f"STRICT DESTINATION LOCK: The user explicitly chose: {chosen}. "
            f"ALL 3 recommended options MUST stay strictly inside {chosen}! "
            f"If the user named a country (e.g. 'Finland'), propose 3 different cities, regions, "
            f"or feasible trip bases INSIDE that exact country (e.g., capital, nature/lakes, Lapland/coast). "
            f"If the user named a single city, propose 3 distinct ways/neighborhoods/day-trip bases centered on that city. "
            f"NEVER change the country or suggest a different country! "
            f"If their budget is tight for {chosen}, keep all 3 options strictly inside {chosen} and "
            f"propose the most feasible, budget-smart ways to do it honestly."
        )
        strict_rule = (
            f"4. MANDATORY: Every single recommendation MUST be in {chosen}. "
            f"Do NOT recommend any city outside {chosen}."
        )
    else:
        destination_instruction = (
            "DISCOVERY MODE: The user has no fixed destination yet and wants you to propose "
            "3 distinct, realistic, affordable destinations that fit their departure city, budget, and interests."
        )
        strict_rule = (
            "4. Propose 3 meaningfully different destinations across suitable countries/regions "
            "(e.g., best value, best overall match, hidden gem)."
        )

    kids_note = (
        f"YES — travelling with child/children (ages: {prefs.children_ages or 'unspecified'}). Prioritize child-friendly, safe destinations with reasonable travel times."
        if prefs.travelling_with_kids
        else "No children specified"
    )

    pets_note = (
        f"YES — travelling with pet(s): {prefs.pet_details or 'pet/dog'}. Prioritize pet-friendly destinations, pet-friendly stays, and practical pet transport (train/car/ferry/cabin flight)."
        if prefs.travelling_with_pets
        else "No pets"
    )

    road_trip_note = (
        "ROAD TRIP / JOURNEY ON THE ROAD MODE (STRICT): The user wants to RENT A CAR and do a multi-city journey sleeping in DIFFERENT towns along the route—NOT staying in just 1 city! "
        "For each of the 3 options, put the multi-city route in `city` (e.g., 'Helsinki → Savonlinna → Kuopio → Turku' or 'Rovaniemi → Levi → Inari → Kuusamo') and the country in `country`. "
        "Include car rental + fuel + flights/ferries in `estimated_costs.transport`!"
        if prefs.is_road_trip
        else "Standard base-city trip."
    )

    return f"""
You are an expert travel planning AI agent (Agent 1: Destination Discovery).
Recommend exactly 3 distinct, realistic travel options that best match the user's preferences and stay as close to their total budget as possible.

USER TRIP PREFERENCES:
- Travellers: {prefs.num_travellers} ({prefs.travel_group})
- Road trip / multi-stop car tour: {road_trip_note}
- Travelling with child/kids: {kids_note}
- Travelling with pets/animals: {pets_note}
- Departure city/airport: {prefs.departure_city}
- Total group budget: {prefs.total_budget:.2f} {prefs.currency} ({prefs.budget_per_person:.2f} {prefs.currency} per person)
- Travel dates: {prefs.start_date.isoformat()} to {prefs.end_date.isoformat()} ({prefs.trip_days} days)
- Date flexibility: {prefs.date_flexibility}
- Destination rule: {destination_instruction}
- Trip types: {', '.join(prefs.trip_types)}
- User's own custom trip idea / notes: {prefs.custom_trip_idea or 'None'}
- Accommodation preference: {prefs.accommodation_preference}
- Preferred transport: {', '.join(prefs.transport_preferences)}
- Personal interests & activities: {prefs.interests or 'Open to suggestions'}

RULES:
1. All cost estimates MUST be in {prefs.currency} and represent the TOTAL for all {prefs.num_travellers} traveller(s) across all {prefs.trip_days} days.
2. Be realistic about transport costs from {prefs.departure_city}.
3. Make the 3 options meaningfully different (e.g., best value, best overall match, scenic/hidden gem).
{strict_rule}
""".strip()


def discover_destinations(prefs: TripPreferences) -> DestinationRecommendations:
    """Call Gemini via our shared helper and return validated DestinationRecommendations."""
    prompt = build_destination_prompt(prefs)
    return generate_structured(prompt, DestinationRecommendations, temperature=0.7)


def get_demo_destinations(prefs: TripPreferences) -> DestinationRecommendations:
    """Return realistic sample data so you can test the UI before adding an API key."""
    budget = prefs.total_budget
    return DestinationRecommendations(
        summary_note=(
            f"Demo Mode: Showing 3 sample destinations tailored for {prefs.num_travellers} "
            f"traveller(s) from {prefs.departure_city} for {prefs.trip_days} days."
        ),
        recommendations=[
            DestinationOption(
                city="Valencia",
                country="Spain",
                tagline="Sunny Mediterranean beaches, historic old town, and unbeatable food value.",
                why_it_fits=(
                    f"Great match for {', '.join(prefs.trip_types[:2])} trips with lower lodging "
                    f"and dining costs than Barcelona or Madrid."
                ),
                best_transport_option=f"Direct flight from {prefs.departure_city} (~2h)",
                estimated_costs=CostBreakdown(
                    transport=round(budget * 0.25, 0),
                    accommodation=round(budget * 0.35, 0),
                    food=round(budget * 0.20, 0),
                    activities=round(budget * 0.12, 0),
                ),
                highlights=[
                    "Explore the futuristic City of Arts and Sciences",
                    "Cycle through the lush Turia Gardens",
                    "Sample authentic paella near Malvarrosa Beach",
                    "Wander the Central Market & historic Carmen district",
                ],
                budget_tip="Grab a Valencia Tourist Card for unlimited public transit and museum discounts.",
            ),
            DestinationOption(
                city="Lisbon",
                country="Portugal",
                tagline="Charming hillside trams, coastal viewpoints, and vibrant local culture.",
                why_it_fits=(
                    "Offers a rich mix of culture, coastal day trips, and lively neighborhoods "
                    "that are easy to explore on foot or by public transit."
                ),
                best_transport_option=f"Direct flight from {prefs.departure_city} (~2.5h)",
                estimated_costs=CostBreakdown(
                    transport=round(budget * 0.28, 0),
                    accommodation=round(budget * 0.36, 0),
                    food=round(budget * 0.19, 0),
                    activities=round(budget * 0.14, 0),
                ),
                highlights=[
                    "Ride historic Tram 28 through Alfama",
                    "Day trip by train to Sintra's fairytale palaces",
                    "Sunset views from Miradouro da Senhora do Monte",
                    "Pastéis de nata tasting in Belém",
                ],
                budget_tip="Use a rechargeable Navegante metro/tram card instead of single tickets.",
            ),
            DestinationOption(
                city="Kraków",
                country="Poland",
                tagline="Walkable medieval beauty, rich history, and one of Europe's best budget gems.",
                why_it_fits=(
                    "Stretches your budget significantly further, leaving room for upgraded stays "
                    "and guided day trips."
                ),
                best_transport_option=f"Budget flight from {prefs.departure_city} (~2h)",
                estimated_costs=CostBreakdown(
                    transport=round(budget * 0.20, 0),
                    accommodation=round(budget * 0.28, 0),
                    food=round(budget * 0.18, 0),
                    activities=round(budget * 0.14, 0),
                ),
                highlights=[
                    "Stroll Europe's largest medieval Main Market Square",
                    "Tour Wawel Royal Castle & Kazimierz district",
                    "Visit the Wieliczka Salt Mine",
                    "Try traditional pierogi at a local milk bar",
                ],
                budget_tip="Book Wieliczka Salt Mine tickets online in advance to avoid tour markups.",
            ),
        ],
    )


__all__ = [
    "discover_destinations",
    "get_demo_destinations",
    "has_valid_api_key",
]
