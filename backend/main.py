from contextlib import asynccontextmanager
from datetime import date, timedelta
from decimal import Decimal
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from backend.config import settings
from backend.database import Base, SessionLocal, engine
from backend.models import BuyerRequirement, Farmer, Owner
from backend.routes.agent import router as agent_router
from backend.routes.auth import router as auth_router
from backend.routes.farmer import router as farmer_router
from backend.routes.health import router as health_router
from backend.routes.locations import router as locations_router
from backend.routes.owner import router as owner_router
from backend.routes.orders import router as orders_router
from backend.routes.predictions import router as predictions_router
from backend.routes.recommendations import router as recommendations_router
from backend.routes.uploads import router as uploads_router


logger = logging.getLogger(__name__)


def _seed_demo_accounts() -> None:
    """Ensure demo farmer and industry owner login numbers exist in non-production environments."""
    if settings.app_environment.lower() == "production":
        return
    try:
        with SessionLocal() as db:
            farmer = db.scalar(select(Farmer).where(Farmer.contact == "9876543210"))
            if farmer is None:
                db.add(
                    Farmer(
                        name="Gurpreet Singh",
                        contact="9876543210",
                        location="Ludhiana, Punjab",
                        district="Ludhiana",
                        state="Punjab",
                    )
                )
            owner = db.scalar(select(Owner).where(Owner.contact == "9811223344"))
            if owner is None:
                owner = Owner(
                    industry_name="GreenFuel Biomass",
                    industry_type="Biomass energy",
                    contact="9811223344",
                    location="Ludhiana, Punjab",
                    district="Ludhiana",
                    state="Punjab",
                )
                db.add(owner)
                db.flush()
            existing_req = db.scalar(
                select(BuyerRequirement).where(BuyerRequirement.owner_id == owner.id)
            )
            if existing_req is None:
                db.add(
                    BuyerRequirement(
                        owner_id=owner.id,
                        crop_type="Rice",
                        quantity_t=Decimal("25"),
                        price_per_tonne_inr=Decimal("2200"),
                        deadline=date.today() + timedelta(days=30),
                        quality_requirements="Dry and free of visible contamination",
                        latitude=30.901,
                        longitude=75.857,
                    )
                )
            db.commit()
    except Exception:
        logger.warning("Skipping demo account seed on startup.", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _seed_demo_accounts()
    yield


app = FastAPI(
    title="PARALI_BAZAAR API",
    description="Backend API for the crop-residue marketplace.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(farmer_router)
app.include_router(owner_router)
app.include_router(locations_router)
app.include_router(orders_router)
app.include_router(predictions_router)
app.include_router(recommendations_router)
app.include_router(agent_router)
app.include_router(uploads_router)
