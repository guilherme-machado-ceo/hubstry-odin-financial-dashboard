"""Testes offline do núcleo agro (sem rede)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agro_core as core  # noqa: E402


def sidra_rows(values):
    """values: {(period, code): 'V'}"""
    rows = [{"D3C": "Mês (Código)", "D4C": "Produto (Código)", "V": "Valor"}]
    for (period, code), v in values.items():
        rows.append({"D3C": period, "D4C": code, "V": v})
    return rows


def good_payload():
    lspa = []
    for code, name in core.LSPA_PRODUCTS.items():
        lspa.append({"code": code, "name": name, "series": [], "latestPeriod": "2026-10",
                     "latestTonnes": 174987245.0 if code == "39443" else 1e7,
                     "changeVsPreviousEstimatePct": 0.5})
    ndvi = [{"id": p["id"], "name": p["name"], "lat": p["lat"], "lon": p["lon"],
             "compositeDate": "2026-11-01", "previousYearDate": "2025-11-01",
             "current": 0.5275, "previousYear": 0.5, "anomaly": core.ndvi_anomaly(0.5275, 0.5)}
            for p in core.NDVI_POINTS]
    return {"schemaVersion": core.SCHEMA_VERSION, "generatedAt": "x", "sources": {},
            "lspa": lspa, "ndvi": ndvi}


class TestParse(unittest.TestCase):
    def test_sidra_markers(self):
        for raw in ("..", "...", "-", "X", ""):
            self.assertIsNone(core.parse_sidra_number(raw))
        self.assertEqual(core.parse_sidra_number("174987245"), 174987245.0)

    def test_parse_lspa_order_and_change(self):
        rows = sidra_rows({("202610", "39443"): "174987245", ("202609", "39443"): "174000000",
                           ("202610", "39441"): ".."})
        out = {p["code"]: p for p in core.parse_lspa(rows)}
        soja = out["39443"]
        self.assertEqual(soja["latestPeriod"], "2026-10")
        self.assertEqual(soja["series"][0]["period"], "2026-09")
        self.assertAlmostEqual(soja["changeVsPreviousEstimatePct"], 0.57, places=2)
        self.assertIsNone(out["39441"]["latestTonnes"])

    def test_ndvi_fill_and_scale(self):
        self.assertEqual(core.ndvi_from_pixels([5275]), 0.5275)
        self.assertIsNone(core.ndvi_from_pixels([-3000, -3000]))
        self.assertEqual(core.ndvi_from_pixels([-3000, 4000, 6000]), 0.5)

    def test_anomaly(self):
        self.assertEqual(core.ndvi_anomaly(0.6, 0.5), 0.1)
        self.assertIsNone(core.ndvi_anomaly(None, 0.5))


class TestGate(unittest.TestCase):
    def test_pass(self):
        self.assertEqual(core.validate(good_payload()), [])

    def test_soja_out_of_range(self):
        p = good_payload()
        next(x for x in p["lspa"] if x["code"] == "39443")["latestTonnes"] = 1000.0
        self.assertTrue(any("soja" in e for e in core.validate(p)))

    def test_ndvi_out_of_range(self):
        p = good_payload()
        p["ndvi"][0]["current"] = 5.0
        p["ndvi"][0]["anomaly"] = core.ndvi_anomaly(5.0, 0.5)
        self.assertTrue(any("fora de" in e for e in core.validate(p)))

    def test_anomaly_mismatch(self):
        p = good_payload()
        p["ndvi"][0]["anomaly"] = 0.9
        self.assertTrue(any("anomalia" in e for e in core.validate(p)))

    def test_too_few_ndvi(self):
        p = good_payload()
        for pt in p["ndvi"][:3]:
            pt["current"] = None
            pt["anomaly"] = None
        self.assertTrue(any("pontos completos" in e for e in core.validate(p)))


if __name__ == "__main__":
    unittest.main()
