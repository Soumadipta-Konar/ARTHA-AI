"""Multi-seed, multi-persona negotiation benchmark comparing seller strategies & RL coverage."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.adaptive_strategy import AdaptiveAgenticStrategy
from app.agents.memory import StrategicMemoryState, update_strategic_memory
from app.core.config import BASE_DIR, get_settings
from app.game_theory.strategy import GameTheoryStrategy
from app.negotiation.pricing import compute_counter_price
from app.negotiation.strategy import (
    FixedPriceStrategy,
    NegotiationAction,
    RuleBasedNegotiationStrategy,
    StrategicProposal,
)
from app.reinforcement_learning.actions import ACTION_TO_INDEX
from app.reinforcement_learning.environment import BUYER_PERSONAS, NegotiationEnv
from app.reinforcement_learning.rl_agent import RLNegotiationAgent


def _select_action_index_for_strategy(
    *,
    strategy_name: str,
    env: NegotiationEnv,
    obs,
    gt_strategy: GameTheoryStrategy,
    rule_strategy: RuleBasedNegotiationStrategy,
    fixed_strategy: FixedPriceStrategy,
    rl_agent: RLNegotiationAgent,
    agentic_strategy: Optional[AdaptiveAgenticStrategy] = None,
    memory: Optional[StrategicMemoryState] = None,
    rl_tracker: Optional[Dict[str, int]] = None,
) -> tuple[int, StrategicProposal, Optional[StrategicMemoryState]]:
    valid = env.valid_actions()
    target_price = max(obs.min_acceptable_price, obs.initial_asking_price * 0.92)

    if strategy_name == "fixed_price":
        prop = fixed_strategy.propose(
            current_seller_price=obs.current_seller_price,
            buyer_offer=obs.buyer_offer,
            min_acceptable_price=obs.min_acceptable_price,
            target_price=target_price,
            current_round=obs.current_round,
            max_rounds=obs.max_rounds,
        )
    elif strategy_name == "rule_based":
        prop = rule_strategy.propose(
            current_seller_price=obs.current_seller_price,
            buyer_offer=obs.buyer_offer,
            min_acceptable_price=obs.min_acceptable_price,
            target_price=target_price,
            current_round=obs.current_round,
            max_rounds=obs.max_rounds,
        )
    elif strategy_name == "game_theory":
        gt_dec = gt_strategy.evaluate(
            initial_asking_price=obs.initial_asking_price,
            current_seller_price=obs.current_seller_price,
            min_acceptable_price=obs.min_acceptable_price,
            target_price=target_price,
            max_concession_per_turn=env.max_concession_per_turn,
            buyer_offer=obs.buyer_offer,
            est_buyer_wtp=obs.est_buyer_wtp,
            buyer_desperation=obs.est_buyer_desperation,
            demand_index=obs.market_demand_index,
            competition_index=0.45,
            inventory_qty=obs.inventory_qty,
            current_round=obs.current_round,
            max_rounds=obs.max_rounds,
        )
        prop = gt_dec.proposal
    elif strategy_name == "rl":
        prop = rl_agent.propose(obs)
        if rl_tracker is not None:
            rl_tracker["queries"] += 1
            if prop.metadata.get("rl_used"):
                rl_tracker["hits"] += 1
    elif strategy_name == "hybrid":
        gt_dec = gt_strategy.evaluate(
            initial_asking_price=obs.initial_asking_price,
            current_seller_price=obs.current_seller_price,
            min_acceptable_price=obs.min_acceptable_price,
            target_price=target_price,
            max_concession_per_turn=env.max_concession_per_turn,
            buyer_offer=obs.buyer_offer,
            est_buyer_wtp=obs.est_buyer_wtp,
            buyer_desperation=obs.est_buyer_desperation,
            demand_index=obs.market_demand_index,
            competition_index=0.45,
            inventory_qty=obs.inventory_qty,
            current_round=obs.current_round,
            max_rounds=obs.max_rounds,
        )
        rl_prop = rl_agent.propose(obs)
        if rl_tracker is not None:
            rl_tracker["queries"] += 1
            if rl_prop.metadata.get("rl_used"):
                rl_tracker["hits"] += 1

        if obs.buyer_offer is not None and obs.buyer_offer < obs.min_acceptable_price * 0.65:
            prop = StrategicProposal(action=NegotiationAction.REJECT, proposed_price=obs.current_seller_price)
        elif (
            obs.buyer_offer is not None
            and obs.buyer_offer >= obs.min_acceptable_price
            and gt_dec.proposal.action == NegotiationAction.ACCEPT
        ):
            prop = StrategicProposal(action=NegotiationAction.ACCEPT, proposed_price=obs.buyer_offer)
        elif rl_prop.metadata.get("rl_used"):
            prop = rl_prop
        else:
            prop = gt_dec.proposal
    elif strategy_name == "agentic":
        assert agentic_strategy is not None
        mem = memory or StrategicMemoryState()
        gt_dec = gt_strategy.evaluate(
            initial_asking_price=obs.initial_asking_price,
            current_seller_price=obs.current_seller_price,
            min_acceptable_price=obs.min_acceptable_price,
            target_price=target_price,
            max_concession_per_turn=env.max_concession_per_turn,
            buyer_offer=obs.buyer_offer,
            est_buyer_wtp=obs.est_buyer_wtp,
            buyer_desperation=obs.est_buyer_desperation,
            demand_index=obs.market_demand_index,
            competition_index=0.45,
            inventory_qty=obs.inventory_qty,
            current_round=obs.current_round,
            max_rounds=obs.max_rounds,
        )
        rl_prop = rl_agent.propose(obs)
        if rl_tracker is not None:
            rl_tracker["queries"] += 1
            if rl_prop.metadata.get("rl_used"):
                rl_tracker["hits"] += 1

        res = agentic_strategy.decide(
            initial_asking_price=obs.initial_asking_price,
            current_seller_price=obs.current_seller_price,
            min_acceptable_price=obs.min_acceptable_price,
            target_price=target_price,
            max_concession_per_turn=env.max_concession_per_turn,
            buyer_offer=obs.buyer_offer,
            est_buyer_wtp=obs.est_buyer_wtp,
            buyer_desperation=obs.est_buyer_desperation,
            concession_velocity=0.02,
            rejection_streak=env.consecutive_rejects,
            demand_index=obs.market_demand_index,
            competition_index=0.45,
            inventory_qty=obs.inventory_qty,
            current_round=obs.current_round,
            max_rounds=obs.max_rounds,
            gt_decision=gt_dec,
            rl_proposal=rl_prop,
            memory=mem,
        )
        prop = res.proposal
        seller_price = compute_counter_price(
            action=prop.action,
            current_seller_price=obs.current_seller_price,
            buyer_offer=obs.buyer_offer,
            min_acceptable_price=obs.min_acceptable_price,
            max_concession_per_turn=env.max_concession_per_turn,
            proposed_price=prop.proposed_price,
        )
        memory = update_strategic_memory(
            prev_memory=mem,
            round_number=obs.current_round,
            buyer_message="",
            buyer_offer=obs.buyer_offer,
            budget_cap_detected=None,
            est_wtp=obs.est_buyer_wtp,
            desperation=obs.est_buyer_desperation,
            wtp_confidence=0.5,
            uncertain_signals=[],
            seller_action=prop.action.value,
            seller_price=seller_price,
            session_status="ACCEPTED" if prop.action == NegotiationAction.ACCEPT else "ACTIVE",
            new_posture=res.posture,
            posture_reason=res.posture_reason,
            retrieved_doc_refs=[],
            opportunity_cost=res.opportunity_cost,
        )
    else:
        raise ValueError(f"Unknown strategy '{strategy_name}'")

    idx = ACTION_TO_INDEX[prop.action]
    if idx not in valid:
        if NegotiationAction.REJECT in [list(ACTION_TO_INDEX.keys())[v] for v in valid]:
            return ACTION_TO_INDEX[NegotiationAction.REJECT], prop, memory
        return valid[0], prop, memory
    return idx, prop, memory


def evaluate_strategy(
    *,
    strategy_name: str,
    seeds: Sequence[int],
    episodes_per_seed: int,
    rl_agent: RLNegotiationAgent,
) -> Dict[str, Any]:
    """Run controlled multi-seed, multi-persona episodes for a single seller strategy."""
    gt_strategy = GameTheoryStrategy(curve="adaptive_nash")
    rule_strategy = RuleBasedNegotiationStrategy()
    fixed_strategy = FixedPriceStrategy()
    agentic_strategy = AdaptiveAgenticStrategy()
    personas = list(BUYER_PERSONAS.keys())

    all_profits: List[float] = []
    all_selling_prices: List[float] = []
    all_successes: List[int] = []
    all_rounds: List[int] = []
    policy_violations = 0
    rl_tracker = {"queries": 0, "hits": 0}
    per_persona: Dict[str, Dict[str, List[float]]] = {
        p: {"profits": [], "successes": [], "rounds": []} for p in personas
    }

    for seed in seeds:
        env = NegotiationEnv(seed=seed, max_rounds=8)
        for ep in range(episodes_per_seed):
            persona = personas[ep % len(personas)]
            _, obs = env.reset(persona_name=persona)
            done = False
            last_info: Dict[str, Any] = {}
            mem = StrategicMemoryState()

            while not done:
                action_idx, _prop, mem = _select_action_index_for_strategy(
                    strategy_name=strategy_name,
                    env=env,
                    obs=obs,
                    gt_strategy=gt_strategy,
                    rule_strategy=rule_strategy,
                    fixed_strategy=fixed_strategy,
                    rl_agent=rl_agent,
                    agentic_strategy=agentic_strategy,
                    memory=mem,
                    rl_tracker=rl_tracker,
                )
                _, _, done, last_info = env.step(action_idx)
                obs = env._build_observation()

            accepted = bool(last_info.get("deal_accepted"))
            profit = float(last_info.get("profit", 0.0)) if accepted else 0.0
            if accepted and last_info.get("agreed_price", 0.0) < env.min_acceptable_price:
                policy_violations += 1
            rounds = int(last_info.get("rounds", 8))

            all_successes.append(1 if accepted else 0)
            all_profits.append(profit)
            all_rounds.append(rounds)
            if accepted and last_info.get("agreed_price") is not None:
                all_selling_prices.append(float(last_info["agreed_price"]))

            per_persona[persona]["profits"].append(profit)
            per_persona[persona]["successes"].append(1.0 if accepted else 0.0)
            per_persona[persona]["rounds"].append(float(rounds))

    persona_summary = {
        p: {
            "success_rate": round(float(np.mean(vals["successes"])), 4),
            "avg_profit": round(float(np.mean(vals["profits"])), 2),
            "avg_rounds": round(float(np.mean(vals["rounds"])), 2),
        }
        for p, vals in per_persona.items()
    }

    rl_coverage = (
        round(rl_tracker["hits"] / rl_tracker["queries"], 4)
        if rl_tracker["queries"] > 0
        else None
    )

    return {
        "strategy": strategy_name,
        "total_episodes": len(seeds) * episodes_per_seed,
        "avg_seller_profit": round(float(np.mean(all_profits)), 2),
        "transaction_success_rate": round(float(np.mean(all_successes)), 4),
        "avg_selling_price": round(
            float(np.mean(all_selling_prices)) if all_selling_prices else 0.0, 2
        ),
        "avg_rounds": round(float(np.mean(all_rounds)), 2),
        "policy_violations": policy_violations,
        "rl_inference_coverage": rl_coverage,
        "per_persona": persona_summary,
    }


def run_comparative_evaluation(
    *,
    seeds: Sequence[int] = (101, 202, 303, 404, 505),
    episodes_per_seed: int = 80,
    policy_path: Path | None = None,
    strategies: Sequence[str] = ("fixed_price", "rule_based", "game_theory", "rl"),
) -> Dict[str, Any]:
    """Evaluate selected seller strategies across identical seeds and buyer personas."""
    settings = get_settings()
    resolved_policy = policy_path or Path(settings.RL_POLICY_PATH)
    rl_agent = RLNegotiationAgent(policy_path=resolved_policy)

    results = [
        evaluate_strategy(
            strategy_name=name,
            seeds=seeds,
            episodes_per_seed=episodes_per_seed,
            rl_agent=rl_agent,
        )
        for name in strategies
    ]
    return {
        "seeds": list(seeds),
        "episodes_per_seed": episodes_per_seed,
        "rl_policy_trained": rl_agent.is_trained,
        "strategies": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate all ARTHA AI seller strategies.")
    parser.add_argument("--episodes-per-seed", type=int, default=80)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()

    all_strategies = ("fixed_price", "rule_based", "game_theory", "rl", "hybrid", "agentic")
    report = run_comparative_evaluation(
        episodes_per_seed=args.episodes_per_seed,
        strategies=all_strategies,
    )
    print(f"Seeds: {report['seeds']} | Episodes/seed: {report['episodes_per_seed']} | RL Trained: {report['rl_policy_trained']}")
    print("-" * 96)
    print(f"{'Strategy':<15} | {'Success Rate':>12} | {'Avg Profit ($)':>14} | {'Avg Price ($)':>13} | {'Avg Rounds':>10} | {'RL Cov':>8}")
    print("-" * 96)
    for row in report["strategies"]:
        cov_str = f"{row['rl_inference_coverage'] * 100:>6.1f}%" if row["rl_inference_coverage"] is not None else "     n/a"
        print(
            f"{row['strategy']:<15} | "
            f"{row['transaction_success_rate'] * 100:>11.2f}% | "
            f"{row['avg_seller_profit']:>14.2f} | "
            f"{row['avg_selling_price']:>13.2f} | "
            f"{row['avg_rounds']:>10.2f} | "
            f"{cov_str:>8}"
        )

    if args.save:
        out_path = BASE_DIR / "backend" / "data" / "models" / "evaluation_report.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print(f"\nSaved evaluation report to {out_path}")


if __name__ == "__main__":
    main()
