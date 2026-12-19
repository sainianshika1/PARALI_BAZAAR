import json
import unittest

from backend.services import impact_calculator


class ImpactCalculatorTests(unittest.TestCase):
    @staticmethod
    def transaction(**overrides):
        record = {
            "transaction_id": "transaction-1",
            "status": "completed",
            "crop_type": "Rice",
            "delivery_confirmed": True,
            "completed_at": "2030-01-15T10:00:00+05:30",
            "actual_quantity_delivered_t": 10,
        }
        record.update(overrides)
        return record

    @staticmethod
    def synthetic_emission_factor():
        return {
            "emission_factor_kg_co2e_per_t": 500,
            "source": "synthetic unittest fixture; not a real factor",
            "version": "test-only",
            "geography": "synthetic test geography",
            "mass_basis": "dry matter",
            "applicable_conditions": ["synthetic test condition"],
            "verified": True,
            "counterfactual_burning_fraction": 0.5,
            "counterfactual_source": "synthetic unittest fixture",
            "counterfactual_evidence": "test data only; not environmental evidence",
        }

    @staticmethod
    def complete_commission_transaction(**overrides):
        record = ImpactCalculatorTests.transaction(
            actual_quantity_delivered_t=10,
            actual_price_per_tonne_inr=2500,
            actual_expenses_inr=1000,
            farmer_commission_rate_pct=2.5,
            buyer_commission_rate_pct=2.5,
            farmer_commission_inr=625,
            buyer_commission_inr=625,
            total_platform_commission_inr=1250,
            farmer_commission_included_in_actual_expenses=False,
            commission_payment_records=[],
        )
        record.update(overrides)
        return record

    def test_only_completed_delivery_confirmed_transactions_are_counted(self):
        transactions = [
            self.transaction(transaction_id="completed"),
            self.transaction(
                transaction_id="pending",
                status="pending",
                delivery_confirmed=True,
            ),
            self.transaction(
                transaction_id="cancelled",
                status="cancelled",
                delivery_confirmed=True,
            ),
            self.transaction(
                transaction_id="unconfirmed",
                delivery_confirmed=False,
            ),
        ]

        result = impact_calculator.calculate_impact(transactions)

        self.assertEqual(result["completed_transaction_count"], 1)
        self.assertEqual(result["actual_residue_delivered_t"], 10)
        self.assertEqual(
            result["data_coverage"]["completed_delivery_confirmed_transaction_count"],
            1,
        )

    def test_identical_duplicate_transaction_is_counted_once(self):
        transaction = self.transaction()
        result = impact_calculator.calculate_impact([transaction, dict(transaction)])

        self.assertEqual(result["completed_transaction_count"], 1)
        self.assertEqual(result["data_coverage"]["unique_transaction_count"], 1)

    def test_conflicting_duplicate_transaction_id_is_rejected(self):
        first = self.transaction()
        second = self.transaction(actual_quantity_delivered_t=11)

        with self.assertRaisesRegex(ValueError, "Conflicting duplicate transaction ID"):
            impact_calculator.calculate_impact([first, second])

    def test_delivered_quantity_and_economic_totals_use_actual_records(self):
        result = impact_calculator.calculate_impact(
            [
                self.transaction(
                    actual_quantity_delivered_t=2.5,
                    actual_price_per_tonne_inr=2400,
                    actual_expenses_inr=250,
                )
            ]
        )

        self.assertEqual(result["actual_residue_delivered_t"], 2.5)
        self.assertEqual(result["economic_impact"]["actual_gross_earnings_inr"], 6000)
        self.assertEqual(result["economic_impact"]["actual_net_earnings_inr"], 5750)

    def test_missing_price_and_expenses_leave_totals_unavailable(self):
        result = impact_calculator.calculate_impact([self.transaction()])

        self.assertIsNone(result["economic_impact"]["actual_gross_earnings_inr"])
        self.assertIsNone(result["economic_impact"]["actual_net_earnings_inr"])
        self.assertFalse(result["economic_impact"]["gross_earnings_complete"])
        self.assertFalse(result["economic_impact"]["net_earnings_complete"])

    def test_missing_expenses_preserves_gross_but_not_net_total(self):
        result = impact_calculator.calculate_impact(
            [self.transaction(actual_price_per_tonne_inr=2500)]
        )

        self.assertEqual(result["economic_impact"]["actual_gross_earnings_inr"], 25000)
        self.assertIsNone(result["economic_impact"]["actual_net_earnings_inr"])

    def test_emissions_are_unavailable_without_verified_evidence(self):
        result = impact_calculator.calculate_impact([self.transaction()])

        self.assertIsNone(result["estimated_avoided_emissions_kg_co2e"])
        self.assertIsNone(result["estimated_residue_otherwise_burned_t"])
        self.assertTrue(result["emissions_unavailable_reasons"])

    def test_synthetic_verified_emission_factor_fixture_is_applied(self):
        result = impact_calculator.calculate_impact(
            [
                self.transaction(
                    actual_quantity_delivered_t=2,
                    delivered_mass_basis="dry matter",
                )
            ],
            {"Rice": self.synthetic_emission_factor()},
        )

        self.assertEqual(result["estimated_residue_otherwise_burned_t"], 1)
        self.assertEqual(result["estimated_avoided_emissions_kg_co2e"], 500)
        self.assertTrue(result["data_coverage"]["emission_factor_coverage_complete"])
        self.assertIn("synthetic unittest fixture", result["emission_factor_source"])

    def test_factor_mass_basis_mismatch_keeps_emissions_unavailable(self):
        result = impact_calculator.calculate_impact(
            [self.transaction(delivered_mass_basis="wet matter")],
            {"Rice": self.synthetic_emission_factor()},
        )

        self.assertIsNone(result["estimated_avoided_emissions_kg_co2e"])
        self.assertTrue(result["emissions_unavailable_reasons"])

    def test_recorded_commission_reconciles_with_transaction_rates(self):
        result = impact_calculator.calculate_impact(
            [self.complete_commission_transaction()]
        )
        commission = result["commission_impact"]

        self.assertEqual(commission["calculated_farmer_commission_inr"], 625)
        self.assertEqual(commission["calculated_buyer_commission_inr"], 625)
        self.assertEqual(commission["calculated_platform_commission_inr"], 1250)
        self.assertEqual(commission["total_farmer_commission_inr"], 625)
        self.assertEqual(commission["total_buyer_commission_inr"], 625)
        self.assertEqual(commission["total_platform_commission_inr"], 1250)

    def test_mismatched_recorded_commission_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "do not match"):
            impact_calculator.calculate_impact(
                [
                    self.complete_commission_transaction(
                        farmer_commission_inr=624,
                        total_platform_commission_inr=1249,
                    )
                ]
            )

    def test_unverified_payment_makes_complete_collected_total_unavailable(self):
        payments = [
            {
                "payment_id": "farmer-payment",
                "commission_side": "farmer",
                "amount_inr": 625,
                "status": "collected",
                "verified": True,
            },
            {
                "payment_id": "buyer-payment",
                "commission_side": "buyer",
                "amount_inr": 625,
                "status": "collected",
                "verified": False,
            },
        ]
        result = impact_calculator.calculate_impact(
            [self.complete_commission_transaction(commission_payment_records=payments)]
        )
        commission = result["commission_impact"]

        self.assertIsNone(commission["actual_collected_platform_commission_revenue_inr"])
        self.assertEqual(
            commission["verified_collected_platform_commission_subtotal_inr"],
            625,
        )
        self.assertEqual(
            commission["payment_data_coverage"]["unverified_payment_record_count"],
            1,
        )

    def test_verified_payments_and_identical_duplicate_payment_are_counted_once(self):
        farmer_payment = {
            "payment_id": "farmer-payment",
            "commission_side": "farmer",
            "amount_inr": 625,
            "status": "collected",
            "verified": True,
        }
        buyer_payment = {
            "payment_id": "buyer-payment",
            "commission_side": "buyer",
            "amount_inr": 625,
            "status": "paid",
            "verified": True,
        }
        transaction = self.complete_commission_transaction(
            commission_payment_records=[
                farmer_payment,
                dict(farmer_payment),
                buyer_payment,
            ]
        )
        result = impact_calculator.calculate_impact([transaction])
        commission = result["commission_impact"]

        self.assertEqual(commission["actual_collected_platform_commission_revenue_inr"], 1250)
        self.assertEqual(commission["payment_data_coverage"]["payment_record_count"], 2)

    def test_conflicting_duplicate_payment_id_is_rejected(self):
        first = {
            "payment_id": "duplicate",
            "commission_side": "farmer",
            "amount_inr": 625,
            "status": "collected",
            "verified": True,
        }
        second = dict(first, amount_inr=600)
        with self.assertRaisesRegex(ValueError, "Conflicting duplicate commission payment ID"):
            impact_calculator.calculate_impact(
                [
                    self.complete_commission_transaction(
                        commission_payment_records=[first, second]
                    )
                ]
            )

    def test_commission_in_expenses_is_not_deducted_twice(self):
        included = self.complete_commission_transaction(
            farmer_commission_included_in_actual_expenses=True,
        )
        excluded = self.complete_commission_transaction(
            transaction_id="transaction-2",
            farmer_commission_included_in_actual_expenses=False,
        )

        included_result = impact_calculator.calculate_impact([included])
        excluded_result = impact_calculator.calculate_impact([excluded])

        self.assertEqual(
            included_result["commission_impact"][
                "total_farmer_net_earnings_after_commission_and_other_expenses_inr"
            ],
            24000,
        )
        self.assertEqual(
            excluded_result["commission_impact"][
                "total_farmer_net_earnings_after_commission_and_other_expenses_inr"
            ],
            23375,
        )

    def test_impact_response_is_strictly_json_serializable(self):
        result = impact_calculator.calculate_impact(
            [self.complete_commission_transaction()]
        )

        json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
