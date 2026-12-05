
from fastapi import FastAPI
from pydantic import BaseModel
import re
import os
import requests
from fastapi.middleware.cors import CORSMiddleware
from fastapi import HTTPException
from dotenv import load_dotenv
from google import genai
load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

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

    message = request.message
    message = re.sub(
        r"\b([A-Za-z]+)\s+ku\b",
        r"to \1",
        message,
        flags=re.IGNORECASE
    )

    message = re.sub(
        r"\bnaal\b",
        "days",
        message,
        flags=re.IGNORECASE
    )

    destination_match = re.search(
        r"\b(?:to|visit)\s+([A-Za-z][A-Za-z\s-]*?)(?=\s+(?:for|within|under|with|on|budget)\b|[,.!?]|$)",
        message,
        re.IGNORECASE
    )

    duration_match = re.search(
        r"\b(\d+)\s*[- ]?\s*days?\b",
        message,
        re.IGNORECASE
    )

    budget_match = re.search(
        r"(?:₹|rs\.?|rupees)\s*([\d,]+)|(?:within|under|budget(?:\s+of)?)\s*(?:₹|rs\.?|rupees)?\s*([\d,]+)",
        message,
        re.IGNORECASE
    )
    travellers_match = re.search(
    r"\b(\d+)\s*(?:people|persons|travellers|travelers|members)\b",
    message,
    re.IGNORECASE
    )

    return {
        "destination": destination_match.group(1).strip() if destination_match else None,
        "duration_days": int(duration_match.group(1)) if duration_match else None,
        "budget_inr": int((budget_match.group(1) or budget_match.group(2)).replace(",", "")) if budget_match else None,
        "travellers": int(travellers_match.group(1)) if travellers_match else None
    }
destinations = {
    "ooty": {
        "day_activities": [
            ["Visit Ooty Lake", "Explore the Botanical Garden", "Enjoy a toy train ride"],
            ["Visit Doddabetta Peak", "Explore the Tea Museum", "Visit Rose Garden"],
            ["Visit Pykara Lake", "Explore Pykara Waterfalls", "Enjoy local shopping"]
        ]
    },
    "chennai": {
        "day_activities": [
            ["Visit Marina Beach", "Explore Kapaleeshwarar Temple", "Visit San Thome Basilica"],
            ["Explore Fort St. George", "Visit Government Museum", "Enjoy shopping at T. Nagar"],
            ["Visit Elliot's Beach", "Explore Besant Nagar", "Enjoy local food"]
        ]
    },
    "pondicherry": {
        "day_activities": [
            ["Explore French Quarter", "Visit Rock Beach", "Visit White Town"],
            ["Visit Auroville", "Explore Serenity Beach", "Enjoy local cafes"],
            ["Visit Paradise Beach", "Explore local markets", "Visit Sri Aurobindo Ashram"]
        ]
    }
}
@app.post("/itinerary")
def generate_itinerary(request: ItineraryRequest):

    destination = request.destination.lower()

    if destination not in destinations:
        return {"error": "Sorry, this destination is not supported yet."}

    activities = destinations[destination]["day_activities"]
    estimated_cost = (
    1500 * request.travellers * request.duration_days
)

    if request.budget_inr is None:
        budget_status = "Budget not provided"
    elif estimated_cost <= request.budget_inr:
        budget_status = "Within budget"
    else:
        budget_status = "Over budget"
    if budget_status == "Budget not provided":
        budget_recommendation = "Please provide your travel budget."

    elif budget_status == "Within budget":
        budget_recommendation = "Great! Your trip fits within your budget."

    else:
        budget_recommendation = "Consider reducing your trip duration or number of travellers to save money."
    itinerary = []

    for day in range(request.duration_days):

        daily_plan = activities[day % len(activities)]

        itinerary.append({
            "day": day + 1,
            "activities": daily_plan
        })

    return {
    "destination": request.destination,
    "duration_days": request.duration_days,
    "travellers": request.travellers,
    "budget_inr": request.budget_inr,
    "estimated_cost": estimated_cost,
    "budget_status": budget_status,
    "budget_recommendation": budget_recommendation,
    "itinerary": itinerary
}
@app.post("/gemini-chat")
def gemini_chat(request: ChatRequest):

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=request.message
    )

    return {
        "user_message": request.message,
        "gemini_response": response.text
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