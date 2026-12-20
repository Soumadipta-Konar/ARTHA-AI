
"""Disposable local harness for the existing app and a separately seeded business ledger."""
import sqlite3
import os
from tempfile import TemporaryDirectory
from pathlib import Path
from scripts.offline import configure

def main():
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        configure(Path(tmp))
        from getpass import getpass
        from app.database.db import init_db, SessionLocal
        from app.api.routes.auth import Credentials, create_account
        from app.business.service import Ledger
        from app.business.api import router_for
        from app.main import create_app
        import uvicorn
        init_db()
        password=os.environ.pop("ARTHA_E2E_PASSWORD", None) or getpass("Disposable business-demo password (15-128 characters): ")
        with SessionLocal() as db:
            a=create_account(db,Credentials(username="business-demo",password=password))
            ident=str(a.id);db.commit()
        ledger=Ledger(sqlite3.connect(Path(tmp)/"business.sqlite",check_same_thread=False))
        ledger.initialize();ledger.seed(ident)
        ledger.db.execute("PRAGMA query_only=ON")
        app=create_app()
        app.include_router(router_for(ledger,"company-a"))
        try: uvicorn.run(app,host="127.0.0.1",port=8017)
        finally: ledger.db.close()
if __name__=="__main__": main()
