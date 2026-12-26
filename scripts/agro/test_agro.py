"""Testes offline do núcleo agro (sem rede)."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agro_core as core  # noqa: E402
import fetch_agro  # noqa: E402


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


OLD = "2026-12-23T17:56:56Z"


class TestIndependentSources(unittest.TestCase):
    """Coletor inteiro, com as duas funções de rede trocadas por respostas de teste."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "agro.json"
        for name, value in (("OUT_DIR", self.file.parent), ("OUT_FILE", self.file)):
            self.patch(fetch_agro, name, value)

    def patch(self, target, name, value):
        p = mock.patch.object(target, name, value)
        p.start()
        self.addCleanup(p.stop)

    def published(self):
        """Arquivo no formato antigo, sem situação nem data por fonte."""
        old = good_payload() | {"generatedAt": OLD}
        self.file.write_text(json.dumps(old))
        return old

    def run_with(self, lspa=None, ndvi=None):
        def down(msg):
            def fail():
                raise RuntimeError(msg)
            return fail
        fetchers = {"lspa": (lambda: lspa) if lspa is not None else down("ibge: HTTP Error 503"),
                    "ndvi": (lambda: ndvi) if ndvi is not None else down("modis: HTTP Error 503")}
        self.patch(fetch_agro, "FETCHERS", fetchers)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = fetch_agro.main()
        return code, out.getvalue(), json.loads(self.file.read_text()) if self.file.exists() else None

    def test_satellite_down_updates_harvest_and_keeps_old_vegetation_date(self):
        old = self.published()
        fresh = [p | {"latestPeriod": "2026-12"} for p in old["lspa"]]
        code, out, new = self.run_with(lspa=fresh)
        self.assertEqual((code, new["lspa"], new["ndvi"]), (0, fresh, old["ndvi"]))
        self.assertEqual(new["retrievedAt"], {"lspa": new["generatedAt"], "ndvi": OLD})
        self.assertEqual([new["sources"][s]["status"] for s in ("lspa", "ndvi")], ["ok", "unavailable"])
        self.assertIn("SKIP agro.ndvi: modis: HTTP Error 503", out)
        self.assertEqual(core.validate(new), [])

    def test_date_survives_repeated_failures(self):
        old = self.published()
        self.run_with(lspa=old["lspa"])
        _, _, new = self.run_with(lspa=old["lspa"])
        self.assertEqual(new["retrievedAt"]["ndvi"], OLD)

    def test_ibge_down_keeps_harvest(self):
        old = self.published()
        code, _, new = self.run_with(ndvi=old["ndvi"])
        self.assertEqual((code, new["lspa"], new["retrievedAt"]["lspa"]), (0, old["lspa"], OLD))
        self.assertEqual(new["retrievedAt"]["ndvi"], new["generatedAt"])

    def test_both_down_write_nothing(self):
        self.published()
        before = self.file.read_bytes()
        code, out, _ = self.run_with()
        self.assertEqual((code, self.file.read_bytes()), (1, before))
        self.assertNotIn("SKIP", out)

    def test_first_run_without_satellite(self):
        code, _, new = self.run_with(lspa=good_payload()["lspa"])
        self.assertEqual((code, new["ndvi"], new["retrievedAt"]["ndvi"]), (0, [], None))

    def test_poorer_or_older_answer_does_not_replace(self):
        old = self.published()
        partial = [pt | {"current": None, "anomaly": None} if i == 0 else pt for i, pt in enumerate(old["ndvi"])]
        older = [pt | {"compositeDate": "2026-10-16"} for pt in old["ndvi"]]
        for answer in (partial, older):
            _, _, new = self.run_with(lspa=old["lspa"], ndvi=answer)
            self.assertEqual((new["ndvi"], new["sources"]["ndvi"]["status"]), (old["ndvi"], "unavailable"))
        _, _, new = self.run_with(lspa=[p | {"latestPeriod": "2026-09"} for p in old["lspa"]], ndvi=old["ndvi"])
        self.assertEqual(new["lspa"], old["lspa"])

    def test_gate_refuses_old_vegetation_dated_as_new(self):
        old = self.published()
        _, _, new = self.run_with(lspa=old["lspa"])
        new["retrievedAt"]["ndvi"] = new["generatedAt"]
        self.assertTrue(any("data de consulta nova" in e for e in core.validate(new)))

    def test_file_names_satellite_product_and_resolution(self):
        old = self.published()
        _, _, new = self.run_with(lspa=old["lspa"], ndvi=old["ndvi"])
        src = new["sources"]["ndvi"]
        self.assertEqual((src["satellite"], src["product"], src["resolutionM"], src["seriesEndedAt"]), ("Terra", "MOD13Q1 v061", 250, "2026-12-01"))

    def test_published_file_in_repository_is_valid(self):
        self.assertEqual(core.validate(json.loads((Path(__file__).resolve().parents[2] / "public/data/agro.json").read_text())), [])


if __name__ == "__main__":
    unittest.main()
