import os
from dataclasses import dataclass

from google import genai
from google.genai import types

from src.agents.llm_client import (
    DEFAULT_MODEL,
    generate_structured,
    get_api_key,
    has_valid_api_key,
)
from src.models import (
    DestinationOption,
    DiningRecommendations,
    RestaurantSpot,
    TripPreferences,
)
from src.tools.travel_tools import (
    convert_currency,
    get_city_weather,
    get_typical_trip_weather,
)

# Map of tool names -> actual Python functions the agent is allowed to execute
AVAILABLE_TOOLS = {
    "get_city_weather": get_city_weather,
    "get_typical_trip_weather": get_typical_trip_weather,
    "convert_currency": convert_currency,
}


@dataclass
class AgentResearchReply:
    """The agent's final answer plus a trace of every Python tool it decided to call."""

    answer: str
    tool_trace: list[dict]


def ask_travel_research_agent(
    question: str,
    prefs: TripPreferences,
    destination: DestinationOption | None = None,
) -> AgentResearchReply:
    """Run an AI Agent loop where Gemini decides when to call our live Python tools."""
    api_key = get_api_key()
    if not has_valid_api_key():
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Please add your key to the .env file."
        )

    client = genai.Client(api_key=api_key)
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)

    dest_text = (
        f"{destination.city}, {destination.country}"
        if destination
        else "Not chosen yet"
    )
    system_instruction = (
        "You are a helpful live travel research assistant (Agent 4). "
        "You have real Python tools to check typical historical weather for future travel dates "
        "(`get_typical_trip_weather`), current live weather (`get_city_weather`), "
        "and live currency exchange rates (`convert_currency`). "
        "When the user asks about weather for their trip dates, prefer `get_typical_trip_weather` "
        "using their travel dates rather than only today's forecast. Do not guess live numbers.\n"
        f"Current trip context: {prefs.num_travellers} traveller(s) from {prefs.departure_city}, "
        f"budget {prefs.total_budget:.0f} {prefs.currency}, "
        f"dates {prefs.start_date} to {prefs.end_date}, selected destination: {dest_text}."
    )

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        tools=[get_typical_trip_weather, get_city_weather, convert_currency],
        # Disable hidden auto-calling so we can inspect & display every tool call in the UI!
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.4,
    )

    # Start the conversation history with the user's question
    contents: list[types.Content] = [
        types.Content(role="user", parts=[types.Part.from_text(text=question)])
    ]
    tool_trace: list[dict] = []

    # Agent Loop (max 4 turns to prevent infinite loops)
    for _ in range(4):
        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=config,
        )

        # If Gemini did NOT ask to call any tools, we have our final answer!
        if not response.function_calls:
            return AgentResearchReply(
                answer=response.text or "No response generated.",
                tool_trace=tool_trace,
            )

        # Otherwise, save the model's tool-request turn
        contents.append(response.candidates[0].content)

        # Execute each tool Gemini requested and send the real results back
        tool_response_parts: list[types.Part] = []
        for call in response.function_calls:
            func = AVAILABLE_TOOLS.get(call.name)
            args = dict(call.args or {})
            if func is None:
                result = {"error": f"Unknown tool: {call.name}"}
            else:
                result = func(**args)

            tool_trace.append(
                {
                    "tool_name": call.name,
                    "arguments": args,
                    "result": result,
                }
            )
            tool_response_parts.append(
                types.Part.from_function_response(name=call.name, response=result)
            )

        contents.append(types.Content(role="user", parts=tool_response_parts))

    return AgentResearchReply(
        answer="I gathered the live data above, but reached the maximum tool steps.",
        tool_trace=tool_trace,
    )


def search_live_web_info(
    question: str,
    prefs: TripPreferences,
    destination: DestinationOption | None = None,
) -> AgentResearchReply:
    """Use Gemini's built-in Google Search grounding to check live museum hours, closures & events."""
    api_key = get_api_key()
    if not has_valid_api_key():
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Please add your key to the .env file."
        )

    client = genai.Client(api_key=api_key)
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    dest_text = (
        f"{destination.city}, {destination.country}"
        if destination
        else "the user's destination"
    )

    prompt = (
        f"You are a live travel fact-checker for {dest_text} "
        f"(travel dates: {prefs.start_date.strftime('%A %Y-%m-%d')} to {prefs.end_date.strftime('%A %Y-%m-%d')}).\n"
        f"Answer clearly and concisely using live web search results. "
        f"If checking museums or attractions, list each one with its opening hours, "
        f"which days of the week it is CLOSED, and whether it is open during the user's trip dates.\n\n"
        f"Question: {question}"
    )

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())],
                temperature=0.3,
            ),
        )
    except Exception as exc:
        # Graceful fallback: Google Search Grounding has stricter free-tier quotas (429).
        # Fall back to standard Gemini knowledge with a transparent note to the user.
        if "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc):
            fallback_resp = client.models.generate_content(
                model=model_name,
                contents=(
                    f"{prompt}\n\n"
                    "Be transparent about typical weekly closing days and remind the user "
                    "to verify exact holiday/seasonal hours on the official website."
                ),
                config=types.GenerateContentConfig(temperature=0.3),
            )
            notice = (
                "> ℹ️ **Note:** Live Google Search grounding reached the free-tier API quota (`429`), "
                "so this answer uses Gemini's built-in knowledge as a fallback. "
                "Always double-check official museum websites for seasonal or holiday changes.\n\n"
            )
            return AgentResearchReply(
                answer=notice + (fallback_resp.text or "No response generated."),
                tool_trace=[
                    {
                        "tool_name": "fallback_standard_gemini",
                        "arguments": {"reason": "Google Search Grounding 429 quota limit"},
                        "result": {"status": "Answered using standard Gemini model"},
                    }
                ],
            )
        raise

    # Extract any web sources Gemini used so the user can verify them directly
    sources: list[dict] = []
    try:
        metadata = response.candidates[0].grounding_metadata
        if metadata and metadata.grounding_chunks:
            for chunk in metadata.grounding_chunks:
                if chunk.web:
                    sources.append(
                        {
                            "title": chunk.web.title or "Web Source",
                            "url": chunk.web.uri or "",
                        }
                    )
    except Exception:
        pass

    trace = [
        {
            "tool_name": "google_search (Gemini Web Grounding)",
            "arguments": {"query_context": question},
            "result": {"sources_found": sources or "Live web search completed"},
        }
    ]
    return AgentResearchReply(
        answer=response.text or "No live search answer returned.",
        tool_trace=trace,
    )


def recommend_restaurants(
    prefs: TripPreferences,
    city: str,
    country: str = "",
    max_meal_budget: float | None = None,
    preferred_restaurant_style: str = "",
) -> DiningRecommendations:
    """Recommend real restaurants & food spots tailored to user's own meal budget and restaurant style."""
    location = f"{city}, {country}".strip(", ")
    special_needs = []
    if prefs.travelling_with_kids:
        special_needs.append(
            f"Travelling with child/children ({prefs.children_ages or 'kids'}) — note kid-friendly options."
        )
    if prefs.travelling_with_pets:
        special_needs.append(
            f"Travelling with pet ({prefs.pet_details or 'pet'}) — note outdoor terraces / pet-friendly spots."
        )
    if prefs.accessibility_needs:
        special_needs.append(
            "Reduced mobility / wheelchair accessibility needed — note step-free access where relevant."
        )
    special_text = " ".join(special_needs) or "Standard adult dining preferences."

    budget_rule = (
        f"STRICT MEAL BUDGET: Keep average cost per person at or under {max_meal_budget:.0f} {prefs.currency} per meal!"
        if (max_meal_budget is not None and max_meal_budget > 0)
        else "Cover a mix of price tiers (€ Budget, €€ Mid-Range, €€€ Upscale)."
    )
    style_rule = (
        f"USER'S REQUESTED KIND OF RESTAURANT / CUISINE: '{preferred_restaurant_style}'. Prioritize places that match this style!"
        if preferred_restaurant_style.strip()
        else "Cover a natural variety of local restaurant typologies."
    )

    prompt = f"""
You are a local food critic and travel dining curator.
Recommend 8 to 12 REAL, well-known, well-loved restaurants and places to eat in **{location}**.

TRIP CONTEXT:
- Destination: {location}
- Travellers: {prefs.num_travellers} ({prefs.travel_group})
- Currency: {prefs.currency}
- Special notes: {special_text}

USER DINING PREFERENCES:
- {budget_rule}
- {style_rule}

RULES:
1. Express `avg_cost_per_person` in {prefs.currency} (e.g., '{prefs.currency} 12-18').
2. Give each place a clear, natural `typology` label that reflects what the user asked for (e.g., 'Pizzeria', 'Local Tavern', 'Ramen', 'Seafood', 'Vegan Café', 'Street Food', etc.).
3. Recommend REAL places that actually exist in {location}, with accurate neighborhoods and signature dishes.
""".strip()

    return generate_structured(prompt, DiningRecommendations, temperature=0.6)


def get_demo_restaurants(
    prefs: TripPreferences,
    city: str,
    country: str = "",
) -> DiningRecommendations:
    """Sample dining guide for Demo Mode."""
    loc = f"{city}, {country}".strip(", ")
    cur = prefs.currency
    return DiningRecommendations(
        destination_label=loc,
        dining_overview=(
            f"Demo Mode: A sample dining guide for {loc} spanning budget markets, "
            "traditional local spots, cafés, and upscale restaurants."
        ),
        places=[
            RestaurantSpot(
                name=f"{city} Central Food Market",
                typology="Street Food & Markets",
                price_tier="€ (Budget)",
                avg_cost_per_person=f"{cur} 8–14",
                neighborhood="Old Town",
                must_try_dish="Fresh seasonal tapas & local street snacks",
                why_go="Lively morning market with dozens of local stalls at unbeatable prices.",
                practical_note="Go before 14:00; stroller and wheelchair accessible main aisles.",
            ),
            RestaurantSpot(
                name=f"Bodega Tradicional {city}",
                typology="Traditional / Local",
                price_tier="€€ (Mid-Range)",
                avg_cost_per_person=f"{cur} 20–30",
                neighborhood="Historic Center",
                must_try_dish="Slow-cooked regional specialty & house wine",
                why_go="Family-run neighborhood favorite known for generous authentic portions.",
                practical_note="Book ahead for Friday/Saturday dinner; outdoor terrace available.",
            ),
            RestaurantSpot(
                name="Café del Mirador",
                typology="Casual Bistro & Café",
                price_tier="€ (Budget)",
                avg_cost_per_person=f"{cur} 10–16",
                neighborhood="Waterfront",
                must_try_dish="Artisanal sandwiches & fresh-squeezed juice",
                why_go="Relaxed sunny terrace ideal for a quick lunch or afternoon coffee.",
                practical_note="Kid-friendly and pet-friendly outdoor seating.",
            ),
            RestaurantSpot(
                name="Marisquería La Costa",
                typology="Seafood / Regional Specialty",
                price_tier="€€ (Mid-Range)",
                avg_cost_per_person=f"{cur} 28–40",
                neighborhood="Harbor / Beachfront",
                must_try_dish="Grilled catch of the day & seafood rice",
                why_go="Fresh daily catch right by the water with friendly service.",
                practical_note="Lunch is the best time for fresh catch; ask for daily specials.",
            ),
            RestaurantSpot(
                name="Verde & Terra Kitchen",
                typology="Vegetarian / Healthy",
                price_tier="€€ (Mid-Range)",
                avg_cost_per_person=f"{cur} 16–24",
                neighborhood="Creative Quarter",
                must_try_dish="Roasted seasonal bowl & homemade hummus",
                why_go="Bright, modern spot great for plant-based and light Mediterranean meals.",
                practical_note="Step-free entrance and high chairs available.",
            ),
            RestaurantSpot(
                name="Pastelería Antigua",
                typology="Bakery & Sweets",
                price_tier="€ (Budget)",
                avg_cost_per_person=f"{cur} 5–9",
                neighborhood="Main Square",
                must_try_dish="Warm traditional morning pastry & espresso",
                why_go="Beloved local bakery operating for decades—perfect breakfast stop.",
                practical_note="Takeaway or standing counter; busiest around 09:00.",
            ),
            RestaurantSpot(
                name=f"Ristorante Panoramico {city}",
                typology="Fine Dining",
                price_tier="€€€ (Upscale)",
                avg_cost_per_person=f"{cur} 60–90",
                neighborhood="Panoramic Hill / Promenade",
                must_try_dish="Chef's seasonal tasting menu",
                why_go="Special-occasion dining with modern twists on classic local ingredients.",
                practical_note="Reservation required at least 3–5 days in advance.",
            ),
            RestaurantSpot(
                name="Osteria del Porto",
                typology="Traditional / Local",
                price_tier="€ (Budget)",
                avg_cost_per_person=f"{cur} 14–20",
                neighborhood="Old Port",
                must_try_dish="Daily set lunch menu (Menú del Día)",
                why_go="Great-value weekday lunch menu popular with local workers and families.",
                practical_note="Lunch menu usually served 13:00–15:30.",
            ),
        ],
    )
