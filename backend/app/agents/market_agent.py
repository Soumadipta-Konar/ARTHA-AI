"""Market agent computing live inventory scarcity, demand, and competitive pressure."""

from dataclasses import dataclass, field
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.agents.schemas import VerifiedAlternativeProduct
from app.database.models import Inventory, Product


@dataclass(frozen=True)
class MarketContext:
    """Live market & inventory signals derived from structured database state."""

    inventory_qty: int
    stock_tier: str  # SCARCE | LIMITED | ABUNDANT
    demand_index: float
    competition_index: float
    scarcity_pressure: float
    spot_price_multiplier: float
    competitive_pressure_note: str
    verified_alternatives: List[VerifiedAlternativeProduct] = field(default_factory=list)


class MarketAgent:
    """Evaluates live Inventory and Product records for strategic pricing signals."""

    def get_market_context(
        self,
        *,
        product: Product,
        inventory: Inventory,
        db: Optional[Session] = None,
        include_alternatives: bool = False,
    ) -> MarketContext:
        qty = max(0, int(inventory.quantity_available))
        demand = max(0.0, min(1.0, float(inventory.market_demand_index)))
        competition = max(0.0, min(1.0, float(inventory.competition_index)))

        if qty <= 2:
            stock_tier = "SCARCE"
            scarcity = 0.85
        elif qty <= 5:
            stock_tier = "LIMITED"
            scarcity = 0.55
        else:
            stock_tier = "ABUNDANT"
            scarcity = 0.25

        scarcity_pressure = round(min(1.0, 0.55 * scarcity + 0.45 * demand - 0.15 * competition), 4)
        spot_multiplier = round(1.0 + 0.12 * (demand - competition) + 0.06 * (scarcity - 0.4), 4)

        if scarcity_pressure >= 0.65:
            note = "Supply is tight with active competing syndicate inquiries."
        elif competition >= 0.60:
            note = "Alternative street brokers are active, increasing price sensitivity."
        else:
            note = "Market conditions are balanced with steady off-grid demand."

        alternatives: List[VerifiedAlternativeProduct] = []
        if include_alternatives and db is not None:
            alternatives = self.get_verified_alternatives(db=db, product=product)

        return MarketContext(
            inventory_qty=qty,
            stock_tier=stock_tier,
            demand_index=round(demand, 4),
            competition_index=round(competition, 4),
            scarcity_pressure=max(0.0, scarcity_pressure),
            spot_price_multiplier=max(0.85, min(1.25, spot_multiplier)),
            competitive_pressure_note=note,
            verified_alternatives=alternatives,
        )

    @staticmethod
    def get_verified_alternatives(
        *,
        db: Session,
        product: Product,
        limit: int = 3,
    ) -> List[VerifiedAlternativeProduct]:
        """Return public catalog alternatives in same category or adjacent price band."""
        base_price = float(product.list_asking_price)
        candidates = list(
            db.scalars(
                select(Product)
                .options(joinedload(Product.inventory))
                .where(Product.is_active.is_(True), Product.id != product.id)
                .order_by(Product.list_asking_price.asc())
            ).all()
        )
        scored = []
        for cand in candidates:
            inv = cand.inventory
            qty = inv.quantity_available if inv is not None else 0
            stock_tier = "OUT_OF_STOCK" if qty <= 0 else ("LOW_STOCK" if qty <= 2 else "IN_STOCK")
            same_cat = 0 if cand.category == product.category else 1
            price_diff = abs(float(cand.list_asking_price) - base_price)
            scored.append((same_cat, price_diff, cand, stock_tier))

        scored.sort(key=lambda item: (item[0], item[1]))
        return [
            VerifiedAlternativeProduct(
                sku=cand.sku,
                name=cand.name,
                category=cand.category,
                list_asking_price=float(cand.list_asking_price),
                stock_tier=stock_tier,
            )
            for _, _, cand, stock_tier in scored[:limit]
        ]
