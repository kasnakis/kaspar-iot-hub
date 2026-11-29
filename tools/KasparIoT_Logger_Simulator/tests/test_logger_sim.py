"""Unit tests of the KasPar-IoT Logger Simulator (no network): python -m pytest tests"""
import copy
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kaspar_logger_sim as sim  # noqa: E402

T0 = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)


def cfg_with(**file_over):
    cfg = copy.deepcopy(sim.DEFAULT_CONFIG)
    cfg["file"].update(file_over)
    sim.validate_config(cfg)
    return cfg


def rows(cfg, n=6, seed=1):
    gen = sim.Generator(cfg, {}, random.Random(seed))
    return [(T0 + timedelta(minutes=10 * i), gen.row(T0 + timedelta(minutes=10 * i))) for i in range(n)]


def test_example_config_is_valid():
    sim.validate_config(copy.deepcopy(sim.DEFAULT_CONFIG))
    example = Path(__file__).resolve().parents[1] / "logger-sim.example.json"
    data = json.loads(example.read_text(encoding="utf-8"))
    cfg = sim._merge(sim.DEFAULT_CONFIG, {k: v for k, v in data.items() if k != "series"})
    cfg["series"] = data["series"]
    sim.validate_config(cfg)


@pytest.mark.parametrize("bad", [
    {"file": {"format": "xml"}}, {"file": {"format": "csv", "decimal": ",", "delimiter": ","}}, {"platform": {"protocol": "ftp"}},
    {"timing": {"interval_min": 0}}, {"file": {"timezone": "Mars/Base"}},
])
def test_invalid_settings(bad):
    cfg = sim._merge(sim.DEFAULT_CONFIG, bad)
    with pytest.raises(sim.SimError):
        sim.validate_config(cfg)


def test_series_key_rules():
    cfg = copy.deepcopy(sim.DEFAULT_CONFIG)
    cfg["series"][0]["key"] = "θερμοκρασία"
    with pytest.raises(sim.SimError):
        sim.validate_config(cfg)
    cfg["series"][0]["key"] = cfg["series"][1]["key"]
    with pytest.raises(sim.SimError):
        sim.validate_config(cfg)


def test_values_stay_in_range():
    cfg = copy.deepcopy(sim.DEFAULT_CONFIG)
    gen = sim.Generator(cfg, {}, random.Random(3))
    for i in range(2000):
        values = gen.row(T0 + timedelta(minutes=10 * i))
        for s in cfg["series"]:
            v = values[s["key"]]
            assert s.get("min") is None or v >= s["min"]
            assert s.get("max") is None or v <= s["max"]


def test_daily_cycle_peaks_in_the_afternoon():
    cfg = copy.deepcopy(sim.DEFAULT_CONFIG)
    s = dict(cfg["series"][0], noise=0)
    gen = sim.Generator(cfg, {}, random.Random(1))
    afternoon = gen.value(s, datetime(2026, 6, 1, 13, 0, tzinfo=timezone.utc))   # 15:00 at +02:00
    night = gen.value(s, datetime(2026, 6, 1, 1, 0, tzinfo=timezone.utc))
    assert afternoon == pytest.approx(s["mean"] + s["amplitude"])
    assert night == pytest.approx(s["mean"] - s["amplitude"])


def test_gaps_and_duplicates():
    cfg = copy.deepcopy(sim.DEFAULT_CONFIG)
    cfg["anomalies"].update(gap_pct=50, duplicate_row_pct=50)
    gen = sim.Generator(cfg, {}, random.Random(5))
    values = [v for i in range(200) for v in gen.row(T0 + timedelta(minutes=i)).values()]
    assert 0.35 < sum(v is None for v in values) / len(values) < 0.65


def test_csv_greek():
    cfg = cfg_with(format="csv", decimal=",", time_format="%d/%m/%Y %H:%M")
    text = sim.render(rows(cfg), cfg)
    lines = text.split("\r\n")
    assert lines[0].startswith("Time;air_temperature;")
    assert lines[1].startswith("30/11/2026 12:00;")          # 10:00 UTC at +02:00
    assert "," in lines[1].split(";")[1]


def test_hydras3_and_iso_epoch():
    cfg = cfg_with(format="hydras3")
    assert sim.render(rows(cfg), cfg).startswith("Date;air_temperature")
    cfg = cfg_with(format="csv", delimiter=",", time_format="iso")
    assert sim.render(rows(cfg), cfg).split("\r\n")[1].startswith("2026-11-30T12:00:00+02:00,")
    cfg = cfg_with(format="csv", time_format="epoch")
    assert sim.render(rows(cfg), cfg).split("\r\n")[1].startswith(str(int(T0.timestamp())) + ";")


def test_toa5_layout():
    cfg = cfg_with(format="toa5", station="ST01")
    lines = sim.render(rows(cfg, 3), cfg, record_start=41).split("\r\n")
    assert lines[0].startswith('"TOA5","ST01"')
    assert lines[1].startswith('"TIMESTAMP","RECORD","air_temperature"')
    assert lines[2].startswith('"TS","RN","°C"')
    assert lines[4].startswith('"2026-11-30 12:00:00",41,')
    assert lines[6].startswith('"2026-11-30 12:20:00",43,')


def test_mis_and_zrxp():
    cfg = cfg_with(format="mis", station="0007")
    text = sim.render(rows(cfg, 2), cfg)
    assert "<STATION>0007</STATION><SENSOR>air_temperature</SENSOR><DATEFORMAT>YYYYMMDD</DATEFORMAT>" in text
    assert "\r\n20261130;120000;" in text
    cfg = cfg_with(format="zrxp", station="0007")
    text = sim.render(rows(cfg, 2), cfg)
    assert "#TZUTC|*|LAYOUT(timestamp,value)|*|" in text
    assert "\r\n20261130100000 " in text                      # ZRXP is written in UTC


def test_missing_values_per_format():
    cfg = cfg_with(format="toa5")
    r = [(T0, {s["key"]: None for s in cfg["series"]})]
    assert '"NAN"' in sim.render(r, cfg)
    cfg = cfg_with(format="zrxp")
    assert " -777" in sim.render(r, cfg)
    cfg = cfg_with(format="mis")
    assert ";" not in sim.render(r, cfg).replace("</DATEFORMAT>", "")


def test_file_name_template():
    cfg = cfg_with()
    assert sim.file_name(cfg, rows(cfg), 7) == "sim-logger-1_20261130_1250_0007.csv"
    cfg["file"]["name_template"] = "{logger}/{bad}"
    with pytest.raises(sim.SimError):
        sim.file_name(cfg, rows(cfg), 1)


def test_fingerprints():
    assert sim.same_fingerprint("SHA256:abcDEF+/0", "abcDEF+/0=")
    assert not sim.same_fingerprint("SHA256:abc", "SHA256:abd")
    hexfp = sim.cert_fingerprint(b"x")
    assert sim.same_fingerprint(hexfp, hexfp.replace(":", "").lower())
    assert sim.sftp_fingerprint(b"key").startswith("SHA256:")


def test_sample_grid_and_collect(tmp_path):
    cfg = copy.deepcopy(sim.DEFAULT_CONFIG)
    path = tmp_path / "logger-sim.json"
    sim.save_config(path, cfg)
    now = [T0 + timedelta(minutes=3)]
    s = sim.Simulator(sim.load_config(path), path, rng=random.Random(1), clock=lambda: now[0])
    assert s.collect() == 0                                   # first start: no history
    now[0] = T0 + timedelta(minutes=41)
    assert s.collect() == 4                                   # 10:10, 10:20, 10:30, 10:40
    assert [t for t, _ in s.state["pending"]][-1] == "2026-11-30T10:40:00Z"
    now[0] = T0 + timedelta(minutes=55)
    assert s.collect() == 1
    assert len(s.state["pending"]) == 5


def test_flush_dry_run_and_state(tmp_path):
    cfg = copy.deepcopy(sim.DEFAULT_CONFIG)
    path = tmp_path / "logger-sim.json"
    sim.save_config(path, cfg)
    now = [T0]
    s = sim.Simulator(sim.load_config(path), path, dry_run=True, rng=random.Random(1), clock=lambda: now[0])
    s.collect()
    now[0] = T0 + timedelta(hours=1)
    s.collect()
    s.flush()
    files = list((tmp_path / "out").glob("*.csv"))
    assert len(files) == 1 and not s.state["pending"]
    assert len(files[0].read_text(encoding="utf-8").splitlines()) == 7
    again = sim.Simulator(sim.load_config(path), path, dry_run=True)
    assert again.state["last_ts"] == "2026-11-30T11:00:00Z" and again.state["seq"] == 1


def test_backfill_one_file_per_day(tmp_path):
    cfg = copy.deepcopy(sim.DEFAULT_CONFIG)
    path = tmp_path / "logger-sim.json"
    sim.save_config(path, cfg)
    s = sim.Simulator(sim.load_config(path), path, dry_run=True, rng=random.Random(2), clock=lambda: T0)
    s.backfill(2)
    names = sorted(p.name for p in (tmp_path / "out").glob("*.csv"))
    assert len(names) == 3                                     # 28/11 (part), 29/11, 30/11 (part) local days
    total = sum(len(p.read_text(encoding="utf-8").splitlines()) - 1 for p in (tmp_path / "out").glob("*.csv"))
    assert total == 2 * 144


def test_pending_limit(tmp_path):
    cfg = copy.deepcopy(sim.DEFAULT_CONFIG)
    cfg["timing"]["max_pending_rows"] = 10
    path = tmp_path / "logger-sim.json"
    sim.save_config(path, cfg)
    now = [T0]
    s = sim.Simulator(sim.load_config(path), path, rng=random.Random(1), clock=lambda: now[0])
    s.collect()
    now[0] = T0 + timedelta(hours=5)
    s.collect()
    assert len(s.state["pending"]) == 10
    assert s.state["pending"][-1][0] == "2026-11-30T15:00:00Z"
