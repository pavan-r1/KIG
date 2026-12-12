from __future__ import annotations

import os
import re
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.database.postgres import get_db
from app.models.crop import CropRecord
from app.models.farmer import FarmerProfile
from app.models.insurance import InsuranceClaim
from app.models.land import LandRecord
from app.models.user import User
from app.api.v1.schemes import get_recommended_schemes
from app.api.v1.mandi_live import get_live_mandi_prices

router = APIRouter(prefix="/assistant", tags=["Agricultural Assistant"])


class AssistantRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    language: Literal["auto", "en", "kn", "hi", "ta", "te", "ml", "mr", "bn", "gu", "pa", "or", "ur"] = "auto"


def detect_ui_action(question: str) -> dict | None:
    """Map supported farmer commands to safe, allow-listed frontend actions."""
    q = " ".join(question.casefold().split())
    if any(term in q for term in ("mandi", "market price", "market rate", "ಮಾರುಕಟ್ಟೆ ಬೆಲೆ", "ಮಂಡಿ ಬೆಲೆ", "ಮಾರುಕಟ್ಟೆ", "ಬೆಲೆ")):
        return {"type": "NAVIGATE", "path": "/farmer/mandi"}
    if any(term in q for term in ("scheme", "yojana", "ಯೋಜನೆ", "ಸರ್ಕಾರಿ ಯೋಜನೆ")):
        return {"type": "NAVIGATE", "path": "/farmer/schemes"}
    if any(term in q for term in ("profile", "ನನ್ನ ಪ್ರೊಫೈಲ್", "ಪ್ರೊಫೈಲ್")):
        return {"type": "NAVIGATE", "path": "/farmer/profile"}
    if any(term in q for term in ("capture photo", "take photo", "click photo", "photo tege", "ಫೋಟೋ ತೆಗ", "ಚಿತ್ರ ತೆಗ")):
        return {"type": "CAPTURE_PHOTO"}
    if any(term in q for term in ("open camera", "start camera", "ಕ್ಯಾಮೆರಾ ತೆರ", "ಕ್ಯಾಮೆರಾ ಓಪನ್")):
        return {"type": "OPEN_CAMERA"}
    # A request to start the claim flow is not consent to submit a claim.
    if any(term in q for term in ("madbeku", "ಮಾಡಬೇಕು", "start claim", "file a claim", "ನಾನು ಕ್ಲೈಮ್", "ಬೆಳೆ ವಿಮೆ")) and any(term in q for term in ("claim", "ಕ್ಲೈಮ್", "ದಾವೆ", "insurance", "ವಿಮೆ")):
        return {"type": "NAVIGATE", "path": "/farmer/insurance", "intent": "start_claim"}
    if any(term in q for term in ("submit claim", "confirm claim", "claim submit", "ಕ್ಲೈಮ್ ಸಲ್ಲಿಸ", "ದಾವೆ ಸಲ್ಲಿಸ")):
        return {"type": "SUBMIT_CLAIM"}
    if any(term in q for term in ("policy number", "policy no", "ಪಾಲಿಸಿ ಸಂಖ್ಯೆ")):
        value = re.sub(r".*?(?:policy number|policy no|ಪಾಲಿಸಿ ಸಂಖ್ಯೆ)\s*", "", question, flags=re.I).strip()
        return {"type": "FILL_CLAIM_FIELD", "field": "policy_number", "value": value} if value else None

    amount = re.search(r"(?:₹|rs\.?\s*)?([0-9][0-9,]*(?:\.[0-9]+)?)\s*(?:rupees|ರೂಪಾಯಿ)?", q)
    if amount and any(term in q for term in ("loss", "amount", "ಲಾಸ್", "ನಷ್ಟ", "ರೂಪಾಯಿ")):
        return {"type": "FILL_CLAIM_FIELD", "field": "estimated_loss", "value": float(amount.group(1).replace(",", ""))}
    area = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(?:acres?|ಎಕರೆ)", q)
    if area:
        return {"type": "FILL_CLAIM_FIELD", "field": "area_acres", "value": float(area.group(1))}
    incident_values = {
        "Dry Spell / Deficit Rainfall": ("drought", "dry spell", "ಬರ", "ಮಳೆ ಕೊರತೆ"),
        "Unseasonal Rain / Hailstorm": ("hailstorm", "unseasonal rain", "ಆಲಿಕಲ್ಲು", "ಅಕಾಲಿಕ ಮಳೆ"),
        "Flood / Waterlogging": ("flood", "waterlogging", "ಪ್ರವಾಹ", "ನೆರೆ"),
        "Pest / Disease Outbreak": ("pest", "disease", "ಕೀಟ", "ರೋಗ"),
    }
    for incident, terms in incident_values.items():
        if any(term in q for term in terms):
            return {"type": "FILL_CLAIM_FIELD", "field": "incident_type", "value": incident}
    crop_values = {
        "ragi": ("ragi", "finger millet", "ರಾಗಿ"),
        "rice": ("rice", "paddy", "ಅಕ್ಕಿ", "ಭತ್ತ"),
        "maize": ("maize", "corn", "ಮೆಕ್ಕೆಜೋಳ"),
        "jowar": ("jowar", "sorghum", "ಜೋಳ"),
        "wheat": ("wheat", "ಗೋಧಿ"),
        "tomato": ("tomato", "ಟೊಮೇಟೊ", "ಟೊಮ್ಯಾಟೊ"),
    }
    for crop_name, terms in crop_values.items():
        if any(term in q for term in terms):
            return {"type": "FILL_CLAIM_FIELD", "field": "crop_id", "crop_name": crop_name}
    if any(term in q for term in ("mandi", "market price", "market rate", "ಮಾರುಕಟ್ಟೆ ಬೆಲೆ", "ಮಂಡಿ ಬೆಲೆ")):
        return {"type": "NAVIGATE", "path": "/farmer/mandi"}
    if any(term in q for term in ("scheme", "yojana", "ಯೋಜನೆ", "ಸರ್ಕಾರಿ ಯೋಜನೆ")):
        return {"type": "NAVIGATE", "path": "/farmer/schemes"}
    if any(term in q for term in ("profile", "ನನ್ನ ಪ್ರೊಫೈಲ್", "ಪ್ರೊಫೈಲ್")):
        return {"type": "NAVIGATE", "path": "/farmer/profile"}
    if any(term in q for term in ("claim", "insurance", "ನಾನು ಕ್ಲೈಮ್", "ಕ್ಲೈಮ್", "ಬೆಳೆ ವಿಮೆ")):
        return {"type": "NAVIGATE", "path": "/farmer/insurance", "intent": "start_claim"}
    return None


class KnowledgeItem:
    def __init__(self, title: str, text: str, source: str, terms: tuple[str, ...]):
        self.title, self.text, self.source, self.terms = title, text, source, terms


KNOWLEDGE = [
    KnowledgeItem("PMFBY claim guidance", "For a crop loss, notify the insurer or designated agriculture office promptly and follow the current season's notification deadline. Keep your policy or application number, bank details, land or tenancy record, crop and sowing details, and dated loss evidence ready. Track the claim in KIG Crop Insurance and respond to document requests. Deadlines and required evidence vary by notified crop, area, and loss type; confirm them with the current official notification.", "PMFBY official portal: https://pmfby.gov.in/", ("claim", "insurance", "pmfby", "crop loss", "document")),
    KnowledgeItem("Mandi price interpretation", "KIG market records report min, modal, and max prices per quintal with the observation date and market. The modal price is the most commonly reported rate, not a guaranteed offer. Compare nearby markets, account for transport and quality deductions, and check the observation date before selling. Forecasts are estimates and should not be treated as guaranteed prices.", "KIG mandi market records", ("mandi", "price", "market", "sell", "forecast", "quintal")),
    KnowledgeItem("PM-KISAN overview", "PM-KISAN provides income support to eligible landholding farmer families under the current scheme rules. Check beneficiary status, e-KYC requirements, exclusions, and current instructions on the official portal. Keep land records and Aadhaar-linked bank details available; KIG does not determine final eligibility.", "PM-KISAN official portal: https://pmkisan.gov.in/", ("pm kisan", "pm-kisan", "kisan", "income support", "ekyc", "e-kyc")),
    KnowledgeItem("Kisan Credit Card", "Kisan Credit Card provides eligible farmers access to agricultural credit through participating banks. Eligibility, sanctioned limits, interest support, and required documents depend on bank and current scheme rules. Contact your bank or agriculture office with identity, land or cultivation records, and cropping details.", "Kisan Credit Card information: https://www.myscheme.gov.in/", ("kcc", "credit", "loan", "interest", "bank")),
    KnowledgeItem("Karnataka micro-irrigation", "Drip and sprinkler assistance can depend on the crop, farmer category, water source, approved equipment, and current state allocation. Confirm current application windows and subsidy rules with the Karnataka agriculture or horticulture department before purchasing equipment.", "Karnataka Raitha Mitra: https://raitamitra.karnataka.gov.in/", ("irrigation", "drip", "sprinkler", "pmksy", "water")),
    KnowledgeItem("KIG account and services", "Use Crop Insurance to submit and track claims, Mandi Intelligence to compare observed prices and forecasts, and Government Schemes to review scheme summaries matched to your profile. Scheme matches are informational; the responsible department makes the eligibility decision.", "KIG platform", ("kig", "account", "dashboard", "where", "navigate", "scheme")),
]

def retrieve(question: str) -> list[KnowledgeItem]:
    q = question.casefold()
    ranked = sorted(
        ((sum(1 for term in item.terms if term in q), item) for item in KNOWLEDGE),
        key=lambda pair: pair[0],
        reverse=True,
    )
    if not ranked or ranked[0][0] == 0:
        return [KNOWLEDGE[-1]]
    return [item for score, item in ranked[:3] if score > 0]


COMMODITY_TERMS: dict[str, tuple[str, ...]] = {
    "ragi": ("finger millet", "ragi", "ರಾಗಿ", "रागी", "मंडुआ", "नाचनी", "రాగి", "கேழ்வரகு", "റാഗി", "നാച്ചണി", "नाचणी", "রাগি", "નાચણી", "ਮੰਡੂਆ", "ମାଣ୍ଡିଆ", "راگی", "ناچنی"),
    "rice": ("paddy", "rice", "ಅಕ್ಕಿ", "ಭತ್ತ", "चावल", "धान", "బియ్యం", "వరి", "அரிசி", "நெல்", "അരി", "നെല്ല്", "तांदूळ", "भात", "চাল", "ধান", "ચોખા", "ડાંગર", "ਚੌਲ", "ਝੋਨਾ", "ଚାଉଳ", "ଧାନ", "چاول", "دھان"),
    "maize": ("maize", "corn", "ಮೆಕ್ಕೆಜೋಳ", "ಮೆಕ್ಕೆ", "मक्का", "మొక్కజొన్న", "மக்காச்சோளம்", "சோளம்", "ചോളം", "मका", "ভুট্টা", "મકાઈ", "ਮੱਕੀ", "ମକା", "مکئی"),
    "jowar": ("sorghum", "jowar", "ಜೋಳ", "ज्वार", "జొన్న", "சோளம்", "ചോളം", "ज्वारी", "জোয়ার", "જુવાર", "ਜਵਾਰ", "ଜଅ", "جوار"),
    "bajra": ("pearl millet", "bajra", "ಸಜ್ಜೆ", "ಬಜ್ರಾ", "बाजरा", "సజ్జలు", "கம்பு", "ബജ്റ", "बाजरी", "বাজরা", "બાજરી", "ਬਾਜਰਾ", "ବାଜରା", "باجرہ"),
    "wheat": ("wheat", "ಗೋಧಿ", "गेहूं", "గోధుమ", "கோதுமை", "ഗോതമ്പ്", "गहू", "গম", "ઘઉં", "ਕਣਕ", "ଗହମ", "گندم"),
    "groundnut": ("groundnut", "peanut", "ಶೇಂಗಾ", "ಕಡಲೆಕಾಯಿ", "मूंगफली", "వేరుశెనగ", "நிலக்கடலை", "നിലക്കടല", "भुईमूग", "চিনাবাদাম", "મગફળી", "ਮੂੰਗਫਲੀ", "ଚିନାବାଦାମ", "مونگ پھلی"),
    "tur": ("pigeon pea", "pigeonpea", "arhar", "toor", "tur", "ತೊಗರಿ", "अरहर", "तूर", "కందులు", "துவரை", "തുവര", "तूर", "অড়হর", "તુવેર", "ਤੂਰ", "ହରଡ଼", "ارہر", "توور"),
    "onion": ("onion", "ಈರುಳ್ಳಿ", "प्याज", "ఉల్లిపాయ", "வெங்காயம்", "സവാള", "कांदा", "পেঁয়াজ", "ડુંગળી", "ਪਿਆਜ਼", "ପିଆଜ", "پیاز"),
    "tomato": ("tomato", "ಟೊಮೇಟೊ", "टमाटर", "టమాటా", "தக்காளி", "തക്കാളി", "टोमॅटो", "টমেটো", "ટામેટાં", "ਟਮਾਟਰ", "ଟମାଟୋ", "ٹماٹر"),
    "potato": ("potato", "ಆಲೂಗಡ್ಡೆ", "आलू", "బంగాళాదుంప", "உருளைக்கிழங்கு", "ഉരുളക്കിഴങ്ങ്", "बटाटा", "আলু", "બટાકા", "ਆਲੂ", "ଆଳୁ", "آلو"),
}
DATA_GOV_COMMODITY_QUERY = {"ragi": "Ragi", "rice": "Paddy", "maize": "Maize", "jowar": "Jowar", "bajra": "Bajra", "wheat": "Wheat", "groundnut": "Groundnut", "tur": "Arhar", "onion": "Onion", "tomato": "Tomato", "potato": "Potato"}
COMMODITY_LOCAL_NAMES: dict[str, dict[str, str]] = {
    "ragi": {"kn": "ರಾಗಿ", "hi": "रागी", "te": "రాగి", "ta": "கேழ்வரகு", "ml": "റാഗി", "mr": "नाचणी", "bn": "রাগি", "gu": "નાચણી", "pa": "ਮੰਡੂਆ", "or": "ମାଣ୍ଡିଆ", "ur": "راگی"},
    "rice": {"kn": "ಅಕ್ಕಿ", "hi": "चावल", "te": "బియ్యం", "ta": "அரிசி", "ml": "അരി", "mr": "तांदूळ", "bn": "চাল", "gu": "ચોખા", "pa": "ਚੌਲ", "or": "ଚାଉଳ", "ur": "چاول"},
    "maize": {"kn": "ಮೆಕ್ಕೆಜೋಳ", "hi": "मक्का", "te": "మొక్కజొన్న", "ta": "மக்காச்சோளம்", "ml": "ചോളം", "mr": "मका", "bn": "ভুট্টা", "gu": "મકાઈ", "pa": "ਮੱਕੀ", "or": "ମକା", "ur": "مکئی"},
}
COMMODITY_LOCAL_NAMES.update({
    "jowar": {"kn": "ಜೋಳ", "hi": "ज्वार", "te": "జొన్న", "ta": "சோளம்", "ml": "ചോളം", "mr": "ज्वारी", "bn": "জোয়ার", "gu": "જુવાર", "pa": "ਜਵਾਰ", "or": "ଜଅ", "ur": "جوار"},
    "bajra": {"kn": "ಸಜ್ಜೆ", "hi": "बाजरा", "te": "సజ్జలు", "ta": "கம்பு", "ml": "ബജ്റ", "mr": "बाजरी", "bn": "বাজরা", "gu": "બાજરી", "pa": "ਬਾਜਰਾ", "or": "ବାଜରା", "ur": "باجرہ"},
    "wheat": {"kn": "ಗೋಧಿ", "hi": "गेहूं", "te": "గోధుమ", "ta": "கோதுமை", "ml": "ഗോതമ്പ്", "mr": "गहू", "bn": "গম", "gu": "ઘઉં", "pa": "ਕਣਕ", "or": "ଗହମ", "ur": "گندم"},
    "groundnut": {"kn": "ಕಡಲೆಕಾಯಿ", "hi": "मूंगफली", "te": "వేరుశెనగ", "ta": "நிலக்கடலை", "ml": "നിലക്കടല", "mr": "भुईमूग", "bn": "চিনাবাদাম", "gu": "મગફળી", "pa": "ਮੂੰਗਫਲੀ", "or": "ଚିନାବାଦାମ", "ur": "مونگ پھلی"},
    "tur": {"kn": "ತೊಗರಿ", "hi": "अरहर / तूर", "te": "కందులు", "ta": "துவரை", "ml": "തുവര", "mr": "तूर", "bn": "অড়হর", "gu": "તુવેર", "pa": "ਤੂਰ", "or": "ହରଡ଼", "ur": "ارہر"},
    "onion": {"kn": "ಈರುಳ್ಳಿ", "hi": "प्याज", "te": "ఉల్లిపాయ", "ta": "வெங்காயம்", "ml": "സവാള", "mr": "कांदा", "bn": "পেঁয়াজ", "gu": "ડુંગળી", "pa": "ਪਿਆਜ਼", "or": "ପିଆଜ", "ur": "پیاز"},
    "tomato": {"kn": "ಟೊಮೇಟೊ", "hi": "टमाटर", "te": "టమాటా", "ta": "தக்காளி", "ml": "തക്കാളി", "mr": "टोमॅटो", "bn": "টমেটো", "gu": "ટામેટાં", "pa": "ਟਮਾਟਰ", "or": "ଟମାଟୋ", "ur": "ٹماٹر"},
    "potato": {"kn": "ಆಲೂಗಡ್ಡೆ", "hi": "आलू", "te": "బంగాళాదుంప", "ta": "உருளைக்கிழங்கு", "ml": "ഉരുളക്കിഴങ്ങ്", "mr": "बटाटा", "bn": "আলু", "gu": "બટાકા", "pa": "ਆਲੂ", "or": "ଆଳୁ", "ur": "آلو"},
})

MARKET_LABELS: dict[str, dict[str, str]] = {
    "en": {"today": "Today's published market observations", "latest": "Latest available published market observations", "no_today": "No record was published for today. Showing the latest available record from {date}.", "state": "State", "district": "District", "market": "Market", "variety": "Variety", "date": "Date", "minimum": "Minimum", "maximum": "Maximum", "modal": "Modal", "not_reported": "Not reported", "ask": "Which commodity price would you like me to check?", "none": "No matching published market records were returned for {commodity}.", "unavailable": "The live mandi feed is temporarily unavailable. Please try again shortly."},
    "kn": {"today": "ಇಂದು ಪ್ರಕಟವಾದ ಮಾರುಕಟ್ಟೆ ದಾಖಲೆಗಳು", "latest": "ಇತ್ತೀಚಿನ ಲಭ್ಯ ಪ್ರಕಟಿತ ಮಾರುಕಟ್ಟೆ ದಾಖಲೆಗಳು", "no_today": "ಇಂದಿನ ದಾಖಲೆ ಲಭ್ಯವಿಲ್ಲ. {date}ರ ಇತ್ತೀಚಿನ ದಾಖಲೆ ತೋರಿಸಲಾಗಿದೆ.", "state": "ರಾಜ್ಯ", "district": "ಜಿಲ್ಲೆ", "market": "ಮಾರುಕಟ್ಟೆ", "variety": "ತಳಿ", "date": "ದಿನಾಂಕ", "minimum": "ಕನಿಷ್ಠ", "maximum": "ಗರಿಷ್ಠ", "modal": "ಮಾದರಿ ಬೆಲೆ", "not_reported": "ದಾಖಲಾಗಿಲ್ಲ", "ask": "ಯಾವ ಬೆಳೆಯ ಮಾರುಕಟ್ಟೆ ಬೆಲೆಯನ್ನು ಪರಿಶೀಲಿಸಲಿ?", "none": "{commodity}ಗೆ ಹೊಂದುವ ಪ್ರಕಟಿತ ಮಾರುಕಟ್ಟೆ ದಾಖಲೆ ಸಿಗಲಿಲ್ಲ.", "unavailable": "ಮಂಡಿ ಮಾಹಿತಿ ಈಗ ಲಭ್ಯವಿಲ್ಲ. ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಪ್ರಯತ್ನಿಸಿ."},
    "hi": {"today": "आज प्रकाशित मंडी रिकॉर्ड", "latest": "नवीनतम उपलब्ध प्रकाशित मंडी रिकॉर्ड", "no_today": "आज का रिकॉर्ड उपलब्ध नहीं है। {date} का नवीनतम रिकॉर्ड दिखाया गया है।", "state": "राज्य", "district": "ज़िला", "market": "मंडी", "variety": "किस्म", "date": "तारीख", "minimum": "न्यूनतम", "maximum": "अधिकतम", "modal": "मोडल", "not_reported": "दर्ज नहीं", "ask": "आप किस फसल का मंडी भाव जानना चाहते हैं?", "none": "{commodity} के लिए कोई मेल खाता प्रकाशित मंडी रिकॉर्ड नहीं मिला।", "unavailable": "लाइव मंडी जानकारी अभी उपलब्ध नहीं है। थोड़ी देर बाद कोशिश करें।"},
    "te": {"today": "ఈరోజు ప్రచురించిన మార్కెట్ రికార్డులు", "latest": "తాజాగా అందుబాటులో ఉన్న ప్రచురిత మార్కెట్ రికార్డులు", "no_today": "ఈరోజు రికార్డు లేదు. {date} నాటి తాజా రికార్డు చూపిస్తున్నాం.", "state": "రాష్ట్రం", "district": "జిల్లా", "market": "మార్కెట్", "variety": "రకం", "date": "తేదీ", "minimum": "కనిష్ఠం", "maximum": "గరిష్ఠం", "modal": "మోడల్", "not_reported": "నమోదు కాలేదు", "ask": "ఏ పంట మార్కెట్ ధరను చూడాలి?", "none": "{commodity}కు సరిపడే ప్రచురిత మార్కెట్ రికార్డు లేదు.", "unavailable": "లైవ్ మార్కెట్ సమాచారం ప్రస్తుతం అందుబాటులో లేదు. కొద్దిసేపటి తర్వాత ప్రయత్నించండి."},
    "ta": {"today": "இன்று வெளியிடப்பட்ட சந்தைப் பதிவுகள்", "latest": "சமீபத்திய கிடைக்கக்கூடிய சந்தைப் பதிவுகள்", "no_today": "இன்றைய பதிவு இல்லை. {date} தேதியிட்ட சமீபத்திய பதிவு காட்டப்படுகிறது.", "state": "மாநிலம்", "district": "மாவட்டம்", "market": "சந்தை", "variety": "வகை", "date": "தேதி", "minimum": "குறைந்தபட்சம்", "maximum": "அதிகபட்சம்", "modal": "சராசரி விலை", "not_reported": "பதிவில்லை", "ask": "எந்தப் பயிரின் சந்தை விலையைப் பார்க்க வேண்டும்?", "none": "{commodity}க்கான சந்தைப் பதிவு கிடைக்கவில்லை.", "unavailable": "நேரடி சந்தைத் தகவல் தற்காலிகமாக கிடைக்கவில்லை. சிறிது நேரம் கழித்து முயற்சிக்கவும்."},
    "ml": {"today": "ഇന്ന് പ്രസിദ്ധീകരിച്ച വിപണി രേഖകൾ", "latest": "ഏറ്റവും പുതിയ ലഭ്യമായ വിപണി രേഖകൾ", "no_today": "ഇന്നത്തെ രേഖ ലഭ്യമല്ല. {date}ലെ ഏറ്റവും പുതിയ രേഖ കാണിക്കുന്നു.", "state": "സംസ്ഥാനം", "district": "ജില്ല", "market": "വിപണി", "variety": "ഇനം", "date": "തീയതി", "minimum": "കുറഞ്ഞത്", "maximum": "കൂടിയത്", "modal": "മോഡൽ വില", "not_reported": "രേഖപ്പെടുത്തിയിട്ടില്ല", "ask": "ഏത് വിളയുടെ വിപണി വിലയാണ് പരിശോധിക്കേണ്ടത്?", "none": "{commodity}യ്ക്ക് പൊരുത്തമുള്ള വിപണി രേഖ ലഭിച്ചില്ല.", "unavailable": "തത്സമയ വിപണി വിവരം ഇപ്പോൾ ലഭ്യമല്ല. കുറച്ച് കഴിഞ്ഞ് വീണ്ടും ശ്രമിക്കുക."},
    "mr": {"today": "आज प्रसिद्ध झालेले बाजारभाव", "latest": "नवीनतम उपलब्ध बाजार नोंदी", "no_today": "आजची नोंद उपलब्ध नाही. {date} ची नवीनतम नोंद दाखवत आहे.", "state": "राज्य", "district": "जिल्हा", "market": "बाजार", "variety": "जात", "date": "दिनांक", "minimum": "किमान", "maximum": "कमाल", "modal": "मोडल", "not_reported": "नोंद नाही", "ask": "कोणत्या पिकाचा बाजारभाव तपासू?", "none": "{commodity} साठी जुळणारी बाजार नोंद मिळाली नाही.", "unavailable": "थेट बाजार माहिती सध्या उपलब्ध नाही. थोड्या वेळाने पुन्हा प्रयत्न करा."},
    "bn": {"today": "আজ প্রকাশিত বাজারের তথ্য", "latest": "সর্বশেষ উপলভ্য বাজারের তথ্য", "no_today": "আজকের তথ্য নেই। {date} তারিখের সর্বশেষ তথ্য দেখানো হচ্ছে।", "state": "রাজ্য", "district": "জেলা", "market": "বাজার", "variety": "জাত", "date": "তারিখ", "minimum": "সর্বনিম্ন", "maximum": "সর্বোচ্চ", "modal": "মোডাল", "not_reported": "নথিভুক্ত নয়", "ask": "কোন ফসলের বাজারদর দেখব?", "none": "{commodity}-এর কোনো মিলে যাওয়া বাজার তথ্য নেই।", "unavailable": "লাইভ বাজারের তথ্য এখন পাওয়া যাচ্ছে না। কিছুক্ষণ পরে আবার চেষ্টা করুন।"},
    "gu": {"today": "આજના પ્રકાશિત બજારના ભાવ", "latest": "તાજેતરના ઉપલબ્ધ બજાર રેકોર્ડ", "no_today": "આજનો રેકોર્ડ ઉપલબ્ધ નથી. {date}નો તાજેતરનો રેકોર્ડ બતાવ્યો છે.", "state": "રાજ્ય", "district": "જિલ્લો", "market": "બજાર", "variety": "જાત", "date": "તારીખ", "minimum": "ન્યૂનતમ", "maximum": "મહત્તમ", "modal": "મોડલ", "not_reported": "નોંધાયેલ નથી", "ask": "કયા પાકનો બજાર ભાવ તપાસું?", "none": "{commodity} માટે મેળ ખાતો બજાર રેકોર્ડ મળ્યો નથી.", "unavailable": "લાઇવ બજાર માહિતી હાલમાં ઉપલબ્ધ નથી. થોડી વાર પછી ફરી પ્રયાસ કરો."},
    "pa": {"today": "ਅੱਜ ਪ੍ਰਕਾਸ਼ਿਤ ਮੰਡੀ ਰਿਕਾਰਡ", "latest": "ਸਭ ਤੋਂ ਨਵੇਂ ਉਪਲਬਧ ਮੰਡੀ ਰਿਕਾਰਡ", "no_today": "ਅੱਜ ਦਾ ਰਿਕਾਰਡ ਨਹੀਂ ਮਿਲਿਆ। {date} ਦਾ ਨਵਾਂ ਰਿਕਾਰਡ ਦਿਖਾ ਰਹੇ ਹਾਂ।", "state": "ਰਾਜ", "district": "ਜ਼ਿਲ੍ਹਾ", "market": "ਮੰਡੀ", "variety": "ਕਿਸਮ", "date": "ਤਾਰੀਖ", "minimum": "ਘੱਟੋ-ਘੱਟ", "maximum": "ਵੱਧ ਤੋਂ ਵੱਧ", "modal": "ਮੋਡਲ", "not_reported": "ਦਰਜ ਨਹੀਂ", "ask": "ਕਿਹੜੀ ਫਸਲ ਦਾ ਮੰਡੀ ਭਾਅ ਵੇਖਾਂ?", "none": "{commodity} ਲਈ ਮੇਲ ਖਾਂਦਾ ਮੰਡੀ ਰਿਕਾਰਡ ਨਹੀਂ ਮਿਲਿਆ।", "unavailable": "ਲਾਈਵ ਮੰਡੀ ਜਾਣਕਾਰੀ ਹੁਣ ਉਪਲਬਧ ਨਹੀਂ। ਥੋੜ੍ਹੀ ਦੇਰ ਬਾਅਦ ਕੋਸ਼ਿਸ਼ ਕਰੋ."},
    "or": {"today": "ଆଜି ପ୍ରକାଶିତ ବଜାର ରେକର୍ଡ", "latest": "ସର୍ବଶେଷ ଉପଲବ୍ଧ ବଜାର ରେକର୍ଡ", "no_today": "ଆଜିର ରେକର୍ଡ ମିଳିଲା ନାହିଁ। {date}ର ସର୍ବଶେଷ ରେକର୍ଡ ଦେଖାଯାଉଛି।", "state": "ରାଜ୍ୟ", "district": "ଜିଲ୍ଲା", "market": "ବଜାର", "variety": "କିସମ", "date": "ତାରିଖ", "minimum": "ସର୍ବନିମ୍ନ", "maximum": "ସର୍ବାଧିକ", "modal": "ମୋଡାଲ", "not_reported": "ରେକର୍ଡ ନାହିଁ", "ask": "କେଉଁ ଫସଲର ବଜାର ଦର ଦେଖିବି?", "none": "{commodity} ପାଇଁ ମେଳ ଖାଉଥିବା ବଜାର ରେକର୍ଡ ମିଳିଲା ନାହିଁ।", "unavailable": "ଲାଇଭ ବଜାର ସୂଚନା ବର୍ତ୍ତମାନ ମିଳୁନାହିଁ। କିଛି ସମୟ ପରେ ଚେଷ୍ଟା କରନ୍ତୁ।"},
    "ur": {"today": "آج شائع شدہ منڈی کے ریکارڈ", "latest": "تازہ ترین دستیاب منڈی ریکارڈ", "no_today": "آج کا ریکارڈ دستیاب نہیں۔ {date} کا تازہ ترین ریکارڈ دکھایا جا رہا ہے۔", "state": "ریاست", "district": "ضلع", "market": "منڈی", "variety": "قسم", "date": "تاریخ", "minimum": "کم از کم", "maximum": "زیادہ سے زیادہ", "modal": "موڈل", "not_reported": "درج نہیں", "ask": "کس فصل کی منڈی قیمت دیکھنی ہے؟", "none": "{commodity} کے لیے کوئی متعلقہ منڈی ریکارڈ نہیں ملا۔", "unavailable": "لائیو منڈی کی معلومات عارضی طور پر دستیاب نہیں۔ کچھ دیر بعد کوشش کریں۔"},
}

# Deterministic, local copy for account tools and response framing. Farmer records
# stay inside KIG; no external model is used to translate private tool output.
ASSISTANT_COPY: dict[str, dict[str, str]] = {
    "en": {"profile_missing": "I could not find a farmer profile linked to this account.", "claims_none": "There are no submitted claims on your account yet.", "claims_title": "Your latest claim records (from your signed-in account):", "claim_status": "status", "claim_submitted": "submitted", "profile_id": "Farmer ID", "location": "Location", "not_set": "not set", "land": "Registered land: {area} acres across {parcels} parcel(s).", "crops": "Crops", "none": "none registered", "schemes_missing": "I could not find a farmer profile linked to this account. Please complete your profile to see relevant scheme matches.", "schemes_none": "No profile-matched schemes are available yet. Add your land and crop details, then check again.", "schemes_intro": "Based on the profile details available in KIG (this is not an eligibility decision):", "match": "Match", "apply": "Apply/check", "weather_missing": "Your village or district is not set in your KIG profile. Add it to your profile or use Local Weather on the dashboard to request device location.", "weather_not_found": "I could not find weather coordinates for {location}. Use Local Weather on the KIG dashboard to share your device location.", "weather_current": "Open-Meteo current weather for {place}", "humidity": "humidity", "precipitation": "precipitation", "outlook": "Three-day outlook", "weather_error": "Weather information is temporarily unavailable. Use Local Weather on the KIG dashboard to retry with your device location.", "tool_disclaimer": "This answer uses information available to your signed-in KIG account. Confirm official decisions with the responsible authority.", "general_disclaimer": "Information is general guidance. Confirm current rules and decisions with the responsible authority.", "sources": "Sources"},
    "kn": {"profile_missing": "ಈ ಖಾತೆಗೆ ಸಂಪರ್ಕಿಸಿದ ರೈತ ಪ್ರೊಫೈಲ್ ಸಿಗಲಿಲ್ಲ.", "claims_none": "ನಿಮ್ಮ ಖಾತೆಯಲ್ಲಿ ಸಲ್ಲಿಸಿದ ಕ್ಲೈಮ್‌ಗಳಿಲ್ಲ.", "claims_title": "ನಿಮ್ಮ ಇತ್ತೀಚಿನ ಕ್ಲೈಮ್ ದಾಖಲೆಗಳು:", "claim_status": "ಸ್ಥಿತಿ", "claim_submitted": "ಸಲ್ಲಿಸಿದ ದಿನಾಂಕ", "profile_id": "ರೈತ ಐಡಿ", "location": "ಸ್ಥಳ", "not_set": "ನಮೂದಿಸಿಲ್ಲ", "land": "ನೋಂದಾಯಿತ ಭೂಮಿ: {parcels} parcel(s) ನಲ್ಲಿ {area} ಎಕರೆ.", "crops": "ಬೆಳೆಗಳು", "none": "ಯಾವುದೂ ನೋಂದಾಯಿಸಿಲ್ಲ", "schemes_missing": "ಈ ಖಾತೆಗೆ ರೈತ ಪ್ರೊಫೈಲ್ ಸಿಗಲಿಲ್ಲ. ಯೋಜನೆ ಹೊಂದಾಣಿಕೆ ನೋಡಲು ಪ್ರೊಫೈಲ್ ಪೂರ್ಣಗೊಳಿಸಿ.", "schemes_none": "ಪ್ರೊಫೈಲ್‌ಗೆ ಹೊಂದುವ ಯೋಜನೆಗಳು ಇನ್ನೂ ಲಭ್ಯವಿಲ್ಲ. ಭೂಮಿ ಮತ್ತು ಬೆಳೆ ವಿವರಗಳನ್ನು ಸೇರಿಸಿ ಮತ್ತೆ ಪರಿಶೀಲಿಸಿ.", "schemes_intro": "KIG ಪ್ರೊಫೈಲ್ ವಿವರಗಳ ಆಧಾರದಲ್ಲಿ (ಇದು ಅರ್ಹತಾ ನಿರ್ಧಾರವಲ್ಲ):", "match": "ಹೊಂದಾಣಿಕೆ", "apply": "ಅರ್ಜಿ/ಪರಿಶೀಲನೆ", "weather_missing": "ನಿಮ್ಮ KIG ಪ್ರೊಫೈಲ್‌ನಲ್ಲಿ ಗ್ರಾಮ ಅಥವಾ ಜಿಲ್ಲೆ ಇಲ್ಲ. ವಿವರ ಸೇರಿಸಿ ಅಥವಾ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್‌ನ ಸ್ಥಳೀಯ ಹವಾಮಾನ ಬಳಸಿ.", "weather_not_found": "{location}ಗೆ ಹವಾಮಾನ ಸ್ಥಳ ಕಂಡುಬರಲಿಲ್ಲ. ಡ್ಯಾಶ್‌ಬೋರ್ಡ್‌ನ ಸ್ಥಳೀಯ ಹವಾಮಾನ ಬಳಸಿ.", "weather_current": "{place}ದ ಪ್ರಸ್ತುತ ಹವಾಮಾನ (Open-Meteo)", "humidity": "ಆರ್ದ್ರತೆ", "precipitation": "ಮಳೆ ಪ್ರಮಾಣ", "outlook": "ಮೂರು ದಿನಗಳ ಮುನ್ಸೂಚನೆ", "weather_error": "ಹವಾಮಾನ ಮಾಹಿತಿ ತಾತ್ಕಾಲಿಕವಾಗಿ ಲಭ್ಯವಿಲ್ಲ. ಸ್ಥಳೀಯ ಹವಾಮಾನದಲ್ಲಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.", "tool_disclaimer": "ಈ ಉತ್ತರವು ನಿಮ್ಮ KIG ಖಾತೆಯ ಮಾಹಿತಿಯನ್ನು ಬಳಸುತ್ತದೆ. ಅಧಿಕೃತ ನಿರ್ಧಾರಗಳನ್ನು ಸಂಬಂಧಿಸಿದ ಇಲಾಖೆಯಲ್ಲಿ ದೃಢಪಡಿಸಿ.", "general_disclaimer": "ಇದು ಸಾಮಾನ್ಯ ಮಾಹಿತಿ. ಪ್ರಸ್ತುತ ನಿಯಮಗಳು ಮತ್ತು ನಿರ್ಧಾರಗಳನ್ನು ಸಂಬಂಧಿಸಿದ ಇಲಾಖೆಯಲ್ಲಿ ದೃಢಪಡಿಸಿ.", "sources": "ಮೂಲಗಳು"},
    "hi": {"profile_missing": "इस खाते से जुड़ी किसान प्रोफ़ाइल नहीं मिली।", "claims_none": "आपके खाते में अभी कोई जमा दावा नहीं है।", "claims_title": "आपके नवीनतम दावा रिकॉर्ड:", "claim_status": "स्थिति", "claim_submitted": "जमा करने की तारीख", "profile_id": "किसान आईडी", "location": "स्थान", "not_set": "दर्ज नहीं", "land": "पंजीकृत भूमि: {parcels} भूखंडों में {area} एकड़।", "crops": "फसलें", "none": "कोई पंजीकृत नहीं", "schemes_missing": "इस खाते से किसान प्रोफ़ाइल नहीं मिली। योजना मिलान देखने के लिए प्रोफ़ाइल पूरी करें।", "schemes_none": "अभी प्रोफ़ाइल से मेल खाने वाली योजना नहीं मिली। भूमि और फसल का विवरण जोड़कर फिर देखें।", "schemes_intro": "KIG प्रोफ़ाइल में उपलब्ध जानकारी के आधार पर (यह पात्रता का निर्णय नहीं है):", "match": "मिलान", "apply": "आवेदन/जाँच", "weather_missing": "आपकी KIG प्रोफ़ाइल में गाँव या ज़िला दर्ज नहीं है। इसे जोड़ें या डैशबोर्ड का स्थानीय मौसम विकल्प इस्तेमाल करें।", "weather_not_found": "{location} के मौसम निर्देशांक नहीं मिले। डैशबोर्ड का स्थानीय मौसम विकल्प इस्तेमाल करें।", "weather_current": "{place} का वर्तमान मौसम (Open-Meteo)", "humidity": "आर्द्रता", "precipitation": "वर्षा", "outlook": "तीन दिन का पूर्वानुमान", "weather_error": "मौसम जानकारी अभी उपलब्ध नहीं है। स्थानीय मौसम विकल्प से फिर कोशिश करें।", "tool_disclaimer": "यह उत्तर आपके KIG खाते में उपलब्ध जानकारी का उपयोग करता है। आधिकारिक निर्णय संबंधित विभाग से जाँचें।", "general_disclaimer": "यह सामान्य जानकारी है। मौजूदा नियम और निर्णय संबंधित विभाग से जाँचें।", "sources": "स्रोत"},
    "te": {"profile_missing": "ఈ ఖాతాకు రైతు ప్రొఫైల్ అనుసంధానం కాలేదు.", "claims_none": "మీ ఖాతాలో ఇంకా సమర్పించిన క్లెయిమ్‌లు లేవు.", "claims_title": "మీ తాజా క్లెయిమ్ రికార్డులు:", "claim_status": "స్థితి", "claim_submitted": "సమర్పించిన తేదీ", "profile_id": "రైతు ID", "location": "ప్రాంతం", "not_set": "నమోదు కాలేదు", "land": "నమోదైన భూమి: {parcels} భూభాగాల్లో {area} ఎకరాలు.", "crops": "పంటలు", "none": "ఏవీ నమోదు కాలేదు", "schemes_missing": "ఈ ఖాతాకు రైతు ప్రొఫైల్ లేదు. పథకాల సరిపోలిక కోసం ప్రొఫైల్ పూర్తి చేయండి.", "schemes_none": "ప్రొఫైల్‌కు సరిపోయే పథకాలు ఇంకా లేవు. భూమి, పంట వివరాలు జోడించి మళ్లీ చూడండి.", "schemes_intro": "KIG ప్రొఫైల్ వివరాల ఆధారంగా (ఇది అర్హత నిర్ణయం కాదు):", "match": "సరిపోలిక", "apply": "దరఖాస్తు/చూడండి", "weather_missing": "మీ KIG ప్రొఫైల్‌లో గ్రామం లేదా జిల్లా లేదు. వివరాలు జోడించండి లేదా డ్యాష్‌బోర్డ్ స్థానిక వాతావరణాన్ని ఉపయోగించండి.", "weather_not_found": "{location}కు వాతావరణ స్థానం కనుగొనలేదు. డ్యాష్‌బోర్డ్ స్థానిక వాతావరణాన్ని ఉపయోగించండి.", "weather_current": "{place} ప్రస్తుత వాతావరణం (Open-Meteo)", "humidity": "తేమ", "precipitation": "వర్షపాతం", "outlook": "మూడు రోజుల అంచనా", "weather_error": "వాతావరణ సమాచారం తాత్కాలికంగా అందుబాటులో లేదు. స్థానిక వాతావరణంలో మళ్లీ ప్రయత్నించండి.", "tool_disclaimer": "ఈ సమాధానం మీ KIG ఖాతా సమాచారాన్ని ఉపయోగిస్తుంది. అధికారిక నిర్ణయాలను సంబంధిత అధికారితో నిర్ధారించండి.", "general_disclaimer": "ఇది సాధారణ సమాచారం. ప్రస్తుత నియమాలు, నిర్ణయాలను సంబంధిత అధికారితో నిర్ధారించండి.", "sources": "మూలాలు"},
    "ta": {"profile_missing": "இந்தக் கணக்குடன் இணைக்கப்பட்ட விவசாயி சுயவிவரம் இல்லை.", "claims_none": "உங்கள் கணக்கில் சமர்ப்பிக்கப்பட்ட கோரிக்கைகள் இல்லை.", "claims_title": "உங்கள் சமீபத்திய கோரிக்கைப் பதிவுகள்:", "claim_status": "நிலை", "claim_submitted": "சமர்ப்பித்த தேதி", "profile_id": "விவசாயி ID", "location": "இடம்", "not_set": "பதிவிடப்படவில்லை", "land": "பதிவு செய்யப்பட்ட நிலம்: {parcels} பகுதிகளில் {area} ஏக்கர்.", "crops": "பயிர்கள்", "none": "பதிவிடப்படவில்லை", "schemes_missing": "இந்தக் கணக்கில் விவசாயி சுயவிவரம் இல்லை. திட்டப் பொருத்தத்தைக் காண சுயவிவரத்தை முடிக்கவும்.", "schemes_none": "சுயவிவரத்துக்கு பொருந்தும் திட்டங்கள் இல்லை. நிலம், பயிர் விவரங்களைச் சேர்த்து மீண்டும் பார்க்கவும்.", "schemes_intro": "KIG சுயவிவரத் தகவலின் அடிப்படையில் (இது தகுதி முடிவு அல்ல):", "match": "பொருத்தம்", "apply": "விண்ணப்பம்/பார்க்க", "weather_missing": "KIG சுயவிவரத்தில் கிராமம் அல்லது மாவட்டம் இல்லை. சேர்க்கவும் அல்லது டாஷ்போர்டின் உள்ளூர் வானிலையைப் பயன்படுத்தவும்.", "weather_not_found": "{location}க்கான வானிலை இடம் கிடைக்கவில்லை. டாஷ்போர்டின் உள்ளூர் வானிலையைப் பயன்படுத்தவும்.", "weather_current": "{place} தற்போதைய வானிலை (Open-Meteo)", "humidity": "ஈரப்பதம்", "precipitation": "மழைப்பொழிவு", "outlook": "மூன்று நாள் முன்னறிவிப்பு", "weather_error": "வானிலைத் தகவல் தற்காலிகமாக இல்லை. உள்ளூர் வானிலை மூலம் மீண்டும் முயற்சிக்கவும்.", "tool_disclaimer": "இந்தப் பதில் உங்கள் KIG கணக்குத் தகவலைப் பயன்படுத்துகிறது. அதிகாரப்பூர்வ முடிவுகளைத் தொடர்புடைய அலுவலகத்தில் உறுதிப்படுத்தவும்.", "general_disclaimer": "இது பொதுவான தகவல். தற்போதைய விதிகள், முடிவுகளைத் தொடர்புடைய அலுவலகத்தில் உறுதிப்படுத்தவும்.", "sources": "ஆதாரங்கள்"},
    "ml": {"profile_missing": "ഈ അക്കൗണ്ടുമായി ബന്ധിപ്പിച്ച കർഷക പ്രൊഫൈൽ കണ്ടെത്താനായില്ല.", "claims_none": "നിങ്ങളുടെ അക്കൗണ്ടിൽ സമർപ്പിച്ച ക്ലെയിമുകളില്ല.", "claims_title": "നിങ്ങളുടെ ഏറ്റവും പുതിയ ക്ലെയിം രേഖകൾ:", "claim_status": "നില", "claim_submitted": "സമർപ്പിച്ച തീയതി", "profile_id": "കർഷക ഐഡി", "location": "സ്ഥലം", "not_set": "സജ്ജമാക്കിയിട്ടില്ല", "land": "രജിസ്റ്റർ ചെയ്ത ഭൂമി: {parcels} ഭാഗങ്ങളിലായി {area} ഏക്കർ.", "crops": "വിളകൾ", "none": "രജിസ്റ്റ് ചെയ്തിട്ടില്ല", "schemes_missing": "ഈ അക്കൗണ്ടിൽ കർഷക പ്രൊഫൈൽ കണ്ടെത്താനായില്ല. പദ്ധതികൾ കാണാൻ പ്രൊഫൈൽ പൂർത്തിയാക്കുക.", "schemes_none": "പ്രൊഫൈലിന് അനുയോജ്യമായ പദ്ധതികളില്ല. ഭൂമി, വിള വിവരങ്ങൾ ചേർത്ത് വീണ്ടും പരിശോധിക്കുക.", "schemes_intro": "KIG പ്രൊഫൈൽ വിവരങ്ങൾ അടിസ്ഥാനമാക്കി (ഇത് യോഗ്യതാ തീരുമാനമല്ല):", "match": "പൊരുത്തം", "apply": "അപേക്ഷ/പരിശോധിക്കുക", "weather_missing": "KIG പ്രൊഫൈലിൽ ഗ്രാമമോ ജില്ലയോ ഇല്ല. ചേർക്കുക അല്ലെങ്കിൽ ഡാഷ്ബോർഡിലെ പ്രാദേശിക കാലാവസ്ഥ ഉപയോഗിക്കുക.", "weather_not_found": "{location}ന്റെ കാലാവസ്ഥാ സ്ഥലം കണ്ടെത്താനായില്ല. ഡാഷ്ബോർഡിലെ പ്രാദേശിക കാലാവസ്ഥ ഉപയോഗിക്കുക.", "weather_current": "{place}ലെ ഇപ്പോഴത്തെ കാലാവസ്ഥ (Open-Meteo)", "humidity": "ഈർപ്പം", "precipitation": "മഴ", "outlook": "മൂന്ന് ദിവസത്തെ പ്രവചനം", "weather_error": "കാലാവസ്ഥാ വിവരം താൽക്കാലികമായി ലഭ്യമല്ല. പ്രാദേശിക കാലാവസ്ഥയിൽ വീണ്ടും ശ്രമിക്കുക.", "tool_disclaimer": "ഈ മറുപടി നിങ്ങളുടെ KIG അക്കൗണ്ടിലെ വിവരങ്ങൾ ഉപയോഗിക്കുന്നു. ഔദ്യോഗിക തീരുമാനങ്ങൾ ബന്ധപ്പെട്ട അധികാരിയോട് ഉറപ്പാക്കുക.", "general_disclaimer": "ഇത് പൊതുവായ വിവരമാണ്. നിലവിലെ നിയമങ്ങളും തീരുമാനങ്ങളും ബന്ധപ്പെട്ട അധികാരിയോട് ഉറപ്പാക്കുക.", "sources": "ഉറവിടങ്ങൾ"},
    "mr": {"profile_missing": "या खात्याशी जोडलेली शेतकरी प्रोफाइल सापडली नाही.", "claims_none": "तुमच्या खात्यावर अजून कोणताही दावा सादर केलेला नाही.", "claims_title": "तुमच्या अलीकडील दावा नोंदी:", "claim_status": "स्थिती", "claim_submitted": "सादर केल्याची तारीख", "profile_id": "शेतकरी आयडी", "location": "ठिकाण", "not_set": "नोंदवलेले नाही", "land": "नोंदणीकृत जमीन: {parcels} तुकड्यांमध्ये {area} एकर.", "crops": "पिके", "none": "नोंदणीकृत नाही", "schemes_missing": "या खात्याशी शेतकरी प्रोफाइल जोडलेली नाही. योजना जुळणी पाहण्यासाठी प्रोफाइल पूर्ण करा.", "schemes_none": "प्रोफाइलशी जुळणाऱ्या योजना नाहीत. जमीन आणि पिकांची माहिती जोडा.", "schemes_intro": "KIG प्रोफाइलमधील माहितीनुसार (हा पात्रतेचा निर्णय नाही):", "match": "जुळणी", "apply": "अर्ज/तपासा", "weather_missing": "KIG प्रोफाइलमध्ये गाव किंवा जिल्हा नाही. ते जोडा किंवा डॅशबोर्डवरील स्थानिक हवामान वापरा.", "weather_not_found": "{location}साठी हवामानाचे स्थान सापडले नाही. स्थानिक हवामान पर्याय वापरा.", "weather_current": "{place}चे सध्याचे हवामान (Open-Meteo)", "humidity": "आर्द्रता", "precipitation": "पर्जन्य", "outlook": "तीन दिवसांचा अंदाज", "weather_error": "हवामान माहिती तात्पुरती उपलब्ध नाही. स्थानिक हवामानातून पुन्हा प्रयत्न करा.", "tool_disclaimer": "हे उत्तर तुमच्या KIG खात्यातील माहिती वापरते. अधिकृत निर्णय संबंधित अधिकाऱ्याकडून तपासा.", "general_disclaimer": "ही सामान्य माहिती आहे. सध्याचे नियम आणि निर्णय संबंधित अधिकाऱ्याकडून तपासा.", "sources": "स्रोत"},
    "bn": {"profile_missing": "এই অ্যাকাউন্টের সঙ্গে কৃষক প্রোফাইল পাওয়া যায়নি।", "claims_none": "আপনার অ্যাকাউন্টে এখনও কোনো জমা দেওয়া দাবি নেই।", "claims_title": "আপনার সাম্প্রতিক দাবি রেকর্ড:", "claim_status": "অবস্থা", "claim_submitted": "জমার তারিখ", "profile_id": "কৃষক আইডি", "location": "অবস্থান", "not_set": "দেওয়া নেই", "land": "নিবন্ধিত জমি: {parcels}টি খণ্ডে {area} একর।", "crops": "ফসল", "none": "নিবন্ধিত নয়", "schemes_missing": "এই অ্যাকাউন্টে কৃষক প্রোফাইল নেই। প্রকল্পের মিল দেখতে প্রোফাইল সম্পূর্ণ করুন।", "schemes_none": "প্রোফাইলের সঙ্গে মেলা প্রকল্প নেই। জমি ও ফসলের বিবরণ যোগ করে আবার দেখুন।", "schemes_intro": "KIG প্রোফাইলের তথ্য অনুযায়ী (এটি যোগ্যতার সিদ্ধান্ত নয়):", "match": "মিল", "apply": "আবেদন/দেখুন", "weather_missing": "KIG প্রোফাইলে গ্রাম বা জেলা নেই। যোগ করুন অথবা ড্যাশবোর্ডের স্থানীয় আবহাওয়া ব্যবহার করুন।", "weather_not_found": "{location}-এর আবহাওয়ার স্থান পাওয়া যায়নি। ড্যাশবোর্ডের স্থানীয় আবহাওয়া ব্যবহার করুন।", "weather_current": "{place}-এর বর্তমান আবহাওয়া (Open-Meteo)", "humidity": "আর্দ্রতা", "precipitation": "বৃষ্টিপাত", "outlook": "তিন দিনের পূর্বাভাস", "weather_error": "আবহাওয়ার তথ্য সাময়িকভাবে নেই। স্থানীয় আবহাওয়া থেকে আবার চেষ্টা করুন।", "tool_disclaimer": "এই উত্তরটি আপনার KIG অ্যাকাউন্টের তথ্য ব্যবহার করে। সরকারি সিদ্ধান্ত সংশ্লিষ্ট কর্তৃপক্ষের কাছে যাচাই করুন।", "general_disclaimer": "এটি সাধারণ তথ্য। বর্তমান নিয়ম ও সিদ্ধান্ত সংশ্লিষ্ট কর্তৃপক্ষের কাছে যাচাই করুন।", "sources": "তথ্যসূত্র"},
    "gu": {"profile_missing": "આ ખાતા સાથે ખેડૂત પ્રોફાઇલ જોડાયેલી નથી.", "claims_none": "તમારા ખાતામાં હજી કોઈ દાવો સબમિટ થયો નથી.", "claims_title": "તમારા તાજેતરના દાવાના રેકોર્ડ:", "claim_status": "સ્થિતિ", "claim_submitted": "સબમિટ તારીખ", "profile_id": "ખેડૂત ID", "location": "સ્થળ", "not_set": "નોધાયેલ નથી", "land": "નોંધાયેલી જમીન: {parcels} ભાગમાં {area} એકર.", "crops": "પાક", "none": "નોંધાયેલ નથી", "schemes_missing": "આ ખાતા સાથે ખેડૂત પ્રોફાઇલ નથી. યોજના મેળ જોવા પ્રોફાઇલ પૂર્ણ કરો.", "schemes_none": "પ્રોફાઇલને મેળ ખાતી યોજના નથી. જમીન અને પાકની વિગતો ઉમેરી ફરી તપાસો.", "schemes_intro": "KIG પ્રોફાઇલની માહિતીના આધારે (આ પાત્રતાનો નિર્ણય નથી):", "match": "મેળ", "apply": "અરજી/તપાસ", "weather_missing": "KIG પ્રોફાઇલમાં ગામ કે જિલ્લો નથી. ઉમેરો અથવા ડેશબોર્ડનું સ્થાનિક હવામાન વાપરો.", "weather_not_found": "{location} માટે હવામાનનું સ્થાન મળ્યું નથી. સ્થાનિક હવામાન વિકલ્પ વાપરો.", "weather_current": "{place}નું હાલનું હવામાન (Open-Meteo)", "humidity": "ભેજ", "precipitation": "વરસાદ", "outlook": "ત્રણ દિવસની આગાહી", "weather_error": "હવામાન માહિતી હાલ ઉપલબ્ધ નથી. સ્થાનિક હવામાનથી ફરી પ્રયાસ કરો.", "tool_disclaimer": "આ જવાબ તમારા KIG ખાતાની માહિતી વાપરે છે. સત્તાવાર નિર્ણય સંબંધિત અધિકારી પાસે ચકાસો.", "general_disclaimer": "આ સામાન્ય માહિતી છે. હાલના નિયમો અને નિર્ણયો સંબંધિત અધિકારી પાસે ચકાસો.", "sources": "સ્રોત"},
    "pa": {"profile_missing": "ਇਸ ਖਾਤੇ ਨਾਲ ਕਿਸਾਨ ਪ੍ਰੋਫ਼ਾਈਲ ਨਹੀਂ ਮਿਲੀ।", "claims_none": "ਤੁਹਾਡੇ ਖਾਤੇ ਵਿੱਚ ਹਾਲੇ ਕੋਈ ਦਾਅਵਾ ਜਮ੍ਹਾਂ ਨਹੀਂ ਹੋਇਆ।", "claims_title": "ਤੁਹਾਡੇ ਨਵੇਂ ਦਾਅਵੇ ਦੇ ਰਿਕਾਰਡ:", "claim_status": "ਸਥਿਤੀ", "claim_submitted": "ਜਮ੍ਹਾਂ ਮਿਤੀ", "profile_id": "ਕਿਸਾਨ ID", "location": "ਟਿਕਾਣਾ", "not_set": "ਦਰਜ ਨਹੀਂ", "land": "ਦਰਜ ਜ਼ਮੀਨ: {parcels} ਹਿੱਸਿਆਂ ਵਿੱਚ {area} ਏਕੜ।", "crops": "ਫ਼ਸਲਾਂ", "none": "ਕੋਈ ਦਰਜ ਨਹੀਂ", "schemes_missing": "ਇਸ ਖਾਤੇ ਨਾਲ ਕਿਸਾਨ ਪ੍ਰੋਫ਼ਾਈਲ ਨਹੀਂ ਮਿਲੀ। ਯੋਜਨਾ ਮਿਲਾਣ ਲਈ ਪ੍ਰੋਫ਼ਾਈਲ ਪੂਰੀ ਕਰੋ।", "schemes_none": "ਪ੍ਰੋਫ਼ਾਈਲ ਨਾਲ ਮੇਲ ਖਾਂਦੀ ਯੋਜਨਾ ਨਹੀਂ। ਜ਼ਮੀਨ ਅਤੇ ਫ਼ਸਲ ਦੇ ਵੇਰਵੇ ਜੋੜੋ।", "schemes_intro": "KIG ਪ੍ਰੋਫ਼ਾਈਲ ਦੀ ਜਾਣਕਾਰੀ ਮੁਤਾਬਕ (ਇਹ ਯੋਗਤਾ ਦਾ ਫ਼ੈਸਲਾ ਨਹੀਂ):", "match": "ਮੇਲ", "apply": "ਅਰਜ਼ੀ/ਜਾਂਚ", "weather_missing": "ਤੁਹਾਡੀ KIG ਪ੍ਰੋਫ਼ਾਈਲ ਵਿੱਚ ਪਿੰਡ ਜਾਂ ਜ਼ਿਲ੍ਹਾ ਨਹੀਂ। ਵੇਰਵਾ ਜੋੜੋ ਜਾਂ ਡੈਸ਼ਬੋਰਡ ਦਾ ਸਥਾਨਕ ਮੌਸਮ ਵਰਤੋ।", "weather_not_found": "{location} ਲਈ ਮੌਸਮ ਸਥਾਨ ਨਹੀਂ ਮਿਲਿਆ। ਸਥਾਨਕ ਮੌਸਮ ਵਿਕਲਪ ਵਰਤੋ।", "weather_current": "{place} ਦਾ ਮੌਜੂਦਾ ਮੌਸਮ (Open-Meteo)", "humidity": "ਨਮੀ", "precipitation": "ਵਰਖਾ", "outlook": "ਤਿੰਨ ਦਿਨਾਂ ਦੀ ਭਵਿੱਖਬਾਣੀ", "weather_error": "ਮੌਸਮ ਜਾਣਕਾਰੀ ਅਸਥਾਈ ਤੌਰ 'ਤੇ ਉਪਲਬਧ ਨਹੀਂ। ਸਥਾਨਕ ਮੌਸਮ ਰਾਹੀਂ ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ।", "tool_disclaimer": "ਇਹ ਜਵਾਬ ਤੁਹਾਡੇ KIG ਖਾਤੇ ਦੀ ਜਾਣਕਾਰੀ ਵਰਤਦਾ ਹੈ। ਸਰਕਾਰੀ ਫ਼ੈਸਲੇ ਸੰਬੰਧਿਤ ਅਧਿਕਾਰੀ ਤੋਂ ਪੱਕੇ ਕਰੋ।", "general_disclaimer": "ਇਹ ਆਮ ਜਾਣਕਾਰੀ ਹੈ। ਮੌਜੂਦਾ ਨਿਯਮ ਅਤੇ ਫ਼ੈਸਲੇ ਸੰਬੰਧਿਤ ਅਧਿਕਾਰੀ ਤੋਂ ਪੱਕੇ ਕਰੋ।", "sources": "ਸਰੋਤ"},
    "or": {"profile_missing": "ଏହି ଖାତା ସହିତ ଚାଷୀ ପ୍ରୋଫାଇଲ ଯୋଡ଼ା ହୋଇନାହିଁ।", "claims_none": "ଆପଣଙ୍କ ଖାତାରେ ଏପର୍ଯ୍ୟନ୍ତ କୌଣସି ଦାବି ଦାଖଲ ହୋଇନାହିଁ।", "claims_title": "ଆପଣଙ୍କ ସର୍ବଶେଷ ଦାବି ରେକର୍ଡ:", "claim_status": "ସ୍ଥିତି", "claim_submitted": "ଦାଖଲ ତାରିଖ", "profile_id": "ଚାଷୀ ID", "location": "ସ୍ଥାନ", "not_set": "ଦିଆଯାଇନାହିଁ", "land": "ପଞ୍ଜୀକୃତ ଜମି: {parcels} ଖଣ୍ଡରେ {area} ଏକର।", "crops": "ଫସଲ", "none": "ପଞ୍ଜୀକୃତ ନୁହେଁ", "schemes_missing": "ଏହି ଖାତାରେ ଚାଷୀ ପ୍ରୋଫାଇଲ ନାହିଁ। ଯୋଜନା ମେଳ ଦେଖିବାକୁ ପ୍ରୋଫାଇଲ ପୂରଣ କରନ୍ତୁ।", "schemes_none": "ପ୍ରୋଫାଇଲ ସହ ମେଳ ଖାଉଥିବା ଯୋଜନା ନାହିଁ। ଜମି ଓ ଫସଲ ବିବରଣୀ ଯୋଡ଼ନ୍ତୁ।", "schemes_intro": "KIG ପ୍ରୋଫାଇଲର ତଥ୍ୟ ଆଧାରରେ (ଏହା ଯୋଗ୍ୟତା ନିଷ୍ପତ୍ତି ନୁହେଁ):", "match": "ମେଳ", "apply": "ଆବେଦନ/ଯାଞ୍ଚ", "weather_missing": "KIG ପ୍ରୋଫାଇଲରେ ଗାଁ କିମ୍ବା ଜିଲ୍ଲା ନାହିଁ। ଯୋଡ଼ନ୍ତୁ କିମ୍ବା ଡ୍ୟାଶବୋର୍ଡର ସ୍ଥାନୀୟ ପାଣିପାଗ ବ୍ୟବହାର କରନ୍ତୁ।", "weather_not_found": "{location} ପାଇଁ ପାଣିପାଗ ସ୍ଥାନ ମିଳିଲା ନାହିଁ। ସ୍ଥାନୀୟ ପାଣିପାଗ ବ୍ୟବହାର କରନ୍ତୁ।", "weather_current": "{place}ର ବର୍ତ୍ତମାନ ପାଣିପାଗ (Open-Meteo)", "humidity": "ଆର୍ଦ୍ରତା", "precipitation": "ବର୍ଷା", "outlook": "ତିନି ଦିନର ପୂର୍ବାନୁମାନ", "weather_error": "ପାଣିପାଗ ସୂଚନା ଏବେ ମିଳୁନାହିଁ। ସ୍ଥାନୀୟ ପାଣିପାଗରେ ପୁଣି ଚେଷ୍ଟା କରନ୍ତୁ।", "tool_disclaimer": "ଏହି ଉତ୍ତର ଆପଣଙ୍କ KIG ଖାତାର ସୂଚନା ବ୍ୟବହାର କରେ। ସରକାରୀ ନିଷ୍ପତ୍ତି ସମ୍ପୃକ୍ତ କାର୍ଯ୍ୟାଳୟରେ ଯାଞ୍ଚ କରନ୍ତୁ।", "general_disclaimer": "ଏହା ସାଧାରଣ ସୂଚନା। ବର୍ତ୍ତମାନ ନିୟମ ଓ ନିଷ୍ପତ୍ତି ସମ୍ପୃକ୍ତ କାର୍ଯ୍ୟାଳୟରେ ଯାଞ୍ଚ କରନ୍ତୁ।", "sources": "ଉତ୍ସ"},
    "ur": {"profile_missing": "اس اکاؤنٹ سے کسان کا پروفائل منسلک نہیں ملا۔", "claims_none": "آپ کے اکاؤنٹ پر ابھی کوئی دعویٰ جمع نہیں ہوا۔", "claims_title": "آپ کے تازہ ترین دعوے کے ریکارڈ:", "claim_status": "حالت", "claim_submitted": "جمع کرانے کی تاریخ", "profile_id": "کسان ID", "location": "مقام", "not_set": "درج نہیں", "land": "رجسٹرڈ زمین: {parcels} قطعوں میں {area} ایکڑ۔", "crops": "فصلیں", "none": "کوئی رجسٹرڈ نہیں", "schemes_missing": "اس اکاؤنٹ سے کسان کا پروفائل نہیں ملا۔ اسکیموں کی مطابقت دیکھنے کے لیے پروفائل مکمل کریں۔", "schemes_none": "ابھی پروفائل سے مطابقت رکھنے والی اسکیم نہیں۔ زمین اور فصل کی تفصیل شامل کرکے دوبارہ دیکھیں۔", "schemes_intro": "KIG پروفائل کی دستیاب معلومات کے مطابق (یہ اہلیت کا فیصلہ نہیں):", "match": "مطابقت", "apply": "درخواست/دیکھیں", "weather_missing": "آپ کے KIG پروفائل میں گاؤں یا ضلع درج نہیں۔ اسے شامل کریں یا ڈیش بورڈ کا مقامی موسم استعمال کریں۔", "weather_not_found": "{location} کے موسم کا مقام نہیں ملا۔ ڈیش بورڈ کا مقامی موسم استعمال کریں۔", "weather_current": "{place} کا موجودہ موسم (Open-Meteo)", "humidity": "نمی", "precipitation": "بارش", "outlook": "تین روزہ پیش گوئی", "weather_error": "موسم کی معلومات عارضی طور پر دستیاب نہیں۔ مقامی موسم سے دوبارہ کوشش کریں۔", "tool_disclaimer": "یہ جواب آپ کے KIG اکاؤنٹ کی معلومات استعمال کرتا ہے۔ سرکاری فیصلے متعلقہ ادارے سے تصدیق کریں۔", "general_disclaimer": "یہ عمومی معلومات ہیں۔ موجودہ قواعد اور فیصلے متعلقہ ادارے سے تصدیق کریں۔", "sources": "ذرائع"},
}


def assistant_copy(language: str, key: str) -> str:
    return ASSISTANT_COPY.get(language, ASSISTANT_COPY["en"])[key]


PROFILE_MATCH_COPY = {
    "en": "Matched to your profile", "kn": "ನಿಮ್ಮ ಪ್ರೊಫೈಲ್‌ಗೆ ಹೊಂದಿದೆ", "hi": "आपकी प्रोफ़ाइल से मेल", "te": "మీ ప్రొఫైల్‌కు సరిపోతుంది",
    "ta": "உங்கள் சுயவிவரத்துடன் பொருந்துகிறது", "ml": "നിങ്ങളുടെ പ്രൊഫൈലുമായി പൊരുത്തപ്പെടുന്നു", "mr": "तुमच्या प्रोफाइलशी जुळते",
    "bn": "আপনার প্রোফাইলের সঙ্গে মেলে", "gu": "તમારી પ્રોફાઇલ સાથે મેળ ખાય છે", "pa": "ਤੁਹਾਡੀ ਪ੍ਰੋਫ਼ਾਈਲ ਨਾਲ ਮੇਲ ਖਾਂਦੀ ਹੈ",
    "or": "ଆପଣଙ୍କ ପ୍ରୋଫାଇଲ ସହ ମେଳ ଖାଉଛି", "ur": "آپ کے پروفائل سے مطابقت رکھتی ہے",
}


GENERAL_FALLBACK = {
    "en": "I could not find a verified answer in KIG's current information. Try asking about crop insurance, mandi prices, weather, or government schemes.",
    "kn": "KIGಯ ಪ್ರಸ್ತುತ ಮಾಹಿತಿಯಲ್ಲಿ ದೃಢೀಕೃತ ಉತ್ತರ ಸಿಗಲಿಲ್ಲ. ಬೆಳೆ ವಿಮೆ, ಮಂಡಿ ಬೆಲೆ, ಹವಾಮಾನ ಅಥವಾ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳ ಬಗ್ಗೆ ಕೇಳಿ.",
    "hi": "KIG की मौजूदा जानकारी में सत्यापित उत्तर नहीं मिला। फसल बीमा, मंडी भाव, मौसम या सरकारी योजनाओं के बारे में पूछें।",
    "te": "KIG ప్రస్తుత సమాచారంలో ధృవీకరించిన సమాధానం దొరకలేదు. పంట బీమా, మార్కెట్ ధరలు, వాతావరణం లేదా ప్రభుత్వ పథకాల గురించి అడగండి.",
    "ta": "KIG தற்போதைய தகவலில் சரிபார்க்கப்பட்ட பதில் இல்லை. பயிர் காப்பீடு, சந்தை விலை, வானிலை அல்லது அரசு திட்டங்களைப் பற்றி கேளுங்கள்.",
    "ml": "KIGയുടെ നിലവിലെ വിവരങ്ങളിൽ സ്ഥിരീകരിച്ച മറുപടി കണ്ടെത്താനായില്ല. വിള ഇൻഷുറൻസ്, വിപണി വില, കാലാവസ്ഥ, സർക്കാർ പദ്ധതികൾ എന്നിവ ചോദിക്കാം.",
    "mr": "KIGच्या सध्याच्या माहितीत पडताळलेले उत्तर मिळाले नाही. पीक विमा, बाजारभाव, हवामान किंवा सरकारी योजनांबद्दल विचारा.",
    "bn": "KIG-এর বর্তমান তথ্যে যাচাই করা উত্তর পাওয়া যায়নি। ফসল বিমা, বাজারদর, আবহাওয়া বা সরকারি প্রকল্প সম্পর্কে জিজ্ঞাসা করুন।",
    "gu": "KIGની હાલની માહિતીમાં ચકાસેલો જવાબ મળ્યો નથી. પાક વીમો, બજાર ભાવ, હવામાન અથવા સરકારી યોજનાઓ વિશે પૂછો.",
    "pa": "KIG ਦੀ ਮੌਜੂਦਾ ਜਾਣਕਾਰੀ ਵਿੱਚ ਪੱਕਾ ਜਵਾਬ ਨਹੀਂ ਮਿਲਿਆ। ਫ਼ਸਲ ਬੀਮਾ, ਮੰਡੀ ਭਾਅ, ਮੌਸਮ ਜਾਂ ਸਰਕਾਰੀ ਯੋਜਨਾਵਾਂ ਬਾਰੇ ਪੁੱਛੋ।",
    "or": "KIGର ବର୍ତ୍ତମାନ ସୂଚନାରେ ଯାଞ୍ଚ ହୋଇଥିବା ଉତ୍ତର ମିଳିଲା ନାହିଁ। ଫସଲ ବୀମା, ବଜାର ଦର, ପାଣିପାଗ କିମ୍ବା ସରକାରୀ ଯୋଜନା ବିଷୟରେ ପଚାରନ୍ତୁ।",
    "ur": "KIG کی موجودہ معلومات میں تصدیق شدہ جواب نہیں ملا۔ فصل بیمہ، منڈی کی قیمت، موسم یا سرکاری اسکیموں کے بارے میں پوچھیں۔",
}


def format_market_answer(canonical: str, rows: list[dict], language: str, current_date: date, asked_today: bool, asked_yesterday: bool, location_note: str | None = None) -> str:
    words = MARKET_LABELS.get(language, MARKET_LABELS["en"])
    dated_rows = []
    for row in rows:
        try:
            obs_date = datetime.strptime(str(row.get("arrivalDate", "")), "%d/%m/%Y").date()
        except ValueError:
            try: obs_date = date.fromisoformat(str(row.get("arrivalDate", "")))
            except ValueError: obs_date = date.min
        dated_rows.append((obs_date, row))
    latest_date = max((obs_date for obs_date, _ in dated_rows), default=date.min)
    commodity_name = COMMODITY_LOCAL_NAMES.get(canonical, {}).get(language, canonical.title())
    if asked_today and latest_date < current_date:
        intro = words["no_today"].format(date=latest_date.isoformat())
    elif asked_yesterday and latest_date < current_date - timedelta(days=1):
        intro = words["no_today"].format(date=latest_date.isoformat())
    elif latest_date == current_date:
        intro = words["today"]
    else:
        intro = words["latest"]
    lines = [f"{intro} · {commodity_name} (₹/quintal)"]
    if location_note:
        lines.append(location_note)
    for _, row in dated_rows:
        lines.append(
            f"{words['state']}: {row.get('state') or '—'} · {words['district']}: {row.get('district') or '—'} · {words['market']}: {row.get('market') or '—'}\n"
            f"{words['variety']}: {row.get('variety') or words['not_reported']} · {words['date']}: {row.get('arrivalDate') or words['not_reported']} · "
            f"{words['minimum']}: ₹{row.get('minPrice') if row.get('minPrice') is not None else '—'} · {words['maximum']}: ₹{row.get('maxPrice') if row.get('maxPrice') is not None else '—'} · {words['modal']}: ₹{row.get('modalPrice') if row.get('modalPrice') is not None else '—'}"
        )
    return "\n\n".join(lines)


def extract_commodity(question: str) -> str | None:
    text = question.casefold()
    candidates = sorted(((alias, canonical) for canonical, aliases in COMMODITY_TERMS.items() for alias in aliases), key=lambda item: len(item[0]), reverse=True)
    for alias, canonical in candidates:
        if alias.isascii() and alias[0].isalnum():
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", text):
                return canonical
        elif alias in text:
            return canonical
    return None


STATE_ALIASES: dict[str, tuple[str, ...]] = {
    "Andhra Pradesh": ("andhra pradesh", "ఆంధ్రప్రదేశ్", "ఆంధ్ర ప్రదేశ్"), "Arunachal Pradesh": ("arunachal pradesh",),
    "Assam": ("assam", "অসম"), "Bihar": ("bihar", "बिहार"), "Chhattisgarh": ("chhattisgarh", "छत्तीसगढ़"),
    "Goa": ("goa",), "Gujarat": ("gujarat", "ગુજરાત", "गुजरात"), "Haryana": ("haryana", "हरियाणा"),
    "Himachal Pradesh": ("himachal pradesh", "हिमाचल प्रदेश"), "Jharkhand": ("jharkhand",), "Karnataka": ("karnataka", "ಕರ್ನಾಟಕ", "कर्नाटक"),
    "Kerala": ("kerala", "കേരളം", "केरल"), "Madhya Pradesh": ("madhya pradesh", "मध्य प्रदेश"), "Maharashtra": ("maharashtra", "महाराष्ट्र"),
    "Manipur": ("manipur",), "Meghalaya": ("meghalaya",), "Mizoram": ("mizoram",), "Nagaland": ("nagaland",),
    "Odisha": ("odisha", "ଓଡ଼ିଶା"), "Punjab": ("punjab", "ਪੰਜਾਬ", "पंजाब"), "Rajasthan": ("rajasthan", "राजस्थान"),
    "Sikkim": ("sikkim",), "Tamil Nadu": ("tamil nadu", "தமிழ்நாடு", "தமிழ் நாடு"), "Telangana": ("telangana", "తెలంగాణ"),
    "Tripura": ("tripura",), "Uttar Pradesh": ("uttar pradesh", "उत्तर प्रदेश"), "Uttarakhand": ("uttarakhand", "उत्तराखंड"),
    "West Bengal": ("west bengal", "পশ্চিমবঙ্গ"),
}


def extract_state(question: str) -> str | None:
    text = question.casefold()
    for state, aliases in STATE_ALIASES.items():
        for alias in aliases:
            if alias.isascii():
                if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", text):
                    return state
            elif alias in text:
                return state
    return None


async def run_farmer_tool(question: str, user: User, db: AsyncSession, language: str) -> dict | None:
    """Run only explicit, bounded read tools using the authenticated farmer identity."""
    q = question.casefold()
    profile_result = await db.execute(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
    profile = profile_result.scalar_one_or_none()

    if any(term in q for term in ("claim status", "my claim", "claim update", "claim reference", "ದಾವೆ ಸ್ಥಿತಿ", "मेरा दावा", "నా క్లెయిమ్", "என் கோரிக்கை")):
        if profile is None:
            return {"answer": assistant_copy(language, "profile_missing"), "sources": []}
        result = await db.execute(
            select(InsuranceClaim, CropRecord)
            .join(CropRecord, InsuranceClaim.crop_id == CropRecord.id)
            .where(InsuranceClaim.farmer_id == profile.id)
            .order_by(InsuranceClaim.submitted_at.desc())
            .limit(10)
        )
        claims = result.all()
        if not claims:
            return {"answer": assistant_copy(language, "claims_none"), "sources": []}
        details = [f"{claim.claim_number}: {crop.crop_name}, {claim.incident_type}, {assistant_copy(language, 'claim_status')} {claim.status}, {assistant_copy(language, 'claim_submitted')} {claim.submitted_at.date().isoformat() if claim.submitted_at else assistant_copy(language, 'not_set')}" for claim, crop in claims]
        return {"answer": assistant_copy(language, "claims_title") + "\n" + "\n".join(details), "sources": [{"title": assistant_copy(language, "claims_title"), "source": "/farmer/insurance"}]}

    if any(term in q for term in ("my profile", "my land", "my crops", "farmer id", "ನನ್ನ ಪ್ರೊಫೈಲ್", "मेरी प्रोफ़ाइल", "నా ప్రొఫైల్", "என் சுயவிவரம்")):
        if profile is None:
            return {"answer": assistant_copy(language, "profile_missing"), "sources": []}
        land_result = await db.execute(select(LandRecord).where(LandRecord.farmer_id == profile.id))
        crop_result = await db.execute(select(CropRecord).join(LandRecord, CropRecord.land_id == LandRecord.id).where(LandRecord.farmer_id == profile.id))
        lands = list(land_result.scalars().all())
        crops = list(crop_result.scalars().all())
        location = ", ".join(value for value in (profile.village, profile.district, profile.state) if value)
        answer = f"{assistant_copy(language, 'profile_id')}: {profile.id}. {assistant_copy(language, 'location')}: {location or assistant_copy(language, 'not_set')}. {assistant_copy(language, 'land').format(area=f'{float(profile.total_land_acres or 0):g}', parcels=len(lands))} {assistant_copy(language, 'crops')}: {', '.join(c.crop_name for c in crops) or assistant_copy(language, 'none')}."
        return {"answer": answer, "sources": [{"title": "Your KIG farmer profile", "source": "/farmer/profile"}]}

    if any(term in q for term in ("scheme", "eligible", "ಯೋಜನೆ", "योजना", "పథకం", "திட்டம்", "યોજના", "ಯೋಜನೆಗಳು")):
        if profile is None:
            return {"answer": assistant_copy(language, "schemes_missing"), "sources": []}
        result = await get_recommended_schemes(db=db, current_user=user)
        matched = [scheme for scheme in result["schemes"] if scheme.get("matched")]
        if not matched:
            return {"answer": assistant_copy(language, "schemes_none"), "sources": []}
        lines = [f"{s['name']}: {PROFILE_MATCH_COPY.get(language, PROFILE_MATCH_COPY['en'])} · {assistant_copy(language, 'apply')}: {s['portalUrl']}" for s in matched]
        return {"answer": assistant_copy(language, "schemes_intro") + "\n" + "\n".join(lines), "sources": [{"title": s["name"], "source": s["portalUrl"]} for s in matched]}

    if any(term in q for term in ("weather", "rain forecast", "temperature", "ಮಳೆ", "ಹವಾಮಾನ", "मौसम", "बारिश", "వాతావరణ", "వర్షం", "வானிலை", "மழை", "കാലാവസ്ഥ", "മഴ", "हवामान", "আবহাওয়া", "હવામાન", "ਮੌਸਮ", "ପାଣିପାଗ", "موسم")):
        location = ", ".join(value for value in ((profile.village if profile else None), (profile.district if profile else None), (profile.state if profile else None)) if value)
        if not location:
            return {"answer": assistant_copy(language, "weather_missing"), "sources": []}
        try:
            async with httpx.AsyncClient(timeout=12) as client:
                geo = await client.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": location, "count": 1, "language": language if language != "auto" else "en", "format": "json"})
                geo.raise_for_status()
                results = geo.json().get("results") or []
                if not results:
                    return {"answer": assistant_copy(language, "weather_not_found").format(location=location), "sources": []}
                place = results[0]
                forecast = await client.get("https://api.open-meteo.com/v1/forecast", params={"latitude": place["latitude"], "longitude": place["longitude"], "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code", "daily": "precipitation_probability_max,temperature_2m_max,temperature_2m_min", "forecast_days": 3, "timezone": "auto"})
                forecast.raise_for_status()
                data = forecast.json()
            current = data.get("current", {})
            days = data.get("daily", {})
            outlook = [f"{days['time'][i]}: {days['temperature_2m_min'][i]}–{days['temperature_2m_max'][i]}°C, {days['precipitation_probability_max'][i]}%" for i in range(min(3, len(days.get("time", []))))]
            copy = ASSISTANT_COPY.get(language, ASSISTANT_COPY["en"])
            answer = f"{copy['weather_current'].format(place=place.get('name', location))}: {current.get('temperature_2m')}°C, {copy['humidity']} {current.get('relative_humidity_2m')}%, {copy['precipitation']} {current.get('precipitation')} mm. {copy['outlook']}:\n" + "\n".join(outlook)
            return {"answer": answer, "sources": [{"title": "Open-Meteo forecast", "source": "https://open-meteo.com/"}]}
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            return {"answer": assistant_copy(language, "weather_error"), "sources": []}

    mandi_terms = ("price", "rate", "mandi", "market rate", "market price", "भाव", "मंडी", "ధర", "మార్కెట్", "விலை", "சந்தை", "ಬೆಲೆ", "ಮಾರುಕಟ್ಟೆ", "വില", "വിപണി", "قیمت", "बाजारभाव", "બજાર ભાવ", "ਮੰਡੀ ਭਾਅ", "ବଜାର ଦର")
    if any(term in q for term in mandi_terms):
        canonical = extract_commodity(question)
        if canonical is None:
            return {"answer": MARKET_LABELS.get(language, MARKET_LABELS["en"])["ask"], "sources": []}

        requested_state = extract_state(question)
        farmer_state = (profile.state or "").strip() if profile else ""
        state = requested_state or farmer_state or None
        requested_district = (profile.district or "").strip() if profile else ""
        data_gov_name = DATA_GOV_COMMODITY_QUERY[canonical]
        try:
            live = await get_live_mandi_prices(
                commodity=data_gov_name,
                state=state,
                search=None,
                district=None,
                market=None,
                variety=None,
                date_from=None,
                date_to=None,
                period_days=None,
                limit=500,
            )
        except (HTTPException, httpx.HTTPError, ValueError, TypeError):
            words = MARKET_LABELS.get(language, MARKET_LABELS["en"])
            return {"answer": words["unavailable"], "sources": [{"title": "data.gov.in AGMARKNET", "source": "https://data.gov.in/"}]}

        rows = [row for row in live.get("marketComparisons", []) if isinstance(row, dict) and row.get("modalPrice") is not None]
        if requested_district:
            rows.sort(key=lambda row: requested_district.casefold() not in str(row.get("district", "")).casefold())
        elif profile and profile.village:
            rows.sort(key=lambda row: profile.village.casefold() not in " ".join(str(row.get(key, "")) for key in ("market", "district")).casefold())

        words = MARKET_LABELS.get(language, MARKET_LABELS["en"])
        if not rows:
            commodity_name = COMMODITY_LOCAL_NAMES.get(canonical, {}).get(language, canonical.title())
            return {"answer": words["none"].format(commodity=commodity_name), "sources": [{"title": "data.gov.in AGMARKNET", "source": "https://data.gov.in/"}]}

        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        asked_yesterday = any(term in q for term in ("yesterday", "ನಿನ್ನೆ", "कल", "నిన్న", "நேற்று", "ഇന്നലെ", "काल"))
        asked_today = any(term in q for term in ("today", "current", "ಇಂದು", "ಇಂದಿನ", "आज", "ఈరోజు", "இன்று", "ഇന്നത്തെ"))
        parsed = []
        for row in rows:
            raw = str(row.get("arrivalDate") or "")
            obs_date = date.min
            for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
                try:
                    obs_date = datetime.strptime(raw, fmt).date()
                    break
                except ValueError:
                    continue
            parsed.append((obs_date, row))
        valid_dates = [obs_date for obs_date, _ in parsed if obs_date != date.min]
        if asked_yesterday:
            target = today - timedelta(days=1)
            eligible = [(obs_date, row) for obs_date, row in parsed if obs_date <= target]
            target_date = max((obs_date for obs_date, _ in eligible), default=date.min)
            parsed = [(obs_date, row) for obs_date, row in eligible if obs_date == target_date]
        elif asked_today and today in valid_dates:
            parsed = [(obs_date, row) for obs_date, row in parsed if obs_date == today]
        else:
            target_date = max(valid_dates, default=date.min)
            parsed = [(obs_date, row) for obs_date, row in parsed if obs_date == target_date]
        parsed.sort(key=lambda pair: (requested_district.casefold() in str(pair[1].get("district", "")).casefold(), pair[1].get("modalPrice") or 0), reverse=True)
        location_note = None
        if state:
            location_note = f"{words['state']}: {state}"
            if requested_district and any(requested_district.casefold() in str(row.get("district", "")).casefold() for _, row in parsed[:8]):
                location_note += f" · {words['district']}: {requested_district}"
        answer = format_market_answer(canonical, [row for _, row in parsed[:8]], language, today, asked_today, asked_yesterday, location_note)
        return {"answer": answer, "sources": [{"title": "data.gov.in AGMARKNET", "source": "https://data.gov.in/"}]}

    return None


async def answer_with_llm(question: str, language: str, items: list[KnowledgeItem]) -> str | None:
    provider = os.getenv("KIG_LLM_PROVIDER", "openai_compatible").strip().casefold()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    api_key = (gemini_key if provider == "gemini" else os.getenv("KIG_LLM_API_KEY", "")).strip()
    if not api_key:
        return None
    endpoint = (os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai") if provider == "gemini" else os.getenv("KIG_LLM_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash") if provider == "gemini" else os.getenv("KIG_LLM_MODEL", "gpt-4o-mini")
    context = "\n\n".join(f"{item.title}: {item.text} Source: {item.source}" for item in items)
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"{endpoint}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": "You are KIG, a careful agricultural information assistant for India. Answer in the requested language. Use only the supplied context, say when it does not contain an answer, do not make eligibility or claim decisions, and keep the answer concise. Cite source URLs/titles from context when relevant. Never invent deadlines or official rules."},
                        {"role": "user", "content": f"Requested language: {language}.\nQuestion: {question}\n\nRetrieved context:\n{context}"},
                    ],
                },
            )
            response.raise_for_status()
            answer = response.json()["choices"][0]["message"]["content"]
            return answer.strip() if isinstance(answer, str) and answer.strip() else None
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return None


@router.post("/query")
async def query_assistant(
    payload: AssistantRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    language = current_user.preferred_language if payload.language == "auto" else payload.language
    action = detect_ui_action(payload.question)
    if action is not None:
        return {
            "answer": (
                "ನಾನು KIG ವಿಭಾಗವನ್ನು ತೆರೆಯಬಹುದು ಅಥವಾ ಕ್ಲೈಮ್ ಫಾರ್ಮ್ ತುಂಬಬಹುದು. ಸಲ್ಲಿಸುವ ಮೊದಲು ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ."
                if language == "kn"
                else "I can open that KIG section or update the claim form. Review all details before submission."
            ),
            "action": action,
            "language": language,
            "mode": "ui_action",
            "sources": [],
            "disclaimer": assistant_copy(language, "tool_disclaimer"),
        }
    tool_result = await run_farmer_tool(payload.question, current_user, db, language)
    if tool_result:
        # Tool output may contain claim references and profile details. Never send it to an external model.
        return {**tool_result, "language": language, "mode": "authenticated_tool", "disclaimer": assistant_copy(language, "tool_disclaimer")}
    items = retrieve(payload.question)
    answer = await answer_with_llm(payload.question, language, items)
    mode = "llm_rag" if answer else "retrieval"
    if not answer:
        answer = GENERAL_FALLBACK.get(language, GENERAL_FALLBACK["en"])
    return {
        "answer": answer,
        "language": language,
        "mode": mode,
        "sources": [{"title": item.title, "source": item.source} for item in items],
        "disclaimer": assistant_copy(language, "general_disclaimer"),
    }
