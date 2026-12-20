
"""Actual MCP discovery, invocation, parity and isolation smoke."""
import asyncio
import json
import sqlite3
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from app.business.service import Ledger,Quote

async def main():
    ledger=Ledger(sqlite3.connect(":memory:"))
    ledger.initialize();ledger.seed()
    params=StdioServerParameters(command=sys.executable,args=["-m","app.business.mcp_server"])
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as client:
            await client.initialize()
            tools=await client.list_tools()
            assert {t.name for t in tools.tools}=={"get_retailer_summary","preview_quote"}
            for code in ("repeat","new","overdue","unknown"):
                q=Quote(retailer=code,amount_paise=100000,quantity=2,basis="unit",days=30)
                r=await client.call_tool("preview_quote",{"quote":q.model_dump()})
                assert not r.isError
                data=json.loads(r.content[0].text)
                assert data==ledger.preview("demo-admin","company-a",q)
            summary=await client.call_tool("get_retailer_summary",{"retailer":"repeat"})
            assert json.loads(summary.content[0].text)==ledger.summary("demo-admin","company-a","repeat")
            denied=await client.call_tool("get_retailer_summary",{"retailer":"company-b/repeat"})
            assert "error" in json.loads(denied.content[0].text)
            injection=await client.call_tool("preview_quote",{"quote":q.model_dump()|{"company":"company-b"}})
            assert injection.isError
    ledger.db.close()
    print("MCP discovery, four-retailer parity, summary and scope denial passed.")
if __name__=="__main__": asyncio.run(main())
