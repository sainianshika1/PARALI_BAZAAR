from decimal import Decimal
from typing import Iterable
from uuid import UUID

from backend.models import Order


RESERVING_STATUSES = {"accepted", "completed"}


def order_consumed_quantity(order: Order) -> Decimal:
    if order.status == "accepted" and order.accepted_quantity_t is not None:
        return order.accepted_quantity_t
    if (
        order.status == "completed"
        and order.actual_quantity_delivered_t is not None
    ):
        return order.actual_quantity_delivered_t
    return Decimal("0")


def quantity_consumed(orders: Iterable[Order]) -> Decimal:
    return sum(
        (order_consumed_quantity(order) for order in orders),
        start=Decimal("0"),
    )


def quantities_consumed_by_record(
    orders: Iterable[Order],
) -> tuple[dict[UUID, Decimal], dict[UUID, Decimal]]:
    listing_quantities: dict[UUID, Decimal] = {}
    requirement_quantities: dict[UUID, Decimal] = {}
    for order in orders:
        quantity = order_consumed_quantity(order)
        if quantity == 0:
            continue
        listing_quantities[order.residue_id] = (
            listing_quantities.get(order.residue_id, Decimal("0")) + quantity
        )
        requirement_quantities[order.requirement_id] = (
            requirement_quantities.get(order.requirement_id, Decimal("0"))
            + quantity
        )
    return listing_quantities, requirement_quantities
