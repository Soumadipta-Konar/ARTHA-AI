"""Unit tests for Game Theory utility, payoff, equilibrium, and bargaining models."""

from app.game_theory.bargaining import SequentialBargainingModel
from app.game_theory.equilibrium import compute_bargaining_power, solve_nash_bargaining
from app.game_theory.payoff import (
    evaluate_payoff_candidates,
    expected_seller_payoff,
    transaction_failure_probability,
)
from app.game_theory.strategy import GameTheoryStrategy, compare_bargaining_strategies
from app.game_theory.utility import (
    buyer_utility,
    compute_zopa,
    joint_welfare,
    seller_utility,
)
from app.negotiation.strategy import NegotiationAction


def test_utility_and_zopa_bounds() -> None:
    """Verify seller/buyer utility bounds, ZOPA existence, and time discounting."""
    zopa = compute_zopa(min_acceptable_price=800.0, est_buyer_wtp=1100.0)
    assert zopa.exists is True
    assert zopa.surplus_width == 300.0

    no_zopa = compute_zopa(min_acceptable_price=1000.0, est_buyer_wtp=900.0)
    assert no_zopa.exists is False

    assert seller_utility(750.0, 800.0, 1200.0) == 0.0
    assert buyer_utility(1150.0, 1100.0, 700.0) == 0.0

    u_r1 = seller_utility(1000.0, 800.0, 1200.0, round_number=1)
    u_r4 = seller_utility(1000.0, 800.0, 1200.0, round_number=4)
    assert u_r1 == 0.5
    assert u_r4 < u_r1

    u_s, u_b, welfare = joint_welfare(950.0, 800.0, 1200.0, 1100.0, 700.0, round_number=1)
    assert u_s > 0 and u_b > 0
    assert abs(welfare - (u_s + u_b)) < 1e-5


def test_failure_probability_and_expected_payoff() -> None:
    """Verify failure probability rises above WTP and expected payoff ranks candidates."""
    p_low = transaction_failure_probability(
        proposed_price=950.0,
        est_buyer_wtp=1100.0,
        current_buyer_offer=900.0,
        round_number=2,
        max_rounds=8,
        competition_index=0.3,
        buyer_desperation=0.7,
    )
    p_high = transaction_failure_probability(
        proposed_price=1350.0,
        est_buyer_wtp=1100.0,
        current_buyer_offer=900.0,
        round_number=2,
        max_rounds=8,
        competition_index=0.3,
        buyer_desperation=0.7,
    )
    assert 0.01 <= p_low < p_high <= 0.99

    payoff_ok = expected_seller_payoff(
        proposed_price=1000.0,
        min_acceptable_price=800.0,
        failure_probability=0.2,
        walkaway_cost=25.0,
    )
    assert payoff_ok == 155.0

    evals = evaluate_payoff_candidates(
        candidate_prices=[850.0, 950.0, 1050.0, 1400.0],
        min_acceptable_price=800.0,
        est_buyer_wtp=1050.0,
        current_buyer_offer=880.0,
        round_number=3,
        max_rounds=8,
    )
    assert len(evals) == 4
    assert evals[0].expected_payoff >= evals[-1].expected_payoff


def test_nash_bargaining_power_and_empty_zopa() -> None:
    """Verify Nash price increases with seller bargaining power and handles empty ZOPA."""
    beta_low = compute_bargaining_power(
        demand_index=0.2, competition_index=0.8, inventory_qty=10, buyer_desperation=0.1
    )
    beta_high = compute_bargaining_power(
        demand_index=0.9, competition_index=0.2, inventory_qty=1, buyer_desperation=0.9
    )
    assert beta_high > beta_low

    sol_low = solve_nash_bargaining(
        min_acceptable_price=800.0,
        ask_price=1200.0,
        est_buyer_wtp=1100.0,
        anchor_low_price=700.0,
        seller_bargaining_power=beta_low,
    )
    sol_high = solve_nash_bargaining(
        min_acceptable_price=800.0,
        ask_price=1200.0,
        est_buyer_wtp=1100.0,
        anchor_low_price=700.0,
        seller_bargaining_power=beta_high,
    )
    assert sol_low.zopa_exists is True
    assert 800.0 <= sol_low.nash_price < sol_high.nash_price <= 1100.0

    empty_sol = solve_nash_bargaining(
        min_acceptable_price=1000.0,
        ask_price=1200.0,
        est_buyer_wtp=850.0,
        anchor_low_price=700.0,
    )
    assert empty_sol.zopa_exists is False
    assert empty_sol.nash_price == 1000.0


def test_sequential_bargaining_curves_and_scenarios() -> None:
    """Verify Boulware holds firmer than Conceder early and failure scenarios respond to risk."""
    model = SequentialBargainingModel()
    boulware_p = model.compute_scheduled_price(
        initial_asking_price=1200.0,
        target_floor_price=900.0,
        min_acceptable_price=800.0,
        current_round=2,
        max_rounds=8,
        curve="boulware",
    )
    conceder_p = model.compute_scheduled_price(
        initial_asking_price=1200.0,
        target_floor_price=900.0,
        min_acceptable_price=800.0,
        current_round=2,
        max_rounds=8,
        curve="conceder",
    )
    assert boulware_p > conceder_p >= 900.0

    scenarios = model.simulate_failure_scenarios(
        proposed_price=1050.0,
        min_acceptable_price=800.0,
        est_buyer_wtp=1080.0,
        current_buyer_offer=900.0,
        round_number=4,
        max_rounds=8,
    )
    assert len(scenarios) == 3
    assert scenarios[0].failure_probability < scenarios[-1].failure_probability


def test_game_theory_strategy_and_comparison() -> None:
    """Verify GameTheoryStrategy selects valid actions and compares curve variants."""
    strat = GameTheoryStrategy(curve="adaptive_nash")

    # Offer above Nash price in round 3 -> should ACCEPT
    accept_decision = strat.evaluate(
        initial_asking_price=1200.0,
        current_seller_price=1120.0,
        min_acceptable_price=800.0,
        target_price=1050.0,
        max_concession_per_turn=0.25,
        buyer_offer=1060.0,
        est_buyer_wtp=1080.0,
        buyer_desperation=0.6,
        demand_index=0.7,
        competition_index=0.3,
        inventory_qty=3,
        current_round=3,
        max_rounds=8,
    )
    assert accept_decision.proposal.action == NegotiationAction.ACCEPT
    assert accept_decision.proposal.proposed_price == 1060.0

    comparisons = compare_bargaining_strategies(
        initial_asking_price=1200.0,
        current_seller_price=1150.0,
        min_acceptable_price=800.0,
        target_price=1050.0,
        max_concession_per_turn=0.25,
        buyer_offer=880.0,
        est_buyer_wtp=1050.0,
        buyer_desperation=0.4,
        demand_index=0.6,
        competition_index=0.5,
        inventory_qty=4,
        current_round=2,
        max_rounds=8,
    )
    assert len(comparisons) == 4
    for row in comparisons:
        assert row["proposed_price"] >= 800.0
        assert "nash_price" in row
        assert "expected_payoff" in row
