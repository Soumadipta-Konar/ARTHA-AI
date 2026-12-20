"""Idempotent database seeding service for catalog, inventory, and seller configs."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR
from app.core.logging import get_logger
from app.database.models import Inventory, Product, SellerConfiguration

logger = get_logger(__name__)

DEFAULT_PRODUCTS_JSON = BACKEND_DIR / "data" / "knowledge_base" / "products.json"

# Confidential seller and inventory parameters kept outside RAG knowledge files.
PRIVATE_CATALOG_PARAMS: Dict[str, Dict[str, Any]] = {
    "CYB-NEURO-X9": {
        "asking_multiplier": 1.15,
        "cost_ratio": 0.68,
        "min_margin_ratio": 0.84,
        "target_ratio": 1.05,
        "quantity_available": 25,
        "market_demand_index": 0.78,
        "competition_index": 0.40,
        "max_concession_per_turn": 0.22,
        "max_rounds": 8,
        "allow_bluffing": True,
    },
    "DECK-PHANTOM-V4": {
        "asking_multiplier": 1.18,
        "cost_ratio": 0.65,
        "min_margin_ratio": 0.82,
        "target_ratio": 1.06,
        "quantity_available": 15,
        "market_demand_index": 0.88,
        "competition_index": 0.30,
        "max_concession_per_turn": 0.20,
        "max_rounds": 8,
        "allow_bluffing": True,
    },
    "OPT-KITSUNE-77": {
        "asking_multiplier": 1.12,
        "cost_ratio": 0.70,
        "min_margin_ratio": 0.85,
        "target_ratio": 1.02,
        "quantity_available": 30,
        "market_demand_index": 0.62,
        "competition_index": 0.55,
        "max_concession_per_turn": 0.25,
        "max_rounds": 8,
        "allow_bluffing": True,
    },
    "STL-GHOST-M2": {
        "asking_multiplier": 1.14,
        "cost_ratio": 0.66,
        "min_margin_ratio": 0.83,
        "target_ratio": 1.03,
        "quantity_available": 40,
        "market_demand_index": 0.55,
        "competition_index": 0.65,
        "max_concession_per_turn": 0.28,
        "max_rounds": 8,
        "allow_bluffing": False,
    },
    "QNT-VAULT-512": {
        "asking_multiplier": 1.16,
        "cost_ratio": 0.67,
        "min_margin_ratio": 0.84,
        "target_ratio": 1.04,
        "quantity_available": 20,
        "market_demand_index": 0.80,
        "competition_index": 0.35,
        "max_concession_per_turn": 0.22,
        "max_rounds": 8,
        "allow_bluffing": True,
    },
    "BIO-ADREN-S3": {
        "asking_multiplier": 1.15,
        "cost_ratio": 0.69,
        "min_margin_ratio": 0.85,
        "target_ratio": 1.05,
        "quantity_available": 25,
        "market_demand_index": 0.72,
        "competition_index": 0.45,
        "max_concession_per_turn": 0.24,
        "max_rounds": 8,
        "allow_bluffing": True,
    },
}


def load_catalog_json(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Load public product definitions from JSON file."""
    target = path or DEFAULT_PRODUCTS_JSON
    with target.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise ValueError(f"Expected list of products in {target}")
    return data


def seed_database(db: Session, products_path: Optional[Path] = None) -> int:
    """Seed products, inventory, and seller configurations idempotently.

    Returns the number of newly created products.
    """
    catalog = load_catalog_json(products_path)
    created_count = 0

    for item in catalog:
        sku = str(item["product_id"])
        existing = db.scalar(select(Product).where(Product.sku == sku))
        if existing is not None:
            continue

        market_price = float(item["market_price"])
        priv = PRIVATE_CATALOG_PARAMS.get(
            sku,
            {
                "asking_multiplier": 1.15,
                "cost_ratio": 0.68,
                "min_margin_ratio": 0.85,
                "target_ratio": 1.04,
                "quantity_available": 5,
                "market_demand_index": 0.65,
                "competition_index": 0.50,
                "max_concession_per_turn": 0.25,
                "max_rounds": 8,
                "allow_bluffing": True,
            },
        )

        product = Product(
            sku=sku,
            name=str(item["name"]),
            category=str(item["category"]),
            specifications=dict(item.get("specifications", {})),
            base_market_price=round(market_price, 2),
            list_asking_price=round(market_price * priv["asking_multiplier"], 2),
            description=str(item["description"]),
            is_active=True,
        )
        db.add(product)
        db.flush()

        inventory = Inventory(
            product_id=product.id,
            quantity_available=int(priv["quantity_available"]),
            reserved_quantity=0,
            market_demand_index=float(priv["market_demand_index"]),
            competition_index=float(priv["competition_index"]),
        )
        seller_config = SellerConfiguration(
            product_id=product.id,
            cost_basis=round(market_price * priv["cost_ratio"], 2),
            min_acceptable_price=round(market_price * priv["min_margin_ratio"], 2),
            target_price=round(market_price * priv["target_ratio"], 2),
            max_concession_per_turn=float(priv["max_concession_per_turn"]),
            max_rounds=int(priv["max_rounds"]),
            allow_bluffing=bool(priv["allow_bluffing"]),
        )
        db.add(inventory)
        db.add(seller_config)
        created_count += 1

    db.commit()
    logger.info("Seeded %d new products into database", created_count)
    return created_count


def restock_catalog(db: Session, *, min_quantity: Optional[int] = None) -> Dict[str, int]:
    """Ensure every catalog product has at least its target (or `min_quantity`) stock."""
    updated: Dict[str, int] = {}
    products = list(db.scalars(select(Product)).all())
    for prod in products:
        if prod.inventory is None:
            continue
        default_qty = int(PRIVATE_CATALOG_PARAMS.get(prod.sku, {}).get("quantity_available", 20))
        target_qty = max(default_qty, int(min_quantity)) if min_quantity is not None else default_qty
        if int(prod.inventory.quantity_available) < target_qty:
            prod.inventory.quantity_available = target_qty
        updated[prod.sku] = int(prod.inventory.quantity_available)
    db.commit()
    logger.info("Restocked catalog inventory for %d products", len(updated))
    return updated
