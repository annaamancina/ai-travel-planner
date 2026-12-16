from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class TripPreferences(BaseModel):
    """Structured blueprint for all user travel inputs and constraints."""

    # 1. Travellers & Departure
    num_travellers: int = Field(ge=1, le=20, description="Number of people travelling")
    departure_city: str = Field(min_length=2, description="Departure city or airport")
    travel_group: str = Field(
        default="Couple",
        description="Who is travelling (e.g., Solo, Couple, Friends, Mum with child, Family, or custom)",
    )
    travelling_with_kids: bool = False
    children_ages: str = ""
    travelling_with_pets: bool = False
    pet_details: str = ""

    # 2. Budget
    budget_amount: float = Field(gt=0, description="Budget figure entered by the user")
    budget_type: Literal["total", "per_person"] = "total"
    currency: Literal["EUR", "USD", "GBP"] = "EUR"

    # 3. Dates & Flexibility
    start_date: date
    end_date: date
    date_flexibility: Literal[
        "Exact dates",
        "+/- 2 days",
        "+/- 1 week",
        "Flexible month",
    ] = "Exact dates"

    # 4. Destinations
    discover_affordable: bool = True
    destinations: list[str] = Field(default_factory=list)
    is_road_trip: bool = False

    # 5. Style, Stay, Transport & Interests
    trip_types: list[str] = Field(min_length=1)
    accommodation_preference: Literal[
        "Hostel / Budget",
        "3-Star Hotel / B&B",
        "4-Star Hotel / Boutique",
        "Luxury / Resort",
        "Apartment / Airbnb",
        "Camping / Eco-lodge",
    ]
    transport_preferences: list[str] = Field(min_length=1)
    interests: str = ""
    custom_trip_idea: str = ""
    accessibility_needs: bool = False

    @model_validator(mode="after")
    def validate_trip_rules(self) -> "TripPreferences":
        """Custom business rules checked automatically by Pydantic."""
        self.departure_city = self.departure_city.strip()
        if len(self.departure_city) < 2:
            raise ValueError("Please enter a valid departure city or airport.")

        if self.end_date <= self.start_date:
            raise ValueError("Return date must be after the departure date.")

        if not self.discover_affordable and len(self.destinations) == 0:
            raise ValueError(
                "Please enter at least one destination, or turn on 'Discover affordable destinations'."
            )

        return self

    # --- Computed helper properties ---
    @property
    def trip_days(self) -> int:
        """Number of nights/days between start and end date."""
        return (self.end_date - self.start_date).days

    @property
    def total_budget(self) -> float:
        """Total budget for the entire group."""
        if self.budget_type == "per_person":
            return round(self.budget_amount * self.num_travellers, 2)
        return round(self.budget_amount, 2)

    @property
    def budget_per_person(self) -> float:
        """Budget divided per traveller."""
        return round(self.total_budget / self.num_travellers, 2)

    @property
    def budget_per_day_total(self) -> float:
        """Average group budget available per day."""
        return round(self.total_budget / max(self.trip_days, 1), 2)


# --- Phase 2: AI Agent Structured Output Models ---


class CostBreakdown(BaseModel):
    """Estimated total group costs in the user's chosen currency."""

    transport: float = Field(ge=0, description="Round-trip transport for all travellers")
    accommodation: float = Field(ge=0, description="Total lodging for all nights")
    food: float = Field(ge=0, description="Meals and drinks for all travellers")
    activities: float = Field(ge=0, description="Tickets, tours, and local activities")

    @property
    def total(self) -> float:
        return round(
            self.transport + self.accommodation + self.food + self.activities, 2
        )


class DestinationOption(BaseModel):
    """One AI-recommended destination with estimated costs and highlights."""

    city: str
    country: str
    tagline: str = Field(description="Short 1-sentence pitch for this destination")
    why_it_fits: str = Field(description="2-3 sentences explaining why it fits the user")
    best_transport_option: str = Field(
        description="Recommended way to get there from departure city"
    )
    estimated_costs: CostBreakdown
    highlights: list[str] = Field(
        min_length=3, max_length=5, description="Top 3-5 local experiences"
    )
    budget_tip: str = Field(description="One practical tip to save money here")


class DestinationRecommendations(BaseModel):
    """Structured response returned by the Destination Discovery AI Agent."""

    summary_note: str = Field(
        description="Brief friendly comparison of the 3 recommended options"
    )
    recommendations: list[DestinationOption] = Field(
        min_length=3, max_length=3, description="Exactly 3 tailored destination options"
    )


# --- Phase 3: Local Activity Options & Day-by-Day Itinerary Models ---


class ActivityOption(BaseModel):
    """One location-specific activity or experience with its estimated group budget."""

    title: str
    category: Literal[
        "Culture & History",
        "Food & Drink",
        "Nature & Outdoors",
        "Adventure",
        "Relaxation",
        "Day Trip",
        "Local Gem",
    ]
    description: str = Field(description="1-2 sentence description of the experience")
    duration_hours: float = Field(ge=0.5, le=12, description="Approximate duration in hours")
    estimated_cost_group: float = Field(
        ge=0, description="Total estimated cost for ALL travellers (0 if free)"
    )
    recommended_time: Literal["Morning", "Afternoon", "Evening", "Full Day"]


class DestinationActivities(BaseModel):
    """Menu of location-specific activities proposed by Agent 2."""

    destination_summary: str = Field(
        description="Short overview of the activity scene and price range in this location"
    )
    activities: list[ActivityOption] = Field(
        min_length=6,
        max_length=12,
        description="8-10 varied activities ranging from free to paid experiences",
    )


class DayPlan(BaseModel):
    """Schedule for a single day of the trip."""

    day_number: int = Field(ge=1)
    theme: str = Field(description="Short catchy theme for the day")
    morning: str
    afternoon: str
    evening: str
    meal_suggestions: str = Field(description="Recommended local food/restaurant ideas")
    estimated_day_cost: float = Field(
        ge=0, description="Estimated spending for this day (activities + food + local transit)"
    )


class MapSpot(BaseModel):
    """A key location or landmark to pin on the destination map."""

    name: str
    spot_type: Literal[
        "Town / Stay",
        "Landmark",
        "Beach / Nature",
        "Trailhead",
        "Food / Market",
    ]
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    note: str = Field(description="Short 1-sentence description of this spot")


class TrailWaypoint(BaseModel):
    """An ordered GPS point along a hiking trail (start, viewpoints, turnaround, finish)."""

    label: str = Field(description="Short name for this waypoint (e.g., 'Start: Parking', 'Summit Viewpoint')")
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class HikingTrail(BaseModel):
    """A real trekking or hiking path near the destination, formatted for printing."""

    name: str
    difficulty: Literal["Easy", "Moderate", "Challenging"]
    distance_km: float = Field(ge=0.5, le=100)
    duration_hours: float = Field(ge=0.5, le=14)
    elevation_gain_m: int = Field(ge=0, le=5000)
    start_point: str = Field(description="Where the trail starts and how to reach it")
    highlights: str = Field(description="What makes this hike special (views, scenery, landmarks)")
    gear_and_safety_tip: str = Field(description="Practical tip: water, shoes, shade, wind, etc.")
    latitude: float = Field(ge=-90, le=90, description="Trailhead latitude")
    longitude: float = Field(ge=-180, le=180, description="Trailhead longitude")
    route_waypoints: list[TrailWaypoint] = Field(
        default_factory=list,
        description="5 to 8 ordered GPS waypoints tracing the actual hiking path from start to finish",
    )


class RoadTripLeg(BaseModel):
    """One driving leg of a multi-stop road trip."""

    day_number: int = Field(ge=1)
    from_place: str = Field(description="Starting town/city for this day's drive")
    to_place: str = Field(description="Destination town/city where you arrive this day")
    driving_km: float = Field(ge=0, le=1500, description="Approximate driving distance in km")
    driving_hours: float = Field(ge=0, le=14, description="Approximate driving time in hours")
    overnight_stay: str = Field(description="Town or area where you sleep that night")
    scenic_stops_on_the_way: str = Field(
        description="Key scenic viewpoints, villages, or parks along the drive"
    )
    latitude: float = Field(ge=-90, le=90, description="Latitude of `to_place`")
    longitude: float = Field(ge=-180, le=180, description="Longitude of `to_place`")


class TripItinerary(BaseModel):
    """Complete personalized day-by-day travel plan generated by Agent 3."""

    title: str
    overview: str
    accommodation_recommendation: str = Field(
        description="Suggested neighborhood and stay style matching the user's preference"
    )
    transport_plan: str = Field(
        description="How to get there from departure city and get around locally"
    )
    days: list[DayPlan] = Field(min_length=1)
    packing_and_local_tips: list[str] = Field(min_length=3, max_length=6)
    estimated_final_total: float = Field(
        ge=0, description="Final estimated total trip cost for the entire group"
    )
    map_spots: list[MapSpot] = Field(
        default_factory=list,
        description="5-8 key spots (towns, beaches, landmarks) with accurate lat/lon coordinates",
    )
    hiking_trails: list[HikingTrail] = Field(
        default_factory=list,
        description="2-4 real local trekking/hiking paths with trailhead coordinates",
    )
    road_trip_legs: list[RoadTripLeg] = Field(
        default_factory=list,
        description="Ordered driving legs when the user requested a multi-stop road trip",
    )


# --- Version 2 (Part B): Smart Packing List & Local Culture Guide ---


class PackingList(BaseModel):
    """Packing checklist divided from must-have essentials to optional extras."""

    essential: list[str] = Field(
        min_length=5,
        max_length=12,
        description="Must-have essentials you cannot travel without",
    )
    useful: list[str] = Field(
        min_length=4,
        max_length=10,
        description="Very useful items tailored to this destination, season, and activities",
    )
    optional: list[str] = Field(
        min_length=3,
        max_length=8,
        description="Nice-to-have / less essential extras",
    )


class LocalFoodItem(BaseModel):
    """A signature local dish or drink."""

    name: str
    description: str = Field(description="1-2 sentences on what it is and why to try it")


class SouvenirItem(BaseModel):
    """An authentic local souvenir or craft worth bringing home."""

    name: str
    why_special: str = Field(description="1-2 sentences on what makes it authentic to this place")


class LocalGuide(BaseModel):
    """Cultural mini-guide for the destination."""

    curiosities: list[str] = Field(
        min_length=4,
        max_length=6,
        description="Fascinating local curiosities, history, legends, or fun facts",
    )
    typical_food_and_drinks: list[LocalFoodItem] = Field(
        min_length=4,
        max_length=6,
        description="Must-try traditional dishes, street food, or local drinks",
    )
    typical_souvenirs: list[SouvenirItem] = Field(
        min_length=3,
        max_length=5,
        description="Authentic local products, crafts, or souvenirs (not generic tourist trinkets)",
    )
    local_etiquette_and_tips: list[str] = Field(
        min_length=3,
        max_length=5,
        description="Practical cultural habits (meal hours, tipping, local greetings, dress norms)",
    )


class TripGuideAndPacking(BaseModel):
    """Structured output returned by Agent 5 (Packing & Local Culture Guide)."""

    destination_label: str
    packing: PackingList
    guide: LocalGuide


# --- Version 3: Accessibility, Nearby Hospitals, Health Insurance & Geopolitical Safety ---


class HospitalInfo(BaseModel):
    """A nearby hospital, urgent care, or medical center."""

    name: str
    facility_type: Literal["General Hospital", "Urgent Care / Clinic", "Medical Center", "Pharmacy / First Aid"]
    note: str = Field(description="Brief note on services, distance, or emergency availability")
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class AccessibilityInfo(BaseModel):
    """Mobility and wheelchair accessibility guidance for the destination."""

    overall_rating: Literal["High", "Moderate", "Challenging"]
    terrain_and_pavement: str = Field(
        description="Notes on hills, cobblestones, sidewalks, ramps, and step-free promenades"
    )
    accessible_transport: str = Field(
        description="Wheelchair-accessible buses, trains, taxis, airport PRM assistance, and rentals"
    )
    accessible_attractions_and_beaches: list[str] = Field(
        min_length=3,
        max_length=6,
        description="Specific step-free landmarks, museums, boardwalks, or accessible beaches",
    )
    practical_mobility_tips: list[str] = Field(
        min_length=3,
        max_length=5,
        description="Actionable tips for travellers with reduced mobility",
    )


class HealthAndInsuranceInfo(BaseModel):
    """Healthcare access, nearby hospitals, and recommended health insurance."""

    emergency_numbers: str = Field(
        description="Local emergency numbers (e.g., 112 for EU ambulance/police/fire)"
    )
    healthcare_overview: str = Field(
        description="Summary of local public/private healthcare quality and English-speaking clinics"
    )
    recommended_insurance: list[str] = Field(
        min_length=3,
        max_length=6,
        description="Specific health insurance recommendations (e.g., EHIC/TEAM card, private travel medical coverage, repatriation, pre-existing conditions)",
    )
    pharmacy_and_medication_tips: str = Field(
        description="Tips on local pharmacies, bringing prescriptions, and medical documentation"
    )
    hospitals_and_clinics: list[HospitalInfo] = Field(
        min_length=2,
        max_length=6,
        description="Real hospitals, clinics, or medical centers near the destination",
    )


class SafetyAndGeopoliticalInfo(BaseModel):
    """Neutral overview of safety, geopolitical stability, and local hazards."""

    safety_level: Literal[
        "Generally Safe",
        "Exercise Normal Caution",
        "Exercise Increased Caution",
        "High Caution — Check Official Advisories",
    ]
    geopolitical_summary: str = Field(
        description="Neutral, factual overview of the country/region's current geopolitical stability and any travel-relevant context"
    )
    street_safety_and_scams: str = Field(
        description="Practical advice on petty crime, pickpocketing, and neighborhood safety"
    )
    environmental_and_health_hazards: str = Field(
        description="Weather/heat, ocean currents, tap water safety, or natural risks"
    )


class PetTravelInfo(BaseModel):
    """Destination-specific pet travel rules, dog-friendly spots, and nearby vets."""

    entry_and_documents: str = Field(
        description="Required pet documents & vaccines (EU Pet Passport, microchip, rabies, special country rules)"
    )
    local_transport_rules: str = Field(
        description="Practical rules for flights/airlines, trains, buses, and ferries with a pet"
    )
    pet_friendly_spots: list[str] = Field(
        min_length=3,
        max_length=6,
        description="Real dog-friendly beaches, parks, trails, or outdoor areas in this destination",
    )
    vet_and_health_tips: str = Field(
        description="Local pet health advice (heat/paw protection, parasites, emergency vet access)"
    )
    nearby_vets: list[HospitalInfo] = Field(
        min_length=1,
        max_length=4,
        description="Real veterinary clinics or 24h emergency vets near the destination",
    )


class AccessibilityHealthSafetyReport(BaseModel):
    """Structured report returned by Agent 6 (Accessibility, Health & Safety)."""

    destination_label: str
    accessibility: AccessibilityInfo
    health_and_insurance: HealthAndInsuranceInfo
    safety_and_geopolitics: SafetyAndGeopoliticalInfo
    pet_travel: PetTravelInfo | None = None


# --- Dining Recommendations (Tab 5: Restaurants & Places to Eat by Typology & Price) ---


class RestaurantSpot(BaseModel):
    """One recommended restaurant, market, café, or street-food spot."""

    name: str
    typology: str = Field(
        description="Kind of place (e.g., Local Tavern, Pizzeria, Street Food, Seafood, Bakery, Fine Dining, or matching the user's request)"
    )
    price_tier: Literal["€ (Budget)", "€€ (Mid-Range)", "€€€ (Upscale)"]
    avg_cost_per_person: str = Field(
        description="Realistic average meal cost per person (e.g. 'EUR 10-15' or 'EUR 25-35')"
    )
    neighborhood: str = Field(description="Area or neighborhood of the city")
    must_try_dish: str = Field(description="Signature dish or item to order here")
    why_go: str = Field(description="1-2 sentences on atmosphere and why locals/travellers love it")
    practical_note: str = Field(
        description="Helpful tip (reservation needed, outdoor terrace, kid/pet/wheelchair friendly)"
    )


class DiningRecommendations(BaseModel):
    """Structured list of restaurants & places to eat divided by typology and price."""

    destination_label: str
    dining_overview: str = Field(
        description="Short overview of local food culture, typical meal hours, and price expectations"
    )
    places: list[RestaurantSpot] = Field(
        min_length=8,
        max_length=14,
        description="9 to 12 real, diverse places to eat spanning multiple typologies and all 3 price tiers",
    )


