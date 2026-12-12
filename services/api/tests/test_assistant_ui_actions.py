import unittest

from app.api.v1.assistant import detect_ui_action


class AssistantUiActionTests(unittest.TestCase):
    def test_navigation_intents(self) -> None:
        cases = [
            ("nanu claim submit madbeku", "/farmer/insurance"),
            ("mandi price", "/farmer/mandi"),
            ("schemes", "/farmer/schemes"),
            ("profile", "/farmer/profile"),
        ]
        for phrase, expected_path in cases:
            with self.subTest(phrase=phrase):
                action = detect_ui_action(phrase)
                self.assertIsNotNone(action)
                self.assertEqual(action["type"], "NAVIGATE")
                self.assertEqual(action["path"], expected_path)

    def test_claim_slot_and_media_actions(self) -> None:
        cases = [
            ("estimated loss is 12,500 rupees", {"type": "FILL_CLAIM_FIELD", "field": "estimated_loss", "value": 12500.0}),
            ("affected area 2.5 acres", {"type": "FILL_CLAIM_FIELD", "field": "area_acres", "value": 2.5}),
            ("flood damage", {"type": "FILL_CLAIM_FIELD", "field": "incident_type", "value": "Flood / Waterlogging"}),
            ("take photo", {"type": "CAPTURE_PHOTO"}),
            ("open camera", {"type": "OPEN_CAMERA"}),
            ("submit claim", {"type": "SUBMIT_CLAIM"}),
            ("ರಾಗಿ", {"type": "FILL_CLAIM_FIELD", "field": "crop_id", "crop_name": "ragi"}),
        ]
        for phrase, expected in cases:
            with self.subTest(phrase=phrase):
                self.assertEqual(detect_ui_action(phrase), expected)


if __name__ == "__main__":
    unittest.main()
