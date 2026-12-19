import asyncio
from uuid import UUID

import httpx
from sqlalchemy import inspect

from backend.database import Base, engine
from backend.main import app
from backend.routes import locations, recommendations


def request(method: str, path: str, body: dict | None = None) -> httpx.Response:
    async def send_request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.request(method, path, json=body)

    return asyncio.run(send_request())


def make_farmer() -> dict:
    response = request(
        "POST",
        "/farmers",
        {
            "name": "Aman Singh",
            "contact": "9876543210",
            "location": "Village A",
            "district": "Ludhiana",
            "state": "Punjab",
        },
    )
    assert response.status_code == 201
    return response.json()


def make_owner(contact: str = "9123456780") -> dict:
    response = request(
        "POST",
        "/owners",
        {
            "industry_name": "GreenFuel",
            "industry_type": "Biomass energy",
            "contact": contact,
            "location": "Industrial Area",
            "district": "Ludhiana",
            "state": "Punjab",
        },
    )
    assert response.status_code == 201
    return response.json()


def make_listing(farmer_id: str, quantity: float = 8) -> dict:
    response = request(
        "POST",
        "/farmers/residue",
        {
            "farmer_id": farmer_id,
            "crop_type": "Rice",
            "state": "Punjab",
            "district": "Ludhiana",
            "available_quantity_t": quantity,
            "asking_price_per_tonne_inr": 1800,
            "harvest_date": "2026-12-01",
            "field_clearing_deadline": "2099-12-28",
            "storage_conditions": "Covered",
            "latitude": 30.9,
            "longitude": 75.85,
        },
    )
    assert response.status_code == 201
    return response.json()


def make_requirement(owner_id: str, quantity: float = 20) -> dict:
    response = request(
        "POST",
        "/owners/requirements",
        {
            "owner_id": owner_id,
            "crop_type": "Rice",
            "quantity": quantity,
            "price": 1800,
            "deadline": "2099-12-20",
            "quality_requirements": "Covered and dry",
            "latitude": 30.92,
            "longitude": 75.88,
        },
    )
    assert response.status_code == 201
    return response.json()


def make_offer(
    owner_id: str,
    listing_id: str,
    requirement_id: str,
    quantity: float,
) -> dict:
    response = request(
        "POST",
        "/orders",
        {
            "owner_id": owner_id,
            "residue_id": listing_id,
            "requirement_id": requirement_id,
            "accepted_quantity": quantity,
            "offered_price": 1750,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_create_and_read_farmer() -> None:
    farmer = make_farmer()

    response = request("GET", f"/farmers/{farmer['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == farmer["id"]
    assert response.json()["contact"] == "9876543210"


def test_create_and_list_residue_listing() -> None:
    farmer = make_farmer()
    payload = {
        "farmer_id": farmer["id"],
        "crop_type": "Rice",
        "state": "Punjab",
        "district": "Ludhiana",
        "land_area_ha": 2.5,
        "available_quantity_t": 8.25,
        "asking_price_per_tonne_inr": 1800,
        "harvest_date": "2026-12-01",
        "field_clearing_deadline": "2026-12-28",
        "storage_conditions": "Covered",
        "latitude": 30.9,
        "longitude": 75.85,
    }

    created = request("POST", "/farmers/residue", payload)
    assert created.status_code == 201
    listing = created.json()
    assert UUID(listing["id"])
    assert listing["available_quantity_t"] == 8.25
    assert listing["estimated_generated_residue_t"] is None
    assert listing["land_area_ha"] == 2.5

    listed = request("GET", f"/farmers/{farmer['id']}/residue")
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["id"] == listing["id"]


def test_residue_listing_rejects_partial_coordinates_and_bad_dates() -> None:
    farmer = make_farmer()
    payload = {
        "farmer_id": farmer["id"],
        "crop_type": "Rice",
        "state": "Punjab",
        "district": "Ludhiana",
        "available_quantity_t": 8,
        "asking_price_per_tonne_inr": 1800,
        "harvest_date": "2026-12-10",
        "field_clearing_deadline": "2026-12-01",
        "storage_conditions": "Covered",
        "latitude": 30.9,
    }

    response = request("POST", "/farmers/residue", payload)

    assert response.status_code == 422


def test_create_owner_and_requirement() -> None:
    owner = make_owner()
    requirement = make_requirement(owner["id"])
    assert requirement["owner_id"] == owner["id"]
    assert requirement["quantity"] == 20
    assert requirement["price"] == 1800

    listed = request("GET", f"/owners/{owner['id']}/requirements")
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1
    assert listed.json()["items"][0]["id"] == requirement["id"]


def test_demo_otp_returns_profile_and_fixed_code() -> None:
    farmer = make_farmer()
    requested = request(
        "POST",
        "/auth/request-otp",
        {"role": "farmer", "phone": farmer["contact"]},
    )
    assert requested.status_code == 200
    assert requested.json()["demo_otp"] == "123456"

    verified = request(
        "POST",
        "/auth/verify-otp",
        {
            "role": "farmer",
            "phone": farmer["contact"],
            "otp": "123456",
        },
    )
    assert verified.status_code == 200
    assert verified.json()["profile"]["id"] == farmer["id"]


def test_demo_otp_rejects_wrong_code_and_unknown_phone() -> None:
    farmer = make_farmer()
    wrong_code = request(
        "POST",
        "/auth/verify-otp",
        {"role": "farmer", "phone": farmer["contact"], "otp": "000000"},
    )
    assert wrong_code.status_code == 401

    unknown_phone = request(
        "POST",
        "/auth/request-otp",
        {"role": "farmer", "phone": "9000000000"},
    )
    assert unknown_phone.status_code == 404


def test_demo_otp_is_disabled_in_production(monkeypatch) -> None:
    monkeypatch.setattr("backend.routes.auth.settings.app_environment", "production")
    response = request(
        "POST",
        "/auth/request-otp",
        {"role": "farmer", "phone": "9876543210"},
    )
    assert response.status_code == 503


def test_order_offer_acceptance_reserves_quantity_and_owner_completes_delivery() -> None:
    farmer = make_farmer()
    owner = make_owner()
    listing = make_listing(farmer["id"], quantity=8)
    requirement = make_requirement(owner["id"], quantity=20)

    first_offer = make_offer(
        owner["id"],
        listing["id"],
        requirement["id"],
        quantity=6,
    )
    second_offer = make_offer(
        owner["id"],
        listing["id"],
        requirement["id"],
        quantity=6,
    )
    assert first_offer["status"] == "offered"
    assert first_offer["accepted_quantity"] == 6
    assert first_offer["farmer_name"] == farmer["name"]
    assert first_offer["owner_name"] == owner["industry_name"]

    accepted = request(
        "PATCH",
        f"/orders/{first_offer['id']}/status",
        {
            "status": "accepted",
            "actor_role": "farmer",
            "actor_id": farmer["id"],
        },
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["accepted_quantity_t"] == 6

    overbooked = request(
        "PATCH",
        f"/orders/{second_offer['id']}/status",
        {
            "status": "accepted",
            "actor_role": "farmer",
            "actor_id": farmer["id"],
        },
    )
    assert overbooked.status_code == 409

    completed = request(
        "PATCH",
        f"/orders/{first_offer['id']}/status",
        {
            "status": "completed",
            "actor_role": "owner",
            "actor_id": owner["id"],
            "actual_quantity_delivered_t": 5.5,
            "verified_quality_notes": "Verified at collection.",
        },
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["actual_quantity_delivered_t"] == 5.5
    assert completed.json()["delivery_confirmed"] is True
    settlement = completed.json()["settlement"]
    assert settlement["agreed_price_per_tonne_inr"] == 1750
    assert settlement["gross_transaction_value_inr"] == 9625
    assert settlement["farmer_commission_rate_pct"] == 2.5
    assert settlement["owner_commission_rate_pct"] == 2.5
    assert settlement["farmer_commission_inr"] == 240.62
    assert settlement["owner_commission_inr"] == 240.62
    assert settlement["total_platform_commission_inr"] == 481.24

    listed = request("GET", f"/orders?farmer_id={farmer['id']}")
    assert listed.status_code == 200
    assert {
        item["id"] for item in listed.json()["items"]
    } == {first_offer["id"], second_offer["id"]}


def test_order_actor_and_transition_rules_are_enforced() -> None:
    farmer = make_farmer()
    owner = make_owner()
    listing = make_listing(farmer["id"])
    requirement = make_requirement(owner["id"])
    offer = make_offer(owner["id"], listing["id"], requirement["id"], 4)

    wrong_actor = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "accepted",
            "actor_role": "farmer",
            "actor_id": owner["id"],
        },
    )
    assert wrong_actor.status_code == 403

    cancelled = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "cancelled",
            "actor_role": "owner",
            "actor_id": owner["id"],
        },
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    invalid_transition = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "accepted",
            "actor_role": "farmer",
            "actor_id": farmer["id"],
        },
    )
    assert invalid_transition.status_code == 409


def test_short_delivery_reopens_remaining_listing_and_requirement() -> None:
    farmer = make_farmer()
    owner = make_owner()
    listing = make_listing(farmer["id"], quantity=6)
    requirement = make_requirement(owner["id"], quantity=6)
    offer = make_offer(owner["id"], listing["id"], requirement["id"], 6)

    accepted = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "accepted",
            "actor_role": "farmer",
            "actor_id": farmer["id"],
        },
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"

    completed = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "completed",
            "actor_role": "owner",
            "actor_id": owner["id"],
            "actual_quantity_delivered_t": 5,
        },
    )
    assert completed.status_code == 200

    listings = request("GET", f"/farmers/{farmer['id']}/residue")
    requirements = request("GET", f"/owners/{owner['id']}/requirements")
    assert listings.json()["items"][0]["is_active"] is True
    assert requirements.json()["items"][0]["is_active"] is True
    follow_up_offer = make_offer(owner["id"], listing["id"], requirement["id"], 1)
    assert follow_up_offer["status"] == "offered"


def test_order_cannot_complete_above_accepted_quantity() -> None:
    farmer = make_farmer()
    owner = make_owner()
    listing = make_listing(farmer["id"])
    requirement = make_requirement(owner["id"])
    offer = make_offer(owner["id"], listing["id"], requirement["id"], 3)

    accepted = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "accepted",
            "actor_role": "farmer",
            "actor_id": farmer["id"],
        },
    )
    assert accepted.status_code == 200

    excess = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "completed",
            "actor_role": "owner",
            "actor_id": owner["id"],
            "actual_quantity_delivered_t": 4,
        },
    )
    assert excess.status_code == 422

    unchanged = request("GET", f"/orders/{offer['id']}")
    assert unchanged.json()["status"] == "accepted"


def test_order_cannot_complete_with_zero_delivered_quantity() -> None:
    farmer = make_farmer()
    owner = make_owner()
    listing = make_listing(farmer["id"])
    requirement = make_requirement(owner["id"])
    offer = make_offer(owner["id"], listing["id"], requirement["id"], 3)

    accepted = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "accepted",
            "actor_role": "farmer",
            "actor_id": farmer["id"],
        },
    )
    assert accepted.status_code == 200

    zero_delivery = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "completed",
            "actor_role": "owner",
            "actor_id": owner["id"],
            "actual_quantity_delivered_t": 0,
        },
    )
    assert zero_delivery.status_code == 422


def test_matches_respect_reserved_quantities_and_return_requirement_ids() -> None:
    farmer = make_farmer()
    owner = make_owner()
    listing = make_listing(farmer["id"], quantity=8)
    requirement = make_requirement(owner["id"], quantity=20)
    offer = make_offer(owner["id"], listing["id"], requirement["id"], 6)

    accepted = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "accepted",
            "actor_role": "farmer",
            "actor_id": farmer["id"],
        },
    )
    assert accepted.status_code == 200

    farmer_matches = request("GET", f"/matches/farmer/{farmer['id']}")
    owner_matches = request("GET", f"/matches/owner/{owner['id']}")

    assert farmer_matches.status_code == 200
    assert owner_matches.status_code == 200
    farmer_item = farmer_matches.json()["items"][0]
    owner_item = owner_matches.json()["items"][0]
    assert farmer_item["matched_quantity_t"] == 2
    assert farmer_item["buyer_requirement_id"] == requirement["id"]
    assert farmer_item["requirement_id"] == requirement["id"]
    assert farmer_item["owner_id"] == owner["id"]
    assert owner_item["matched_quantity_t"] == 2
    assert owner_item["buyer_requirement_id"] == requirement["id"]
    assert owner_item["residue_id"] == listing["id"]


def test_matching_maps_service_data_errors_to_generic_server_error(
    monkeypatch,
) -> None:
    farmer = make_farmer()
    owner = make_owner()
    make_listing(farmer["id"])
    make_requirement(owner["id"])

    def broken_match(*args, **kwargs):
        raise ValueError("private malformed stored record")

    monkeypatch.setattr(recommendations, "match_buyers", broken_match)

    response = request("GET", f"/matches/farmer/{farmer['id']}")

    assert response.status_code == 500
    assert response.json() == {
        "detail": (
            "Matching is temporarily unavailable due to invalid marketplace data."
        )
    }


def test_matching_returns_empty_items_when_no_matches_exist() -> None:
    farmer = make_farmer()
    owner = make_owner()
    make_listing(farmer["id"])

    farmer_matches = request("GET", f"/matches/farmer/{farmer['id']}")
    owner_matches = request("GET", f"/matches/owner/{owner['id']}")

    assert farmer_matches.status_code == 200
    assert farmer_matches.json() == {"items": []}
    assert owner_matches.status_code == 200
    assert owner_matches.json() == {"items": []}


def test_matching_top_k_is_applied_per_listing_and_requirement() -> None:
    farmer = make_farmer()
    owner = make_owner()
    make_listing(farmer["id"])
    make_listing(farmer["id"])
    make_requirement(owner["id"])
    make_requirement(owner["id"])

    farmer_matches = request(
        "GET",
        f"/matches/farmer/{farmer['id']}?top_k=1",
    )
    owner_matches = request(
        "GET",
        f"/matches/owner/{owner['id']}?top_k=1",
    )

    assert farmer_matches.status_code == 200
    assert len(farmer_matches.json()["items"]) == 2
    assert owner_matches.status_code == 200
    assert len(owner_matches.json()["items"]) == 2


def test_price_recommendation_returns_optional_suggestion_without_changing_ask() -> None:
    farmer = make_farmer()
    owner = make_owner()
    listing = make_listing(farmer["id"])
    make_requirement(owner["id"])

    response = request(
        "POST",
        "/pricing/recommendation",
        {"listing_id": listing["id"]},
    )

    assert response.status_code == 200
    assert "recommended_price_per_tonne_inr" in response.json()
    saved_listing = request(
        "GET",
        f"/farmers/{farmer['id']}/residue",
    ).json()["items"][0]
    assert saved_listing["asking_price_per_tonne_inr"] == 1800


def test_price_recommendation_reports_unknown_stored_storage_as_server_error() -> None:
    farmer = make_farmer()
    update = request(
        "POST",
        "/farmers/residue",
        {
            "farmer_id": farmer["id"],
            "crop_type": "Wheat",
            "state": "Punjab",
            "district": "Ludhiana",
            "available_quantity_t": 3,
            "asking_price_per_tonne_inr": 1800,
            "harvest_date": "2026-12-01",
            "field_clearing_deadline": "2099-12-28",
            "storage_conditions": "Mystery storage",
        },
    )
    assert update.status_code == 201

    response = request(
        "POST",
        "/pricing/recommendation",
        {"listing_id": update.json()["id"]},
    )

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Price recommendation is unavailable due to invalid listing data."
    }


def test_impact_counts_completed_delivered_quantity_and_calculated_commissions() -> None:
    farmer = make_farmer()
    owner = make_owner()
    listing = make_listing(farmer["id"], quantity=8)
    requirement = make_requirement(owner["id"], quantity=20)
    offer = make_offer(owner["id"], listing["id"], requirement["id"], 6)

    accepted = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "accepted",
            "actor_role": "farmer",
            "actor_id": farmer["id"],
        },
    )
    assert accepted.status_code == 200

    completed = request(
        "PATCH",
        f"/orders/{offer['id']}/status",
        {
            "status": "completed",
            "actor_role": "owner",
            "actor_id": owner["id"],
            "actual_quantity_delivered_t": 5.5,
        },
    )
    assert completed.status_code == 200

    response = request("GET", "/impact")
    assert response.status_code == 200
    impact = response.json()
    assert impact["completed_transaction_count"] == 1
    assert impact["actual_residue_delivered_t"] == 5.5
    assert impact["estimated_avoided_emissions_kg_co2e"] is None
    assert impact["commission_impact"]["calculated_farmer_commission_inr"] == 240.62
    assert impact["commission_impact"]["calculated_buyer_commission_inr"] == 240.62
    assert impact["commission_impact"]["actual_collected_platform_commission_revenue_inr"] is None


def test_owner_cannot_offer_on_another_owners_requirement() -> None:
    farmer = make_farmer()
    owner = make_owner()
    other_owner = make_owner("9234567890")
    listing = make_listing(farmer["id"])
    requirement = make_requirement(owner["id"])

    response = request(
        "POST",
        "/orders",
        {
            "owner_id": other_owner["id"],
            "residue_id": listing["id"],
            "requirement_id": requirement["id"],
            "offered_quantity_t": 2,
            "offered_price_per_tonne_inr": 1750,
        },
    )

    assert response.status_code == 403


def test_location_options_use_crop_yield_dataset(
    tmp_path,
    monkeypatch,
) -> None:
    dataset_path = tmp_path / "crop_yield.csv"
    dataset_path.write_text(
        "State_Name,District_Name\nPunjab,Ludhiana\nPunjab,Amritsar\n"
        "Haryana,Karnal\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(locations, "CROP_YIELD_DATA_PATH", dataset_path)
    locations._read_location_data.cache_clear()

    states = request("GET", "/locations/states")
    districts = request("GET", "/locations/districts?state=punjab")

    assert states.status_code == 200
    assert states.json() == {"items": ["Haryana", "Punjab"]}
    assert districts.status_code == 200
    assert districts.json() == {"items": ["Amritsar", "Ludhiana"]}


def test_bundled_crop_yield_dataset_enables_location_options() -> None:
    locations._read_location_data.cache_clear()
    try:
        states = request("GET", "/locations/states")
        districts = request("GET", "/locations/districts?state=Punjab")

        assert states.status_code == 200
        assert "Punjab" in states.json()["items"]
        assert districts.status_code == 200
        assert any(
            district.casefold() == "ludhiana"
            for district in districts.json()["items"]
        )
    finally:
        locations._read_location_data.cache_clear()


def test_application_startup_creates_marketplace_tables() -> None:
    Base.metadata.drop_all(bind=engine)

    async def start_application() -> set[str]:
        async with app.router.lifespan_context(app):
            return set(inspect(engine).get_table_names())

    tables = asyncio.run(start_application())

    assert {
        "farmers",
        "owners",
        "residue_listings",
        "buyer_requirements",
        "orders",
        "order_settlements",
    }.issubset(tables)
