import json
import unittest
from datetime import date

from backend.services import earnings_calculator as earnings


class EarningsCalculatorTests(unittest.TestCase):
    calculation_date = date(2030, 1, 1)

    @classmethod
    def target_listing(cls, **overrides):
        record = {
            "listing_id": "target",
            "crop_type": "Rice",
            "available_quantity_t": 8,
            "clearance_deadline": "2030-01-08",
            "harvest_date": "2029-12-24",
            "storage_condition": "Dry and covered",
            "is_active": True,
            "asking_price_per_tonne": 2300,
        }
        record.update(overrides)
        return record

    @staticmethod
    def buyer(**overrides):
        record = {
            "buyer_id": "buyer-1",
            "accepted_crop_types": ["Rice"],
            "required_quantity_t": 6,
            "offered_price_per_tonne": 2500,
            "collection_date": "2030-01-02",
            "is_active": True,
        }
        record.update(overrides)
        return record

    @staticmethod
    def supply_listing(**overrides):
        record = {
            "listing_id": "target",
            "crop_type": "Rice",
            "available_quantity_t": 8,
            "clearance_deadline": "2030-01-08",
            "is_active": True,
        }
        record.update(overrides)
        return record

    def market_inputs(self):
        target = self.target_listing()
        buyers = [
            self.buyer(
                buyer_id="buyer-1",
                buyer_requirement_id="requirement-1",
                required_quantity_t=6,
                offered_price_per_tonne=2500,
            ),
            self.buyer(
                buyer_id="buyer-2",
                buyer_requirement_id="requirement-2",
                required_quantity_t=8,
                offered_price_per_tonne=2600,
            ),
        ]
        supplies = [
            self.supply_listing(),
            self.supply_listing(
                listing_id="other",
                available_quantity_t=7,
            ),
        ]
        return target, buyers, supplies

    def test_gross_and_net_earnings_calculation(self):
        result = earnings.calculate_earnings(10, 2500, 100, 50, 25)

        self.assertEqual(result["estimated_gross_earnings_inr"], 25000)
        self.assertEqual(result["estimated_total_expenses_inr"], 175)
        self.assertEqual(result["estimated_net_earnings_inr"], 24825)
        json.dumps(result, allow_nan=False)

    def test_invalid_quantities_prices_and_expenses_are_rejected(self):
        invalid_calls = (
            (0, 2500, 0, 0, 0),
            (-1, 2500, 0, 0, 0),
            (1, -1, 0, 0, 0),
            (1, 2500, -1, 0, 0),
            (1, 2500, 0, float("inf"), 0),
            (1, 2500, 0, 0, True),
        )
        for args in invalid_calls:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    earnings.calculate_earnings(*args)

    def test_dynamic_price_uses_eligible_market_records(self):
        target, buyers, supplies = self.market_inputs()

        result = earnings.recommend_dynamic_price(
            target,
            buyers,
            supplies,
            calculation_date=self.calculation_date,
        )

        self.assertEqual(result["status"], "available")
        self.assertEqual(result["total_demand_t"], 14)
        self.assertEqual(result["total_supply_t"], 15)
        self.assertEqual(result["reference_price_per_tonne_inr"], 2550)
        self.assertEqual(result["recommended_price_per_tonne_inr"], 2422.5)
        self.assertEqual(result["eligible_buyer_count"], 2)
        json.dumps(result, allow_nan=False)

    def test_target_listing_is_not_double_counted(self):
        target, buyers, supplies = self.market_inputs()

        included = earnings.recommend_dynamic_price(
            target,
            buyers,
            supplies,
            calculation_date=self.calculation_date,
        )
        omitted = earnings.recommend_dynamic_price(
            target,
            buyers,
            supplies[1:],
            calculation_date=self.calculation_date,
        )

        self.assertEqual(included["total_supply_t"], 15)
        self.assertEqual(omitted["total_supply_t"], 15)
        self.assertEqual(included["eligible_listing_count"], 2)

    def test_duplicate_buyer_requirements_are_deduplicated_by_requirement_id(self):
        target = self.target_listing()
        buyer = self.buyer(buyer_requirement_id="requirement-1")
        result = earnings.recommend_dynamic_price(
            target,
            [buyer, dict(buyer)],
            [self.supply_listing()],
            calculation_date=self.calculation_date,
        )

        self.assertEqual(result["eligible_buyer_count"], 1)
        self.assertEqual(result["total_demand_t"], 6)

    def test_conflicting_duplicate_buyer_requirement_is_rejected(self):
        first = self.buyer(buyer_requirement_id="requirement-1")
        second = self.buyer(
            buyer_requirement_id="requirement-1",
            required_quantity_t=7,
        )
        with self.assertRaisesRegex(ValueError, "Conflicting duplicate buyer requirement"):
            earnings.recommend_dynamic_price(
                self.target_listing(),
                [first, second],
                [self.supply_listing()],
                calculation_date=self.calculation_date,
            )

    def test_mixed_presence_of_requirement_ids_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Provide buyer_requirement_id"):
            earnings.recommend_dynamic_price(
                self.target_listing(),
                [
                    self.buyer(buyer_requirement_id="requirement-1"),
                    self.buyer(buyer_id="buyer-2"),
                ],
                [self.supply_listing()],
                calculation_date=self.calculation_date,
            )

    def test_recommendation_is_separate_from_farmer_asking_price(self):
        target, buyers, supplies = self.market_inputs()
        asking_price = target["asking_price_per_tonne"]

        result = earnings.recommend_dynamic_price(
            target,
            buyers,
            supplies,
            calculation_date=self.calculation_date,
        )

        self.assertEqual(target["asking_price_per_tonne"], asking_price)
        self.assertNotIn("asking_price_per_tonne", result)
        self.assertNotEqual(
            result["recommended_price_per_tonne_inr"],
            asking_price,
        )

    def test_no_comparable_demand_returns_unavailable_recommendation(self):
        result = earnings.recommend_dynamic_price(
            self.target_listing(),
            [],
            [self.supply_listing()],
            calculation_date=self.calculation_date,
        )

        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["recommended_price_per_tonne_inr"])
        self.assertIsNotNone(result["unavailable_reason"])

    def test_zero_market_supply_returns_unavailable_recommendation(self):
        target = self.target_listing(available_quantity_t=0)
        result = earnings.recommend_dynamic_price(
            target,
            [self.buyer()],
            [self.supply_listing(available_quantity_t=0)],
            calculation_date=self.calculation_date,
        )

        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["demand_supply_ratio"])
        self.assertIsNone(result["recommended_price_per_tonne_inr"])

    def test_age_storage_and_clearance_adjustments_are_applied(self):
        target = self.target_listing(
            clearance_deadline="2030-01-02",
            harvest_date="2029-12-16",
            storage_condition="Open field",
        )
        buyer = self.buyer(
            required_quantity_t=8,
            offered_price_per_tonne=1000,
            collection_date="2030-01-02",
        )
        supply = self.supply_listing(clearance_deadline="2030-01-02")

        result = earnings.recommend_dynamic_price(
            target,
            [buyer],
            [supply],
            calculation_date=self.calculation_date,
        )

        self.assertEqual(result["effective_age_days"], 24)
        self.assertEqual(result["age_storage_depreciation_percentage"], 10)
        self.assertEqual(result["urgency_discount_percentage"], 10)
        self.assertEqual(result["recommended_price_per_tonne_inr"], 810)

    def test_commission_reconciles_using_agreed_transaction_value(self):
        target, buyers, supplies = self.market_inputs()
        recommendation = earnings.recommend_dynamic_price(
            target,
            buyers,
            supplies,
            calculation_date=self.calculation_date,
        )
        commission = earnings.calculate_transaction_commission(
            quantity_t=10,
            agreed_price_per_tonne_inr=2500,
            farmer_commission_rate_pct=2.5,
            buyer_commission_rate_pct=2.5,
        )

        self.assertEqual(recommendation["recommended_price_per_tonne_inr"], 2422.5)
        self.assertEqual(commission["gross_transaction_value_inr"], 25000)
        self.assertEqual(commission["farmer_commission_inr"], 625)
        self.assertEqual(commission["buyer_commission_inr"], 625)
        self.assertEqual(
            commission["farmer_proceeds_before_other_expenses_inr"],
            24375,
        )
        self.assertEqual(commission["buyer_total_payable_inr"], 25625)
        self.assertEqual(commission["total_platform_commission_inr"], 1250)
        self.assertNotEqual(
            commission["gross_transaction_value_inr"],
            round(10 * recommendation["recommended_price_per_tonne_inr"], 2),
        )
        json.dumps(commission, allow_nan=False)

    def test_commission_rounds_each_side_to_cents(self):
        result = earnings.calculate_transaction_commission(7.5, 2450)

        self.assertEqual(result["gross_transaction_value_inr"], 18375)
        self.assertEqual(result["farmer_commission_inr"], 459.38)
        self.assertEqual(result["buyer_commission_inr"], 459.38)
        self.assertEqual(result["total_platform_commission_inr"], 918.76)
        self.assertAlmostEqual(
            result["buyer_total_payable_inr"],
            result["farmer_proceeds_before_other_expenses_inr"]
            + result["total_platform_commission_inr"],
        )

    def test_earnings_and_dynamic_pricing_responses_are_json_serializable(self):
        target, buyers, supplies = self.market_inputs()
        pricing = earnings.recommend_dynamic_price(
            target,
            buyers,
            supplies,
            calculation_date=self.calculation_date,
        )
        earnings_result = earnings.calculate_earnings(10, 2500)

        json.dumps(pricing, allow_nan=False)
        json.dumps(earnings_result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
