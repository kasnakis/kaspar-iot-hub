#!/usr/bin/env python3
"""KasPar-IoT Logger Simulator: εικονικός datalogger που γράφει αρχεία δεδομένων και τα ανεβάζει στη θυρίδα SFTP / FTPS
μιας πλατφόρμας KasPar-IoT, όπως ένας πραγματικός logger στο πεδίο.

Τι κάνει
  * Κάθε `interval_min` λεπτά «μετρά» τις χρονοσειρές που ορίζετε (ημερήσιος κύκλος, τυχαίος περίπατος, βροχή σε
    επεισόδια, σταθερή, ημιτονοειδής, βηματική, μετρητής, τυχαία), προαιρετικά με κενά, ακραίες τιμές και διπλές γραμμές.
  * Κάθε `upload_every_min` λεπτά γράφει ένα αρχείο με τις νέες γραμμές και το ανεβάζει στη θυρίδα της συσκευής.
    Αν η αποστολή αποτύχει, κρατά τις γραμμές και τις στέλνει με το επόμενο αρχείο (store and forward).
  * Μορφές: γενικό CSV, HYDRAS 3 CSV, Campbell TOA5, OTT MIS, Kisters ZRXP: οι έτοιμες ρυθμίσεις του προφίλ
    «Αρχείο datalogger» της KasPar-IoT.
  * Ανεβάζει ως <όνομα>.part και μετονομάζει στο τέλος, ώστε η πλατφόρμα να μη διαβάσει ποτέ μισό αρχείο.
  * Ελέγχει την ταυτότητα του server: fingerprint του κλειδιού SSH (SFTP) ή SHA-256 του πιστοποιητικού (FTPS),
    όπως τα δείχνει η κάρτα της συσκευής.

Χρήση
  kaspar_logger_sim.py                    μενού (ρυθμίσεις στο logger-sim.json δίπλα στο πρόγραμμα)
  kaspar_logger_sim.py run                ζωντανή λειτουργία μέχρι Ctrl+C
  kaspar_logger_sim.py once               αποστολή των γραμμών που περιμένουν και έξοδος
  kaspar_logger_sim.py backfill 7         ιστορικό 7 ημερών (ένα αρχείο ανά ημέρα) και έξοδος
  kaspar_logger_sim.py preview            το επόμενο αρχείο, χωρίς αποστολή
  kaspar_logger_sim.py test               σύνδεση, έλεγχος fingerprint, login, λίστα φακέλου
  kaspar_logger_sim.py init               γράφει ένα logger-sim.json με παράδειγμα
  επιλογές: --config ΑΡΧΕΙΟ   --dry-run (αρχεία στον φάκελο out αντί για αποστολή)   --verbose

Άδεια: MIT. Μέρος του kaspar-iot-hub (tools/KasparIoT_Logger_Simulator).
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

VERSION = "1.1.0"
log = logging.getLogger("logger-sim")

TELEMETRY_KEY = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
FORMATS = ("csv", "hydras3", "toa5", "mis", "zrxp")
FORMAT_LABELS = {
    "csv": "Γενικό CSV (διαχωριστικό, δεκαδικό και μορφή χρόνου της επιλογής σας)",
    "hydras3": "HYDRAS 3 CSV export (Date;…): preset «HYDRAS 3 · CSV export»",
    "toa5": "Campbell Scientific TOA5 (.dat): preset «Campbell Scientific · TOA5»",
    "mis": "OTT MIS: preset «OTT · MIS»",
    "zrxp": "Kisters ZRXP: preset «Kisters · ZRXP» (χρόνοι σε UTC)",
}
EXTENSIONS = {"csv": "csv", "hydras3": "csv", "toa5": "dat", "mis": "mis", "zrxp": "zrx"}
PROTOCOLS = ("sftp", "ftps")
DEFAULT_PORTS = {"sftp": 2222, "ftps": 2121}
YES = ("y", "yes", "ν", "ναι", "nai")

PATTERNS = {
    # όνομα: [(παράμετρος, προεπιλογή, εξήγηση)]
    "daily_cycle": [("mean", 15.0, "μέση τιμή"),
                    ("amplitude", 5.0, "μισή διαφορά ημέρας/νύχτας· αρνητικό = χαμηλότερο το απόγευμα, π.χ. υγρασία"),
                    ("peak_hour", 15.0, "τοπική ώρα της μέγιστης τιμής"),
                    ("noise", 0.3, "τυχαίος θόρυβος (τυπική απόκλιση)")],
    "random_walk": [("start", 1.0, "πρώτη τιμή"), ("step", 0.02, "τυπική μεταβολή ανά μέτρηση")],
    "rain": [("probability", 0.03, "πιθανότητα να αρχίσει βροχή σε μια μέτρηση (0..1)"),
             ("max_rate", 2.0, "μέγιστη τιμή κατά τη βροχή"), ("event_len", 6, "τυπική διάρκεια (μετρήσεις)")],
    "constant": [("value", 12.6, "τιμή"), ("noise", 0.02, "τυχαίος θόρυβος (τυπική απόκλιση)")],
    "sine": [("mean", 0.0, "μέση τιμή"), ("amplitude", 1.0, "πλάτος"), ("period_min", 60.0, "περίοδος σε λεπτά"),
             ("noise", 0.0, "τυχαίος θόρυβος (τυπική απόκλιση)")],
    "step": [("low", 0.0, "χαμηλή τιμή"), ("high", 1.0, "υψηλή τιμή"), ("every", 6, "μετρήσεις σε κάθε επίπεδο")],
    "counter": [("start", 0.0, "πρώτη τιμή"), ("increment", 1.0, "προσθέτει σε κάθε μέτρηση")],
    "uniform": [],
}
PATTERN_HELP = {
    "daily_cycle": "ημερήσιος κύκλος (θερμοκρασία αέρα, υγρασία, ακτινοβολία)",
    "random_walk": "αργές τυχαίες μεταβολές (στάθμη, υγρασία εδάφους, πίεση)",
    "rain": "βροχή: συνήθως 0, κάποιες φορές μερικές μετρήσεις με βροχή",
    "constant": "σχεδόν σταθερή (τάση μπαταρίας, σημείο ρύθμισης)",
    "sine": "ημιτονοειδής με περίοδο σε λεπτά",
    "step": "εναλλάσσεται ανάμεσα σε δύο επίπεδα (αντλία on/off, θυρόφραγμα)",
    "counter": "πάντα αυξάνεται (αθροιστική βροχή, ενέργεια, παλμοί)",
    "uniform": "τυχαίες τιμές ανάμεσα σε min και max",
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
        "format": "hydras3",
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

HELP_TEXT = """
Τι είναι
  Ένας εικονικός datalogger. Μετρά τις χρονοσειρές που ορίζετε, γράφει αρχεία όπως ένας πραγματικός logger και τα
  ανεβάζει στη θυρίδα SFTP / FTPS μιας συσκευής της KasPar-IoT.

Βήματα στην KasPar-IoT (μία φορά)
  1. Η θυρίδα είναι ανοιχτή στον server (εντολή «kaspar-iot inbox») και η θύρα της ανοιχτή στο firewall
     (SFTP 2222· FTPS 2121 και όλο το passive εύρος).
  2. Συσκευές → Προφίλ συσκευών → Νέο προφίλ, μορφή «Αρχείο datalogger». Στις «Έτοιμες ρυθμίσεις» διαλέξτε αυτή
     που ταιριάζει με τη μορφή του προσομοιωτή (επιλογή 2 του μενού):
       hydras3 → «HYDRAS 3 · CSV export»       toa5 → «Campbell Scientific · TOA5» (+ ζώνη ώρας +02:00)
       mis     → «OTT · MIS» (+ ζώνη +02:00)    zrxp → «Kisters · ZRXP»
       csv     → ίδιο διαχωριστικό, δεκαδικό, μορφή και ζώνη χρόνου με τον προσομοιωτή
     Δοκιμάστε με ένα αρχείο του προσομοιωτή (επιλογή 9 με --dry-run) στη «Δοκιμή με δείγμα» και αποθηκεύστε.
  3. Σταθμός → Διαχείριση → Συσκευές → Νέα συσκευή με αυτό το προφίλ, ενεργή.
  4. Κάρτα της συσκευής → «Αρχεία datalogger» → «Θυρίδα SFTP / FTPS» → «Δημιουργία λογαριασμού». Κρατήστε τον
     χρήστη (= κλειδί της συσκευής), τον κωδικό (φαίνεται μία φορά) και το fingerprint.

Βήματα εδώ
  1) Πλατφόρμα: host (μόνο το όνομα, π.χ. kaspar-iot.com, χωρίς https://), χρήστης, fingerprint.
     Κωδικός: καλύτερα σε μεταβλητή περιβάλλοντος, πριν ξεκινήσετε το πρόγραμμα:
         $env:KASPAR_INBOX_PASSWORD = 'ο-κωδικός'
  2) Μορφή αρχείου (ίδια με το προφίλ).        3) Χρονοσειρές (κλειδιά = ονόματα στηλών).
  6) Δοκιμή σύνδεσης.   9) Ιστορικό ημερών.   10) Ζωντανή λειτουργία.

Μετά το πρώτο αρχείο, στην κάρτα της συσκευής: «Κλειδιά χωρίς κανάλι» → ένα κανάλι ανά κλειδί προς τη χρονοσειρά του
σταθμού → «Επανεπεξεργασία» για τα αρχεία που ήρθαν πριν από τα κανάλια.

Με --dry-run τίποτα δεν στέλνεται: τα αρχεία γράφονται στον φάκελο «out» (για τη «Δοκιμή με δείγμα» του προφίλ).
"""


class SimError(Exception):
    """Πρόβλημα που διορθώνει ο χρήστης (ρυθμίσεις, σύνδεση, fingerprint)."""


# ============================================================================ ρυθμίσεις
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
        raise SimError(f"το {path} δεν υπάρχει: τρέξτε «init» ή ανοίξτε το μενού για να δημιουργηθεί")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise SimError(f"{path}: δεν είναι έγκυρο JSON (γραμμή {exc.lineno}, στήλη {exc.colno}): {exc.msg}")
    if not isinstance(data, dict):
        raise SimError(f"{path}: οι ρυθμίσεις πρέπει να είναι αντικείμενο JSON")
    cfg = _merge(DEFAULT_CONFIG, {k: v for k, v in data.items() if k != "series"})
    cfg["series"] = data.get("series", copy.deepcopy(DEFAULT_CONFIG["series"]))
    cfg["platform"]["host"] = clean_host(cfg["platform"]["host"])
    validate_config(cfg)
    return cfg


def save_config(path: Path, cfg: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def clean_host(text: str) -> str:
    """«https://kaspar-iot.com/», «sftp://host:2222» → «kaspar-iot.com» / «host» (μόνο το όνομα ή η IP)."""
    value = (text or "").strip()
    value = re.sub(r"^[A-Za-z][A-Za-z0-9+.-]*://", "", value)
    value = value.split("/")[0].split("@")[-1]
    if value.startswith("["):                                  # [IPv6]:port
        value = value[1:].split("]")[0]
    elif value.count(":") == 1:                                # host:port
        value = value.split(":")[0]
    return value


def validate_config(cfg: dict) -> None:
    p, f, t = cfg["platform"], cfg["file"], cfg["timing"]
    if p["protocol"] not in PROTOCOLS:
        raise SimError('platform.protocol: "sftp" ή "ftps"')
    if not isinstance(p["port"], int) or not 1 <= p["port"] <= 65535:
        raise SimError("platform.port: 1..65535")
    if not p["host"]:
        raise SimError("platform.host: δώστε το όνομα ή την IP της πλατφόρμας")
    if f["format"] not in FORMATS:
        raise SimError(f"file.format: ένα από {', '.join(FORMATS)}")
    if f["decimal"] not in (".", ","):
        raise SimError('file.decimal: "." ή ","')
    if f["format"] == "csv":
        if f["delimiter"] not in (";", ",", "\t", "|"):
            raise SimError('file.delimiter: ";" "," "\\t" ή "|"')
        if f["decimal"] == "," and f["delimiter"] == ",":
            raise SimError('με δεκαδικό "," χρειάζεται άλλο διαχωριστικό (συνήθως ";")')
    if f["encoding"] not in ("utf-8", "cp1253"):
        raise SimError('file.encoding: "utf-8" ή "cp1253"')
    if f["newline"] not in ("crlf", "lf"):
        raise SimError('file.newline: "crlf" ή "lf"')
    resolve_timezone(f["timezone"])
    for name in ("interval_min", "upload_every_min"):
        value = t[name]
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            raise SimError(f"timing.{name}: θετικός αριθμός λεπτών")
    if t["interval_min"] * 60 < 1:
        raise SimError("timing.interval_min: πολύ μικρό")
    if not isinstance(cfg["series"], list) or not cfg["series"]:
        raise SimError("ορίστε τουλάχιστον μία χρονοσειρά")
    seen = set()
    for index, s in enumerate(cfg["series"], 1):
        key = s.get("key")
        if not isinstance(key, str) or not TELEMETRY_KEY.match(key):
            raise SimError(f"χρονοσειρά {index}: το κλειδί θέλει 1..64 λατινικά γράμματα, ψηφία και _ . : -")
        if key in seen:
            raise SimError(f"χρονοσειρά {index}: το κλειδί {key} υπάρχει δύο φορές")
        seen.add(key)
        if s.get("pattern") not in PATTERNS:
            raise SimError(f"χρονοσειρά {key}: μοτίβο ένα από {', '.join(PATTERNS)}")
        if s["pattern"] == "uniform" and (s.get("min") is None or s.get("max") is None):
            raise SimError(f"χρονοσειρά {key}: το μοτίβο uniform θέλει min και max")
        if s.get("min") is not None and s.get("max") is not None and s["min"] > s["max"]:
            raise SimError(f"χρονοσειρά {key}: το min είναι μεγαλύτερο από το max")
    for name in ("gap_pct", "spike_pct", "duplicate_row_pct"):
        value = cfg["anomalies"][name]
        if not isinstance(value, (int, float)) or not 0 <= value <= 100:
            raise SimError(f"anomalies.{name}: 0..100")


_OFFSET = re.compile(r"^(?:UTC|GMT)?\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?$", re.I)


def resolve_timezone(name: str):
    """Ίδιοι κανόνες με την KasPar-IoT: «UTC», σταθερή διαφορά («+02:00», «UTC+2») ή όνομα IANA («Europe/Athens»)."""
    text = (name or "").strip()
    if not text or text.upper() in ("UTC", "GMT", "Z"):
        return timezone.utc
    match = _OFFSET.match(text)
    if match:
        sign, hours, minutes = match.group(1), int(match.group(2)), int(match.group(3) or 0)
        if hours > 14 or minutes > 59:
            raise SimError(f"ζώνη ώρας εκτός ορίων: {text}")
        delta = timedelta(hours=hours, minutes=minutes)
        return timezone(delta if sign == "+" else -delta)
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(text)
    except Exception:
        raise SimError(f"άγνωστη ζώνη ώρας {text} (π.χ. +02:00, UTC, Europe/Athens· στα Windows χρειάζεται το tzdata)")


def _sanitize(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("._")
    return name[:180] or "logger"


# ============================================================================ τιμές
class Generator:
    """Παράγει τις τιμές των χρονοσειρών· ό,τι πρέπει να συνεχίζει ανάμεσα σε εκτελέσεις μένει στο `state`."""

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


# ============================================================================ αρχεία
def _fmt_number(value, decimals: int, decimal: str) -> str:
    text = f"{value:.{decimals}f}"
    return text.replace(".", ",") if decimal == "," else text


def _quote(text: str, delimiter: str) -> str:
    if delimiter in text or '"' in text:
        return '"' + text.replace('"', '""') + '"'
    return text


class _Stamp:
    """Περιτύλιγμα datetime ώστε τα πρότυπα ονομάτων να δέχονται {end:%Y%m%d}."""

    def __init__(self, value: datetime):
        self.value = value

    def __format__(self, spec: str) -> str:
        return self.value.strftime(spec or "%Y%m%d_%H%M%S")


def render(rows: list[tuple[datetime, dict]], cfg: dict, record_start: int = 1) -> str:
    """Το κείμενο ενός αρχείου με αυτές τις γραμμές (χρόνοι σε UTC· γράφονται στη ζώνη του αρχείου)."""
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
                    continue                    # MIS: η τιμή που λείπει είναι γραμμή που λείπει
                local = ts.astimezone(tz)
                lines.append(f"{local:%Y%m%d};{local:%H%M%S};{_fmt_number(v, dec[s['key']], '.')}")
    else:                                       # zrxp, πάντα UTC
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
        raise SimError(f"file.name_template: {exc} (πεδία: logger, start, end, seq, ext)")
    return _sanitize(name)


def encode(text: str, cfg: dict) -> bytes:
    try:
        return text.encode(cfg["file"]["encoding"])
    except UnicodeEncodeError as exc:
        raise SimError(f"ένας χαρακτήρας δεν γράφεται ως {cfg['file']['encoding']}: {exc}")


# ============================================================================ fingerprints
def sftp_fingerprint(key_bytes: bytes) -> str:
    """Fingerprint SHA256 του κλειδιού SSH, στη μορφή του OpenSSH (όπως στην κάρτα της συσκευής)."""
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


# ============================================================================ αποστολή
LOGIN_REFUSED = ("ο server αρνήθηκε τη σύνδεση: λάθος χρήστης (= κλειδί της συσκευής) ή κωδικός, η συσκευή δεν είναι "
                 "ενεργή, ή ο λογαριασμός είναι κλειδωμένος (τα δείχνει η κάρτα της συσκευής· «Νέος κωδικός» ξεκλειδώνει)")


class Uploader:
    """Μία σύνδεση με τη θυρίδα· χρήση ως context manager."""

    def __init__(self, cfg: dict, password: str, confirm_fingerprint=None):
        self.cfg = cfg
        self.p = cfg["platform"]
        self.password = password
        self.confirm_fingerprint = confirm_fingerprint   # callable(kind, fingerprint) -> bool, ή None
        self.new_fingerprint: str | None = None

    def _check(self, kind: str, actual: str) -> None:
        field = f"{kind}_fingerprint"
        expected = self.p.get(field) or ""
        if expected:
            if not same_fingerprint(expected, actual):
                raise SimError(f"η ταυτότητα {kind.upper()} του {self.p['host']} ΔΕΝ ταιριάζει!\n"
                               f"  αναμενόμενη: {expected}\n  του server:  {actual}\n"
                               "Συγκρίνετε με την κάρτα της συσκευής. Αν η θυρίδα εγκαταστάθηκε από την αρχή, βάλτε "
                               f"το νέο στο platform.{field}· αλλιώς μη συνδεθείτε.")
            return
        if self.confirm_fingerprint and self.confirm_fingerprint(kind, actual):
            self.new_fingerprint = actual
            return
        if self.p.get("trust_on_first_use"):
            log.warning("δεν έχει οριστεί fingerprint %s· γίνεται δεκτό το %s (trust_on_first_use)", kind.upper(), actual)
            self.new_fingerprint = actual
            return
        raise SimError(f"δεν έχει οριστεί fingerprint {kind.upper()}. Ο server δηλώνει:\n  {actual}\n"
                       f"Ελέγξτε το στην κάρτα της συσκευής και βάλτε το στο platform.{field}, ή συνδεθείτε μία "
                       "φορά από το μενού.")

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
            raise SimError("το SFTP θέλει το paramiko: pip install -r requirements.txt")
        timeout = self.p["timeout_s"]
        try:
            sock = socket.create_connection((self.p["host"], self.p["port"]), timeout=timeout)
        except OSError as exc:
            raise SimError(f"δεν φτάνω στο {self.p['host']}:{self.p['port']} ({exc}). Ελέγξτε host, θύρα, ότι η "
                           "θυρίδα είναι ανοιχτή και το firewall")
        self.transport = paramiko.Transport(sock)
        self.transport.banner_timeout = timeout
        try:
            self.transport.start_client(timeout=timeout)
            self._check("sftp", sftp_fingerprint(self.transport.get_remote_server_key().asbytes()))
            self.transport.auth_password(self.p["username"], self.password)
        except paramiko.AuthenticationException:
            self.close()
            raise SimError(LOGIN_REFUSED)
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
        context.verify_mode = ssl.CERT_NONE           # self-signed: η ταυτότητα είναι το fingerprint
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
            if str(exc).startswith("530"):
                raise SimError(LOGIN_REFUSED)
            raise SimError(f"FTPS: {exc}")
        except (OSError, EOFError, ftplib.Error) as exc:
            self.close()
            raise SimError(f"FTPS {self.p['host']}:{self.p['port']}: {exc}. Ελέγξτε host, θύρα, firewall και τις "
                           "passive θύρες")

    # ---------------------------------------------------------------- κοινά
    def listdir(self) -> list[str]:
        if self.p["protocol"] == "sftp":
            return sorted(self.sftp.listdir(self.p.get("remote_dir") or "/"))
        return sorted(self.ftp.nlst())

    def upload(self, name: str, data: bytes) -> None:
        """Ανεβάζει ως <όνομα>.part και μετονομάζει: η πλατφόρμα αγνοεί τα *.part μέχρι να ολοκληρωθούν."""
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
            raise SimError(f"η αποστολή του {name} απέτυχε: {exc}")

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


# ============================================================================ προσομοιωτής
def _iso(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def ask_password(prompt: str) -> str:
    """Κρυφή πληκτρολόγηση. Στην κονσόλα των Windows το Ctrl+V δεν επικολλά εδώ: δεξί κλικ."""
    print("  (ο κωδικός δεν φαίνεται καθώς γράφετε· για επικόλληση: ΔΕΞΙ ΚΛΙΚ, όχι Ctrl+V)")
    for _ in range(3):
        value = getpass.getpass(prompt)
        if value:
            print(f"  ✓ δόθηκε κωδικός ({len(value)} χαρακτήρες)")
            return value
        print("  ! κενός κωδικός· ξαναδοκιμάστε (δεξί κλικ για επικόλληση)")
    return ""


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

    # ---------------------------------------------------------------- κατάσταση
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
                log.warning("το αρχείο κατάστασης %s δεν διαβάζεται· ξεκινά από την αρχή", self.state_path)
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

    # ---------------------------------------------------------------- χρόνος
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
        """Χρόνοι μέτρησης t με after < t <= until, πάνω στο πλέγμα του διαστήματος."""
        out = []
        t = self._floor(after, self.interval) + self.interval
        while t <= until:
            out.append(t)
            t += self.interval
        return out

    def next_upload_at(self, now: datetime) -> datetime:
        return self._floor(now, self.upload_every) + self.upload_every + timedelta(
            seconds=self.cfg["timing"].get("upload_delay_s", 0))

    # ---------------------------------------------------------------- γραμμές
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
            log.warning("η μνήμη του logger γέμισε: %d γραμμές περιμένουν, χάνονται οι %d παλαιότερες",
                        len(rows), len(rows) - limit)
            rows = rows[-limit:]
        self.state["pending"] = [[_iso(t), v] for t, v in rows]

    def collect(self, now: datetime | None = None) -> int:
        """Κάνει τις μετρήσεις που οφείλονται και τις προσθέτει στις γραμμές που περιμένουν αποστολή."""
        now = now or self.clock()
        last = _parse_iso(self.state["last_ts"]) if self.state.get("last_ts") else None
        if last is None:
            last = self._floor(now, self.interval)
            self.state["last_ts"] = _iso(last)
            log.info("πρώτη εκκίνηση: μετρήσεις από %s και μετά (χωρίς ιστορικό· γι' αυτό υπάρχει το backfill)", _iso(last))
            return 0
        times = self.sample_times(last, now)
        if not times:
            return 0
        rows = self._pending_rows() + self.make_rows(times)
        self._set_pending(rows)
        self.state["last_ts"] = _iso(times[-1])
        return len(times)

    # ---------------------------------------------------------------- αρχεία και αποστολή
    def password(self) -> str:
        if self._password is not None:
            return self._password
        p = self.cfg["platform"]
        value = p.get("password") or os.environ.get(p.get("password_env") or "", "")
        if not value and self.interactive:
            value = ask_password(f"Κωδικός θυρίδας του {p['username'] or '(δεν έχει οριστεί χρήστης)'}: ")
        if not value:
            raise SimError(f"δεν δόθηκε κωδικός: ορίστε πριν την εκκίνηση τη μεταβλητή {p.get('password_env')} "
                           f"($env:{p.get('password_env')} = 'ο-κωδικός'), ή το platform.password, ή δώστε τον από το "
                           "μενού (δεξί κλικ για επικόλληση)")
        self._password = value
        return value

    def _confirm(self, kind: str, fingerprint: str) -> bool:
        if not self.interactive:
            return False
        print(f"\nΟ server {kind.upper()} {self.cfg['platform']['host']} δηλώνει την ταυτότητα:\n  {fingerprint}")
        print("Συγκρίνετε με το fingerprint της κάρτας της συσκευής (Αρχεία datalogger → Θυρίδα SFTP / FTPS).")
        return input("Είναι ίδιο; Να το εμπιστευτώ και να το αποθηκεύσω; [ν/Ο]: ").strip().lower() in YES

    def _remember_fingerprint(self, up: Uploader) -> None:
        if up.new_fingerprint:
            self.cfg["platform"][f"{self.cfg['platform']['protocol']}_fingerprint"] = up.new_fingerprint
            save_config(self.cfg_path, self.cfg)
            log.info("το fingerprint αποθηκεύτηκε στο %s", self.cfg_path.name)

    def build_files(self, rows, per_day: bool = False) -> list[tuple[str, bytes, int]]:
        """[(όνομα, bytes, τιμές)] για αυτές τις γραμμές· per_day = ένα αρχείο ανά τοπική ημέρα (backfill)."""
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
        """Στέλνει (ή, με --dry-run, γράφει) τα αρχεία με τη σειρά· επιστρέφει πόσα παραδόθηκαν."""
        if not files:
            return 0
        if self.dry_run:
            out = self._path(self.cfg["logger"]["output_dir"])
            out.mkdir(parents=True, exist_ok=True)
            for name, data, values in files:
                (out / name).write_bytes(data)
                log.info("γράφτηκε %s (%d bytes, %d τιμές) [δοκιμή χωρίς αποστολή]", out / name, len(data), values)
            return len(files)
        done = 0
        with Uploader(self.cfg, self.password(), self._confirm) as up:
            self._remember_fingerprint(up)
            for name, data, values in files:
                up.upload(name, data)
                done += 1
                self.state["files_sent"] = self.state.get("files_sent", 0) + 1
                self.state["values_sent"] = self.state.get("values_sent", 0) + values
                log.info("στάλθηκε %s (%d bytes, %d τιμές)", name, len(data), values)
        return done

    def flush(self) -> bool:
        """Στέλνει όλες τις γραμμές που περιμένουν ως ένα αρχείο. Σε αποτυχία οι γραμμές μένουν για την επόμενη φορά."""
        rows = self._pending_rows()
        if not rows:
            log.info("δεν υπάρχει ακόμα κάτι για αποστολή")
            return True
        seq, record = self.state.get("seq", 0), self.state.get("record", 0)
        files = self.build_files(rows)
        try:
            self.deliver(files)
        except SimError:
            self.state["seq"], self.state["record"] = seq, record       # το ίδιο αρχείο την επόμενη φορά
            raise
        self.state["pending"] = []
        self.state["last_upload"] = _iso(self.clock())
        self.save_state()
        return True

    # ---------------------------------------------------------------- εντολές
    def once(self) -> None:
        now = self.clock()
        if not self.state.get("last_ts"):
            self.state["last_ts"] = _iso(self._floor(now - self.upload_every, self.interval))
        self.collect(now)
        self.save_state()
        self.flush()

    def backfill(self, days: float) -> None:
        now = self.clock()
        times = self.sample_times(now - timedelta(days=days), now)
        if not times:
            raise SimError("δεν υπάρχουν χρόνοι μέτρησης σε αυτό το διάστημα")
        last = _parse_iso(self.state["last_ts"]) if self.state.get("last_ts") else None
        if last and last > times[0]:
            log.info("σημείωση: το διάστημα επικαλύπτει γραμμές που έγιναν ήδη· η πλατφόρμα κρατά την πρώτη τιμή κάθε χρόνου")
        rows = self.make_rows(times)
        files = self.build_files(rows, per_day=True)
        log.info("ιστορικό: %d μετρήσεις από %s έως %s σε %d αρχείο(α)", len(times), _iso(times[0]), _iso(times[-1]),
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
        """Ζωντανά: μετρά στο πλέγμα, στέλνει κάθε upload_every_min· Ctrl+C σταματά (η κατάσταση αποθηκεύεται)."""
        t = self.cfg["timing"]
        target = (f"στον φάκελο {self._path(self.cfg['logger']['output_dir'])}" if self.dry_run
                  else f"στο {self.cfg['platform']['host']}:{self.cfg['platform']['port']}")
        log.info("ζωντανά: %s, μέτρηση κάθε %s λεπτά, αποστολή κάθε %s λεπτά %s (%s). Ctrl+C για διακοπή",
                 self.cfg["logger"]["name"], t["interval_min"], t["upload_every_min"], target, self.cfg["file"]["format"])
        started = time.monotonic()
        backoff = 60.0
        retry_at = None
        next_upload = self.next_upload_at(self.clock())
        log.info("επόμενη αποστολή: %s", next_upload.astimezone(resolve_timezone(self.cfg["file"]["timezone"])).strftime("%H:%M:%S"))
        try:
            while True:
                now = self.clock()
                made = self.collect(now)
                if made:
                    log.info("%d νέα μέτρηση(εις), %d γραμμή(ές) περιμένουν αποστολή", made, len(self.state["pending"]))
                    self.save_state()
                due = now >= next_upload and (retry_at is None or now >= retry_at)
                if due and self.state.get("pending"):
                    try:
                        self.flush()
                        backoff, retry_at = 60.0, None
                    except SimError as exc:
                        log.error("%s· κρατήθηκαν %d γραμμή(ές), νέα προσπάθεια σε %d s",
                                  exc, len(self.state["pending"]), backoff)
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
            log.info("διακοπή· οι %d γραμμή(ές) που περιμένουν κρατιούνται για την επόμενη εκτέλεση",
                     len(self.state.get("pending", [])))
        finally:
            self.save_state()


# ============================================================================ μενού
def _ask(prompt: str, default=None, cast=str, choices=None, help_text: str | None = None):
    if help_text:
        print(f"  ℹ {help_text}")
    while True:
        shown = "" if default in (None, "") else f" [{default}]"
        text = input(f"{prompt}{shown}: ").strip()
        if not text:
            if default is None:
                print("  χρειάζεται τιμή")
                continue
            return default
        try:
            value = cast(text)
        except ValueError:
            print("  μη έγκυρη τιμή")
            continue
        if choices and value not in choices:
            print(f"  μία από: {', '.join(map(str, choices))}")
            continue
        return value


def _yes(prompt: str, default: bool = False) -> bool:
    answer = input(f"{prompt} [{'Ν/ο' if default else 'ν/Ο'}]: ").strip().lower()
    return default if not answer else answer in YES


def _optional_float(text: str):
    return None if text.strip().lower() in ("-", "none", "") else float(text.replace(",", "."))


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def _menu_platform(cfg: dict) -> None:
    p = cfg["platform"]
    print("\n— Πλατφόρμα και λογαριασμός —")
    old = p["protocol"]
    p["protocol"] = _ask("Πρωτόκολλο (sftp / ftps)", p["protocol"], str.lower, PROTOCOLS,
                         "SFTP: μία θύρα, προτείνεται. FTPS: explicit TLS, θέλει και τις passive θύρες ανοιχτές.")
    if p["protocol"] != old and p["port"] == DEFAULT_PORTS[old]:
        p["port"] = DEFAULT_PORTS[p["protocol"]]
    host = _ask("Host της πλατφόρμας", p["host"], help_text="Μόνο το όνομα ή η IP, π.χ. kaspar-iot.com (χωρίς https:// και χωρίς θύρα).")
    p["host"] = clean_host(host)
    if p["host"] != host:
        print(f"  → χρησιμοποιείται: {p['host']}")
    p["port"] = _ask("Θύρα", p["port"], int, help_text="Η θύρα της θυρίδας: SFTP συνήθως 2222, FTPS 2121.")
    p["username"] = _ask("Χρήστης", p["username"] or None,
                         help_text="Ο «Χρήστης» της κάρτας της συσκευής (= κλειδί της συσκευής, π.χ. demo-sftp-1-d1).")
    print("  ℹ Κωδικός: προτείνεται η μεταβλητή περιβάλλοντος πριν ξεκινήσετε το πρόγραμμα:\n"
          f"      $env:{p['password_env']} = 'ο-κωδικός'\n"
          "    Αλλιώς σας τον ζητά σε κάθε εκκίνηση. Αν τον αποθηκεύσετε εδώ, μένει ως απλό κείμενο στο αρχείο ρυθμίσεων.")
    if _yes("Αποθήκευση του κωδικού στο αρχείο ρυθμίσεων;", False):
        value = ask_password("Κωδικός: ")
        if value:
            p["password"] = value
        else:
            print("  ! δεν δόθηκε κωδικός· δεν αποθηκεύτηκε")
    else:
        p["password"] = ""
    field = f"{p['protocol']}_fingerprint"
    current = p.get(field) or "-"
    value = _ask(f"Fingerprint {p['protocol'].upper()}", current, str,
                 help_text="Από την κάρτα της συσκευής (Αρχεία datalogger → Θυρίδα SFTP / FTPS). "
                           "«-» = θα σας ρωτήσει στην πρώτη σύνδεση.")
    p[field] = "" if value == "-" else value.strip()


def _menu_file(cfg: dict) -> None:
    f = cfg["file"]
    print("\n— Μορφή αρχείου —")
    print("  ℹ Πρέπει να ταιριάζει με τις «Ρυθμίσεις αρχείου» του προφίλ της συσκευής στην KasPar-IoT.")
    for i, fmt in enumerate(FORMATS, 1):
        print(f"  {i}) {fmt:8} {FORMAT_LABELS[fmt]}")
    choice = _ask("Μορφή", str(FORMATS.index(f["format"]) + 1), str, [str(i) for i in range(1, len(FORMATS) + 1)])
    f["format"] = FORMATS[int(choice) - 1]
    if f["format"] == "csv":
        f["delimiter"] = _ask('Διαχωριστικό (";" "," "tab" "|")', "tab" if f["delimiter"] == "\t" else f["delimiter"],
                              lambda s: "\t" if s.lower() == "tab" else s, [";", ",", "\t", "|"])
        f["decimal"] = _ask('Δεκαδικό ("." ή ",")', f["decimal"], str, [".", ","])
        f["time_column"] = _ask("Όνομα της στήλης χρόνου", f["time_column"])
        f["time_format"] = _ask("Μορφή χρόνου", f["time_format"],
                                help_text="Μοτίβο strftime, π.χ. %Y-%m-%d %H:%M:%S ή %d/%m/%Y %H:%M· ή iso, ή epoch.")
    if f["format"] in ("toa5", "mis", "zrxp"):
        f["station"] = _ask("Κωδικός / όνομα σταθμού μέσα στο αρχείο", f["station"])
    if f["format"] != "zrxp":
        f["timezone"] = _ask("Ζώνη ώρας (+02:00, UTC, Europe/Athens)", f["timezone"],
                             help_text="Ίδια με το προφίλ. Οι loggers κρατούν συνήθως χειμερινή ώρα όλο τον χρόνο: +02:00.")
    f["name_template"] = _ask("Πρότυπο ονόματος αρχείου", f["name_template"],
                              help_text="Πεδία: logger, start, end, seq, ext· π.χ. {logger}_{end:%Y%m%d_%H%M}_{seq:04d}.{ext}")


def _menu_series_edit(s: dict) -> dict:
    s["key"] = _ask("Κλειδί (όνομα στήλης)", s.get("key"),
                    help_text="Λατινικά γράμματα, ψηφία και _ . : - (π.χ. air_temperature). Αυτό βλέπει η πλατφόρμα.")
    s["unit"] = _ask("Μονάδα (για σημείωση και για TOA5/ZRXP, «-» = καμία)", s.get("unit") or "-")
    if s["unit"] == "-":
        s["unit"] = ""
    for i, name in enumerate(PATTERNS, 1):
        print(f"  {i}) {name:12} {PATTERN_HELP[name]}")
    names = list(PATTERNS)
    current = str(names.index(s["pattern"]) + 1) if s.get("pattern") in PATTERNS else "1"
    s["pattern"] = names[int(_ask("Μοτίβο", current, str, [str(i) for i in range(1, len(names) + 1)])) - 1]
    for name, default, help_text in PATTERNS[s["pattern"]]:
        cast = int if isinstance(default, int) else _number
        s[name] = _ask(f"  {name} ({help_text})", s.get(name, default), cast)
    s["decimals"] = _ask("Δεκαδικά ψηφία", s.get("decimals", 2), int)
    s["min"] = _ask("Ελάχιστο («-» = χωρίς)", "-" if s.get("min") is None else s["min"], _optional_float)
    s["max"] = _ask("Μέγιστο («-» = χωρίς)", "-" if s.get("max") is None else s["max"], _optional_float)
    for k in ("min", "max"):
        if s[k] == "-":
            s[k] = None
    allowed = {"key", "unit", "pattern", "decimals", "min", "max", "column", "sensor"} | {n for n, _, _ in PATTERNS[s["pattern"]]}
    return {k: v for k, v in s.items() if k in allowed}


def _menu_series(cfg: dict) -> None:
    print("\n— Χρονοσειρές —")
    print("  ℹ Κάθε χρονοσειρά γίνεται μία στήλη (ή ένα block στα MIS/ZRXP). Στην KasPar-IoT ορίζετε ένα κανάλι ανά κλειδί.")
    while True:
        for i, s in enumerate(cfg["series"], 1):
            params = ", ".join(f"{n}={s.get(n)}" for n, _, _ in PATTERNS[s["pattern"]])
            print(f"  {i}) {s['key']} [{s.get('unit', '')}] {s['pattern']} ({params}) min={s.get('min')} max={s.get('max')}")
        action = _ask("a = προσθήκη, e N = αλλαγή, r N = αφαίρεση, Enter = πίσω", "", str).lower()
        if not action:
            return
        try:
            if action in ("a", "α"):
                cfg["series"].append(_menu_series_edit({"pattern": "random_walk"}))
            elif action[0] in "erαδ":
                index = int(action[1:].strip()) - 1
                if not 0 <= index < len(cfg["series"]):
                    raise ValueError
                if action[0] in "eα":
                    cfg["series"][index] = _menu_series_edit(dict(cfg["series"][index]))
                elif len(cfg["series"]) > 1:
                    cfg["series"].pop(index)
                else:
                    print("  χρειάζεται τουλάχιστον μία χρονοσειρά")
        except ValueError:
            print("  π.χ. «e 2» ή «r 3»")


def _menu_timing(cfg: dict) -> None:
    t = cfg["timing"]
    print("\n— Χρόνοι —")
    t["interval_min"] = _ask("Μέτρηση κάθε (λεπτά)", t["interval_min"], _number,
                             help_text="Κάθε πόσο «μετρά» ο logger. Συνήθως 10 ή 15 λεπτά.")
    t["upload_every_min"] = _ask("Αποστολή κάθε (λεπτά)", t["upload_every_min"], _number,
                                 help_text="Κάθε πόσο στέλνει αρχείο, στα όρια της ώρας (π.χ. 60 = κάθε :00). "
                                           "Στο προφίλ βάλτε «Αναμενόμενο διάστημα» ίσο με αυτό σε δευτερόλεπτα.")
    t["upload_delay_s"] = _ask("Καθυστέρηση μετά το όριο (δευτερόλεπτα)", t["upload_delay_s"], int)
    for name in ("interval_min", "upload_every_min"):
        if float(t[name]).is_integer():
            t[name] = int(t[name])


def _menu_anomalies(cfg: dict) -> None:
    a = cfg["anomalies"]
    print("\n— Ανωμαλίες —")
    print("  ℹ Κάνουν τα δεδομένα να μοιάζουν με πραγματικό σταθμό, για δοκιμή κανόνων ποιότητας και alarms (0 = καμία).")
    a["gap_pct"] = _ask("Τιμές που λείπουν (% των τιμών)", a["gap_pct"], _number)
    a["spike_pct"] = _ask("Ακραίες τιμές (% των τιμών)", a["spike_pct"], _number)
    a["spike_factor"] = _ask("Μέγεθος ακραίας τιμής (× ¼ του min..max)", a["spike_factor"], _number)
    a["duplicate_row_pct"] = _ask("Διπλές γραμμές (% των γραμμών)", a["duplicate_row_pct"], _number)


def _menu_logger_name(cfg: dict) -> None:
    cfg["logger"]["name"] = _sanitize(_ask("Όνομα του logger (μπαίνει στα ονόματα αρχείων)", cfg["logger"]["name"]))


def _wizard(cfg_path: Path) -> None:
    cfg = load_config(cfg_path)
    print("\n=== Οδηγός πρώτης ρύθμισης ===")
    print("Θα χρειαστείτε από την KasPar-IoT: τον χρήστη, τον κωδικό και το fingerprint από την κάρτα της συσκευής\n"
          "(«Αρχεία datalogger» → «Θυρίδα SFTP / FTPS»), και το προφίλ της συσκευής με τις ρυθμίσεις αρχείου.\n"
          "Για τα βήματα στην KasPar-IoT, επιλογή H του μενού.")
    for step in (_menu_platform, _menu_file, _menu_timing):
        step(cfg)
        validate_config(cfg)
        save_config(cfg_path, cfg)
    print("\n  ✓ αποθηκεύτηκε. Επόμενα: 6 (δοκιμή σύνδεσης), 7 (προεπισκόπηση), 9 (ιστορικό), 10 (ζωντανά).")


MENU = """\
 Ρυθμίσεις
   1) Πλατφόρμα και λογαριασμός   host, χρήστης, κωδικός, fingerprint
   2) Μορφή αρχείου               ίδια με το προφίλ της συσκευής
   3) Χρονοσειρές                 κλειδιά, μοτίβα, εύρος τιμών
   4) Χρόνοι                      κάθε πόσο μετρά και κάθε πόσο στέλνει
   5) Ανωμαλίες                   κενά, ακραίες τιμές, διπλές γραμμές
  11) Όνομα logger
 Ενέργειες
   6) Δοκιμή σύνδεσης             fingerprint, login, λίστα φακέλου· δεν στέλνει τίποτα
   7) Προεπισκόπηση               το επόμενο αρχείο, χωρίς αποστολή
   8) Αποστολή τώρα               οι γραμμές που περιμένουν (την πρώτη φορά: της τελευταίας ώρας)
   9) Ιστορικό (backfill)         μετρήσεις Ν ημερών, ένα αρχείο ανά ημέρα
  10) Ζωντανή λειτουργία          μετρά και στέλνει μέχρι Ctrl+C
  12) Μηδενισμός κατάστασης       ξεχνά πού σταμάτησε και τις γραμμές που περιμένουν
 Άλλα
   0) Οδηγός πρώτης ρύθμισης      H) Βοήθεια: τα βήματα στην KasPar-IoT      Q) Έξοδος"""


def menu(cfg_path: Path, dry_run: bool) -> int:
    first = not cfg_path.exists()
    if first:
        save_config(cfg_path, DEFAULT_CONFIG)
        print(f"Δημιουργήθηκε το {cfg_path} με ρυθμίσεις παραδείγματος.")
    print(f"\nKasPar-IoT Logger Simulator {VERSION}: εικονικός datalogger για τη θυρίδα SFTP / FTPS της KasPar-IoT.")
    if dry_run:
        print("ΔΟΚΙΜΗ ΧΩΡΙΣ ΑΠΟΣΤΟΛΗ (--dry-run): τα αρχεία γράφονται στον φάκελο «out». Η δοκιμή σύνδεσης (6) συνδέεται κανονικά.")
    if first and _yes("Να ξεκινήσει ο οδηγός πρώτης ρύθμισης;", True):
        try:
            _wizard(cfg_path)
        except SimError as exc:
            print(f"  ! {exc}")
    while True:
        try:
            cfg = load_config(cfg_path)
            problem = None
        except SimError as exc:
            cfg, problem = None, str(exc)
        print(f"\n=== KasPar-IoT Logger Simulator {VERSION} === {cfg_path}")
        if problem:
            print(f"  ! {problem}")
            print("  Διορθώστε το αρχείο και πατήστε Enter, ή Q για έξοδο.")
            if input("> ").strip().lower() in ("q", "ε"):
                return 1
            continue
        p, f, t = cfg["platform"], cfg["file"], cfg["timing"]
        password = "κωδικός: αρχείο" if p["password"] else (
            "κωδικός: μεταβλητή" if os.environ.get(p["password_env"] or "") else "κωδικός: θα ζητηθεί")
        fp = "fingerprint ✓" if p.get(f"{p['protocol']}_fingerprint") else "fingerprint: θα ζητηθεί"
        print(f"  {cfg['logger']['name']} · {p['protocol'].upper()} {p['username'] or '(χωρίς χρήστη)'}@{p['host']}:{p['port']}"
              f" · {password} · {fp}")
        print(f"  μορφή {f['format']} · μέτρηση κάθε {t['interval_min']}′, αποστολή κάθε {t['upload_every_min']}′"
              f" · {len(cfg['series'])} χρονοσειρές{' · ΧΩΡΙΣ ΑΠΟΣΤΟΛΗ' if dry_run else ''}")
        print(MENU)
        choice = input("> ").strip().lower()
        if not choice:
            continue
        if choice in ("q", "quit", "exit", "ε"):
            return 0
        try:
            if choice in ("h", "η", "?", "help"):
                print(HELP_TEXT)
                input("Enter για επιστροφή στο μενού...")
                continue
            if choice == "0":
                _wizard(cfg_path)
                continue
            if choice in ("1", "2", "3", "4", "5", "11"):
                {"1": _menu_platform, "2": _menu_file, "3": _menu_series, "4": _menu_timing, "5": _menu_anomalies,
                 "11": _menu_logger_name}[choice](cfg)
                validate_config(cfg)
                save_config(cfg_path, cfg)
                print("  ✓ αποθηκεύτηκε")
                continue
            sim = Simulator(cfg, cfg_path, interactive=True, dry_run=dry_run)
            if choice == "6":
                names = sim.test()
                print(f"  ✓ σύνδεση και login επιτυχή. Αρχεία στον φάκελο: {', '.join(names) or '(κανένα)'}")
            elif choice == "7":
                print(sim.preview())
            elif choice == "8":
                sim.once()
            elif choice == "9":
                days = _ask("Ημέρες ιστορικού", 2.0, _number)
                sim.backfill(days)
            elif choice == "10":
                sim.run()
            elif choice == "12":
                if _yes("Να ξεχάσει τον τελευταίο χρόνο, τις γραμμές που περιμένουν και τους μετρητές;", False):
                    sim.reset_state()
                    print("  ✓ η κατάσταση μηδενίστηκε")
            else:
                print("  άγνωστη επιλογή")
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


def _console_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream.encoding and stream.encoding.lower() not in ("utf-8", "utf8"):
                stream.reconfigure(errors="replace")
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="KasPar-IoT Logger Simulator: εικονικός datalogger για τη θυρίδα SFTP / FTPS της KasPar-IoT. "
                    "Χωρίς εντολή ανοίγει το μενού.")
    parser.add_argument("command", nargs="?", default="menu",
                        choices=["menu", "run", "once", "backfill", "preview", "test", "init"],
                        help="menu (μενού), run (ζωντανά), once (αποστολή τώρα), backfill Ν (ιστορικό Ν ημερών), "
                             "preview (επόμενο αρχείο), test (δοκιμή σύνδεσης), init (αρχείο ρυθμίσεων)")
    parser.add_argument("days", nargs="?", type=float, help="ημέρες ιστορικού (για backfill)")
    parser.add_argument("--config", default=None, help="αρχείο ρυθμίσεων (προεπιλογή: logger-sim.json δίπλα στο πρόγραμμα)")
    parser.add_argument("--dry-run", action="store_true", help="γράφει τα αρχεία στον φάκελο out, χωρίς αποστολή")
    parser.add_argument("--verbose", action="store_true", help="περισσότερα μηνύματα")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)

    frozen = getattr(sys, "frozen", False)
    here = Path(sys.executable).parent if frozen else Path(__file__).resolve().parent
    cfg_path = Path(args.config).resolve() if args.config else here / "logger-sim.json"
    _console_utf8()

    if args.command == "init":
        if cfg_path.exists():
            print(f"το {cfg_path} υπάρχει ήδη· δεν αντικαταστάθηκε")
            return 1
        save_config(cfg_path, DEFAULT_CONFIG)
        print(f"γράφτηκε το {cfg_path}")
        return 0
    if args.command == "menu":
        setup_logging(None, cfg_path.parent, args.verbose)
        try:
            return menu(cfg_path, args.dry_run)
        except (KeyboardInterrupt, EOFError):
            print()
            return 0
        except Exception as exc:                      # ώστε το παράθυρο του .exe να μην κλείσει χωρίς μήνυμα
            print(f"\nΑπρόσμενο σφάλμα: {exc.__class__.__name__}: {exc}")
            if frozen:
                input("Enter για κλείσιμο...")
            return 3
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
                raise SimError("το backfill θέλει αριθμό ημερών, π.χ. backfill 7")
            sim.backfill(args.days)
        elif args.command == "preview":
            print(sim.preview())
        elif args.command == "test":
            names = sim.test()
            print(f"σύνδεση και login επιτυχή. Αρχεία στον φάκελο: {', '.join(names) or '(κανένα)'}")
        return 0
    except SimError as exc:
        if logging.getLogger().handlers:
            log.error("%s", exc)
        else:
            print(f"σφάλμα: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
