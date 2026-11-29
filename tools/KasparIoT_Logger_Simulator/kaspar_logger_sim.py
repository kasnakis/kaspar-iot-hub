#!/usr/bin/env python3
"""KasPar-IoT Logger Simulator: a virtual datalogger that writes data files and uploads them to the SFTP / FTPS inbox
of a KasPar-IoT platform, like a real logger in the field.

What it does
  * Makes measurements every `interval_min` minutes for the series you define (daily cycle, random walk, rain events,
    constant, sine, step, counter, uniform), optionally with gaps, spikes and duplicate rows.
  * Every `upload_every_min` minutes it writes one file with the new rows and uploads it to the inbox of the device.
    A failed upload keeps the rows and sends them with the next file (store and forward, as a logger does).
  * Formats: generic CSV, HYDRAS 3 CSV export, Campbell TOA5, OTT MIS, Kisters ZRXP - the presets of the device profile
    "Αρχείο datalogger" of KasPar-IoT.
  * Uploads as <name>.part and renames it at the end, so the platform never reads a half-written file.
  * Checks the identity of the server: the SFTP host key fingerprint (SHA256:...) or the SHA-256 of the FTPS
    certificate, both shown on the device card in KasPar-IoT.

Usage
  python kaspar_logger_sim.py                      interactive menu (logger-sim.json in this folder)
  python kaspar_logger_sim.py run                  live: measure, write and upload until Ctrl+C
  python kaspar_logger_sim.py once                 upload the rows due now and exit
  python kaspar_logger_sim.py backfill 7           history of the last 7 days (one file per day), then exit
  python kaspar_logger_sim.py preview              show the next file without uploading it
  python kaspar_logger_sim.py test                 connect, check the fingerprint, log in, list the folder
  python kaspar_logger_sim.py init                 write an example logger-sim.json
  options: --config FILE   --dry-run (write the files to the output folder instead of uploading)   --verbose

License: MIT. Part of kaspar-iot-hub (tools/kaspar-logger-sim).
"""
from __future__ import annotations

import argparse
import base64
import copy
import ftplib
import getpass
import hashlib
import io
import json
import logging
import math
import os
import random
import re
import socket
import ssl
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

VERSION = "1.0.0"
log = logging.getLogger("logger-sim")

TELEMETRY_KEY = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
FORMATS = ("csv", "hydras3", "toa5", "mis", "zrxp")
FORMAT_LABELS = {
    "csv": "Generic CSV (delimiter, decimal and time format of your choice)",
    "hydras3": "HYDRAS 3 CSV export (Date;sensor;... - preset 'HYDRAS 3 · CSV export')",
    "toa5": "Campbell Scientific TOA5 (.dat - preset 'Campbell Scientific · TOA5')",
    "mis": "OTT MIS (preset 'OTT · MIS')",
    "zrxp": "Kisters ZRXP (preset 'Kisters · ZRXP'), times in UTC",
}
EXTENSIONS = {"csv": "csv", "hydras3": "csv", "toa5": "dat", "mis": "mis", "zrxp": "zrx"}
PROTOCOLS = ("sftp", "ftps")
DEFAULT_PORTS = {"sftp": 2222, "ftps": 2121}

PATTERNS = {
    # name: [(parameter, default, help)]
    "daily_cycle": [("mean", 15.0, "average value"), ("amplitude", 5.0, "half of the day/night swing (negative = lowest "
                    "in the afternoon, e.g. humidity)"), ("peak_hour", 15.0, "local hour of the highest value"),
                    ("noise", 0.3, "random noise (standard deviation)")],
    "random_walk": [("start", 1.0, "first value"), ("step", 0.02, "typical change per measurement")],
    "rain": [("probability", 0.03, "chance that a rain event starts at a measurement (0..1)"),
             ("max_rate", 2.0, "highest value during an event"), ("event_len", 6, "typical event length (measurements)")],
    "constant": [("value", 12.6, "value"), ("noise", 0.02, "random noise (standard deviation)")],
    "sine": [("mean", 0.0, "average value"), ("amplitude", 1.0, "amplitude"), ("period_min", 60.0, "period in minutes"),
             ("noise", 0.0, "random noise (standard deviation)")],
    "step": [("low", 0.0, "low value"), ("high", 1.0, "high value"), ("every", 6, "measurements per level")],
    "counter": [("start", 0.0, "first value"), ("increment", 1.0, "added at every measurement")],
    "uniform": [],
}
PATTERN_HELP = {
    "daily_cycle": "day/night cycle (air temperature, humidity, radiation)",
    "random_walk": "slow random changes (water level, soil moisture, pressure)",
    "rain": "rain events: mostly 0, sometimes a few measurements with rain",
    "constant": "almost constant (battery voltage, set point)",
    "sine": "sine wave with a period in minutes",
    "step": "alternates between two levels (pump on/off, gate)",
    "counter": "always increasing (cumulative rain, energy, pulses)",
    "uniform": "random values between min and max",
}

DEFAULT_CONFIG = {
    "logger": {
        "name": "sim-logger-1",
        "state_file": "logger-sim.state.json",
        "log_file": "logger-sim.log",
        "output_dir": "out",
    },
    "platform": {
        "protocol": "sftp",
        "host": "your-platform.example.com",
        "port": 2222,
        "username": "",
        "password": "",
        "password_env": "KASPAR_INBOX_PASSWORD",
        "sftp_fingerprint": "",
        "ftps_fingerprint": "",
        "trust_on_first_use": False,
        "remote_dir": "/",
        "timeout_s": 30,
    },
    "file": {
        "format": "csv",
        "delimiter": ";",
        "decimal": ".",
        "time_column": "Time",
        "time_format": "%Y-%m-%d %H:%M:%S",
        "timezone": "+02:00",
        "station": "0001",
        "name_template": "{logger}_{end:%Y%m%d_%H%M}_{seq:04d}.{ext}",
        "encoding": "utf-8",
        "newline": "crlf",
    },
    "timing": {
        "interval_min": 10,
        "upload_every_min": 60,
        "upload_delay_s": 20,
        "max_pending_rows": 20000,
    },
    "series": [
        {"key": "air_temperature", "unit": "°C", "pattern": "daily_cycle", "mean": 14.0, "amplitude": 6.0,
         "peak_hour": 15.0, "noise": 0.3, "decimals": 2, "min": -30, "max": 50},
        {"key": "relative_humidity", "unit": "%", "pattern": "daily_cycle", "mean": 65.0, "amplitude": -18.0,
         "peak_hour": 15.0, "noise": 1.0, "decimals": 1, "min": 5, "max": 100},
        {"key": "rain", "unit": "mm", "pattern": "rain", "probability": 0.03, "max_rate": 2.5, "event_len": 6,
         "decimals": 1, "min": 0},
        {"key": "water_level", "unit": "m", "pattern": "random_walk", "start": 1.20, "step": 0.01, "decimals": 3,
         "min": 0.2, "max": 3.5},
        {"key": "battery", "unit": "V", "pattern": "constant", "value": 12.6, "noise": 0.03, "decimals": 2},
    ],
    "anomalies": {
        "gap_pct": 0.0,
        "spike_pct": 0.0,
        "spike_factor": 4.0,
        "duplicate_row_pct": 0.0,
    },
}


class SimError(Exception):
    """A problem the user can fix (settings, connection, fingerprint)."""


# ============================================================================ settings
def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_config(path: Path) -> dict:
    if not path.exists():
        raise SimError(f"{path} does not exist: run 'init' or start the menu to create it")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise SimError(f"{path}: not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}")
    if not isinstance(data, dict):
        raise SimError(f"{path}: the settings must be a JSON object")
    cfg = _merge(DEFAULT_CONFIG, {k: v for k, v in data.items() if k != "series"})
    cfg["series"] = data.get("series", copy.deepcopy(DEFAULT_CONFIG["series"]))
    validate_config(cfg)
    return cfg


def save_config(path: Path, cfg: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def validate_config(cfg: dict) -> None:
    p, f, t = cfg["platform"], cfg["file"], cfg["timing"]
    if p["protocol"] not in PROTOCOLS:
        raise SimError('platform.protocol must be "sftp" or "ftps"')
    if not isinstance(p["port"], int) or not 1 <= p["port"] <= 65535:
        raise SimError("platform.port must be 1..65535")
    if f["format"] not in FORMATS:
        raise SimError(f"file.format must be one of: {', '.join(FORMATS)}")
    if f["decimal"] not in (".", ","):
        raise SimError('file.decimal must be "." or ","')
    if f["format"] == "csv":
        if f["delimiter"] not in (";", ",", "\t", "|"):
            raise SimError('file.delimiter must be ";" "," "\\t" or "|"')
        if f["decimal"] == "," and f["delimiter"] == ",":
            raise SimError('decimal "," needs another delimiter (";" is the usual one)')
    if f["encoding"] not in ("utf-8", "cp1253"):
        raise SimError('file.encoding must be "utf-8" or "cp1253"')
    if f["newline"] not in ("crlf", "lf"):
        raise SimError('file.newline must be "crlf" or "lf"')
    resolve_timezone(f["timezone"])
    for name in ("interval_min", "upload_every_min"):
        value = t[name]
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            raise SimError(f"timing.{name} must be a positive number of minutes")
    if t["interval_min"] * 60 < 1:
        raise SimError("timing.interval_min is too small")
    if not isinstance(cfg["series"], list) or not cfg["series"]:
        raise SimError("define at least one series")
    seen = set()
    for index, s in enumerate(cfg["series"], 1):
        key = s.get("key")
        if not isinstance(key, str) or not TELEMETRY_KEY.match(key):
            raise SimError(f"series {index}: key must be 1..64 of letters, digits and _ . : -")
        if key in seen:
            raise SimError(f"series {index}: key {key} is used twice")
        seen.add(key)
        if s.get("pattern") not in PATTERNS:
            raise SimError(f"series {key}: pattern must be one of: {', '.join(PATTERNS)}")
        if s["pattern"] == "uniform" and (s.get("min") is None or s.get("max") is None):
            raise SimError(f"series {key}: pattern uniform needs min and max")
        if s.get("min") is not None and s.get("max") is not None and s["min"] > s["max"]:
            raise SimError(f"series {key}: min is greater than max")
    for name in ("gap_pct", "spike_pct", "duplicate_row_pct"):
        value = cfg["anomalies"][name]
        if not isinstance(value, (int, float)) or not 0 <= value <= 100:
            raise SimError(f"anomalies.{name} must be 0..100")


_OFFSET = re.compile(r"^(?:UTC|GMT)?\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?$", re.I)


def resolve_timezone(name: str):
    """The same rules as KasPar-IoT: "UTC", fixed offsets ("+02:00", "UTC+2") or IANA names ("Europe/Athens")."""
    text = (name or "").strip()
    if not text or text.upper() in ("UTC", "GMT", "Z"):
        return timezone.utc
    match = _OFFSET.match(text)
    if match:
        sign, hours, minutes = match.group(1), int(match.group(2)), int(match.group(3) or 0)
        if hours > 14 or minutes > 59:
            raise SimError(f"time zone offset out of range: {text}")
        delta = timedelta(hours=hours, minutes=minutes)
        return timezone(delta if sign == "+" else -delta)
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(text)
    except Exception:
        raise SimError(f"unknown time zone {text} (e.g. +02:00, UTC, Europe/Athens; on Windows install tzdata)")


def _sanitize(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("._")
    return name[:180] or "logger"


# ============================================================================ values
class Generator:
    """Makes the values of the series; keeps what has to continue between runs in `state`."""

    def __init__(self, cfg: dict, state: dict, rng: random.Random | None = None):
        self.cfg = cfg
        self.state = state.setdefault("series_state", {})
        self.rng = rng or random.Random()
        self.tz = resolve_timezone(cfg["file"]["timezone"])

    def _clamp(self, s: dict, value: float) -> float:
        low, high = s.get("min"), s.get("max")
        if low is not None and value < low:
            value = low
        if high is not None and value > high:
            value = high
        return value

    def value(self, s: dict, ts: datetime) -> float:
        p = s["pattern"]
        st = self.state.setdefault(s["key"], {})
        g = self.rng.gauss
        if p == "daily_cycle":
            local = ts.astimezone(self.tz)
            hour = local.hour + local.minute / 60 + local.second / 3600
            v = s.get("mean", 15.0) + s.get("amplitude", 5.0) * math.cos(2 * math.pi * (hour - s.get("peak_hour", 15.0)) / 24)
            v += g(0, s.get("noise", 0.3)) if s.get("noise", 0.3) else 0
        elif p == "random_walk":
            v = st.get("value", s.get("start", 1.0)) + g(0, s.get("step", 0.02))
            low, high = s.get("min"), s.get("max")
            if low is not None and v < low:
                v = low + (low - v)
            if high is not None and v > high:
                v = high - (v - high)
            st["value"] = v
        elif p == "rain":
            left = st.get("event_left", 0)
            if left <= 0 and self.rng.random() < s.get("probability", 0.03):
                left = max(1, int(round(self.rng.expovariate(1 / max(1.0, float(s.get("event_len", 6)))))))
                st["intensity"] = self.rng.uniform(0.2, 1.0)
            if left > 0:
                v = max(0.0, self.rng.uniform(0.1, 1.0) * st.get("intensity", 0.5) * s.get("max_rate", 2.0))
                left -= 1
            else:
                v = 0.0
            st["event_left"] = left
        elif p == "constant":
            v = s.get("value", 0.0) + (g(0, s.get("noise", 0.0)) if s.get("noise") else 0)
        elif p == "sine":
            minutes = ts.timestamp() / 60
            v = s.get("mean", 0.0) + s.get("amplitude", 1.0) * math.sin(2 * math.pi * minutes / max(1e-6, s.get("period_min", 60.0)))
            v += g(0, s.get("noise", 0.0)) if s.get("noise") else 0
        elif p == "step":
            n = st.get("n", 0)
            every = max(1, int(s.get("every", 6)))
            v = s.get("high", 1.0) if (n // every) % 2 else s.get("low", 0.0)
            st["n"] = n + 1
        elif p == "counter":
            v = st.get("value", s.get("start", 0.0) - s.get("increment", 1.0)) + s.get("increment", 1.0)
            st["value"] = v
        else:                                   # uniform
            v = self.rng.uniform(s["min"], s["max"])
        return self._clamp(s, v)

    def row(self, ts: datetime) -> dict:
        an = self.cfg["anomalies"]
        values: dict = {}
        for s in self.cfg["series"]:
            v = self.value(s, ts)
            if an["gap_pct"] and self.rng.random() * 100 < an["gap_pct"]:
                values[s["key"]] = None
                continue
            if an["spike_pct"] and self.rng.random() * 100 < an["spike_pct"]:
                span = (s["max"] - s["min"]) if s.get("min") is not None and s.get("max") is not None else abs(v) or 1.0
                v = v + self.rng.choice((-1, 1)) * span * an.get("spike_factor", 4.0) / 4
            values[s["key"]] = round(v, int(s.get("decimals", 2)))
        return values


# ============================================================================ files
def _fmt_number(value, decimals: int, decimal: str) -> str:
    text = f"{value:.{decimals}f}"
    return text.replace(".", ",") if decimal == "," else text


def _quote(text: str, delimiter: str) -> str:
    if delimiter in text or '"' in text:
        return '"' + text.replace('"', '""') + '"'
    return text


class _Stamp:
    """datetime wrapper so name templates can use {end:%Y%m%d}."""

    def __init__(self, value: datetime):
        self.value = value

    def __format__(self, spec: str) -> str:
        return self.value.strftime(spec or "%Y%m%d_%H%M%S")


def render(rows: list[tuple[datetime, dict]], cfg: dict, record_start: int = 1) -> str:
    """The text of one data file with these rows (times UTC-aware; written in the file time zone)."""
    f = cfg["file"]
    series = cfg["series"]
    tz = resolve_timezone(f["timezone"])
    nl = "\r\n" if f["newline"] == "crlf" else "\n"
    fmt = f["format"]
    lines: list[str] = []
    dec = {s["key"]: int(s.get("decimals", 2)) for s in series}

    if fmt in ("csv", "hydras3"):
        if fmt == "hydras3":
            delimiter, decimal, tcol, tfmt = ";", ".", "Date", "%Y-%m-%d %H:%M:%S"
        else:
            delimiter, decimal, tcol, tfmt = f["delimiter"], f["decimal"], f["time_column"] or "Time", f["time_format"]
        lines.append(delimiter.join([_quote(tcol, delimiter)] + [_quote(s.get("column") or s["key"], delimiter)
                                                                   for s in series]))
        for ts, values in rows:
            local = ts.astimezone(tz)
            if tfmt == "iso":
                stamp = local.isoformat(timespec="seconds")
            elif tfmt == "epoch":
                stamp = str(int(ts.timestamp()))
            else:
                stamp = local.strftime(tfmt)
            cells = [stamp] + ["" if values.get(s["key"]) is None else _fmt_number(values[s["key"]], dec[s["key"]], decimal)
                               for s in series]
            lines.append(delimiter.join(cells))
    elif fmt == "toa5":
        station = f.get("station") or cfg["logger"]["name"]
        lines.append(f'"TOA5","{station}","CR1000X","00001","CR1000X.Std.07","CPU:KASPAR_SIM.CR1X","{VERSION}","Table10"')
        lines.append(",".join(['"TIMESTAMP"', '"RECORD"'] + [f'"{s.get("column") or s["key"]}"' for s in series]))
        lines.append(",".join(['"TS"', '"RN"'] + [f'"{s.get("unit", "")}"' for s in series]))
        lines.append(",".join(['""', '""'] + ['"Smp"' for _ in series]))
        for n, (ts, values) in enumerate(rows):
            cells = [f'"{ts.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S")}"', str(record_start + n)]
            cells += ['"NAN"' if values.get(s["key"]) is None else _fmt_number(values[s["key"]], dec[s["key"]], ".")
                      for s in series]
            lines.append(",".join(cells))
    elif fmt == "mis":
        station = f.get("station") or "0001"
        for s in series:
            sensor = s.get("sensor") or s["key"]
            lines.append(f"<STATION>{station}</STATION><SENSOR>{sensor}</SENSOR><DATEFORMAT>YYYYMMDD</DATEFORMAT>")
            for ts, values in rows:
                v = values.get(s["key"])
                if v is None:
                    continue                    # MIS: a missing value is a missing line
                local = ts.astimezone(tz)
                lines.append(f"{local:%Y%m%d};{local:%H%M%S};{_fmt_number(v, dec[s['key']], '.')}")
    else:                                       # zrxp, always UTC
        station = f.get("station") or "0001"
        for s in series:
            cnr = s.get("sensor") or s["key"]
            lines.append(f"#REXCHANGE{station}.{cnr}|*|SANR{station}|*|SNAME{cfg['logger']['name']}|*|")
            lines.append(f"#CNR{cnr}|*|CNAME{s.get('column') or s['key']}|*|CUNIT{s.get('unit', '')}|*|RINVAL-777|*|")
            lines.append("#TZUTC|*|LAYOUT(timestamp,value)|*|ZRXPCREATORKasPar-IoT Logger Simulator|*|")
            for ts, values in rows:
                v = values.get(s["key"])
                text = "-777" if v is None else _fmt_number(v, dec[s["key"]], ".")
                lines.append(f"{ts.astimezone(timezone.utc):%Y%m%d%H%M%S} {text}")
    return nl.join(lines) + nl


def file_name(cfg: dict, rows: list, seq: int) -> str:
    tz = resolve_timezone(cfg["file"]["timezone"])
    start = rows[0][0].astimezone(tz) if rows else datetime.now(tz)
    end = rows[-1][0].astimezone(tz) if rows else start
    try:
        name = cfg["file"]["name_template"].format_map({"logger": cfg["logger"]["name"], "start": _Stamp(start),
                                                        "end": _Stamp(end), "seq": seq,
                                                        "ext": EXTENSIONS[cfg["file"]["format"]]})
    except (KeyError, ValueError, IndexError) as exc:
        raise SimError(f"file.name_template: {exc} (fields: logger, start, end, seq, ext)")
    return _sanitize(name)


def encode(text: str, cfg: dict) -> bytes:
    try:
        return text.encode(cfg["file"]["encoding"])
    except UnicodeEncodeError as exc:
        raise SimError(f"a character cannot be written as {cfg['file']['encoding']}: {exc}")


# ============================================================================ fingerprints
def sftp_fingerprint(key_bytes: bytes) -> str:
    """OpenSSH style SHA256 fingerprint of a host key (the form the device card shows)."""
    return "SHA256:" + base64.b64encode(hashlib.sha256(key_bytes).digest()).decode().rstrip("=")


def cert_fingerprint(der: bytes) -> str:
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))


def _normalize_fp(text: str) -> str:
    value = (text or "").strip()
    if value.upper().startswith("SHA256:"):
        value = value[7:]
    compact = value.replace(":", "").replace(" ", "")
    if re.fullmatch(r"[0-9A-Fa-f]{64}", compact):
        return "hex:" + compact.lower()
    return "b64:" + value.rstrip("=")


def same_fingerprint(a: str, b: str) -> bool:
    return bool(a and b) and _normalize_fp(a) == _normalize_fp(b)


# ============================================================================ upload
class Uploader:
    """One connection to the inbox; use as a context manager."""

    def __init__(self, cfg: dict, password: str, confirm_fingerprint=None):
        self.cfg = cfg
        self.p = cfg["platform"]
        self.password = password
        self.confirm_fingerprint = confirm_fingerprint   # callable(kind, fingerprint) -> bool, or None
        self.new_fingerprint: str | None = None

    def _check(self, kind: str, actual: str) -> None:
        field = f"{kind}_fingerprint"
        expected = self.p.get(field) or ""
        if expected:
            if not same_fingerprint(expected, actual):
                raise SimError(f"the {kind.upper()} identity of {self.p['host']} does not match!\n"
                               f"  expected: {expected}\n  server:   {actual}\n"
                               "Compare with the device card in KasPar-IoT. If the inbox was reinstalled, set the new "
                               f"platform.{field}; otherwise do not connect.")
            return
        if self.confirm_fingerprint and self.confirm_fingerprint(kind, actual):
            self.new_fingerprint = actual
            return
        if self.p.get("trust_on_first_use"):
            log.warning("%s fingerprint not set; trusting %s (trust_on_first_use)", kind.upper(), actual)
            self.new_fingerprint = actual
            return
        raise SimError(f"the {kind.upper()} fingerprint is not set. The server says:\n  {actual}\n"
                       f"Check it on the device card in KasPar-IoT and put it in platform.{field}.")

    def __enter__(self):
        if self.p["protocol"] == "sftp":
            self._open_sftp()
        else:
            self._open_ftps()
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    # ---------------------------------------------------------------- SFTP
    def _open_sftp(self):
        try:
            import paramiko
        except ImportError:
            raise SimError("SFTP needs paramiko: pip install -r requirements.txt")
        timeout = self.p["timeout_s"]
        try:
            sock = socket.create_connection((self.p["host"], self.p["port"]), timeout=timeout)
        except OSError as exc:
            raise SimError(f"cannot reach {self.p['host']}:{self.p['port']} ({exc}); check host, port and firewall")
        self.transport = paramiko.Transport(sock)
        self.transport.banner_timeout = timeout
        try:
            self.transport.start_client(timeout=timeout)
            self._check("sftp", sftp_fingerprint(self.transport.get_remote_server_key().asbytes()))
            self.transport.auth_password(self.p["username"], self.password)
        except paramiko.AuthenticationException:
            self.close()
            raise SimError("login refused: wrong username (= device key) or password, the device is not active, or "
                           "the account is locked (the device card shows it)")
        except paramiko.SSHException as exc:
            self.close()
            raise SimError(f"SFTP: {exc}")
        self.sftp = paramiko.SFTPClient.from_transport(self.transport)
        self.sftp.get_channel().settimeout(timeout)

    def _remote(self, name: str) -> str:
        base = (self.p.get("remote_dir") or "/").rstrip("/")
        return f"{base}/{name}" if base else f"/{name}"

    # ---------------------------------------------------------------- FTPS
    def _open_ftps(self):
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE           # self-signed: the identity is the pinned fingerprint
        self.ftp = ftplib.FTP_TLS(context=context, timeout=self.p["timeout_s"])
        try:
            self.ftp.connect(self.p["host"], self.p["port"])
            self.ftp.auth()
            self._check("ftps", cert_fingerprint(self.ftp.sock.getpeercert(binary_form=True)))
            self.ftp.login(self.p["username"], self.password)
            self.ftp.prot_p()
            self.ftp.set_pasv(True)
            base = self.p.get("remote_dir") or "/"
            if base not in ("", "/"):
                self.ftp.cwd(base)
        except ftplib.error_perm as exc:
            self.close()
            text = str(exc)
            if text.startswith("530"):
                raise SimError("login refused: wrong username (= device key) or password, the device is not active, "
                               "or the account is locked (the device card shows it)")
            raise SimError(f"FTPS: {text}")
        except (OSError, EOFError, ftplib.Error) as exc:
            self.close()
            raise SimError(f"FTPS {self.p['host']}:{self.p['port']}: {exc}; check host, port, firewall and the passive ports")

    # ---------------------------------------------------------------- common
    def listdir(self) -> list[str]:
        if self.p["protocol"] == "sftp":
            return sorted(self.sftp.listdir(self.p.get("remote_dir") or "/"))
        return sorted(self.ftp.nlst())

    def upload(self, name: str, data: bytes) -> None:
        """Uploads as <name>.part and renames: the platform ignores *.part until the file is complete."""
        part = name + ".part"
        try:
            if self.p["protocol"] == "sftp":
                self.sftp.putfo(io.BytesIO(data), self._remote(part), confirm=True)
                try:
                    self.sftp.posix_rename(self._remote(part), self._remote(name))
                except IOError:
                    self.sftp.rename(self._remote(part), self._remote(name))
            else:
                self.ftp.storbinary(f"STOR {part}", io.BytesIO(data))
                self.ftp.rename(part, name)
        except (OSError, EOFError, ftplib.Error) as exc:
            raise SimError(f"upload of {name} failed: {exc}")

    def close(self):
        for attr in ("sftp", "transport"):
            obj = getattr(self, attr, None)
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
                setattr(self, attr, None)
        ftp = getattr(self, "ftp", None)
        if ftp is not None:
            try:
                ftp.quit()
            except Exception:
                try:
                    ftp.close()
                except Exception:
                    pass
            self.ftp = None


# ============================================================================ simulator
def _iso(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class Simulator:
    def __init__(self, cfg: dict, cfg_path: Path, interactive: bool = False, dry_run: bool = False,
                 rng: random.Random | None = None, clock=None):
        self.cfg = cfg
        self.cfg_path = cfg_path
        self.interactive = interactive
        self.dry_run = dry_run
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.base = cfg_path.parent
        self.state_path = self._path(cfg["logger"]["state_file"])
        self.state = self._load_state()
        self.gen = Generator(cfg, self.state, rng)
        self._password: str | None = None

    # ---------------------------------------------------------------- state
    def _path(self, name: str) -> Path:
        path = Path(name)
        return path if path.is_absolute() else self.base / path

    @staticmethod
    def _fresh_state() -> dict:
        return {"last_ts": None, "pending": [], "series_state": {}, "record": 0, "seq": 0, "files_sent": 0,
                "values_sent": 0, "last_upload": None}

    def _load_state(self) -> dict:
        if self.state_path.exists():
            try:
                state = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(state, dict):
                    return {**self._fresh_state(), **state}
            except (OSError, json.JSONDecodeError):
                log.warning("state file %s is not readable; starting fresh", self.state_path)
        return self._fresh_state()

    def save_state(self) -> None:
        tmp = self.state_path.with_name(self.state_path.name + ".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.state_path)

    def reset_state(self) -> None:
        self.state.clear()
        self.state.update(self._fresh_state())
        self.gen.state = self.state.setdefault("series_state", {})
        self.save_state()

    # ---------------------------------------------------------------- time
    @property
    def interval(self) -> timedelta:
        return timedelta(seconds=round(self.cfg["timing"]["interval_min"] * 60))

    @property
    def upload_every(self) -> timedelta:
        return timedelta(seconds=round(self.cfg["timing"]["upload_every_min"] * 60))

    def _floor(self, ts: datetime, step: timedelta) -> datetime:
        seconds = int(step.total_seconds())
        epoch = int(ts.timestamp())
        return datetime.fromtimestamp(epoch - epoch % seconds, tz=timezone.utc)

    def sample_times(self, after: datetime, until: datetime) -> list[datetime]:
        """Measurement times t with after < t <= until, on the interval grid."""
        first = self._floor(after, self.interval) + self.interval
        out = []
        t = first
        while t <= until:
            out.append(t)
            t += self.interval
        return out

    def next_upload_at(self, now: datetime) -> datetime:
        return self._floor(now, self.upload_every) + self.upload_every + timedelta(
            seconds=self.cfg["timing"].get("upload_delay_s", 0))

    # ---------------------------------------------------------------- rows
    def make_rows(self, times: list[datetime]) -> list[tuple[datetime, dict]]:
        rows = [(t, self.gen.row(t)) for t in times]
        dup = self.cfg["anomalies"]["duplicate_row_pct"]
        if dup:
            out = []
            for row in rows:
                out.append(row)
                if self.gen.rng.random() * 100 < dup:
                    out.append((row[0], dict(row[1])))
            rows = out
        return rows

    def _pending_rows(self) -> list[tuple[datetime, dict]]:
        return [(_parse_iso(t), v) for t, v in self.state.get("pending", [])]

    def _set_pending(self, rows) -> None:
        limit = int(self.cfg["timing"].get("max_pending_rows", 20000))
        if len(rows) > limit:
            log.warning("logger memory full: %d rows waiting, the oldest %d are dropped", len(rows), len(rows) - limit)
            rows = rows[-limit:]
        self.state["pending"] = [[_iso(t), v] for t, v in rows]

    def collect(self, now: datetime | None = None) -> int:
        """Makes the measurements that are due and adds them to the rows waiting for upload."""
        now = now or self.clock()
        last = _parse_iso(self.state["last_ts"]) if self.state.get("last_ts") else None
        if last is None:
            last = self._floor(now, self.interval)
            self.state["last_ts"] = _iso(last)
            log.info("first start: measuring from %s on (no history; use 'backfill' for that)", _iso(last))
            return 0
        times = self.sample_times(last, now)
        if not times:
            return 0
        rows = self._pending_rows() + self.make_rows(times)
        self._set_pending(rows)
        self.state["last_ts"] = _iso(times[-1])
        return len(times)

    # ---------------------------------------------------------------- files and upload
    def password(self) -> str:
        if self._password is not None:
            return self._password
        p = self.cfg["platform"]
        value = p.get("password") or os.environ.get(p.get("password_env") or "", "")
        if not value and self.interactive:
            value = getpass.getpass(f"Inbox password of {p['username'] or '(username not set)'}: ")
        if not value:
            raise SimError(f"no password: set platform.password, the environment variable {p.get('password_env')}, "
                           "or run from the menu")
        self._password = value
        return value

    def _confirm(self, kind: str, fingerprint: str) -> bool:
        if not self.interactive:
            return False
        print(f"\nThe {kind.upper()} server {self.cfg['platform']['host']} identifies itself with:\n  {fingerprint}")
        print("Compare it with the fingerprint on the device card in KasPar-IoT (Αρχεία datalogger → Θυρίδα).")
        return input("Is it the same? Trust and save it [y/N]: ").strip().lower() in ("y", "yes", "ν", "ναι")

    def _remember_fingerprint(self, up: Uploader) -> None:
        if up.new_fingerprint:
            self.cfg["platform"][f"{self.cfg['platform']['protocol']}_fingerprint"] = up.new_fingerprint
            save_config(self.cfg_path, self.cfg)
            log.info("fingerprint saved to %s", self.cfg_path.name)

    def build_files(self, rows, per_day: bool = False) -> list[tuple[str, bytes, int]]:
        """[(name, bytes, values)] for these rows; per_day splits by local date (backfill)."""
        if not rows:
            return []
        groups: list[list] = []
        if per_day:
            tz = resolve_timezone(self.cfg["file"]["timezone"])
            current_day = None
            for row in rows:
                day = row[0].astimezone(tz).date()
                if day != current_day:
                    groups.append([])
                    current_day = day
                groups[-1].append(row)
        else:
            groups = [rows]
        files = []
        for group in groups:
            self.state["seq"] = self.state.get("seq", 0) + 1
            record = self.state.get("record", 0) + 1
            text = render(group, self.cfg, record_start=record)
            self.state["record"] = record + len(group) - 1
            values = sum(1 for _, v in group for x in v.values() if x is not None)
            files.append((file_name(self.cfg, group, self.state["seq"]), encode(text, self.cfg), values))
        return files

    def deliver(self, files: list[tuple[str, bytes, int]]) -> int:
        """Uploads (or, with --dry-run, writes) the files in order; returns how many were delivered."""
        if not files:
            return 0
        if self.dry_run:
            out = self._path(self.cfg["logger"]["output_dir"])
            out.mkdir(parents=True, exist_ok=True)
            for name, data, values in files:
                (out / name).write_bytes(data)
                log.info("written %s (%d bytes, %d values) [dry run]", out / name, len(data), values)
            return len(files)
        done = 0
        with Uploader(self.cfg, self.password(), self._confirm) as up:
            self._remember_fingerprint(up)
            for name, data, values in files:
                up.upload(name, data)
                done += 1
                self.state["files_sent"] = self.state.get("files_sent", 0) + 1
                self.state["values_sent"] = self.state.get("values_sent", 0) + values
                log.info("uploaded %s (%d bytes, %d values)", name, len(data), values)
        return done

    def flush(self) -> bool:
        """Uploads every waiting row as one file. On failure the rows stay for the next try."""
        rows = self._pending_rows()
        if not rows:
            log.info("nothing to upload yet")
            return True
        seq, record = self.state.get("seq", 0), self.state.get("record", 0)
        files = self.build_files(rows)
        try:
            self.deliver(files)
        except SimError:
            self.state["seq"], self.state["record"] = seq, record       # the same file next time
            raise
        self.state["pending"] = []
        self.state["last_upload"] = _iso(self.clock())
        self.save_state()
        return True

    # ---------------------------------------------------------------- commands
    def once(self) -> None:
        now = self.clock()
        if not self.state.get("last_ts"):
            start = now - self.upload_every
            self.state["last_ts"] = _iso(self._floor(start, self.interval))
        self.collect(now)
        self.save_state()
        self.flush()

    def backfill(self, days: float) -> None:
        now = self.clock()
        start = now - timedelta(days=days)
        times = self.sample_times(start, now)
        if not times:
            raise SimError("no measurement times in that period")
        last = _parse_iso(self.state["last_ts"]) if self.state.get("last_ts") else None
        if last and last > times[0]:
            log.info("note: the period overlaps rows already made; the platform keeps the first value of a time")
        rows = self.make_rows(times)
        files = self.build_files(rows, per_day=True)
        log.info("backfill: %d measurements from %s to %s in %d file(s)", len(times), _iso(times[0]), _iso(times[-1]),
                 len(files))
        self.deliver(files)
        if not last or last < times[-1]:
            self.state["last_ts"] = _iso(times[-1])
        self.save_state()

    def preview(self, rows_count: int | None = None) -> str:
        n = rows_count or max(1, int(self.upload_every / self.interval))
        now = self.clock()
        times = self.sample_times(now - self.interval * n, now)
        state_copy = copy.deepcopy(self.state)
        try:
            rows = self.make_rows(times)
            text = render(rows, self.cfg, record_start=self.state.get("record", 0) + 1)
            name = file_name(self.cfg, rows, self.state.get("seq", 0) + 1)
        finally:
            self.state.clear()
            self.state.update(state_copy)
            self.gen.state = self.state.setdefault("series_state", {})
        return f"--- {name} ---\n{text}"

    def test(self) -> list[str]:
        with Uploader(self.cfg, self.password(), self._confirm) as up:
            self._remember_fingerprint(up)
            return up.listdir()

    def run(self, stop_after: float | None = None) -> None:
        """Live: measure on the grid, upload every upload_every_min; Ctrl+C stops (the state is saved)."""
        t = self.cfg["timing"]
        log.info("live: %s every %s min, upload every %s min to %s (%s); Ctrl+C to stop", self.cfg["logger"]["name"],
                 t["interval_min"], t["upload_every_min"],
                 "the output folder" if self.dry_run else f"{self.cfg['platform']['host']}:{self.cfg['platform']['port']}",
                 self.cfg["file"]["format"])
        started = time.monotonic()
        backoff = 60.0
        retry_at = None
        next_upload = self.next_upload_at(self.clock())
        try:
            while True:
                now = self.clock()
                made = self.collect(now)
                if made:
                    log.debug("%d new measurement(s), %d row(s) waiting", made, len(self.state["pending"]))
                    self.save_state()
                due = now >= next_upload and (retry_at is None or now >= retry_at)
                if due and self.state.get("pending"):
                    try:
                        self.flush()
                        backoff, retry_at = 60.0, None
                    except SimError as exc:
                        log.error("%s; %d row(s) kept, next try in %d s", exc, len(self.state["pending"]), backoff)
                        retry_at = now + timedelta(seconds=backoff)
                        backoff = min(backoff * 2, 900.0)
                        self.save_state()
                if now >= next_upload and retry_at is None:
                    next_upload = self.next_upload_at(now)
                if stop_after is not None and time.monotonic() - started >= stop_after:
                    break
                next_sample = self._floor(now, self.interval) + self.interval
                wake = min(next_sample, next_upload, retry_at or next_upload)
                time.sleep(max(0.5, min(30.0, (wake - self.clock()).total_seconds() + 0.2)))
        except KeyboardInterrupt:
            log.info("stopped; %d row(s) waiting are kept for the next run", len(self.state.get("pending", [])))
        finally:
            self.save_state()


# ============================================================================ interactive menu
def _ask(prompt: str, default=None, cast=str, choices=None):
    while True:
        shown = "" if default in (None, "") else f" [{default}]"
        text = input(f"{prompt}{shown}: ").strip()
        if not text:
            if default is None:
                print("  a value is needed")
                continue
            return default
        try:
            value = cast(text)
        except ValueError:
            print("  not a valid value")
            continue
        if choices and value not in choices:
            print(f"  one of: {', '.join(map(str, choices))}")
            continue
        return value


def _optional_float(text: str):
    return None if text.strip().lower() in ("-", "none", "") else float(text)


def _menu_platform(cfg: dict) -> None:
    p = cfg["platform"]
    old = p["protocol"]
    p["protocol"] = _ask("Protocol (sftp / ftps)", p["protocol"], str.lower, PROTOCOLS)
    if p["protocol"] != old and p["port"] == DEFAULT_PORTS[old]:
        p["port"] = DEFAULT_PORTS[p["protocol"]]
    p["host"] = _ask("Host of the platform (name or IP)", p["host"])
    p["port"] = _ask("Port", p["port"], int)
    p["username"] = _ask("Username (= device key, shown on the device card)", p["username"] or None)
    print("Password: leave empty to be asked at every start, or set the environment variable "
          f"{p['password_env']} (recommended). Saving it in the settings file keeps it in plain text.")
    if _ask("Save the password in the settings file? (y/n)", "n", str.lower, ("y", "n")) == "y":
        p["password"] = getpass.getpass("Password: ")
    else:
        p["password"] = ""
    field = f"{p['protocol']}_fingerprint"
    print("Fingerprint: from the device card (Αρχεία datalogger → Θυρίδα SFTP / FTPS). Empty = you will be asked to "
          "confirm it at the first connection.")
    p[field] = _ask(f"{p['protocol'].upper()} fingerprint", p.get(field) or "-", str)
    if p[field] == "-":
        p[field] = ""


def _menu_file(cfg: dict) -> None:
    f = cfg["file"]
    for i, fmt in enumerate(FORMATS, 1):
        print(f"  {i}) {fmt:8} {FORMAT_LABELS[fmt]}")
    choice = _ask("Format", str(FORMATS.index(f["format"]) + 1), str, [str(i) for i in range(1, len(FORMATS) + 1)])
    f["format"] = FORMATS[int(choice) - 1]
    if f["format"] == "csv":
        f["delimiter"] = _ask('Delimiter (";" "," "tab" "|")', "tab" if f["delimiter"] == "\t" else f["delimiter"],
                              lambda s: "\t" if s.lower() == "tab" else s, [";", ",", "\t", "|"])
        f["decimal"] = _ask('Decimal mark ("." or ",")', f["decimal"], str, [".", ","])
        f["time_column"] = _ask("Name of the time column", f["time_column"])
        print("Time format: a strftime pattern (e.g. %Y-%m-%d %H:%M:%S or %d/%m/%Y %H:%M), iso or epoch.")
        f["time_format"] = _ask("Time format", f["time_format"])
    if f["format"] in ("toa5", "mis", "zrxp"):
        f["station"] = _ask("Station id / name written in the file", f["station"])
    if f["format"] != "zrxp":
        print("Time zone of the times in the file. It must match the setting of the device profile in KasPar-IoT. "
              "Loggers usually keep winter time all year: +02:00.")
        f["timezone"] = _ask("Time zone (+02:00, UTC, Europe/Athens)", f["timezone"])
    f["name_template"] = _ask("File name template (fields logger, start, end, seq, ext)", f["name_template"])


def _menu_series_edit(s: dict) -> dict:
    s["key"] = _ask("Key (column name; letters, digits, _ . : -)", s.get("key"))
    s["unit"] = _ask("Unit (for your notes and TOA5/ZRXP)", s.get("unit", "-"))
    if s["unit"] == "-":
        s["unit"] = ""
    for i, name in enumerate(PATTERNS, 1):
        print(f"  {i}) {name:12} {PATTERN_HELP[name]}")
    names = list(PATTERNS)
    current = str(names.index(s["pattern"]) + 1) if s.get("pattern") in PATTERNS else "1"
    s["pattern"] = names[int(_ask("Pattern", current, str, [str(i) for i in range(1, len(names) + 1)])) - 1]
    for name, default, help_text in PATTERNS[s["pattern"]]:
        s[name] = _ask(f"  {name} ({help_text})", s.get(name, default), type(default) if not isinstance(default, int) else int)
    s["decimals"] = _ask("Decimals", s.get("decimals", 2), int)
    s["min"] = _ask("Minimum (- = none)", "-" if s.get("min") is None else s["min"], _optional_float)
    s["max"] = _ask("Maximum (- = none)", "-" if s.get("max") is None else s["max"], _optional_float)
    for k in ("min", "max"):
        if s[k] == "-":
            s[k] = None
    allowed = {"key", "unit", "pattern", "decimals", "min", "max", "column", "sensor"} | {n for n, _, _ in PATTERNS[s["pattern"]]}
    return {k: v for k, v in s.items() if k in allowed}


def _menu_series(cfg: dict) -> None:
    while True:
        print("\nSeries:")
        for i, s in enumerate(cfg["series"], 1):
            params = ", ".join(f"{n}={s.get(n)}" for n, _, _ in PATTERNS[s["pattern"]])
            print(f"  {i}) {s['key']} [{s.get('unit', '')}] {s['pattern']} ({params}) min={s.get('min')} max={s.get('max')}")
        action = _ask("a = add, e N = edit, r N = remove, Enter = back", "", str).lower()
        if not action:
            return
        try:
            if action == "a":
                cfg["series"].append(_menu_series_edit({"pattern": "random_walk"}))
            elif action[0] in "er":
                index = int(action[1:].strip()) - 1
                if not 0 <= index < len(cfg["series"]):
                    raise ValueError
                if action[0] == "e":
                    cfg["series"][index] = _menu_series_edit(dict(cfg["series"][index]))
                elif len(cfg["series"]) > 1:
                    cfg["series"].pop(index)
                else:
                    print("  at least one series is needed")
        except ValueError:
            print("  e.g. 'e 2' or 'r 3'")


def _menu_timing(cfg: dict) -> None:
    t = cfg["timing"]
    t["interval_min"] = _ask("Measure every (minutes)", t["interval_min"], float)
    t["upload_every_min"] = _ask("Upload every (minutes)", t["upload_every_min"], float)
    t["upload_delay_s"] = _ask("Upload delay after the hour (seconds)", t["upload_delay_s"], int)
    for name in ("interval_min", "upload_every_min"):
        if float(t[name]).is_integer():
            t[name] = int(t[name])


def _menu_anomalies(cfg: dict) -> None:
    a = cfg["anomalies"]
    print("Anomalies make the data look like a real field station, to test quality rules and alarms (0 = none).")
    a["gap_pct"] = _ask("Missing values (% of values)", a["gap_pct"], float)
    a["spike_pct"] = _ask("Spikes (% of values)", a["spike_pct"], float)
    a["spike_factor"] = _ask("Spike size (x a quarter of min..max)", a["spike_factor"], float)
    a["duplicate_row_pct"] = _ask("Duplicate rows (% of rows)", a["duplicate_row_pct"], float)


def menu(cfg_path: Path, dry_run: bool) -> int:
    if not cfg_path.exists():
        save_config(cfg_path, DEFAULT_CONFIG)
        print(f"Created {cfg_path} with example settings.")
    while True:
        try:
            cfg = load_config(cfg_path)
            problem = None
        except SimError as exc:
            cfg, problem = None, str(exc)
        print(f"\n=== KasPar-IoT Logger Simulator {VERSION} === {cfg_path}")
        if problem:
            print(f"  ! {problem}")
            print("  Fix the file and press Enter, or Q to quit.")
            if input("> ").strip().lower() == "q":
                return 1
            continue
        p, f, t = cfg["platform"], cfg["file"], cfg["timing"]
        print(f"  logger {cfg['logger']['name']} · {p['protocol'].upper()} {p['username'] or '?'}@{p['host']}:{p['port']}"
              f" · {f['format']} · every {t['interval_min']} min, upload every {t['upload_every_min']} min"
              f" · {len(cfg['series'])} series{' · DRY RUN' if dry_run else ''}")
        print(" 1) Platform and account      2) File format        3) Series")
        print(" 4) Timing                    5) Anomalies          6) Test connection")
        print(" 7) Preview the next file     8) Upload once now    9) Backfill (history)")
        print(" 10) Run live                 11) Logger name       12) Reset state    Q) Quit")
        choice = input("> ").strip().lower()
        if choice in ("q", "quit", "exit"):
            return 0
        try:
            if choice in ("1", "2", "3", "4", "5", "11"):
                {"1": _menu_platform, "2": _menu_file, "3": _menu_series, "4": _menu_timing,
                 "5": _menu_anomalies,
                 "11": lambda c: c["logger"].__setitem__("name", _sanitize(_ask("Logger name", c["logger"]["name"])))
                 }[choice](cfg)
                validate_config(cfg)
                save_config(cfg_path, cfg)
                print("  saved")
                continue
            sim = Simulator(cfg, cfg_path, interactive=True, dry_run=dry_run)
            if choice == "6":
                names = sim.test()
                print(f"  connected and logged in. Files in the folder: {', '.join(names) or '(none)'}")
            elif choice == "7":
                print(sim.preview())
            elif choice == "8":
                sim.once()
            elif choice == "9":
                days = _ask("Days of history", 7.0, float)
                sim.backfill(days)
            elif choice == "10":
                sim.run()
            elif choice == "12":
                if _ask("Forget the last time, the waiting rows and the counters? (y/n)", "n", str.lower, ("y", "n")) == "y":
                    sim.reset_state()
                    print("  state reset")
        except SimError as exc:
            print(f"  ! {exc}")
        except (KeyboardInterrupt, EOFError):
            print()


# ============================================================================ main
def setup_logging(cfg: dict | None, base: Path, verbose: bool) -> None:
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    root.addHandler(console)
    if cfg and cfg["logger"].get("log_file"):
        path = Path(cfg["logger"]["log_file"])
        path = path if path.is_absolute() else base / path
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(fmt)
        root.addHandler(handler)
    logging.getLogger("paramiko").setLevel(logging.WARNING)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KasPar-IoT Logger Simulator: a virtual datalogger for the SFTP / FTPS inbox.")
    parser.add_argument("command", nargs="?", default="menu",
                        choices=["menu", "run", "once", "backfill", "preview", "test", "init"])
    parser.add_argument("days", nargs="?", type=float, help="days of history (backfill)")
    parser.add_argument("--config", default=None, help="settings file (default logger-sim.json next to the program)")
    parser.add_argument("--dry-run", action="store_true", help="write the files to the output folder, do not upload")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)

    here = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    cfg_path = Path(args.config).resolve() if args.config else here / "logger-sim.json"
    try:
        if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
            sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass

    if args.command == "init":
        if cfg_path.exists():
            print(f"{cfg_path} exists already; not overwritten")
            return 1
        save_config(cfg_path, DEFAULT_CONFIG)
        print(f"written {cfg_path}")
        return 0
    if args.command == "menu":
        setup_logging(None, cfg_path.parent, args.verbose)
        try:
            return menu(cfg_path, args.dry_run)
        except (KeyboardInterrupt, EOFError):
            print()
            return 0
    try:
        cfg = load_config(cfg_path)
        setup_logging(cfg, cfg_path.parent, args.verbose)
        sim = Simulator(cfg, cfg_path, interactive=sys.stdin.isatty(), dry_run=args.dry_run)
        if args.command == "run":
            sim.run()
        elif args.command == "once":
            sim.once()
        elif args.command == "backfill":
            if not args.days or args.days <= 0:
                raise SimError("backfill needs the number of days, e.g. backfill 7")
            sim.backfill(args.days)
        elif args.command == "preview":
            print(sim.preview())
        elif args.command == "test":
            names = sim.test()
            print(f"connected and logged in. Files in the folder: {', '.join(names) or '(none)'}")
        return 0
    except SimError as exc:
        log.error("%s", exc) if logging.getLogger().handlers else print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
