import csv
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from crude import MarketConstruct, CrudeDemurrageModel


class CrudeTests(unittest.TestCase):
    def setUp(self):
        self.m = MarketConstruct()
        self.model = CrudeDemurrageModel(self.m)

    def test_laytime_boundary(self):
        for days in (0, 2.5, 3):
            self.assertEqual(self.model.compute(21, days, days)["demurrage"], 0)
        self.assertAlmostEqual(self.model.compute(21, 3.5, 3.5)["demurrage"], .015)

    def test_default_benchmark(self):
        r = self.model.compute(21, 30, 30, 30)
        self.assertEqual(r["billable_days"], 27)
        self.assertEqual(r["carry_days"], 51)
        self.assertAlmostEqual(r["demurrage"], .81)
        self.assertAlmostEqual(r["demurrage_cargo_usd"], 1_620_000)
        self.assertAlmostEqual(r["financing"], 80 * .055 * 51 / 365)
        self.assertAlmostEqual(r["incremental_hurdle"], 4.213794520547945)
        self.assertAlmostEqual(r["delivered_cost"], 84.21379452054795)
        self.assertAlmostEqual(r["signed_roll_adjustment"], 2)
        self.assertAlmostEqual(r["roll_adjusted_cost"], 86.21379452054795)

    def test_elapsed_vs_counted_time(self):
        a = self.model.compute(21, 30, 30)
        b = self.model.compute(21, 30, 22.5)
        self.assertEqual(a["financing"], b["financing"])
        self.assertAlmostEqual(b["demurrage"], .585)
        self.assertAlmostEqual(a["incremental_hurdle"] - b["incremental_hurdle"], .225)

    def test_roll_independence(self):
        a = self.model.compute(21, 10, 0, 15)
        b = self.model.compute(21, 10, 10, 15)
        self.assertEqual(a["signed_roll_adjustment"], b["signed_roll_adjustment"])
        self.assertAlmostEqual(a["signed_roll_adjustment"], 1)
        self.assertEqual(self.model.compute(21, 10, 10)["signed_roll_adjustment"], 0)

    def test_contango_and_flat(self):
        for deferred, expected in ((82, -2), (80, 0)):
            m = replace(self.m, deferred_usd_bbl=deferred)
            self.assertAlmostEqual(CrudeDemurrageModel(m).compute(21, 30, 30, 30)["signed_roll_adjustment"], expected)

    def test_components_reconcile(self):
        r = self.model.compute(21, 30, 30, 30)
        keys = ("freight", "port", "demurrage", "financing", "lc_fee", "loss_allowance", "insurance", "inspection")
        self.assertAlmostEqual(sum(r[k] for k in keys), r["incremental_hurdle"])
        self.assertAlmostEqual(r["incremental_cargo_usd"], r["incremental_hurdle"] * self.m.cargo_bbl)
        self.assertAlmostEqual(r["roll_adjusted_cost"] - r["delivered_cost"], r["signed_roll_adjustment"])

    def test_cargo_size(self):
        m = replace(self.m, cargo_bbl=1_000_000)
        a = self.model.compute(21, 30, 30)
        b = CrudeDemurrageModel(m).compute(21, 30, 30)
        self.assertAlmostEqual(b["demurrage"], 2*a["demurrage"])
        self.assertEqual(a["demurrage_cargo_usd"], b["demurrage_cargo_usd"])

    def test_financing_and_zero_rate(self):
        self.assertGreater(self.model.compute(21, 3, 0)["financing"], self.model.compute(21, 0, 0)["financing"])
        m = replace(self.m, financing_apr=0, demurrage_usd_day=0)
        r = CrudeDemurrageModel(m).compute(21, 30, 30)
        self.assertEqual(r["financing"], 0)
        self.assertEqual(r["demurrage"], 0)

    def test_invalid_market(self):
        for kwargs in ({"cargo_bbl":0}, {"roll_period_days":0}, {"financing_apr":-1},
                       {"fob_usd_bbl": math.nan}, {"demurrage_usd_day":math.inf}, {"lc_rate":1.1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                MarketConstruct(**kwargs)

    def test_invalid_scenarios(self):
        for args in ((-1, 30, 30), (21, 3, 4), (21, math.nan, 0), (21, 3, 0, -1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.model.compute(*args)
        for fraction in (-1, 1.1, math.nan):
            with self.assertRaises(ValueError):
                self.model.sensitivity(counted_fraction=fraction)

    def test_cli_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(Path(__file__).with_name("crude.py")), "--output", tmp, "--counted-fraction", ".75"], check=True)
            p = Path(tmp)
            with (p/"sensitivity.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 6)
            self.assertAlmostEqual(float(rows[-1]["demurrage"]), .585)
            self.assertAlmostEqual(float(rows[-1]["incremental_hurdle"]), 3.988794520547945)
            self.assertAlmostEqual(float(rows[-1]["signed_roll_adjustment"]), 2)
            metadata = json.loads((p/"assumptions.json").read_text())
            self.assertEqual(metadata["data_kind"], "synthetic_assumptions")
            self.assertEqual(metadata["counted_fraction"], .75)
            self.assertTrue((p/"Crude.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))


if __name__ == "__main__":
    unittest.main()
