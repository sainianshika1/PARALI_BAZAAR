from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings
from backend.database import Base, engine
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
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
