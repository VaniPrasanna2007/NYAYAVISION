from typing import Optional

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user
from app.core.database import get_database
from app.schemas.analytics import DashboardOverviewResponse
from app.schemas.auth import UserPublic
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Dashboard & Analytics"])


@router.get("/overview", response_model=DashboardOverviewResponse)
async def dashboard_overview(
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    _: UserPublic = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> DashboardOverviewResponse:
    return await analytics_service.get_dashboard_overview(db, date_from=date_from, date_to=date_to)
