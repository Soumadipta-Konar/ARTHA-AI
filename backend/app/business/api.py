
"""Mount only after integration approval. Identity always comes from existing auth."""
from fastapi import APIRouter, Depends, HTTPException
from app.api.routes.auth import current_account
from .service import Denied, Ledger, Quote

def router_for(ledger: Ledger, company: str):
    router=APIRouter(prefix="/api/business")
    def translate(call):
        try: return call()
        except Denied: raise HTTPException(404,"Business resource unavailable") from None
    @router.get("/retailers")
    def retailers(account=Depends(current_account)):
        return translate(lambda:ledger.list_retailers(str(account.id),company))
    @router.get("/retailers/{code}")
    def summary(code:str,account=Depends(current_account)):
        return translate(lambda:ledger.summary(str(account.id),company,code))
    @router.post("/preview")
    def preview(quote:Quote,account=Depends(current_account)):
        return translate(lambda:ledger.preview(str(account.id),company,quote))
    return router
