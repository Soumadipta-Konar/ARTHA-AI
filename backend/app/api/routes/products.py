"""Buyer-safe product catalog API routes."""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.schemas.product import ProductPublicResponse
from app.database.db import get_db
from app.database.models import Product

router = APIRouter(prefix="/products", tags=["Products"])


def _to_public_product(product: Product) -> ProductPublicResponse:
    inv = product.inventory
    qty = inv.quantity_available if inv is not None else 0
    if qty <= 0:
        stock_tier = "OUT_OF_STOCK"
    elif qty <= 2:
        stock_tier = "LOW_STOCK"
    else:
        stock_tier = "IN_STOCK"

    return ProductPublicResponse(
        id=product.id,
        sku=product.sku,
        name=product.name,
        category=product.category,
        specifications=dict(product.specifications),
        base_market_price=float(product.base_market_price),
        list_asking_price=float(product.list_asking_price),
        description=product.description,
        stock_tier=stock_tier,
        demand_index=round(float(inv.market_demand_index), 3) if inv is not None else 0.5,
        competition_index=round(float(inv.competition_index), 3) if inv is not None else 0.5,
    )


@router.get("", response_model=List[ProductPublicResponse])
def list_products(db: Session = Depends(get_db)) -> List[ProductPublicResponse]:
    """Return active marketplace products without exposing confidential seller thresholds."""
    products = db.scalars(
        select(Product)
        .options(joinedload(Product.inventory))
        .where(Product.is_active.is_(True))
        .order_by(Product.sku.asc())
    ).all()
    return [_to_public_product(p) for p in products]


@router.get("/{product_id}", response_model=ProductPublicResponse)
def get_product(product_id: UUID, db: Session = Depends(get_db)) -> ProductPublicResponse:
    """Return public details for a single active marketplace product."""
    product = db.scalar(
        select(Product)
        .options(joinedload(Product.inventory))
        .where(Product.id == product_id, Product.is_active.is_(True))
    )
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product {product_id} not found.",
        )
    return _to_public_product(product)
