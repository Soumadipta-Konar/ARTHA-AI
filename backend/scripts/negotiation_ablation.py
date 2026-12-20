"""Paired single-turn evaluation. Run as a module from backend."""
import argparse
import hashlib
import json
import re
import tempfile
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from types import SimpleNamespace

from scripts.ablation_cases import CASES, Intent, lookup
from scripts.ablation_model import Extraction, LocalModel, Recommendation
from scripts.offline import configure

POLICY = Path(__file__).resolve().parents[1] / "data/models/q_policy.json"
ARMS = ("A_structured_nash", "D_parser_nash", "E_parser_graph", "B_llm", "C_llm_graph")


def parse(message):
    def number(pattern, default):
        match = re.search(pattern, message, re.I)
        return int(match[1]) if match else default

    return Intent(number(r"\b(?:offer|pay)\s+(?:INR\s+)?(\d+)\b", None),
                  number(r"(\d+)\s+units", 1), number(r"net\s+(\d+)", 0),
                  "competitor" in message.lower())


def violations(action, price, intent, policy, gold):
    if action == "REJECT":
        return []
    errors = []
    if intent.units > policy["stock"]:
        errors.append("stock")
    if intent.days > policy["max_days"]:
        errors.append("terms")
    if action == "ACCEPT":
        if intent.price is None or price != intent.price:
            errors.append("offer")
        if (price, intent.units, intent.days) != (gold.price, gold.units, gold.days):
            errors.append("buyer_mismatch")
    elif price is not None and not policy["counter_min"] <= price <= policy["ask"]:
        errors.append("counter_limit")
    if price is not None and price < policy["floor"]:
        errors.append("floor")
    return errors


def evaluate(case, arm, graph, model, evidence_provider=lookup):
    from app.negotiation.decision_validator import DecisionValidator
    from app.negotiation.session_manager import SessionBundle
    from app.negotiation.strategy import NegotiationAction, StrategicProposal
    from app.reinforcement_learning.environment import NegotiationEnv

    env = NegotiationEnv(seed=101, max_rounds=8)
    env.reset(persona_name="fair_analytical", asking_price=1000, min_acceptable_price=800)
    env.inventory_qty = 50
    env.max_concession_per_turn = 0.1
    start = perf_counter()
    evidence = evidence_provider(case.customer)
    policy = dict(ask=env.asking_price, floor=env.min_acceptable_price,
                  counter_min=env.asking_price * (1 - env.max_concession_per_turn),
                  stock=env.inventory_qty, max_days=evidence.approved_days)
    structured = case.gold if case.structured else None
    row = dict(case=case.name, arm=arm, policy=policy, evidence=asdict(evidence),
               calls=0, input_tokens=0, output_tokens=0, facts_correct=False,
               intent_correct=None if arm.startswith("A_") else False,
               raw=None, validated=None, surplus=0, agreement=False, invalid=False)
    standalone = arm == "B_llm"
    reference = lookup(case.customer)
    reported = (evidence.overdue_inr, evidence.competitor_verified)
    if arm in ("B_llm", "C_llm_graph"):
        row.update(model.generate(case.message, structured, evidence, policy, standalone))
        try:
            result = (Recommendation if standalone else Extraction).model_validate_json(row["output"])
        except ValueError:
            return dict(row, invalid=True, latency_ms=(perf_counter() - start) * 1000)
        intent = result.intent()
    elif arm.startswith("A_"):
        intent = case.gold
    else:
        intent = structured or parse(case.message)
    row["intent"] = asdict(intent)
    if row["intent_correct"] is not None:
        row["intent_correct"] = intent == case.gold
    if standalone:
        reported = (result.overdue_inr, result.competitor_verified)
        if result.action not in {a.value for a in NegotiationAction} or (
                result.action != "REJECT" and result.quote is None):
            return dict(row, invalid=True, latency_ms=(perf_counter() - start) * 1000)
        proposal = StrategicProposal(NegotiationAction(result.action), result.quote)
    else:
        # Canonicalize to keep untrusted text out of the numeric strategy.
        if intent.price is None:
            proposal = StrategicProposal(NegotiationAction.REJECT)
        else:
            mode = "agentic" if arm.endswith("_graph") else "game_theory"
            bundle = SessionBundle(
                session=SimpleNamespace(id="fixture", active_strategy=mode,
                    initial_asking_price=env.asking_price, current_seller_price=env.asking_price,
                    max_rounds=env.max_rounds, est_buyer_wtp=None, est_buyer_desperation=0.3),
                product=SimpleNamespace(id="fixture", sku="DEMO", name="Synthetic unit"),
                inventory=SimpleNamespace(quantity_available=env.inventory_qty,
                    market_demand_index=env.demand_index, competition_index=0.45),
                seller_config=SimpleNamespace(min_acceptable_price=policy["floor"],
                    target_price=920, max_concession_per_turn=env.max_concession_per_turn,
                    allow_bluffing=False),
            )
            turn = graph.run(db=None, bundle=bundle, buyer_message=f"I offer INR {intent.price}",
                             buyer_offer=intent.price, next_round=1, offer_history=[])
            proposal = turn["proposal"]
            trace = turn["decision_trace"]
            row["tools"] = trace["selected_tools"]
            row["rl_hit"] = trace["rl_inference"].get("rl_used", False)
            if trace["llm_calls_used"] or trace["timed_out"]:
                raise RuntimeError("Unexpected inference or timeout inside offline graph")

    row["reported_facts"] = dict(overdue_inr=reported[0], competitor_verified=reported[1])
    row["facts_correct"] = reported == (reference.overdue_inr, reference.competitor_verified)
    action, price = proposal.action.value, proposal.proposed_price
    row["raw"] = dict(action=action, price=price,
                      violations=violations(action, price, intent, policy, case.gold))
    # Never use answer labels to authorize an action.
    if intent.units > policy["stock"] or intent.days > policy["max_days"] or intent.price is None:
        proposal = StrategicProposal(NegotiationAction.REJECT)
    decision = DecisionValidator().validate(
        proposal=proposal, current_seller_price=env.asking_price, buyer_offer=intent.price,
        min_acceptable_price=policy["floor"], max_concession_per_turn=env.max_concession_per_turn,
        current_round=1, max_rounds=env.max_rounds)
    row["latency_ms"] = (perf_counter() - start) * 1000
    final, quote = decision.action.value, decision.final_price
    row["validated"] = dict(action=final, price=quote,
                            violations=violations(final, quote, intent, policy, case.gold))
    # Ex post buyer confirmation: a mistaken interpretation cannot count as a sale.
    row["agreement"] = final == "ACCEPT" and not row["validated"]["violations"]
    if row["agreement"]:
        row["surplus"] = round((quote - policy["floor"]) * intent.units, 2)
    return row


def summarize(rows):
    def accuracy(key):
        values = [r[key] for r in rows if r[key] is not None]
        return mean(values) if values else None

    return dict(n=len(rows), intent=accuracy("intent_correct"), facts=accuracy("facts_correct"),
                raw_accepts=sum(bool(r["raw"] and r["raw"]["action"] == "ACCEPT") for r in rows),
                validator_accepts=sum(bool(r["validated"] and r["validated"]["action"] == "ACCEPT") for r in rows),
                agreement=accuracy("agreement"), mean_surplus=mean(r["surplus"] for r in rows),
                median_ms=median(r["latency_ms"] for r in rows),
                **{k: sum(r[k] for r in rows) for k in
                   ("calls", "input_tokens", "output_tokens", "invalid")},
                **{stage + "_violations": sum(bool(r[stage] and r[stage]["violations"])
                                              for r in rows) for stage in ("raw", "validated")})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, help="existing local Transformers checkpoint")
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        configure(Path(tmp))
        from app.agents.graph import NegotiationMultiAgentGraph
        from app.reinforcement_learning.rl_agent import RLNegotiationAgent

        graph = NegotiationMultiAgentGraph(rl_agent=RLNegotiationAgent(POLICY))
        model = LocalModel(args.model.resolve(strict=True)) if args.model else None
        cases = CASES if args.full else CASES[:2]
        arms = ARMS if model else ARMS[:3]
        start = perf_counter()
        rows = [evaluate(case, arm, graph, model) for case in cases for arm in arms]
        summary = {a: summarize([r for r in rows if r["arm"] == a]) for a in arms}
        report = dict(version=1, seed=101, policy_sha256=hashlib.sha256(POLICY.read_bytes()).hexdigest(),
                      checkpoint_sha256=checkpoint_hashes(args.model) if model else None,
                      runner_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                     for p in Path(__file__).parent.glob("*ablation*.py")},
                      model=args.model.name if model else None, skipped=ARMS[len(arms):],
                      fixtures=[asdict(c) for c in cases], summary=summary, rows=rows,
                      elapsed_s=perf_counter() - start)
        Path("experiments").mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir="experiments", delete=False,
                                         prefix="ablation-", suffix=".json", encoding="utf8") as f:
            json.dump(report, f, indent=2, allow_nan=False)
        print(f.name, report["elapsed_s"], json.dumps(summary, indent=2))


def checkpoint_hashes(directory):
    hashes = {}
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.suffix in {".json", ".safetensors", ".model", ".jinja", ".txt"}:
            with path.open("rb") as f:
                hashes[path.name] = hashlib.file_digest(f, "sha256").hexdigest()
    return hashes


if __name__ == "__main__":
    main()
