
import sqlite3
import pytest
from pydantic import ValidationError
from app.business.service import Ledger, Quote, Denied

@pytest.fixture
def ledger():
    c=sqlite3.connect(":memory:",check_same_thread=False)
    l=Ledger(c);l.initialize();l.seed()
    yield l
    c.close()

def q(retailer="repeat",**kw):
    return Quote(**(dict(retailer=retailer,amount_paise=100000,quantity=2,basis="unit",days=30)|kw))

@pytest.mark.parametrize("code,status",[("repeat","eligible"),("new","prepayment"),("overdue","prepayment"),("unknown","review")])
def test_demo(ledger,code,status):
    before=list(ledger.db.iterdump())
    r=ledger.preview("demo-admin","company-a",q(code))
    assert r["status"]==status and r["total_paise"]==200000
    today=ledger.preview("demo-admin","company-a",q(code,days=0))
    assert today["status"]==("review" if code=="unknown" else "eligible")
    if code=="overdue": assert today["existing_overdue_paise"]==300000
    assert list(ledger.db.iterdump())==before

@pytest.mark.parametrize("account,company,code",[("demo-admin","company-b","repeat"),("developer","company-a","repeat"),("nobody","company-a","new"),("demo-admin","company-a","company-b/repeat")])
def test_denial(ledger,account,company,code):
    with pytest.raises(Denied): ledger.summary(account,company,code)
    with pytest.raises(Denied): ledger.preview(account,company,q(code))

def test_assignment_and_retailer_redaction(ledger):
    ledger.db.executemany("INSERT INTO memberships VALUES (?,?,?,?)",[("company-a","rep","sales","repeat"),("company-a","ret","retailer","new")])
    assert ledger.list_retailers("rep","company-a")==[dict(code="repeat",name="Repeat")]
    with pytest.raises(Denied): ledger.summary("rep","company-a","overdue")
    assert "evidence" not in ledger.summary("ret","company-a","new")
    with pytest.raises(Denied): ledger.preview("ret","company-a",q("new"))

@pytest.mark.parametrize("kw,reason",[
 (dict(amount_paise=70000),"FLOOR_FAILED"),(dict(amount_paise=85000),"CONCESSION_FAILED"),
 (dict(quantity=51),"STOCK_FAILED"),(dict(product="foreign"),"PRODUCT_FAILED"),
 (dict(basis="ambiguous"),"CONFIRM_PRICE_BASIS")])
def test_guards(ledger,kw,reason):
    assert reason in ledger.preview("demo-admin","company-a",q(**kw))["reasons"]

def test_total(ledger):
    r=ledger.preview("demo-admin","company-a",q(amount_paise=1800000,quantity=20,basis="total",days=0))
    assert r["unit_paise"]==90000 and r["total_paise"]==1800000 and r["status"]=="eligible"

def test_credit(ledger):
    ledger.db.execute("UPDATE retailers SET credit=100000 WHERE company='company-a' AND code='repeat'")
    assert "INSUFFICIENT_CREDIT" in ledger.preview("demo-admin","company-a",q())["reasons"]

def test_partial_due_today_duplicate_and_future(ledger):
    ledger.db.execute("INSERT INTO invoices VALUES ('company-a','repeat','partial','2026-12-01','2026-12-20',100000)")
    ledger.db.execute("INSERT INTO payments VALUES ('company-a','p','partial','2026-12-10',30000)")
    ledger.db.execute("INSERT INTO payments VALUES ('company-a','future','partial','2026-12-21',70000)")
    s=ledger.summary("demo-admin","company-a","repeat")
    assert s["open_paise"]==70000 and s["overdue_paise"]==0 and s["on_time"]==s["settled"]==12
    with pytest.raises(sqlite3.IntegrityError):
        ledger.db.execute("INSERT INTO payments VALUES ('company-a','p','partial','2026-12-10',30000)")

def test_stale_inconsistent(ledger):
    ledger.db.execute("UPDATE retailers SET updated='2026-01-01' WHERE company='company-a'")
    assert ledger.preview("demo-admin","company-a",q(days=0))["status"]=="review"
    ledger.db.execute("UPDATE payments SET amount=200000 WHERE company='company-b'")
    assert ledger.summary("other-admin","company-b","repeat")["issues"]==["RECORDS_INCONSISTENT"]

@pytest.mark.parametrize("kw",[dict(quantity=0),dict(amount_paise=True),dict(days=60),dict(company="company-b"),dict(amount_paise=1.2)])
def test_validation(kw):
    with pytest.raises(ValidationError):q(**kw)


def test_api_boundary(ledger,db_session):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.business.api import router_for
    from app.api.routes.auth import current_account
    from types import SimpleNamespace
    app=FastAPI()
    app.include_router(router_for(ledger,"company-a"))
    with TestClient(app) as c:
        assert c.get("/api/business/retailers").status_code==401
        app.dependency_overrides[current_account]=lambda:SimpleNamespace(id="developer")
        assert c.get("/api/business/retailers").status_code==404
        app.dependency_overrides[current_account]=lambda:SimpleNamespace(id="demo-admin")
        assert c.get("/api/business/retailers").status_code==200
        assert c.post("/api/business/preview",json=q().model_dump()).json()["status"]=="eligible"
        assert c.post("/api/business/preview",json=q().model_dump()|{"company":"company-b"}).status_code==422


def test_late_settlement_and_exposure(ledger):
    ledger.db.execute("UPDATE payments SET paid='2026-11-03' WHERE company='company-a' AND id IN ('repeat-01','repeat-02')")
    s=ledger.summary("demo-admin","company-a","repeat")
    assert s["on_time"]==10 and s["settled"]==12 and s["overdue_paise"]==0
    assert "ON_TIME_THRESHOLD" in ledger.preview("demo-admin","company-a",q())["reasons"]

def test_nondivisible_total(ledger):
    r=ledger.preview("demo-admin","company-a",q(amount_paise=100001,quantity=3,basis="total"))
    assert r["status"]=="review" and "CONFIRM_UNIT_ROUNDING" in r["reasons"]

def test_concurrent_read_only(ledger):
    from concurrent.futures import ThreadPoolExecutor
    before=list(ledger.db.iterdump())
    with ThreadPoolExecutor(6) as pool:
        results=list(pool.map(lambda _:ledger.preview("demo-admin","company-a",q()),range(36)))
    assert all(r["status"]=="eligible" for r in results)
    assert before==list(ledger.db.iterdump())


def test_policy_is_bound_and_missing_denies(ledger):
    ledger.policy_version="missing"
    assert ledger.preview("demo-admin","company-a",q())["status"]=="review"

def test_insufficient_history_and_overdue_exposure(ledger):
    ledger.db.execute("DELETE FROM payments WHERE company='company-a' AND invoice IN (SELECT id FROM invoices WHERE company='company-a' AND retailer='repeat') AND id NOT IN ('repeat-01','repeat-02','repeat-03','repeat-04')")
    r=ledger.preview("demo-admin","company-a",q())
    assert "INSUFFICIENT_HISTORY" in r["reasons"] and "OVERDUE_BALANCE" in r["reasons"]
