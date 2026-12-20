from typing import Optional

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, require_roles
from app.core.database import get_database
from app.schemas.analytics import (
    DashboardOverviewResponse,
    ReviewerOverviewResponse,
    WeeklyInspectionActivityResponse,
)
from app.schemas.auth import UserPublic, UserRole
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Dashboard & Analytics"])


@router.get("/overview", response_model=DashboardOverviewResponse)
async def dashboard_overview(
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    brand: Optional[str] = Query(default=None),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> DashboardOverviewResponse:
    return await analytics_service.get_dashboard_overview(
        db, date_from=date_from, date_to=date_to, category=category, brand=brand, actor_user=current_user
    )


@router.get("/weekly-activity", response_model=WeeklyInspectionActivityResponse)
async def weekly_inspection_activity(
    weeks: int = Query(default=4, ge=4, le=8),
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> WeeklyInspectionActivityResponse:
    normalized_weeks = 8 if weeks >= 8 else 4
    return await analytics_service.get_weekly_inspection_activity(
        db, weeks=normalized_weeks, actor_user=current_user
    )


@router.get("/reviewer-overview", response_model=ReviewerOverviewResponse)
async def reviewer_overview(
    current_user: UserPublic = Depends(require_roles([UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ReviewerOverviewResponse:
    return await analytics_service.get_reviewer_overview(db, actor_user=current_user)
