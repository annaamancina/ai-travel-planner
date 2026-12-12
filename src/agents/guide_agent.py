from src.agents.llm_client import generate_structured
from src.models import (
    DestinationOption,
    LocalFoodItem,
    LocalGuide,
    PackingList,
    SouvenirItem,
    TripGuideAndPacking,
    TripItinerary,
    TripPreferences,
)


def build_guide_prompt(
    prefs: TripPreferences,
    destination: DestinationOption,
    itinerary: TripItinerary | None = None,
) -> str:
    """Create the prompt for Agent 5 (Smart Packing List & Local Culture Guide)."""
    has_hikes = bool(itinerary and itinerary.hiking_trails)
    hikes_note = (
        f"The trip includes hiking/trekking trails: {', '.join(t.name for t in itinerary.hiking_trails)}."
        if has_hikes
        else "Include general walking gear appropriate for the destination."
    )

    kids_packing_note = (
        f"IMPORTANT: The traveller is a parent/mum travelling with a child/children (ages: {prefs.children_ages or 'unspecified'}). "
        "Include specific, age-appropriate child essentials in `essential` and `useful` (e.g., child ID/passport & travel consent if travelling solo with a minor, stroller/baby carrier, diapers/wipes if toddler, kids' sun hat & SPF 50+, pediatric fever/first-aid meds, snacks/water bottle, favorite comfort item/travel entertainment)!"
        if prefs.travelling_with_kids
        else "No children specified."
    )

    pets_packing_note = (
        f"IMPORTANT: Travelling with pet(s) ({prefs.pet_details or 'dog/cat'}). "
        "Include essential pet travel items in `essential` and `useful` (EU Pet Passport / microchip & rabies vaccination papers, carrier/harness, leash & muzzle if required on public transit/ferries, collapsible water bowl, waste bags, pet food & meds, towel/blanket)!"
        if prefs.travelling_with_pets
        else "No pets."
    )

    return f"""
You are a seasoned travel writer and packing expert (Agent 5: Packing & Local Culture Guide).
Create a tailored **priority-based packing list** and a **rich local cultural guide** for **{destination.city}, {destination.country}**.

TRIP CONTEXT:
- Destination: {destination.city}, {destination.country}
- Travel dates: {prefs.start_date.isoformat()} to {prefs.end_date.isoformat()} ({prefs.trip_days} days)
- Travellers: {prefs.num_travellers} ({prefs.travel_group})
- Children / Mum & Child context: {kids_packing_note}
- Pets / Animals context: {pets_packing_note}
- Trip style: {', '.join(prefs.trip_types)}
- User's own custom trip idea: {prefs.custom_trip_idea or 'None'}
- Accommodation: {prefs.accommodation_preference}
- Transport: {', '.join(prefs.transport_preferences)}
- Personal interests: {prefs.interests or 'General exploration'}
- Hiking context: {hikes_note}

RULES:
1. Divide the packing list strictly into three tiers:
   - `essential`: Must-have items (documents, season/weather essentials, core clothing, hiking shoes if hiking, meds, adapters/chargers).
   - `useful`: Very helpful items specific to {destination.city}, {destination.country} and the season/activities (e.g., windbreaker, reef-safe sunscreen, reusable bottle, daypack).
   - `optional`: Nice-to-have / less critical comfort items (e.g., binoculars, travel journal, dry bag, snorkel mask).
2. Make the Local Guide deeply specific to {destination.city}, {destination.country}—real local curiosities/fun facts, authentic signature dishes & drinks, genuine regional souvenirs/crafts, and practical cultural habits.
""".strip()


def generate_guide_and_packing(
    prefs: TripPreferences,
    destination: DestinationOption,
    itinerary: TripItinerary | None = None,
) -> TripGuideAndPacking:
    """Call Gemini to generate the priority packing list and destination culture guide."""
    prompt = build_guide_prompt(prefs, destination, itinerary)
    return generate_structured(prompt, TripGuideAndPacking, temperature=0.7)


def get_demo_guide_and_packing(
    prefs: TripPreferences,
    destination: DestinationOption,
) -> TripGuideAndPacking:
    """Sample packing list & cultural guide for Demo Mode."""
    city = destination.city
    country = destination.country
    return TripGuideAndPacking(
        destination_label=f"{city}, {country}",
        packing=PackingList(
            essential=[
                "Passport / National ID & travel insurance copy",
                "Bank cards + small amount of local cash",
                "Phone charger + universal power adapter",
                "Comfortable walking or hiking shoes",
                "Weather-appropriate layers for your travel dates",
                "Personal medications & basic first-aid plasters",
            ],
            useful=[
                "Lightweight windbreaker or rain shell",
                "Daypack (15–20L) for excursions and hikes",
                "Reusable water bottle",
                "Sunglasses & high-SPF sunscreen",
                "Portable power bank for maps and photos",
            ],
            optional=[
                "Compact travel towel",
                "Light binoculars for scenic viewpoints",
                "Small dry bag for beach or boat trips",
                "Foldable tote bag for local markets and souvenirs",
            ],
        ),
        guide=LocalGuide(
            curiosities=[
                f"{city} blends centuries-old local traditions with distinctive regional architecture.",
                "Many historic plazas and coastal paths were originally built as trade or fishing routes.",
                "Local markets are still the social heart of daily life, especially in the mornings.",
                "Regional festivals often celebrate seasonal harvests, sea heritage, and patron saints.",
            ],
            typical_food_and_drinks=[
                LocalFoodItem(
                    name="Signature Regional Specialty",
                    description=f"Ask locally in {city} for the traditional slow-cooked dish of the region.",
                ),
                LocalFoodItem(
                    name="Fresh Market Tapas / Small Plates",
                    description="Seasonal seafood, local cheeses, and freshly baked bread served at neighborhood bars.",
                ),
                LocalFoodItem(
                    name="Traditional Local Pastry",
                    description="Best enjoyed warm in the morning alongside a local coffee.",
                ),
                LocalFoodItem(
                    name="Regional Wine or Artisanal Drink",
                    description="Locally produced beverage paired with evening meals.",
                ),
            ],
            typical_souvenirs=[
                SouvenirItem(
                    name="Handcrafted Local Ceramics",
                    why_special="Traditional painted bowls or tiles made by regional artisans.",
                ),
                SouvenirItem(
                    name="Regional Gourmet Specialties",
                    why_special="Local olive oil, spices, sea salt, or artisanal sweets easy to pack.",
                ),
                SouvenirItem(
                    name="Woven Textiles or Natural Crafts",
                    why_special="Lightweight handmade accessories unique to the area.",
                ),
            ],
            local_etiquette_and_tips=[
                "Learning 'hello', 'please', and 'thank you' in the local language is always warmly appreciated.",
                "Check typical local lunch and dinner hours—many family-run spots close between lunch and dinner.",
                "Bring small bills or coins for small bakeries, buses, and rural cafés.",
            ],
        ),
    )
