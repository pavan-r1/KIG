import asyncio
import unittest
from datetime import date
from unittest.mock import AsyncMock, patch

from app.api.v1.mandi_live import _to_float, get_live_mandi_prices


class MandiPriceParsingTests(unittest.TestCase):
    def test_parses_live_modal_price_values(self):
        self.assertEqual(_to_float(3150), 3150.0)
        self.assertEqual(_to_float("3150.50"), 3150.5)

    def test_ignores_missing_or_invalid_price_values(self):
        self.assertIsNone(_to_float(None))
        self.assertIsNone(_to_float(""))
        self.assertIsNone(_to_float("not a price"))

    def test_live_endpoint_applies_variety_and_date_filters_after_paged_fetch(self):
        today = date.today()
        records = [
            {"commodity": "Ragi", "state": "Karnataka", "district": "Kolar", "market": "Kolar APMC", "variety": "Local", "arrival_date": today.strftime("%d/%m/%Y"), "min_price": "3000", "max_price": "3500", "modal_price": "3250"},
            {"commodity": "Ragi", "state": "Karnataka", "district": "Kolar", "market": "Kolar APMC", "variety": "Other", "arrival_date": today.strftime("%d/%m/%Y"), "min_price": "3000", "max_price": "3500", "modal_price": "3250"},
            {"commodity": "Ragi", "state": "Karnataka", "district": "Kolar", "market": "Kolar APMC", "variety": "Local", "arrival_date": "01/01/2020", "min_price": "3000", "max_price": "3500", "modal_price": "3250"},
        ]
        with patch("app.api.v1.mandi_live.fetch_all_records", new_callable=AsyncMock, return_value={"success": True, "records": records}) as fetch:
            result = asyncio.run(get_live_mandi_prices(
                commodity="Ragi", state="Karnataka", search=None, district=None, market=None,
                variety="Local", date_from=today, date_to=today, period_days=None, limit=150,
            ))
        fetch.assert_awaited_once_with(state="Karnataka", commodity="Ragi", page_size=100, max_pages=2)
        self.assertEqual(len(result["marketComparisons"]), 1)
        self.assertEqual(result["marketComparisons"][0]["variety"], "Local")
        self.assertEqual(result["marketComparisons"][0]["arrivalDate"], today.strftime("%d/%m/%Y"))


if __name__ == "__main__":
    unittest.main()
