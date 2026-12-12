import asyncio
import unittest
from datetime import date
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError

from app.api.v1.assistant import AssistantRequest, GENERAL_FALLBACK, assistant_copy, extract_commodity, retrieve, run_farmer_tool
from app.models.crop import CropRecord
from app.models.farmer import FarmerProfile
from app.models.insurance import InsuranceClaim
from app.models.user import User


class Result:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalars(self):
        return self

    def all(self):
        return self.value


class FakeDatabase:
    def __init__(self, results):
        self.results = iter(results)
        self.statements = []

    async def execute(self, statement):
        self.statements.append(statement)
        return next(self.results)


class AssistantTests(unittest.TestCase):
    def test_retrieval_selects_relevant_reference(self):
        items = retrieve("How do I track my PMFBY claim?")
        self.assertEqual(items[0].title, "PMFBY claim guidance")
        self.assertIn("pmfby.gov.in", items[0].source)

    def test_unknown_query_uses_navigation_guidance(self):
        items = retrieve("Tell me something unrelated")
        self.assertEqual(items[0].title, "KIG account and services")

    def test_all_supported_language_codes_validate(self):
        for language in ("en", "kn", "hi", "te", "ta", "ml", "mr", "bn", "gu", "pa", "or", "ur"):
            self.assertEqual(AssistantRequest(question="Help", language=language).language, language)
        with self.assertRaises(ValidationError):
            AssistantRequest(question="Help", language="xx")

    def test_chat_response_copy_and_fallback_exist_for_every_supported_language(self):
        for language in ("en", "kn", "hi", "te", "ta", "ml", "mr", "bn", "gu", "pa", "or", "ur"):
            with self.subTest(language=language):
                self.assertTrue(assistant_copy(language, "tool_disclaimer"))
                self.assertTrue(assistant_copy(language, "general_disclaimer"))
                self.assertTrue(GENERAL_FALLBACK[language])

    def test_commodity_extraction_english_and_multilingual(self):
        cases = {
            "Today's ragi mandi price": "ragi",
            "What is the current price of rice in Karnataka?": "rice",
            "Show maize mandi prices near my district": "maize",
            "ರಾಗಿಯ ಇಂದಿನ ಮಾರುಕಟ್ಟೆ ಬೆಲೆ ಎಷ್ಟು?": "ragi",
            "आज रागी का मंडी भाव कितना है?": "ragi",
            "ఈరోజు రాగి మార్కెట్ ధర ఎంత?": "ragi",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                self.assertEqual(extract_commodity(question), expected)

    def test_mandi_answer_calls_live_feed_with_normalized_commodity_and_state(self):
        database = FakeDatabase([Result(FarmerProfile(id=31, user_id=9, state="Karnataka", district="Kolar"))])
        user = User(id=9, role_id=1, full_name="Test Farmer", phone_number="9999999999", password_hash="unused", preferred_language="en")
        live_result = {"marketComparisons": [{"state": "Karnataka", "district": "Kolar", "market": "Kolar", "variety": "Local", "arrivalDate": date.today().strftime("%d/%m/%Y"), "minPrice": 3000, "maxPrice": 3600, "modalPrice": 3300}]}
        with patch("app.api.v1.assistant.get_live_mandi_prices", new_callable=AsyncMock, return_value=live_result) as live:
            result = asyncio.run(run_farmer_tool("Today's ragi mandi price", user, database, "en"))
        self.assertIn("₹3300", result["answer"])
        self.assertIn("Kolar", result["answer"])
        self.assertIn("Local", result["answer"])
        self.assertIn("https://data.gov.in/", result["sources"][0]["source"])
        self.assertEqual(live.await_args.kwargs["commodity"], "Ragi")
        self.assertEqual(live.await_args.kwargs["state"], "Karnataka")

    def test_mandi_empty_results_dont_claim_a_price(self):
        database = FakeDatabase([Result(None)])
        user = User(id=9, role_id=1, full_name="Test Farmer", phone_number="9999999999", password_hash="unused", preferred_language="en")
        with patch("app.api.v1.assistant.get_live_mandi_prices", new_callable=AsyncMock, return_value={"marketComparisons": []}):
            result = asyncio.run(run_farmer_tool("Today's ragi mandi price", user, database, "en"))
        self.assertIn("No matching published market records", result["answer"])

    def test_multilingual_mandi_response_uses_selected_language(self):
        database = FakeDatabase([Result(None)])
        user = User(id=9, role_id=1, full_name="Test Farmer", phone_number="9999999999", password_hash="unused", preferred_language="kn")
        live_result = {"marketComparisons": [{"state": "Karnataka", "district": "Kolar", "market": "Kolar", "variety": "Local", "arrivalDate": date.today().strftime("%d/%m/%Y"), "minPrice": 3000, "maxPrice": 3600, "modalPrice": 3300}]}
        with patch("app.api.v1.assistant.get_live_mandi_prices", new_callable=AsyncMock, return_value=live_result):
            result = asyncio.run(run_farmer_tool("ರಾಗಿಯ ಇಂದಿನ ಮಾರುಕಟ್ಟೆ ಬೆಲೆ ಎಷ್ಟು?", user, database, "kn"))
        self.assertIn("ರಾಗಿ", result["answer"])
        self.assertIn("ಇಂದು ಪ್ರಕಟವಾದ", result["answer"])
        self.assertIn("ಮಾದರಿ ಬೆಲೆ", result["answer"])

    def test_mandi_api_failure_is_reported_without_fabricating_records(self):
        from fastapi import HTTPException
        database = FakeDatabase([Result(None)])
        user = User(id=9, role_id=1, full_name="Test Farmer", phone_number="9999999999", password_hash="unused", preferred_language="en")
        with patch("app.api.v1.assistant.get_live_mandi_prices", new_callable=AsyncMock, side_effect=HTTPException(status_code=502)):
            result = asyncio.run(run_farmer_tool("Today's ragi mandi price", user, database, "en"))
        self.assertIn("temporarily unavailable", result["answer"])

    def test_claim_status_tool_scopes_query_to_authenticated_profile(self):
        profile = FarmerProfile(id=31, user_id=9, state="Karnataka")
        claim = InsuranceClaim(id=7, claim_number="KIG-AB12", farmer_id=31, crop_id=5, incident_type="Drought", status="under_review")
        crop = CropRecord(id=5, land_id=3, crop_name="Ragi", cultivated_area_acres=2, status="growing")
        database = FakeDatabase([Result(profile), Result([(claim, crop)])])
        user = User(id=9, role_id=1, full_name="Test Farmer", phone_number="9999999999", password_hash="unused", preferred_language="en")
        result = asyncio.run(run_farmer_tool("What is my claim status?", user, database, "en"))
        self.assertIn("KIG-AB12", result["answer"])
        self.assertIn("under_review", result["answer"])
        self.assertIn("insurance_claims.farmer_id", str(database.statements[1]))


if __name__ == "__main__":
    unittest.main()
