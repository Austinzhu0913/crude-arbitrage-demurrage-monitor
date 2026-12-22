"""Illustrative physical crude delivered-cost and exposure scenario calculator."""
from dataclasses import dataclass, asdict
import argparse
import csv
import math
from pathlib import Path


def nonnegative(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative number")


@dataclass(frozen=True)
class MarketConstruct:
    # Round-number synthetic assumptions, not live or historical vendor data.
    cargo_bbl: float = 2_000_000
    demurrage_usd_day: float = 60_000
    allowed_laytime_days: float = 3
    fob_usd_bbl: float = 80
    freight_usd_bbl: float = 2.25
    port_usd_bbl: float = .18
    financing_apr: float = .055
    lc_rate: float = .002
    loss_rate: float = .002
    insurance_rate: float = .0003
    inspection_usd_bbl: float = .015
    prompt_usd_bbl: float = 80
    deferred_usd_bbl: float = 78
    roll_period_days: float = 30

    def __post_init__(self):
        for name, value in asdict(self).items():
            nonnegative(name, value)
        for name in ("cargo_bbl", "roll_period_days"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        for name in ("lc_rate", "loss_rate", "insurance_rate"):
            if getattr(self, name) > 1:
                raise ValueError(f"{name} must be a fraction in [0, 1]")


class CrudeDemurrageModel:
    def __init__(self, market=None):
        self.market = MarketConstruct() if market is None else market

    def compute(self, voyage_days, elapsed_port_days, counted_port_days, roll_exposure_days=0):
        """Counted days are externally adjudicated under the relevant contract.
        Roll exposure is a separate signed scenario adjustment, not hedge P&L.
        All cost components use USD per loaded barrel.
        """
        for name, value in (("voyage_days", voyage_days), ("elapsed_port_days", elapsed_port_days),
                            ("counted_port_days", counted_port_days), ("roll_exposure_days", roll_exposure_days)):
            nonnegative(name, value)
        if counted_port_days > elapsed_port_days:
            raise ValueError("counted_port_days cannot exceed elapsed_port_days")
        m = self.market
        billable_days = max(0, counted_port_days - m.allowed_laytime_days)
        carry_days = voyage_days + elapsed_port_days
        cost = {
            "freight": m.freight_usd_bbl,
            "port": m.port_usd_bbl,
            "demurrage": billable_days * m.demurrage_usd_day / m.cargo_bbl,
            "financing": m.fob_usd_bbl * m.financing_apr * carry_days / 365,
            "lc_fee": m.fob_usd_bbl * m.lc_rate,
            "loss_allowance": m.fob_usd_bbl * m.loss_rate,
            "insurance": m.fob_usd_bbl * m.insurance_rate,
            "inspection": m.inspection_usd_bbl,
        }
        hurdle = sum(cost.values())
        roll = (m.prompt_usd_bbl - m.deferred_usd_bbl) * roll_exposure_days / m.roll_period_days
        result = {
            "voyage_days": voyage_days,
            "elapsed_port_days": elapsed_port_days,
            "counted_port_days": counted_port_days,
            "billable_days": billable_days,
            "carry_days": carry_days,
            "roll_exposure_days": roll_exposure_days,
            "fob_usd_bbl": m.fob_usd_bbl,
            **cost,
            "incremental_hurdle": hurdle,
            "delivered_cost": m.fob_usd_bbl + hurdle,
            "signed_roll_adjustment": roll,
            "roll_adjusted_cost": m.fob_usd_bbl + hurdle + roll,
            "incremental_cargo_usd": hurdle * m.cargo_bbl,
            "demurrage_cargo_usd": billable_days * m.demurrage_usd_day,
        }
        if not all(math.isfinite(v) for v in result.values()):
            raise ValueError("Nonfinite scenario result")
        return result

    def sensitivity(self, voyage_days=21, delays=(0, 3, 7, 14, 21, 30), counted_fraction=1, roll_days_per_waiting_day=1):
        nonnegative("counted_fraction", counted_fraction)
        nonnegative("roll_days_per_waiting_day", roll_days_per_waiting_day)
        if counted_fraction > 1:
            raise ValueError("counted_fraction cannot exceed 1")
        if not delays:
            raise ValueError("At least one delay scenario is required")
        return [self.compute(voyage_days, d, d * counted_fraction, d * roll_days_per_waiting_day) for d in delays]


def export_scenarios(output_dir, market=None, voyage_days=21, counted_fraction=1, roll_days_per_waiting_day=1):
    import json
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    model = CrudeDemurrageModel(market)
    rows = model.sensitivity(voyage_days=voyage_days, counted_fraction=counted_fraction,
                             roll_days_per_waiting_day=roll_days_per_waiting_day)
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    with (path / "sensitivity.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    metadata = {"data_kind": "synthetic_assumptions", "price_unit": "USD per loaded barrel",
                "market": asdict(model.market), "voyage_days": voyage_days,
                "counted_fraction": counted_fraction, "roll_days_per_waiting_day": roll_days_per_waiting_day,
                "limitations": "Not a charterparty calculation, market quote, actual hedge P&L or trade recommendation."}
    (path / "assumptions.json").write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    x = [r["elapsed_port_days"] for r in rows]
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    for key, label in (("demurrage", "Demurrage"), ("financing", "FOB capital carry")):
        axes[0].plot(x, [r[key] for r in rows], marker="o", label=label)
    axes[0].set_ylabel("USD / loaded bbl")
    axes[0].legend()
    for key, label in (("delivered_cost", "Modeled delivered cost"), ("roll_adjusted_cost", "Signed roll scenario")):
        axes[1].plot(x, [r[key] for r in rows], marker="o", label=label)
    axes[1].set_ylabel("USD / loaded bbl")
    axes[1].set_xlabel("Elapsed port days")
    axes[1].legend()
    fig.suptitle("Illustrative crude cost sensitivity | synthetic inputs")
    fig.tight_layout()
    fig.savefig(path / "Crude.png", dpi=150)
    plt.close(fig)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", default="outputs", type=Path)
    p.add_argument("--voyage-days", default=21, type=float)
    p.add_argument("--counted-fraction", default=1, type=float)
    p.add_argument("--roll-days-per-waiting-day", default=1, type=float)
    p.add_argument("--cargo-bbl", default=2_000_000, type=float)
    p.add_argument("--demurrage-usd-day", default=60_000, type=float)
    p.add_argument("--laytime-days", default=3, type=float)
    p.add_argument("--fob-usd-bbl", default=80, type=float)
    p.add_argument("--financing-apr", default=.055, type=float)
    p.add_argument("--prompt-usd-bbl", default=80, type=float)
    p.add_argument("--deferred-usd-bbl", default=78, type=float)
    a = p.parse_args()
    m = MarketConstruct(cargo_bbl=a.cargo_bbl, demurrage_usd_day=a.demurrage_usd_day,
                        allowed_laytime_days=a.laytime_days, fob_usd_bbl=a.fob_usd_bbl,
                        financing_apr=a.financing_apr, prompt_usd_bbl=a.prompt_usd_bbl,
                        deferred_usd_bbl=a.deferred_usd_bbl)
    rows = export_scenarios(a.output, m, a.voyage_days, a.counted_fraction, a.roll_days_per_waiting_day)
    print(f"30-day scenario: demurrage={rows[-1]['demurrage']:.6f}; hurdle={rows[-1]['incremental_hurdle']:.6f}; signed_roll={rows[-1]['signed_roll_adjustment']:.6f} USD/bbl")


if __name__ == "__main__":
    main()
