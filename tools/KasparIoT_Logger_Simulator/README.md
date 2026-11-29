# KasPar-IoT Logger Simulator

Ένας **εικονικός datalogger**. Κάνει μετρήσεις, γράφει αρχεία δεδομένων και τα ανεβάζει στη **θυρίδα SFTP / FTPS** μιας πλατφόρμας KasPar-IoT, όπως ένας πραγματικός logger στο πεδίο. Τρέχει σε Windows (και ως `.exe`, χωρίς Python) και σε Linux. Μενού και μηνύματα στα ελληνικά, με εξηγήσεις σε κάθε ερώτηση και οδηγό πρώτης ρύθμισης.

Χρησιμεύει για:
- **δοκιμή της θυρίδας** χωρίς πραγματικό datalogger (onboarding, οδηγοί, εκπαίδευση);
- **demo** με σταθμό που έχει ζωντανά δεδομένα όλη μέρα, και ιστορικό ημερών με μία εντολή;
- **κανόνες ποιότητας και alarms**, με σκόπιμα κενά, ακραίες τιμές και διπλές γραμμές;
- **φόρτο**, με πολλούς εικονικούς loggers ταυτόχρονα (ένα αρχείο ρυθμίσεων για τον καθένα).

Ανήκει στην ίδια οικογένεια με τα [`KasparIoT_Universal_ESP32`](../../firmware/KasparIoT_Universal_ESP32) (MQTT/TLS) και [`KasparIoT_Universal_MKR1310`](../../firmware/KasparIoT_Universal_MKR1310) (LoRaWAN).

---

## 1. Τι κάνει

1. Κάθε **`interval_min`** λεπτά «μετρά» τις χρονοσειρές που ορίζετε: ημερήσιος κύκλος, τυχαίος περίπατος, βροχή σε επεισόδια, σταθερή, ημιτονοειδής, βηματική, μετρητής ή τυχαία τιμή.
2. Κάθε **`upload_every_min`** λεπτά γράφει **ένα αρχείο** με τις νέες γραμμές και το ανεβάζει στη θυρίδα της συσκευής.
3. Ανεβάζει το αρχείο ως `όνομα.part` και το μετονομάζει στο τέλος. Η πλατφόρμα αγνοεί τα `*.part`, άρα δεν διαβάζει ποτέ μισό αρχείο.
4. Αν η αποστολή αποτύχει, **κρατά τις γραμμές** και τις στέλνει με το επόμενο αρχείο (store and forward, όπως ένας logger).
5. Ελέγχει την **ταυτότητα του server**: το fingerprint του κλειδιού SSH (SFTP) ή το SHA-256 του πιστοποιητικού (FTPS). Και τα δύο φαίνονται στην κάρτα της συσκευής στην KasPar-IoT.
6. Θυμάται πού σταμάτησε (`logger-sim.state.json`): μετά από επανεκκίνηση συνεχίζει χωρίς κενά και χωρίς διπλές μετρήσεις.

## 2. Μορφές αρχείων και προφίλ στην KasPar-IoT

Το αρχείο πρέπει να ταιριάζει με τις **ρυθμίσεις αρχείου του προφίλ** της συσκευής (μορφή «Αρχείο datalogger»). Κάθε μορφή του προσομοιωτή αντιστοιχεί σε μια έτοιμη ρύθμιση (preset) της πλατφόρμας:

| `file.format` | Τι γράφει | Preset στο προφίλ της KasPar-IoT | Ζώνη ώρας στο προφίλ |
|---|---|---|---|
| `hydras3` (προεπιλογή) | `Date;air_temperature;…`, χρόνος `2026-11-30 12:00:00`, δεκαδικό `.` | «HYDRAS 3 · CSV export» | το preset έχει ήδη `+02:00` |
| `csv` | Γενικό CSV: διαχωριστικό, δεκαδικό, μορφή χρόνου της επιλογής σας | «Γενικό CSV · ερωτηματικό, δεκαδικό κόμμα, ηη/μμ/εεεε» ή «Γενικό CSV · κόμμα, ISO χρόνος», ή δικές σας ρυθμίσεις (βλ. 2.1) | ίδια με `file.timezone` (όχι με `iso`/`epoch`) |
| `toa5` | Campbell TOA5 (`.dat`): 4 γραμμές κεφαλίδας, `TIMESTAMP`, `RECORD`, `NAN` | «Campbell Scientific · TOA5» | ίδια με `file.timezone` (το TOA5 δεν γράφει ζώνη) |
| `mis` | OTT MIS: `<STATION>…</STATION><SENSOR>…</SENSOR>…`, γραμμές `ημερομηνία;ώρα;τιμή` | «OTT · MIS» | ίδια με `file.timezone` |
| `zrxp` | Kisters ZRXP: κεφαλίδες `#…|*|`, `TZUTC`, γραμμές `yyyyMMddHHmmss τιμή`, κενή τιμή `-777` | «Kisters · ZRXP» | δεν χρειάζεται (το αρχείο λέει UTC) |

**Κλειδιά:** στα `csv`, `hydras3` και `toa5` το κλειδί της χρονοσειράς στην πλατφόρμα είναι το όνομα της στήλης (`column`, αλλιώς `key`). Στα `mis` και `zrxp` είναι το `sensor` (αλλιώς `key`). Στην KasPar-IoT ορίζετε ένα **κανάλι** ανά κλειδί προς τη χρονοσειρά του σταθμού.

**Ζώνη ώρας:** οι υδρομετεωρολογικοί loggers κρατούν συνήθως **χειμερινή ώρα όλο τον χρόνο**: `+02:00`, που είναι και η προεπιλογή. Με `Europe/Athens` (θερινή ώρα) η ώρα 03:00–04:00 της τελευταίας Κυριακής του Οκτωβρίου γράφεται δύο φορές, και η πλατφόρμα δεν μπορεί να ξεχωρίσει τις δύο. Το ίδιο συμβαίνει και με πραγματικούς loggers. Στο προφίλ υπάρχουν δύο πεδία ζώνης (συσκευής και αρχείου): για τα αρχεία ισχύει η ζώνη των ρυθμίσεων αρχείου· βάλτε και τα δύο ίδια.

### 2.1 Δικές σας ρυθμίσεις CSV

Παράδειγμα: `file.format = "csv"`, `delimiter = ";"`, `decimal = ","`, `time_format = "%d/%m/%Y %H:%M"`, `timezone = "+02:00"`. Στο προφίλ βάζετε τα ίδια: διαχωριστικό `;`, δεκαδικό `,`, μορφή χρόνου `%d/%m/%Y %H:%M` (ή `auto`), ζώνη `+02:00`.

## 3. Πριν ξεκινήσετε, στην KasPar-IoT

Τα ίδια βήματα δείχνει και η επιλογή **H** (Βοήθεια) του μενού.

1. Η **θυρίδα** είναι ανοιχτή (`kaspar-iot inbox`) και η θύρα της ανοιχτή στο firewall (SFTP `2222`· για FTPS `2121` **και** όλο το passive εύρος).
2. **Προφίλ συσκευής** με μορφή «Αρχείο datalogger» και το preset του §2. **Αναμενόμενο διάστημα** = `upload_every_min` σε δευτερόλεπτα (π.χ. `3600`), **εκτός σύνδεσης** π.χ. `7200`. Πριν την αποθήκευση, «Δοκιμή με δείγμα» με ένα αρχείο του προσομοιωτή (§5, `--dry-run`).
3. **Συσκευή** στον σταθμό με αυτό το προφίλ, **ενεργή**.
4. Κάρτα της συσκευής → «Αρχεία datalogger» → «Θυρίδα SFTP / FTPS» → **«Δημιουργία λογαριασμού»**. Κρατήστε:
   - **χρήστη** (= το κλειδί της συσκευής, π.χ. `demo-sftp-1-d1`);
   - **κωδικό** (εμφανίζεται μία φορά);
   - **fingerprint** (SFTP: `SHA256:…`, FTPS: `AB:CD:…`).
5. Μετά το πρώτο αρχείο: «Κλειδιά χωρίς κανάλι» → ένα κανάλι ανά κλειδί → «Επανεπεξεργασία» για τα αρχεία που ήρθαν πριν από τα κανάλια.

## 4. Εγκατάσταση

### 4.1 Έτοιμο `.exe` (Windows, χωρίς Python)

- Από τα **Releases** του `kaspar-iot-hub` (αρχείο `KasparIoT_Logger_Simulator-windows.zip`), ή από τα **Actions** → «Logger Simulator» → τελευταία εκτέλεση → Artifacts.
- Ή φτιάξτε το μόνοι σας, σε υπολογιστή με Python, σε αυτόν τον φάκελο:
  ```
  powershell -NoProfile -ExecutionPolicy Bypass -File .\build-exe.ps1
  ```
  Αποτέλεσμα: `dist\kaspar-logger-sim.exe`.

Αποσυμπιέστε σε έναν φάκελο και κάντε **διπλό κλικ** στο `kaspar-logger-sim.exe`. Ανοίγει το μενού και ο οδηγός πρώτης ρύθμισης· το `logger-sim.json` δημιουργείται δίπλα στο `.exe`. Τα Windows μπορεί να δείξουν «Τα Windows προστάτεψαν τον υπολογιστή σας», γιατί το `.exe` δεν είναι υπογεγραμμένο: «Περισσότερες πληροφορίες» → «Εκτέλεση οπωσδήποτε».

### 4.2 Με Python 3.10 ή νεότερη

Σε δικό του περιβάλλον μέσα στον φάκελο (ο `.venv` είναι στο `.gitignore`):
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe kaspar_logger_sim.py
```
Linux: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python kaspar_logger_sim.py`.

Αν δεν υπάρχει Python στα Windows: `winget install -e --id Python.Python.3.12`, και μετά νέο παράθυρο PowerShell. Το `tzdata` (στο `requirements.txt`) χρειάζεται στα Windows για ζώνες όπως `Europe/Athens`.

Στα παραδείγματα παρακάτω, το `kaspar-logger-sim.exe` και το `.\.venv\Scripts\python.exe kaspar_logger_sim.py` είναι ισοδύναμα.

## 5. Χρήση

**Μενού:** χωρίς εντολή. Ρυθμίσεις (1–5, 11), ενέργειες (6–10, 12), οδηγός (0), βοήθεια (H). Κάθε ερώτηση έχει μια γραμμή εξήγησης (ℹ) και η προτεινόμενη τιμή φαίνεται σε `[αγκύλες]`: Enter την κρατά.
```powershell
.\kaspar-logger-sim.exe
```

**Εντολές:**

| Εντολή | Τι κάνει |
|---|---|
| `kaspar-logger-sim.exe test` | Σύνδεση, έλεγχος fingerprint, login, λίστα του φακέλου. Δεν στέλνει τίποτα |
| `kaspar-logger-sim.exe preview` | Δείχνει το επόμενο αρχείο χωρίς να το στείλει |
| `kaspar-logger-sim.exe once` | Στέλνει τώρα τις γραμμές που περιμένουν (την πρώτη φορά: της τελευταίας περιόδου αποστολής) |
| `kaspar-logger-sim.exe backfill 7` | Ιστορικό 7 ημερών, ένα αρχείο ανά ημέρα· μετά η ζωντανή λειτουργία συνεχίζει από εκεί |
| `kaspar-logger-sim.exe run` | Ζωντανή λειτουργία μέχρι `Ctrl+C` |
| `kaspar-logger-sim.exe init` | Γράφει ένα `logger-sim.json` με το παράδειγμα |

**Επιλογές:**
- `--config ΑΡΧΕΙΟ`: άλλο αρχείο ρυθμίσεων, π.χ. ένα ανά logger.
- `--dry-run`: γράφει τα αρχεία στον φάκελο `out\` αντί να τα στείλει. Χρήσιμο για τη «Δοκιμή με δείγμα» του προφίλ.
- `--verbose`: περισσότερα μηνύματα.

**Κωδικός:** μην τον αφήνετε στο αρχείο ρυθμίσεων. Ορίστε τη μεταβλητή περιβάλλοντος στο ίδιο παράθυρο, πριν ξεκινήσετε (μονά εισαγωγικά· ένα `'` μέσα στον κωδικό γράφεται `''`):
```powershell
$env:KASPAR_INBOX_PASSWORD = 'ο-κωδικός-της-κάρτας'
.\kaspar-logger-sim.exe run
```
Αλλιώς ο προσομοιωτής τον ζητά. Στην κρυφή πληκτρολόγηση της κονσόλας των Windows **το Ctrl+V δεν επικολλά**: επικόλληση με **δεξί κλικ**. Ο προσομοιωτής επιβεβαιώνει πόσους χαρακτήρες πήρε.

**Ως υπηρεσία:** στα Windows, με το Task Scheduler («At startup», ενέργεια `kaspar-logger-sim.exe run`, «Start in» = ο φάκελος· ο κωδικός ως μεταβλητή συστήματος ή στο αρχείο ρυθμίσεων). Στο Linux, με μια μονάδα `systemd` και `Restart=always`.

## 6. Ρυθμίσεις (`logger-sim.json`)

| Ενότητα / πεδίο | Προεπιλογή | Περιγραφή |
|---|---|---|
| `logger.name` | `sim-logger-1` | Όνομα του logger (στα ονόματα αρχείων) |
| `logger.state_file` / `log_file` / `output_dir` | `logger-sim.state.json` / `logger-sim.log` / `out` | Κατάσταση, log, φάκελος του `--dry-run` |
| `platform.protocol` | `sftp` | `sftp` (προτείνεται, μία θύρα) ή `ftps` (explicit TLS, passive) |
| `platform.host` / `port` | — / `2222` | Μόνο το όνομα ή η IP (ένα `https://` ή `:θύρα` αφαιρείται αυτόματα) και η θύρα της θυρίδας (FTPS: `2121`) |
| `platform.username` | — | Το κλειδί της συσκευής |
| `platform.password` / `password_env` | κενό / `KASPAR_INBOX_PASSWORD` | Κωδικός· προτιμήστε τη μεταβλητή περιβάλλοντος |
| `platform.sftp_fingerprint` / `ftps_fingerprint` | κενό | Από την κάρτα της συσκευής. Κενό: στο μενού σας ρωτά στην πρώτη σύνδεση· στις εντολές σταματά |
| `platform.trust_on_first_use` | `false` | `true` = δέχεται το πρώτο fingerprint χωρίς ερώτηση (μόνο για δοκιμές) |
| `platform.remote_dir` / `timeout_s` | `/` / `30` | Φάκελος (η θυρίδα δέχεται μόνο `/`) και χρονικό όριο |
| `file.format` | `hydras3` | `hydras3`, `csv`, `toa5`, `mis`, `zrxp` (§2) |
| `file.delimiter` / `decimal` | `;` / `.` | Μόνο για `csv` |
| `file.time_column` / `time_format` | `Time` / `%Y-%m-%d %H:%M:%S` | Μόνο για `csv`· μορφή strftime, `iso` ή `epoch` |
| `file.timezone` | `+02:00` | `+02:00`, `UTC`, `Europe/Athens` (§2) |
| `file.station` | `0001` | Σταθμός στα `toa5`, `mis`, `zrxp` |
| `file.name_template` | `{logger}_{end:%Y%m%d_%H%M}_{seq:04d}.{ext}` | Πεδία: `logger`, `start`, `end`, `seq`, `ext` |
| `file.encoding` / `newline` | `utf-8` / `crlf` | `utf-8` ή `cp1253` · `crlf` ή `lf` |
| `timing.interval_min` | `10` | Κάθε πόσα λεπτά μετρά |
| `timing.upload_every_min` | `60` | Κάθε πόσα λεπτά στέλνει (στα όρια της ώρας, π.χ. :00) |
| `timing.upload_delay_s` | `20` | Καθυστέρηση μετά το όριο, όπως οι πραγματικοί loggers |
| `timing.max_pending_rows` | `20000` | «Μνήμη» του logger όταν δεν στέλνει· μετά χάνονται οι παλαιότερες |
| `anomalies.gap_pct` | `0` | % τιμών που λείπουν |
| `anomalies.spike_pct` / `spike_factor` | `0` / `4` | % ακραίων τιμών και μέγεθός τους (× ¼ του min..max) |
| `anomalies.duplicate_row_pct` | `0` | % γραμμών που γράφονται δύο φορές (η πλατφόρμα κρατά την πρώτη τιμή) |

### 6.1 Χρονοσειρές (`series`)

Κάθε χρονοσειρά: `key`, `unit`, `pattern`, οι παράμετροι του μοτίβου, `decimals`, `min`, `max`. Προαιρετικά: `column` (άλλο όνομα στήλης) και `sensor` (MIS/ZRXP).

| `pattern` | Για | Παράμετροι |
|---|---|---|
| `daily_cycle` | θερμοκρασία, υγρασία, ακτινοβολία | `mean`, `amplitude` (αρνητικό = χαμηλότερο το απόγευμα), `peak_hour` (τοπική ώρα), `noise` |
| `random_walk` | στάθμη, υγρασία εδάφους, πίεση | `start`, `step` |
| `rain` | βροχή | `probability` (ανά μέτρηση), `max_rate`, `event_len` |
| `constant` | τάση μπαταρίας | `value`, `noise` |
| `sine` | περιοδικά μεγέθη | `mean`, `amplitude`, `period_min`, `noise` |
| `step` | αντλία on/off, θυρόφραγμα | `low`, `high`, `every` |
| `counter` | αθροιστική βροχή, ενέργεια, παλμοί | `start`, `increment` |
| `uniform` | τυχαίες τιμές | χρειάζεται `min` και `max` |

Τα `min`/`max` κόβουν τις τιμές. Στον τυχαίο περίπατο λειτουργούν ως «τοίχοι» που ανακλούν την τιμή. Στο μενού οι αριθμοί δέχονται και κόμμα (`2,5`).

## 7. Αντιμετώπιση προβλημάτων

| Μήνυμα | Τι κάνετε |
|---|---|
| `δεν φτάνω στο host:θύρα` / timeout | Λάθος διεύθυνση ή θύρα, η θυρίδα κλειστή, ή κόβει το firewall (της πλατφόρμας ή του παρόχου, π.χ. το firewall του VPS) |
| `η ταυτότητα SFTP … ΔΕΝ ταιριάζει` | Το fingerprint δεν είναι το ίδιο με της κάρτας. Αν η θυρίδα εγκαταστάθηκε από την αρχή, βάλτε το νέο· **αλλιώς μη συνδεθείτε** |
| `δεν έχει οριστεί fingerprint` | Βάλτε το fingerprint της κάρτας στο `platform.sftp_fingerprint` / `ftps_fingerprint`, ή συνδεθείτε μία φορά από το μενού (6) |
| `δεν δόθηκε κωδικός` | Μεταβλητή περιβάλλοντος (§5), ή επικόλληση με δεξί κλικ |
| `ο server αρνήθηκε τη σύνδεση` | Χρήστης = κλειδί συσκευής ακριβώς· σωστός κωδικός· συσκευή ενεργή· λογαριασμός όχι κλειδωμένος («Νέος κωδικός» στην κάρτα ξεκλειδώνει) |
| FTPS: συνδέεται αλλά κολλά στην αποστολή | Οι passive θύρες δεν περνούν από το firewall, ή λάθος «Διεύθυνση της θυρίδας». Ή χρησιμοποιήστε SFTP |
| Στην πλατφόρμα το αρχείο πάει στο `failed` | Οι ρυθμίσεις του προφίλ δεν ταιριάζουν με το αρχείο (§2): δοκιμάστε ένα αρχείο του `--dry-run` στη «Δοκιμή με δείγμα» του προφίλ |
| Οι μετρήσεις φαίνονται 2 ώρες μετατοπισμένες | Η ζώνη ώρας του προφίλ δεν είναι ίδια με το `file.timezone` |
| Η συσκευή φαίνεται «καθυστερεί» | Το «Αναμενόμενο διάστημα» του προφίλ είναι μικρότερο από το `upload_every_min` |

## 8. Ασφάλεια

- Το `logger-sim.json`, το `*.state.json` και το `*.log` είναι στο `.gitignore`. Μην ανεβάζετε ποτέ κωδικούς ή fingerprints μιας πραγματικής εγκατάστασης.
- Ο έλεγχος fingerprint προστατεύει από server που προσποιείται τη θυρίδα. Μην τον απενεργοποιείτε σε σύνδεση μέσω internet.
- Τα δεδομένα είναι **τεχνητά**. Μην τα στέλνετε σε σταθμό με πραγματικές μετρήσεις.

## 9. Δοκιμές (για προγραμματιστές)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests
```
Το GitHub Actions (`.github/workflows/logger-sim.yml`) τρέχει τις δοκιμές και φτιάχνει το `.exe` σε κάθε αλλαγή του φακέλου· σε tag `logger-sim-vX.Y.Z` το ανεβάζει και στα Releases.

## 10. Εκδόσεις

- **1.1.0:** μενού και μηνύματα στα ελληνικά, με εξηγήσεις σε κάθε ερώτηση· οδηγός πρώτης ρύθμισης (0) και βοήθεια με τα βήματα στην KasPar-IoT (H)· το host καθαρίζεται από `https://` και θύρα· ο κωδικός δεν αποθηκεύεται κενός και επιβεβαιώνεται το μήκος του· προεπιλεγμένη μορφή `hydras3`· αριθμοί με κόμμα στο μενού· `.exe` από το GitHub Actions.
- **1.0.0:** πρώτη έκδοση.

---

### English summary

A virtual datalogger for the SFTP / FTPS inbox of KasPar-IoT (Greek user interface). It measures the series you define (daily cycle, random walk, rain events, constant, sine, step, counter, uniform), writes a file every `upload_every_min` minutes in one of the formats of the platform's file profile presets (HYDRAS 3 CSV, generic CSV, Campbell TOA5, OTT MIS, Kisters ZRXP), and uploads it as `*.part` + rename. It pins the server identity (SFTP host key `SHA256:…` or FTPS certificate SHA-256, both on the device card), keeps unsent rows for the next upload (store and forward), and can backfill days of history. Windows `.exe` from the Releases / Actions of kaspar-iot-hub, or `python kaspar_logger_sim.py`. Commands: `test`, `preview`, `once`, `backfill N`, `run`. License: MIT.
