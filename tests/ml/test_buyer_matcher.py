import json
import unittest
from datetime import datetime
from unittest.mock import patch

from backend.services import buyer_matcher


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2030, 1, 1, tzinfo=tz)


class BuyerMatcherTests(unittest.TestCase):
    def setUp(self):
        self.date_patch = patch.object(buyer_matcher, "datetime", FrozenDateTime)
        self.date_patch.start()
        self.addCleanup(self.date_patch.stop)

    @staticmethod
    def farmer_listing(**overrides):
        record = {
            "listing_id": "listing-1",
            "crop_type": "Rice",
            "available_quantity_t": 10,
            "latitude": 30.0,
            "longitude": 75.0,
            "clearance_deadline": "2030-01-10",
        }
        record.update(overrides)
        return record

    @staticmethod
    def buyer(**overrides):
        record = {
            "buyer_id": "buyer-1",
            "factory_name": "Test Mill",
            "accepted_crop_types": ["Rice"],
            "required_quantity_t": 5,
            "latitude": 30.0,
            "longitude": 75.0,
            "offered_price_per_tonne": 3000,
            "collection_date": "2030-01-02",
            "is_active": True,
        }
        record.update(overrides)
        return record

    @staticmethod
    def buyer_requirement(**overrides):
        record = {
            "buyer_id": "buyer-1",
            "accepted_crop_types": ["Rice"],
            "required_quantity_t": 8,
            "latitude": 30.0,
            "longitude": 75.0,
            "offered_price_per_tonne": 2500,
            "collection_date": "2030-01-02",
            "is_active": True,
        }
        record.update(overrides)
        return record

    @staticmethod
    def farmer_record(**overrides):
        record = {
            "listing_id": "listing-1",
            "farmer_id": "farmer-1",
            "crop_type": "Rice",
            "available_quantity_t": 8,
            "latitude": 30.0,
            "longitude": 75.0,
            "clearance_deadline": "2030-01-10",
            "is_active": True,
            "asking_price_per_tonne": 2400,
        }
        record.update(overrides)
        return record

    def test_farmer_to_buyer_matching_scores_and_ranks(self):
        listing = self.farmer_listing()
        buyers = [
            self.buyer(buyer_id="buyer-A", required_quantity_t=5, offered_price_per_tonne=3000),
            self.buyer(
                buyer_id="buyer-B",
                required_quantity_t=10,
                offered_price_per_tonne=2000,
                latitude=30.0,
                longitude=76.0,
                collection_date="2030-01-10",
            ),
        ]

        results = buyer_matcher.match_buyers(listing, buyers)

        self.assertEqual([item["buyer_id"] for item in results], ["buyer-A", "buyer-B"])
        self.assertEqual(results[0]["compatibility_scores"]["distance"], 1.0)
        self.assertEqual(results[0]["compatibility_scores"]["quantity"], 0.5)
        self.assertEqual(results[0]["compatibility_scores"]["offered_price"], 1.0)
        self.assertEqual(results[0]["overall_match_score"], 85.0)
        self.assertEqual(results[1]["overall_match_score"], 30.0)
        self.assertEqual(results[0]["listing_id"], "listing-1")

    def test_farmer_to_buyer_filters_incompatible_inactive_and_expired_records(self):
        buyers = [
            self.buyer(buyer_id="wrong-crop", accepted_crop_types=["Wheat"]),
            self.buyer(buyer_id="inactive", is_active=False),
            self.buyer(buyer_id="past", collection_date="2029-12-31"),
            self.buyer(buyer_id="after-deadline", collection_date="2030-01-11"),
        ]
        self.assertEqual(buyer_matcher.match_buyers(self.farmer_listing(), buyers), [])

    def test_buyer_to_farmer_matching_scores_and_ranks(self):
        requirement = self.buyer_requirement()
        listings = [
            self.farmer_record(
                listing_id="near",
                available_quantity_t=8,
                asking_price_per_tonne=2400,
            ),
            self.farmer_record(
                listing_id="far",
                available_quantity_t=4,
                asking_price_per_tonne=2600,
                latitude=30.0,
                longitude=76.0,
            ),
        ]

        results = buyer_matcher.match_farmers(requirement, listings)

        self.assertEqual([item["listing_id"] for item in results], ["near", "far"])
        self.assertEqual(results[0]["compatibility_scores"]["distance"], 1.0)
        self.assertEqual(results[0]["compatibility_scores"]["quantity"], 1.0)
        self.assertEqual(results[0]["compatibility_scores"]["asking_price"], 1.0)
        self.assertEqual(results[0]["overall_match_score"], 100.0)
        self.assertEqual(results[1]["matched_quantity_t"], 4.0)
        self.assertTrue(results[1]["price_compatibility"]["asking_price_exceeds_offer"])
        self.assertEqual(results[0]["farmer_id"], "farmer-1")

    def test_buyer_to_farmer_filters_inactive_incompatible_and_expired_listings(self):
        listings = [
            self.farmer_record(listing_id="inactive", is_active=False),
            self.farmer_record(listing_id="wrong-crop", crop_type="Wheat"),
            self.farmer_record(listing_id="zero", available_quantity_t=0),
            self.farmer_record(listing_id="expired", clearance_deadline="2029-12-31"),
        ]
        self.assertEqual(
            buyer_matcher.match_farmers(self.buyer_requirement(), listings),
            [],
        )

    def test_inactive_or_expired_buyer_requirement_returns_no_matches(self):
        listings = [self.farmer_record()]
        for requirement in (
            self.buyer_requirement(is_active=False),
            self.buyer_requirement(collection_date="2029-12-31"),
        ):
            with self.subTest(requirement=requirement):
                self.assertEqual(
                    buyer_matcher.match_farmers(requirement, listings),
                    [],
                )

    def test_invalid_coordinates_are_rejected_in_both_directions(self):
        with self.assertRaises(ValueError):
            buyer_matcher.match_buyers(
                self.farmer_listing(latitude=91),
                [self.buyer()],
            )
        with self.assertRaises(ValueError):
            buyer_matcher.match_buyers(
                self.farmer_listing(),
                [self.buyer(longitude=181)],
            )
        with self.assertRaises(ValueError):
            buyer_matcher.match_farmers(
                self.buyer_requirement(latitude=-91),
                [self.farmer_record()],
            )
        with self.assertRaises(ValueError):
            buyer_matcher.match_farmers(
                self.buyer_requirement(),
                [self.farmer_record(longitude=181)],
            )

    def test_invalid_quantities_are_rejected_in_both_directions(self):
        with self.assertRaises(ValueError):
            buyer_matcher.match_buyers(
                self.farmer_listing(available_quantity_t=0),
                [self.buyer()],
            )
        with self.assertRaises(ValueError):
            buyer_matcher.match_buyers(
                self.farmer_listing(),
                [self.buyer(required_quantity_t=0)],
            )
        with self.assertRaises(ValueError):
            buyer_matcher.match_farmers(
                self.buyer_requirement(required_quantity_t=0),
                [self.farmer_record()],
            )
        with self.assertRaises(ValueError):
            buyer_matcher.match_farmers(
                self.buyer_requirement(),
                [self.farmer_record(available_quantity_t=-1)],
            )

    def test_tied_buyer_results_have_deterministic_identifier_order(self):
        buyers = [
            self.buyer(buyer_id="Z"),
            self.buyer(buyer_id="A"),
        ]

        first = buyer_matcher.match_buyers(self.farmer_listing(), buyers)
        second = buyer_matcher.match_buyers(self.farmer_listing(), list(reversed(buyers)))

        self.assertEqual([item["buyer_id"] for item in first], ["A", "Z"])
        self.assertEqual(first, second)

    def test_identical_duplicate_farmer_listing_is_counted_once(self):
        listing = self.farmer_record()

        results = buyer_matcher.match_farmers(
            self.buyer_requirement(),
            [listing, dict(listing)],
        )

        self.assertEqual(len(results), 1)

    def test_conflicting_duplicate_farmer_listing_id_is_rejected(self):
        first = self.farmer_record()
        second = self.farmer_record(asking_price_per_tonne=2500)

        with self.assertRaisesRegex(ValueError, "Conflicting duplicate listing ID"):
            buyer_matcher.match_farmers(
                self.buyer_requirement(),
                [first, second],
            )

    def test_empty_inputs_produce_empty_recommendations(self):
        self.assertEqual(buyer_matcher.match_buyers(self.farmer_listing(), []), [])
        self.assertEqual(
            buyer_matcher.match_farmers(self.buyer_requirement(), []),
            [],
        )

    def test_both_matching_responses_are_json_serializable(self):
        forward = buyer_matcher.match_buyers(
            self.farmer_listing(),
            [self.buyer()],
        )
        reverse = buyer_matcher.match_farmers(
            self.buyer_requirement(),
            [self.farmer_record()],
        )

        json.dumps(forward, allow_nan=False)
        json.dumps(reverse, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
