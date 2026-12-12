from src.agents.llm_client import generate_structured
from src.maps import ground_hospital_coordinates
from src.models import (
    AccessibilityHealthSafetyReport,
    AccessibilityInfo,
    DestinationOption,
    HealthAndInsuranceInfo,
    HospitalInfo,
    PetTravelInfo,
    SafetyAndGeopoliticalInfo,
    TripPreferences,
)


def build_safety_prompt(
    prefs: TripPreferences,
    destination_name: str,
    country_name: str = "",
) -> str:
    """Create the prompt for Agent 6 (Accessibility, Health Insurance & Geopolitical Safety)."""
    location = f"{destination_name}, {country_name}".strip(", ")
    mobility_emphasis = (
        "IMPORTANT: The traveller explicitly indicated reduced mobility / wheelchair accessibility needs. "
        "Prioritize step-free routes, accessible beaches/attractions, accessible transfers, and practical mobility advice."
        if prefs.accessibility_needs
        else "Provide clear, practical accessibility guidance for travellers who may have walking difficulties or reduced mobility."
    )

    kids_safety_note = (
        f"IMPORTANT: Travelling as a parent/mum with a child/children (ages: {prefs.children_ages or 'unspecified'}). "
        "Include stroller/pushchair accessibility notes, pediatric urgent-care / children's hospital info, and family health insurance advice!"
        if prefs.travelling_with_kids
        else "Standard adult group."
    )

    pets_safety_note = (
        f"IMPORTANT: Travelling with pet(s) ({prefs.pet_details or 'dog/cat'}). "
        "Include local pet entry/vaccination rules (e.g. EU Pet Passport, rabies), emergency veterinary clinic tips, and heat/paw safety!"
        if prefs.travelling_with_pets
        else "No pets."
    )

    return f"""
You are a specialist in accessible travel, travel healthcare, and destination safety (Agent 6: Accessibility, Health & Safety).
Produce a clear, practical, accurate report for **{location}**.

TRIP CONTEXT:
- Destination: {location}
- Departure city/country: {prefs.departure_city}
- Travellers: {prefs.num_travellers} ({prefs.travel_group})
- Children / Mum & Child context: {kids_safety_note}
- Pets / Animals context: {pets_safety_note}
- Dates: {prefs.start_date.isoformat()} to {prefs.end_date.isoformat()} ({prefs.trip_days} days)
- Accessibility context: {mobility_emphasis}

RULES:
1. ACCESSIBILITY: Be honest and specific about terrain (hills, cobblestones, flat promenades), accessible public transit/taxis, airport PRM assistance, and real step-free attractions or accessible beaches.
2. HEALTHCARE & INSURANCE:
   - List real, named hospitals, medical centers, or urgent-care clinics near {location} (so our OpenStreetMap geocoder can pin them accurately).
   - Provide exact local emergency numbers (e.g., 112 in the EU).
   - Explain recommended health insurance clearly: e.g., **EHIC / TEAM (Tessera Europea di Assicurazione Malattia)** if travelling within the EU/EEA, PLUS why private travel health insurance (covering private clinics, medical repatriation, ambulance/mountain rescue, and pre-existing conditions) is recommended—especially outside the EU or on islands.
3. GEOPOLITICAL & SAFETY SITUATION:
   - Give a calm, neutral, factual summary of geopolitical stability, regional safety context, street crime/scams, and environmental hazards (heat, ocean currents, tap water).
   - Never invent fake crises; if the destination is politically stable, state that clearly while reminding the user to check official government advisories before departure.
4. PET TRAVEL & VETERINARY GUIDE (`pet_travel`):
   - Always populate `pet_travel` with practical entry/vaccine rules (e.g. EU Pet Passport, microchip, rabies), realistic flight/train/ferry pet rules, 3-5 real dog-friendly beaches/parks/trails in {location}, local pet health tips, and 2-3 real veterinary clinics or 24h emergency vets near {location}.
""".strip()


def generate_safety_and_accessibility_report(
    prefs: TripPreferences,
    destination_name: str,
    country_name: str = "",
) -> AccessibilityHealthSafetyReport:
    """Call Gemini for the Accessibility, Health & Safety report and snap hospitals to real OSM coordinates."""
    prompt = build_safety_prompt(prefs, destination_name, country_name)
    report = generate_structured(
        prompt, AccessibilityHealthSafetyReport, temperature=0.4
    )
    return ground_hospital_coordinates(report, destination_name, country_name)


def get_demo_safety_report(
    prefs: TripPreferences,
    destination: DestinationOption | None = None,
    custom_city: str = "",
) -> AccessibilityHealthSafetyReport:
    """Sample Accessibility, Health & Safety report for Demo Mode."""
    city = custom_city or (destination.city if destination else "Valencia")
    country = destination.country if (destination and not custom_city) else "Spain"
    return AccessibilityHealthSafetyReport(
        destination_label=f"{city}, {country}",
        accessibility=AccessibilityInfo(
            overall_rating="High",
            terrain_and_pavement=(
                f"Central {city} and coastal promenades are mostly flat with wide paved walkways and dropped curbs; "
                "some older historic alleys have uneven paving."
            ),
            accessible_transport=(
                "Low-floor city buses with wheelchair ramps, accessible metro stations with elevators, "
                "and pre-bookable adapted taxis (Eurotaxi). Request free PRM airport assistance at least 48h before flying."
            ),
            accessible_attractions_and_beaches=[
                "Main waterfront promenade with wooden boardwalks and accessible beach ramps",
                "Major modern museums and cultural centers with elevators and loaner wheelchairs",
                "Flat urban parks with paved loops and accessible restrooms",
            ],
            practical_mobility_tips=[
                "Request a ground-floor or elevator-access room with a roll-in shower when booking.",
                "Book airport PRM (Persons with Reduced Mobility) assistance through your airline 48h ahead.",
                "Carry a doctor's note if travelling with mobility aids or medical batteries.",
            ],
        ),
        health_and_insurance=HealthAndInsuranceInfo(
            emergency_numbers="112 (EU-wide Emergency: Ambulance, Police, Fire)",
            healthcare_overview=(
                "Modern public hospitals and private international clinics with English-speaking staff in tourist areas."
            ),
            recommended_insurance=[
                "EHIC / TEAM (Tessera Europea di Assicurazione Malattia) for EU citizens — covers necessary public healthcare.",
                "Private travel health insurance covering private clinics, 24/7 assistance, and medical repatriation.",
                "Coverage for pre-existing medical conditions and trip cancellation if needed.",
                "Emergency rescue / outdoor activity coverage if doing excursions or coastal/island walks.",
            ],
            pharmacy_and_medication_tips=(
                "Pharmacies (marked with a green cross) are widespread, with 24h duty pharmacies rotating daily. "
                "Bring prescription medicines in original packaging plus a copy of your prescription."
            ),
            hospitals_and_clinics=[
                HospitalInfo(
                    name=f"Hospital Universitari i Politècnic La Fe ({city})",
                    facility_type="General Hospital",
                    note="Major 24/7 public hospital with full emergency department.",
                    latitude=39.4442,
                    longitude=-0.3761,
                ),
                HospitalInfo(
                    name=f"Hospital Clínico Universitario de {city}",
                    facility_type="General Hospital",
                    note="Central public hospital with 24h emergency care.",
                    latitude=39.4791,
                    longitude=-0.3612,
                ),
            ],
        ),
        safety_and_geopolitics=SafetyAndGeopoliticalInfo(
            safety_level="Generally Safe",
            geopolitical_summary=(
                f"{country} is a stable EU democracy with no active geopolitical conflicts affecting travellers. "
                "Public infrastructure, emergency services, and tourist support are reliable."
            ),
            street_safety_and_scams=(
                "Violent crime is very low; standard precaution against pickpocketing in crowded markets, beaches, and public transit."
            ),
            environmental_and_health_hazards=(
                "Strong sun and warm temperatures in summer (stay hydrated and use SPF); always obey beach flag warnings for ocean currents."
            ),
        ),
        pet_travel=PetTravelInfo(
            entry_and_documents=(
                "EU Pet Passport, ISO microchip, and valid rabies vaccination (given at least 21 days before travel)."
            ),
            local_transport_rules=(
                "Small pets in carriers are allowed on many regional trains and select airlines (check cabin weight limits ~8 kg; Ryanair/easyJet do not carry pets). Bring a leash and muzzle for ferries or public buses."
            ),
            pet_friendly_spots=[
                f"Designated dog-friendly beach section near {city}",
                f"Main urban park / riverfront greenway in {city}",
                "Shaded coastal promenade walks (early morning & sunset)",
            ],
            vet_and_health_tips=(
                "Avoid hot pavement at midday, carry fresh water, and check flea/tick/sandfly prevention with your vet before travelling to Mediterranean areas."
            ),
            nearby_vets=[
                HospitalInfo(
                    name=f"Hospital Veterinario 24h {city}",
                    facility_type="Urgent Care / Clinic",
                    note="24/7 emergency veterinary hospital.",
                    latitude=39.4690,
                    longitude=-0.3770,
                ),
            ],
        ),
    )
