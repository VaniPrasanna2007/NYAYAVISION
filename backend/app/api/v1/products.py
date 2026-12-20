from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, require_roles
from app.core.database import get_database
from app.schemas.auth import UserPublic, UserRole
from app.schemas.product import PaginatedProductsResponse, ProductCreate, ProductResponse, ProductUpdate
from app.services import product_service

router = APIRouter(prefix="/products", tags=["Product Repository"])


@router.get("", response_model=PaginatedProductsResponse)
async def list_products(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    include_test: bool = Query(default=False),
    _: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> PaginatedProductsResponse:
    return await product_service.list_products(db, search=search, category=category, page=page, page_size=page_size, include_test=include_test)


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ProductResponse:
    return await product_service.create_product(db, payload, actor_email=current_user.email)


@router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: str,
    _: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ProductResponse:
    return await product_service.get_product(db, product_id)


@router.patch("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: str,
    payload: ProductUpdate,
    current_user: UserPublic = Depends(require_roles([UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ProductResponse:
    return await product_service.update_product(db, product_id, payload, actor_email=current_user.email)
