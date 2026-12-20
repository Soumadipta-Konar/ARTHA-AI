
"""Local stdio demo only. Company and principal cannot be selected by tools."""
import sqlite3
from typing import Annotated
from pydantic import Field
from mcp.server.fastmcp import FastMCP
from .service import Ledger, Quote, Denied

def create_server():
    ledger=Ledger(sqlite3.connect(":memory:",check_same_thread=False))
    ledger.initialize();ledger.seed()
    ledger.db.execute("PRAGMA query_only=ON")
    server=FastMCP("ARTHA synthetic business",log_level="WARNING")
    def safe(fn):
        try:
            result=fn()
            # Hard bound on transport evidence, no SQL or raw record export.
            if "evidence" in result:
                result["evidence"]=result["evidence"][:50]
            return result
        except (Denied,ValueError,KeyError,sqlite3.Error):
            return {"error":"Business resource unavailable","synthetic":True}
    @server.tool()
    def get_retailer_summary(retailer:Annotated[str,Field(min_length=1,max_length=80)]) -> dict:
        """Read permitted synthetic retailer summary and invoice evidence."""
        return safe(lambda:ledger.summary("demo-admin","company-a",retailer))
    @server.tool()
    def preview_quote(quote:Quote) -> dict:
        """Preview synthetic commercial policy. Does not place an order or grant credit."""
        return safe(lambda:ledger.preview("demo-admin","company-a",quote))
    return server

if __name__=="__main__":
    create_server().run(transport="stdio")
