
"""Read-only commercial policy previews over an explicitly scoped synthetic ledger."""
from datetime import date
import json
import sqlite3
from threading import RLock
from functools import wraps
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from app.negotiation.decision_validator import DecisionValidator
from app.negotiation.strategy import StrategicProposal, NegotiationAction

AS_OF = date(2026, 12, 20)

class Quote(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    retailer: str = Field(min_length=1, max_length=80)
    product: str = "demo-widget"
    amount_paise: int = Field(gt=0, le=100_000_000)
    quantity: int = Field(gt=0, le=10000)
    basis: Literal["unit", "total", "ambiguous"]
    days: Literal[0, 30]

class Denied(Exception):
    pass

def serialized(fn):
    @wraps(fn)
    def call(self, *args, **kwargs):
        with self.lock:
            return fn(self, *args, **kwargs)
    return call

class Ledger:
    """Demo initialization is explicit. No connection to application or hosted databases."""
    def __init__(self, connection: sqlite3.Connection, policy_version: str = "v1"):
        self.policy_version = policy_version
        self.lock = RLock()
        self.db = connection
        self.db.row_factory = sqlite3.Row

    def initialize(self):
        self.db.executescript("""
        CREATE TABLE companies(id TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE memberships(company TEXT, account TEXT, role TEXT, retailer TEXT,
            PRIMARY KEY(company, account, retailer));
        CREATE TABLE retailers(company TEXT, code TEXT, name TEXT, state TEXT, updated TEXT, credit INTEGER,
            PRIMARY KEY(company, code));
        CREATE TABLE invoices(company TEXT, retailer TEXT, id TEXT, issued TEXT, due TEXT, amount INTEGER,
            PRIMARY KEY(company, id));
        CREATE TABLE payments(company TEXT, id TEXT, invoice TEXT, paid TEXT, amount INTEGER,
            PRIMARY KEY(company, id));
        CREATE TABLE policies(company TEXT, version TEXT, payload TEXT, PRIMARY KEY(company, version));
        """)

    def seed(self, account="demo-admin"):
        policy = dict(product="demo-widget", stock=50, ask=100000, floor=80000,
                      max_discount_bps=1000, minimum_settled=5, on_time_percent=90,
                      freshness_days=7, effective="2026-01-01")
        for company in ("company-a", "company-b"):
            self.db.execute("INSERT INTO companies VALUES (?,?)", (company, company))
            self.db.execute("INSERT INTO policies VALUES (?,?,?)", (company, "v1", json.dumps(policy)))
            self.db.execute("INSERT INTO memberships VALUES (?,?,?,?)", (company, account if company=="company-a" else "other-admin", "admin", "*"))
            for code, state in (("repeat","known"),("new","new"),("overdue","known"),("unknown","missing")):
                self.db.execute("INSERT INTO retailers VALUES (?,?,?,?,?,?)", (company, code, code.title(), state, AS_OF.isoformat(), 1000000))
            for i in range(12):
                ident = f"repeat-{i+1:02}"
                self.db.execute("INSERT INTO invoices VALUES (?,?,?,?,?,?)", (company, "repeat", ident, "2026-10-01", "2026-11-01", 100000))
                self.db.execute("INSERT INTO payments VALUES (?,?,?,?,?)", (company, ident, ident, "2026-10-30", 100000))
            self.db.execute("INSERT INTO invoices VALUES (?,?,?,?,?,?)", (company,"overdue","overdue-01","2026-11-01","2026-12-01",300000))
        self.db.commit()

    @serialized
    def scope(self, account, company, retailer=None, preview=False):
        rows = self.db.execute("SELECT role,retailer FROM memberships WHERE company=? AND account=?", (company,account)).fetchall()
        roles = {"admin","sales"} if preview else {"admin","sales","retailer"}
        if not any(r["role"] in roles and ((r["role"]=="admin" and r["retailer"]=="*") or r["retailer"]==retailer) for r in rows):
            raise Denied("Business resource unavailable")
        return rows

    @serialized
    def list_retailers(self, account, company):
        rows = self.db.execute("SELECT role,retailer FROM memberships WHERE company=? AND account=?", (company,account)).fetchall()
        if not rows: raise Denied("Business resource unavailable")
        result=[]
        for r in self.db.execute("SELECT code,name FROM retailers WHERE company=? ORDER BY code", (company,)):
            try: self.scope(account,company,r["code"])
            except Denied: continue
            result.append(dict(r))
        if not result: raise Denied("Business resource unavailable")
        return result

    @serialized
    def summary(self, account, company, code):
        roles=self.scope(account,company,code)
        r=self.db.execute("SELECT * FROM retailers WHERE company=? AND code=?", (company,code)).fetchone()
        if not r: raise Denied("Business resource unavailable")
        issues=[]
        if r["state"] not in ("known","new"): issues.append("RECORDS_MISSING")
        updated=date.fromisoformat(r["updated"])
        if updated>AS_OF or (AS_OF-updated).days>7: issues.append("RECORDS_STALE")
        invoices=self.db.execute("SELECT * FROM invoices WHERE company=? AND retailer=? AND issued<=? ORDER BY due,id", (company,code,AS_OF.isoformat())).fetchall()
        settled=on_time=balance=overdue=0
        evidence=[]
        for inv in invoices:
            pays=self.db.execute("SELECT * FROM payments WHERE company=? AND invoice=? AND paid<=? ORDER BY paid,id", (company,inv["id"],AS_OF.isoformat())).fetchall()
            total=sum(p["amount"] for p in pays)
            if inv["amount"]<=0 or inv["due"]<inv["issued"] or total>inv["amount"] or any(p["amount"]<=0 or p["paid"]<inv["issued"] for p in pays):
                issues.append("RECORDS_INCONSISTENT")
            remaining=max(0,inv["amount"]-total)
            full=remaining==0
            timely=full and sum(p["amount"] for p in pays if p["paid"]<=inv["due"])>=inv["amount"]
            settled+=int(full);on_time+=int(timely);balance+=remaining
            if inv["due"]<AS_OF.isoformat(): overdue+=remaining
            evidence.append(dict(invoice=inv["id"],issued=inv["issued"],due=inv["due"],amount_paise=inv["amount"],paid_paise=total,open_paise=remaining,on_time=timely,payments=[dict(id=p["id"],date=p["paid"],amount_paise=p["amount"]) for p in pays]))
        if (r["state"]=="new" and invoices) or (r["state"]=="known" and not invoices) or r["credit"]<0: issues.append("RECORDS_INCONSISTENT")
        result=dict(retailer=code,as_of=AS_OF.isoformat(),synthetic=True,state=r["state"],settled=settled,on_time=on_time,open_paise=balance,overdue_paise=overdue,available_credit_paise=max(0,r["credit"]-balance),issues=sorted(set(issues)),evidence=evidence)
        if not any(x["role"]=="admin" or (x["role"]=="sales" and x["retailer"]==code) for x in roles):
            result.pop("evidence");result.pop("available_credit_paise")
        return result

    @serialized
    def preview(self, account, company, quote: Quote):
        self.scope(account,company,quote.retailer,preview=True)
        s=self.summary(account,company,quote.retailer)
        row=self.db.execute("SELECT version,payload FROM policies WHERE company=? AND version=?",(company,self.policy_version)).fetchone()
        if not row: return dict(status="review",reasons=["POLICY_MISSING"],synthetic=True)
        p=json.loads(row["payload"])
        total=quote.amount_paise*quote.quantity if quote.basis=="unit" else quote.amount_paise
        reasons=list(s["issues"])
        checks={}
        if quote.basis=="ambiguous": reasons.append("CONFIRM_PRICE_BASIS")
        if quote.basis=="total" and total%quote.quantity: reasons.append("CONFIRM_UNIT_ROUNDING")
        unit=total//quote.quantity
        checks["product"]=quote.product==p["product"]
        checks["stock"]=quote.quantity<=p["stock"]
        checks["floor"]=unit>=p["floor"]
        checks["concession"]=unit*10000>=p["ask"]*(10000-p["max_discount_bps"])
        checks["ceiling"]=unit<=p["ask"]
        decision=DecisionValidator().validate(
            proposal=StrategicProposal(action=NegotiationAction.ACCEPT, rationale="Synthetic commercial preview"),
            current_seller_price=p["ask"]/100, buyer_offer=unit/100,
            min_acceptable_price=p["floor"]/100, max_concession_per_turn=p["max_discount_bps"]/10000,
            current_round=1, max_rounds=8)
        checks["financial_validator"]=decision.action==NegotiationAction.ACCEPT
        for key,ok in checks.items():
            if not ok: reasons.append(key.upper()+"_FAILED")
        terms=[]
        if quote.days:
            if s["settled"]<p["minimum_settled"]: terms.append("INSUFFICIENT_HISTORY")
            if not s["settled"] or s["on_time"]*100<s["settled"]*p["on_time_percent"]: terms.append("ON_TIME_THRESHOLD")
            if s["overdue_paise"]: terms.append("OVERDUE_BALANCE")
            if total>s["available_credit_paise"]: terms.append("INSUFFICIENT_CREDIT")
        checks["payment_terms"]=not terms and not s["issues"]
        reasons.extend(terms)
        review=bool(s["issues"]) or quote.basis=="ambiguous" or (quote.basis=="total" and total%quote.quantity!=0)
        status="review" if review else ("blocked" if not all(checks[k] for k in checks if k!="payment_terms") else ("prepayment" if terms else "eligible"))
        return dict(status=status,synthetic=True,as_of=AS_OF.isoformat(),policy_version=row["version"],retailer=quote.retailer,quantity=quote.quantity,unit_paise=unit,total_paise=total,days=quote.days,checks=checks,reasons=reasons,alternative_days=0 if status=="prepayment" else None,existing_overdue_paise=s["overdue_paise"],evidence=s["evidence"],notice="Simulation only. No order, credit or stock reservation.")
