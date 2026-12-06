
from fastapi import FastAPI
from pydantic import BaseModel
import re
import os
import requests
from fastapi.middleware.cors import CORSMiddleware
from fastapi import HTTPException
from dotenv import load_dotenv
load_dotenv(override=True)

gemini_key = os.getenv("GEMINI_API_KEY")

print("Gemini key loaded:", bool(gemini_key))
print("Gemini key format:", gemini_key[:4] if gemini_key else "MISSING")



def generate_gemini_content(prompt, json_mode=False):
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="Gemini API key is missing"
        )

    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"

    headers = {
        "x-goog-api-key": api_key
    }

    payload = {
        "contents": [
            {"parts": [{"text": prompt}]}
        ]
    }

    if json_mode:
        payload["generationConfig"] = {
            "responseMimeType": "application/json"
        }

    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=60
    )

    response.raise_for_status()

    data = response.json()

    return data["candidates"][0]["content"]["parts"][0]["text"]
app = FastAPI(
    title="VoyageAI",
    description="Multilingual Voice-First Travel Concierge",
    version="1.0.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str
class ItineraryRequest(BaseModel):
    destination: str
    duration_days: int
    travellers: int = 1
    budget_inr: int = None
class FlightRequest(BaseModel):
    departure_id: str
    arrival_id: str
    outbound_date: str
    adults: int = 1
    return_date: str | None = None
class HotelRequest(BaseModel):
    destination: str
    check_in_date: str
    check_out_date: str
    adults: int = 2
class WeatherRequest(BaseModel):
    destination: str
@app.get("/")
def home():
    return {"message": "Welcome to VoyageAI!"}

@app.get("/health")
def health():
    return {"status": "healthy"}

@app.post("/chat")
def chat(request: ChatRequest):
    return {
        "user_message": request.message,
        "ai_response": f"Hello! I received your travel request: {request.message}"
    }


@app.post("/extract-intent")
def extract_intent(request: ChatRequest):

    prompt = f"""
    Extract travel information from the user's message.

    User message: {request.message}

    Return ONLY valid JSON with these fields:
    {{
        "destination": "destination name or null",
        "duration_days": number or null,
        "budget_inr": number or null,
        "travellers": number or null
    }}

    Rules:
    - Understand English and Tanglish.
    - Convert budget to INR.
    - If the user says "3 friends", travellers means 4
      (the user plus 3 friends).
    - Do not guess missing information.
    """

    try:
       import json
       response_text = generate_gemini_content(prompt, json_mode=True)
       travel_details = json.loads(response_text)
       return travel_details

    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Travel intent extraction failed: {str(e)}"
        )


@app.post("/itinerary")
def generate_itinerary(request: ItineraryRequest):

    if request.duration_days <= 0 or request.travellers <= 0:
        raise HTTPException(
            status_code=400,
            detail="Duration and travellers must be greater than zero"
        )

    prompt = f"""
    You are VoyageAI, an intelligent travel planning assistant.

    Create a personalised {request.duration_days}-day travel itinerary
    for {request.destination}.

    Number of travellers: {request.travellers}
    Budget in INR: {request.budget_inr}

    Return a day-by-day itinerary with 3 activities per day.

    Include:
    - Day number
    - Places to visit
    - Suggested activities
    - Travel tips

    Return the result in clear, structured JSON format.
    """

    try:
        import json

        response_text = generate_gemini_content(prompt, json_mode=True)
        itinerary = json.loads(response_text)

        return {
            "destination": request.destination,
            "duration_days": request.duration_days,
            "travellers": request.travellers,
            "budget_inr": request.budget_inr,
            "itinerary": itinerary
        }

    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Gemini itinerary generation failed: {str(e)}"
        )

@app.post("/gemini-chat")
def gemini_chat(request: ChatRequest):

    response_text = generate_gemini_content(request.message)

    return {
        "user_message": request.message,
        "gemini_response": response_text
    }
@app.post("/flights")
def search_flights(request: FlightRequest):

    api_key = os.getenv("SERPAPI_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="SerpApi API key is missing"
        )

    params = {
    "engine": "google_flights",
    "api_key": api_key,
    "departure_id": request.departure_id,
    "arrival_id": request.arrival_id,
    "outbound_date": request.outbound_date,
    "adults": request.adults,
    "currency": "INR",
    "hl": "en",
    "gl": "in"
    }
    if request.return_date:
        params["return_date"] = request.return_date
        params["type"] = "1"
    else:
        params["type"] = "2"

    try:
        response = requests.get(
            "https://serpapi.com/search",
            params=params,
            timeout=60
        )

        response.raise_for_status()
        data = response.json()

        if "error" in data:
            raise HTTPException(status_code=502, detail=data["error"])

        return {
            "best_flights": data.get("best_flights", []),
            "other_flights": data.get("other_flights", []),
            "price_insights": data.get("price_insights", {})
        }

    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=str(e))
@app.post("/hotels")
def search_hotels(request: HotelRequest):

    api_key = os.getenv("SERPAPI_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="SerpApi API key is missing"
        )

    params = {
        "engine": "google_hotels",
        "api_key": api_key,
        "q": request.destination,
        "check_in_date": request.check_in_date,
        "check_out_date": request.check_out_date,
        "adults": request.adults,
        "currency": "INR",
        "gl": "in",
        "hl": "en"
    }

    try:
        response = requests.get(
            "https://serpapi.com/search",
            params=params,
            timeout=60
        )

        response.raise_for_status()
        data = response.json()

        if "error" in data:
            raise HTTPException(status_code=502, detail=data["error"])

        return {
            "destination": request.destination,
            "hotels": data.get("properties", [])
        }

    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=str(e))
@app.post("/weather")
def get_weather(request: WeatherRequest):

    try:
        # Step 1: Find destination coordinates
        geo_response = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={
                "name": request.destination,
                "countryCode": "IN" if request.destination.lower() == "goa" else None,
                "count": 1,
                "language": "en",
                "format": "json"
            },
            timeout=30
        )

        geo_response.raise_for_status()
        geo_data = geo_response.json()

        locations = geo_data.get("results", [])

        if not locations:
            raise HTTPException(
                status_code=404,
                detail="Destination not found"
            )

        location = locations[0]

        # Step 2: Fetch weather using coordinates
        weather_response = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": location["latitude"],
                "longitude": location["longitude"],
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "forecast_days": 3,
                "timezone": "auto"
            },
            timeout=30
        )

        weather_response.raise_for_status()
        weather_data = weather_response.json()

        return {
            "destination": location["name"],
            "country": location.get("country"),
            "current_weather": weather_data.get("current"),
            "three_day_forecast": weather_data.get("daily")
        }

    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=str(e))

@app.post("/plan-trip")
def plan_trip(request: ChatRequest):

    # Step 1: Extract travel details using Gemini
    prompt = f"""
    Extract travel information from this message:
    {request.message}

    Return ONLY valid JSON:
    {{
        
    "destination": "string or null",
    "departure_city": "departure city or null",
    "outbound_date": "YYYY-MM-DD or null",
    "return_date": "YYYY-MM-DD or null",
    "duration_days": number or null,
    "budget_inr": number or null,
    "travellers": number or null

    }}

    Understand English and Tanglish.
    Do not guess missing information.
    Convert dates into YYYY-MM-DD format.
    If the user says "tomorrow" or "next Monday", interpret it relative to the current date.
    Extract the departure city separately from the destination.
    Extract the IATA airport codes for departure and arrival cities.

    IMPORTANT:
    - Always include both departure_id and arrival_id in the JSON.
    - Chennai = MAA
    - Goa = GOI
    - If the departure city is Chennai, departure_id must be MAA.
    - If the destination is Goa, arrival_id must be GOI.
    - Never omit these fields.
    """

    try:
        import json

        response_text = generate_gemini_content(prompt, json_mode=True)
        details = json.loads(response_text)
        
        # Step 2: Check required information
        required_fields = [
         "destination",
         "departure_city",
        "departure_city",
        "outbound_date",
        "duration_days",
        "travellers"
        ]

        missing_fields = [
            field for field in required_fields
            if not details.get(field)
        ]

        if missing_fields:
            return {
                "message": "Please provide the missing travel details.",
                "missing_fields": missing_fields,
                "extracted_details": details
            }

        # Step 3: Generate itinerary using Gemini
        itinerary_request = ItineraryRequest(
            destination=details["destination"],
            duration_days=details["duration_days"],
            travellers=details["travellers"],
            budget_inr=details.get("budget_inr")
        )

        itinerary_result = generate_itinerary(itinerary_request)
        flight_request = FlightRequest(
        departure_id=details["departure_id"],
        arrival_id=details["arrival_id"],
        outbound_date=details["outbound_date"],
        adults=details["travellers"],
        return_date=details.get("return_date")
        )
        
        try:
            flight_result = search_flights(flight_request)
        except Exception as e:
            flight_result = {
            "error": "Flight results currently unavailable",
            "details": str(e)
            }
        try:
            weather_result = get_weather(
            WeatherRequest(destination=details["destination"])
        )
        except Exception as e:
            weather_result = {
            "error": "Weather service temporarily unavailable",
            "details": str(e)
            }

        # Step 4: Return complete result
        return {
        "travel_details": details,
        "travel_plan": itinerary_result,
        "flights": flight_result,
        "weather": weather_result
        }

    except Exception as e:
        print("PLAN-TRIP ERROR:", repr(e))
        raise HTTPException(
            status_code=502,
            detail=f"Trip planning failed: {str(e)}"
        )
