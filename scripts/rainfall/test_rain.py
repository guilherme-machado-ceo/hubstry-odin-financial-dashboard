"""Testes offline do núcleo de chuva (sem rede, só biblioteca padrão)."""
import calendar
import json
import math
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rain_core as core  # noqa: E402

END_Y, END_M = 2025, 12
N_MONTHS = core.month_index(END_Y, END_M) + 1


def full_days(year, month, mm_per_day=1.0):
    n = calendar.monthrange(year, month)[1]
    return {date(year, month, d): mm_per_day for d in range(1, n + 1)}


def full_station_days(mm_per_day=1.0, years=range(1991, 2026)):
    days = {}
    for y in years:
        for m in range(1, 13):
            days.update(full_days(y, m, mm_per_day))
    return days


META = {"code": "02243000", "name": "Teste (RJ)", "network": "Hidroweb", "responsible": "ANA", "lat": -22.9, "lon": -43.2}


def good_payload():
    st = core.build_station(META, full_station_days(), END_Y, END_M)
    return core.build_payload(
        [st], generated_at="2026-12-09T00:00:00Z", end_ym="2025-12", evaluated=4,
        daily_evaluated=2, integrity=core.empty_integrity(),
        library={"name": "pyuniplu", "version": "0.1.0"}, networks=["Hidroweb"],
        sub_daily_excluded=1, unknown_resolution_excluded=1)


class TestAnomalyTable(unittest.TestCase):
    """Tabela de validação matemática da Luna (gate v0.3)."""

    def test_table(self):
        cases = [
            (150, 100, 50, 50),
            (50, 100, -50, -50),
            (0, 100, -100, -100),
            (100, 100, 0, 0),
            (20, 0, 20, None),
            (0, 0, 0, None),
            (None, 100, None, None),
        ]
        for p, n, a, ap in cases:
            with self.subTest(p=p, normal=n):
                self.assertEqual(core.anomaly(p, n), (a, ap))

    def test_simulator_example(self):
        self.assertEqual(core.anomaly(75, 100), (-25, -25.0))

    def test_missing_normal(self):
        self.assertEqual(core.anomaly(50, None), (None, None))


class TestIntegrity(unittest.TestCase):
    def test_absent_is_not_zero(self):
        days, c = core.clean_daily([("2020-01-01", 0.0), ("2020-01-02", None)])
        self.assertEqual(days[date(2020, 1, 1)], 0.0)
        self.assertIsNone(days[date(2020, 1, 2)])
        self.assertNotIn(date(2020, 1, 3), days)
        self.assertEqual(c["nullsToMissing"], 1)

    def test_sentinels_become_missing(self):
        days, c = core.clean_daily([("2020-01-01", -9999), ("2020-01-02", -999.9)])
        self.assertIsNone(days[date(2020, 1, 1)])
        self.assertIsNone(days[date(2020, 1, 2)])
        self.assertEqual(c["sentinelsToMissing"], 2)

    def test_negative_and_nan(self):
        days, c = core.clean_daily([("2020-01-01", -1.0), ("2020-01-02", float("nan")), ("2020-01-03", "x")])
        self.assertTrue(all(v is None for v in days.values()))
        self.assertEqual(c["negativesToMissing"], 1)
        self.assertEqual(c["nullsToMissing"], 2)

    def test_daily_physical_limit(self):
        days, c = core.clean_daily([("2020-01-01", 1825.0), ("2020-01-02", 1825.1)])
        self.assertEqual(days[date(2020, 1, 1)], 1825.0)
        self.assertIsNone(days[date(2020, 1, 2)])
        self.assertEqual(c["aboveDailyLimit"], 1)

    def test_duplicates_and_conflicts(self):
        days, c = core.clean_daily([
            ("2020-01-01", 5.0), ("2020-01-01 00:00:00", 5.0),
            ("2020-01-02", 5.0), ("2020-01-02", 7.0),
        ])
        self.assertEqual(days[date(2020, 1, 1)], 5.0)
        self.assertIsNone(days[date(2020, 1, 2)])
        self.assertEqual(c["duplicatesDropped"], 1)
        self.assertEqual(c["conflictingDays"], 1)

    def test_invalid_dates(self):
        days, c = core.clean_daily([("2019-02-29", 1.0), ("2020-02-29", 1.0), ("lixo", 1.0)])
        self.assertEqual(c["invalidDates"], 2)
        self.assertIn(date(2020, 2, 29), days)


class TestResolution(unittest.TestCase):
    """CL01 P1: só time_step declarado = 1440 é diário; sem inferência."""

    def test_daily(self):
        for v in (1440, "1440", 1440.0, "1440.0", " 1440 "):
            self.assertEqual(core.classify_resolution(v), "daily", v)

    def test_subdaily(self):
        for v in (10, "15", 60, 1439, 2880):
            self.assertEqual(core.classify_resolution(v), "subdaily", v)

    def test_unknown(self):
        for v in (None, "", "nan", float("nan"), "diário", 0, -1440, "inf"):
            self.assertEqual(core.classify_resolution(v), "unknown", v)


class TestHotspots(unittest.TestCase):
    """CL01 P2: distribuição de duplicidades e conflitos por estação."""

    def test_concentration(self):
        per = {"A": {"duplicatesDropped": 90, "conflictingDays": 0},
               "B": {"duplicatesDropped": 10, "conflictingDays": 4},
               "C": {"duplicatesDropped": 0, "conflictingDays": 0}}
        h = core.integrity_hotspots(per, top=1)
        self.assertEqual(h["duplicatesDropped"]["total"], 100)
        self.assertEqual(h["duplicatesDropped"]["stationsAffected"], 2)
        self.assertEqual(h["duplicatesDropped"]["topShare"], 0.9)
        self.assertEqual(h["duplicatesDropped"]["top"], [{"code": "A", "n": 90}])
        self.assertEqual(h["conflictingDays"]["top"], [{"code": "B", "n": 4}])

    def test_empty(self):
        h = core.integrity_hotspots({})
        self.assertEqual(h["conflictingDays"], {"total": 0, "stationsAffected": 0, "topShare": 0.0, "top": []})


class TestMonthly(unittest.TestCase):
    def test_complete_month(self):
        self.assertEqual(core.monthly_total(full_days(2021, 3, 2.0), 2021, 3), 62.0)

    def test_one_missing_day_invalidates(self):
        d = full_days(2021, 3, 2.0)
        del d[date(2021, 3, 15)]
        self.assertIsNone(core.monthly_total(d, 2021, 3))

    def test_invalid_day_invalidates(self):
        d = full_days(2021, 3, 2.0)
        d[date(2021, 3, 15)] = None
        self.assertIsNone(core.monthly_total(d, 2021, 3))

    def test_leap_february(self):
        d = full_days(2020, 2, 1.0)
        self.assertEqual(len(d), 29)
        self.assertEqual(core.monthly_total(d, 2020, 2), 29.0)
        del d[date(2020, 2, 29)]
        self.assertIsNone(core.monthly_total(d, 2020, 2))
        self.assertEqual(core.monthly_total(full_days(2021, 2, 1.0), 2021, 2), 28.0)

    def test_zero_month_is_valid(self):
        self.assertEqual(core.monthly_total(full_days(2021, 7, 0.0), 2021, 7), 0.0)

    def test_series_is_contiguous(self):
        s = core.monthly_series({}, END_Y, END_M)
        self.assertEqual(len(s), N_MONTHS)
        self.assertTrue(all(v is None for v in s))
        self.assertEqual(core.ym_of(0), "1991-01")
        self.assertEqual(core.ym_of(N_MONTHS - 1), "2025-12")


class TestNormals(unittest.TestCase):
    def test_min_years_is_24(self):
        self.assertEqual(core.MIN_YEARS, 24)

    def test_24_years_valid_6_missing(self):
        days = full_station_days(1.0, years=range(1997, 2021))  # 24 anos de referência
        n = core.normals(core.monthly_series(days, END_Y, END_M))
        self.assertTrue(all(x["yearsValid"] == 24 and x["mm"] is not None for x in n))

    def test_23_years_invalid(self):
        days = full_station_days(1.0, years=range(1998, 2021))  # 23 anos
        n = core.normals(core.monthly_series(days, END_Y, END_M))
        self.assertTrue(all(x["yearsValid"] == 23 and x["mm"] is None for x in n))

    def test_no_consecutive_years_criterion(self):
        # 6 anos consecutivos faltando (1991–1996) e ainda válida (WMO-No. 1203, 4.4.2)
        days = full_station_days(1.0, years=range(1997, 2026))
        n = core.normals(core.monthly_series(days, END_Y, END_M))
        self.assertTrue(all(x["mm"] is not None for x in n))

    def test_ineligible_station(self):
        days = full_station_days(1.0)
        for y in range(1991, 1998):  # 7 julhos faltando → julho com 23 anos
            for d in range(1, 32):
                days.pop(date(y, 7, d), None)
        self.assertIsNone(core.build_station(META, days, END_Y, END_M))


class TestPayloadAndGate(unittest.TestCase):
    def test_good_payload_passes(self):
        self.assertEqual(core.validate(good_payload()), [])

    def test_negative_anomaly_is_valid(self):
        p = good_payload()
        st = p["stations"][0]
        i = core.month_index(2025, 1)
        st["p"][i] = 0.0
        st["anom"][i], st["anomPct"][i] = core.anomaly(0.0, st["normal"][0]["mm"])
        self.assertLess(st["anom"][i], 0)
        self.assertEqual(core.validate(p), [])

    def test_negative_precipitation_blocked(self):
        p = good_payload()
        p["stations"][0]["p"][0] = -1.0
        self.assertTrue(any("precipitação inválida" in e for e in core.validate(p)))

    def test_zero_normal_requires_null_pct(self):
        days = full_station_days(1.0)
        for y in range(1991, 2026):
            days.update(full_days(y, 7, 0.0))
        st = core.build_station(META, days, END_Y, END_M)
        self.assertEqual(st["normal"][6]["mm"], 0.0)
        i = core.month_index(2025, 7)
        self.assertIsNone(st["anomPct"][i])
        p = core.build_payload([st], generated_at="x", end_ym="2025-12", evaluated=1, daily_evaluated=1,
                               integrity=core.empty_integrity(), library={}, networks=[])
        self.assertEqual(core.validate(p), [])
        st["anomPct"][i] = 0.0
        self.assertTrue(any("anomalia não confere" in e for e in core.validate(p)))

    def test_nan_and_infinity_blocked(self):
        for bad in (float("nan"), float("inf")):
            p = good_payload()
            p["stations"][0]["anom"][5] = bad
            errs = core.validate(p)
            self.assertTrue(errs and "NaN/Infinity" in errs[0])
            with self.assertRaises(ValueError):
                core.dumps(p)

    def test_invalid_month_with_number_blocked(self):
        p = good_payload()
        st = p["stations"][0]
        st["p"][10] = None
        st["monthsValid"] -= 1
        self.assertTrue(any("mês inválido com anomalia" in e for e in core.validate(p)))

    def test_monthly_limit(self):
        p = good_payload()
        st = p["stations"][0]
        st["p"][0] = 9300.1
        st["anom"][0], st["anomPct"][0] = core.anomaly(9300.1, st["normal"][0]["mm"])
        self.assertTrue(any("limite físico mensal" in e for e in core.validate(p)))

    def test_years_valid_recorded(self):
        p = good_payload()
        self.assertTrue(all(n["yearsValid"] == 30 for n in p["stations"][0]["normal"]))
        p["stations"][0]["normal"][0]["yearsValid"] = 20
        self.assertTrue(any("anos (< 24)" in e for e in core.validate(p)))

    def test_no_station_blocked(self):
        p = good_payload()
        p["stations"] = []
        p["scope"]["stationsEligible"] = 0
        self.assertTrue(any("nenhuma estação" in e for e in core.validate(p)))

    def test_classification_must_add_up(self):
        p = good_payload()
        p["scope"]["unknownResolutionExcluded"] = 5
        self.assertTrue(any("classificação de resolução" in e for e in core.validate(p)))

    def test_dumps_roundtrip(self):
        p = good_payload()
        self.assertEqual(json.loads(core.dumps(p)), p)

    def test_series_lengths(self):
        st = good_payload()["stations"][0]
        for k in ("p", "anom", "anomPct"):
            self.assertEqual(len(st[k]), N_MONTHS)


if __name__ == "__main__":
    unittest.main()
