# Crude Delivered-Cost & Demurrage Sensitivity

Independent research prototype | synthetic assumptions | AI-assisted maintenance

A transparent physical crude cargo scenario model for shipping costs, financing carry and a separate signed calendar-spread exposure. Not a live Baltic/Bloomberg feed, a fixture quote, a charterparty claims calculator or a trading P&L system.

## Model and assumptions

All cost components are in USD per loaded barrel. The synthetic baseline represents a stylized VLCC cargo, not a specific contract or current market.

| Input | Value |
|---|---:|
| Loaded cargo | 2,000,000 bbl |
| FOB proxy | 80 USD/bbl |
| Freight / port | 2.25 / 0.18 USD/bbl |
| Allowed laytime / demurrage | 3 days / 60,000 USD/day |
| Voyage | 21 days |
| Simple financing APR | 5.5% |
| LC fee / loss allowance / insurance | 0.20% / 0.20% / 0.03% of FOB |
| Inspection | 0.015 USD/bbl |
| Illustrative prompt / deferred prices | 80 / 78 USD/bbl |
| Linear roll reference period | 30 days |

### Three independent clocks

1. **Elapsed port days**: added to voyage days for simple capital carry on FOB only, using ACT/365.
2. **Contract-counted port days**: supplied by the analyst after reviewing relevant terms and events. Billable demurrage days = max(0, counted days − available laytime). Demurrage per loaded barrel = billable days × agreed daily rate / loaded cargo.
3. **Roll exposure days**: separately specified. Signed illustrative adjustment = (prompt − deferred) × exposure days / reference period. This is a hypothetical convention, not a contractual fee, hedge result or deterministic loss. Contango produces a negative adjustment under this convention; the actual sign depends on position and contract pricing.

The delivered-cost estimate adds freight, port, demurrage, capital carry, LC fee, a simple FOB loss allowance, insurance and inspection to the FOB proxy. The calendar-spread adjustment is reported separately. The model does not infer contract-counted time from a Notice of Readiness alone or resolve exceptions before/after laytime expiry. The CLI fraction is solely a sensitivity assumption, not a legal determination. For definitions, see [BIMCO Laytime Definitions for Charter Parties 2013 (reproduced by Trans-Lex)](https://www.trans-lex.org/803720/).

### Worked example (30 elapsed port days)

| Scenario | Counted days | Billable days | Demurrage USD/bbl | Financing USD/bbl | Incremental hurdle USD/bbl |
|---|---:|---:|---:|---:|---:|
| All time counted | 30 | 27 | 0.810 | 0.615 | 4.214 |
| 75% counted | 22.5 | 19.5 | 0.585 | 0.615 | 3.989 |

Both assume 51 days of financing; both show a separate +2 USD/bbl roll adjustment only if the hypothetical exposure lasts 30 days. Demurrage reduction in the second scenario is 450,000 USD for this cargo. None of these figures are actual settlements or estimated savings from a real fixture.

## Reproduce

Python 3.10+.

```bash
python -m pip install -r requirements.txt
python -m unittest -v
python crude.py --output outputs/all-counted
python crude.py --counted-fraction .75 --output outputs/partial-counted
python crude.py --roll-days-per-waiting-day 0 --output outputs/no-roll
```

Use `python crude.py --help` for configurable rates, cargo size, voyage, FOB and spread assumptions. Python users can call `CrudeDemurrageModel.compute` directly with separately specified clocks and configure all cost parameters using the immutable `MarketConstruct` dataclass. Each CLI run exports `sensitivity.csv`, `assumptions.json` and a labeled `Crude.png`. The root-level legacy image and historical commits contain earlier unverified inputs; they are not evidence for the revised model. No proprietary data are needed or added by this revision.

## Limitations

Assumes a single remaining laytime allowance and already adjudicated counted time. Does not implement event-level notice validity, contractual laytime exclusions, once-on-demurrage rules, despatch, detention, multiple ports, contractual pricing periods, actual hedge transactions, payment dates, basis risk or inventory valuation. Financing on FOB only is a simplifying convention. The loss allowance is not an exact delivered-volume normalization. Dependency ranges are not a lockfile. The linear roll scenario is a sensitivity proxy even beyond one reference period, not a forecast or actual roll execution. Historical vendor data redistribution rights have not been independently verified.
