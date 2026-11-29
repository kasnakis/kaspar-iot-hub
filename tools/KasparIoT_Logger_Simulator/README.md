# KasPar-IoT Logger Simulator

Ένας **εικονικός datalogger**. Κάνει μετρήσεις, γράφει αρχεία δεδομένων και τα ανεβάζει στη **θυρίδα SFTP / FTPS** μιας πλατφόρμας KasPar-IoT, όπως ένας πραγματικός logger στο πεδίο. Τρέχει σε Windows και Linux, χωρίς πλακέτα και χωρίς logger.

Χρησιμεύει για:
- **δοκιμή της θυρίδας** χωρίς πραγματικό datalogger (onboarding, οδηγοί, εκπαίδευση);
- **demo** με σταθμό που έχει ζωντανά δεδομένα όλη μέρα, και ιστορικό ημερών με μία εντολή;
- **κανόνες ποιότητας και alarms**, με σκόπιμα κενά, ακραίες τιμές και διπλές γραμμές;
- **φόρτο**, με πολλούς εικονικούς loggers ταυτόχρονα (ένας φάκελος ρυθμίσεων για τον καθένα).

Ανήκει στην ίδια οικογένεια με τα `KasparIoT_Universal_ESP32` (MQTT/TLS) και `KasparIoT_Universal_MKR1310` (LoRaWAN).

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
| `csv` | Γενικό CSV: διαχωριστικό, δεκαδικό, μορφή χρόνου της επιλογής σας | «Γενικό CSV · ερωτηματικό, δεκαδικό κόμμα, ηη/μμ/εεεε» ή «Γενικό CSV · κόμμα, ISO χρόνος», ή δικές σας ρυθμίσεις (βλ. 2.1) | ίδια με `file.timezone` (όχι με `iso`/`epoch`) |
| `hydras3` | `Date;air_temperature;…`, χρόνος `2026-11-30 12:00:00`, δεκαδικό `.` | «HYDRAS 3 · CSV export» | το preset έχει ήδη `+02:00` |
| `toa5` | Campbell TOA5 (`.dat`): 4 γραμμές κεφαλίδας, `TIMESTAMP`, `RECORD`, `NAN` | «Campbell Scientific · TOA5» | ίδια με `file.timezone` (το TOA5 δεν γράφει ζώνη) |
| `mis` | OTT MIS: `<STATION>…</STATION><SENSOR>…</SENSOR>…`, γραμμές `ημερομηνία;ώρα;τιμή` | «OTT · MIS» | ίδια με `file.timezone` |
| `zrxp` | Kisters ZRXP: κεφαλίδες `#…|*|`, `TZUTC`, γραμμές `yyyyMMddHHmmss τιμή`, κενή τιμή `-777` | «Kisters · ZRXP» | δεν χρειάζεται (το αρχείο λέει UTC) |

**Κλειδιά:** στα `csv`, `hydras3` και `toa5` το κλειδί της χρονοσειράς στην πλατφόρμα είναι το όνομα της στήλης (`column`, αλλιώς `key`). Στα `mis` και `zrxp` είναι το `sensor` (αλλιώς `key`). Στην KasPar-IoT ορίζετε ένα **κανάλι** ανά κλειδί προς τη χρονοσειρά του σταθμού.

**Ζώνη ώρας:** οι υδρομετεωρολογικοί loggers κρατούν συνήθως **χειμερινή ώρα όλο τον χρόνο**: `+02:00`, που είναι και η προεπιλογή. Με `Europe/Athens` (θερινή ώρα) η ώρα 03:00–04:00 της τελευταίας Κυριακής του Οκτωβρίου γράφεται δύο φορές, και η πλατφόρμα δεν μπορεί να ξεχωρίσει τις δύο. Το ίδιο συμβαίνει και με πραγματικούς loggers.

### 2.1 Δικές σας ρυθμίσεις CSV

Παράδειγμα: `file.format = "csv"`, `delimiter = ";"`, `decimal = ","`, `time_format = "%d/%m/%Y %H:%M"`, `timezone = "+02:00"`. Στο προφίλ βάζετε τα ίδια: διαχωριστικό `;`, δεκαδικό `,`, μορφή χρόνου `%d/%m/%Y %H:%M` (ή `auto`), ζώνη `+02:00`. Το κουμπί «Δοκιμή με δείγμα» του προφίλ δέχεται ένα αρχείο από το `preview` ή το `--dry-run` (§5).

## 3. Πριν ξεκινήσετε, στην KasPar-IoT

1. Η **θυρίδα** είναι ανοιχτή (`kaspar-iot inbox`) και η θύρα της ανοιχτή στο firewall (SFTP `2222`· για FTPS `2121` **και** όλο το passive εύρος).
2. **Προφίλ συσκευής** με μορφή «Αρχείο datalogger» και το preset του §2.
3. **Συσκευή** στον σταθμό με αυτό το προφίλ, **ενεργή**.
4. Κάρτα της συσκευής → «Αρχεία datalogger» → «Θυρίδα SFTP / FTPS» → **«Δημιουργία λογαριασμού»**. Κρατήστε:
   - **χρήστη** (= το κλειδί της συσκευής);
   - **κωδικό** (εμφανίζεται μία φορά);
   - **fingerprint** (SFTP: `SHA256:…`, FTPS: `AB:CD:…`).
5. Μετά το πρώτο αρχείο: «Κλειδιά χωρίς κανάλι» → ένα κανάλι ανά κλειδί → «Επανεπεξεργασία» για τα πρώτα αρχεία.

## 4. Εγκατάσταση

**Με Python 3.10+** (Windows ή Linux):
```
py -m pip install -r requirements.txt
```
Στο Linux: `python3 -m pip install -r requirements.txt`. Το `tzdata` χρειάζεται στα Windows για ζώνες όπως `Europe/Athens`.

**Ως .exe** (Windows, χωρίς Python στον υπολογιστή που θα τρέχει): στον φάκελο αυτό, μία φορά, σε υπολογιστή με Python:
```
powershell -NoProfile -ExecutionPolicy Bypass -File .\build-exe.ps1
```
Το αποτέλεσμα είναι το `dist\kaspar-logger-sim.exe`. Το `logger-sim.json` μπαίνει δίπλα στο `.exe`.

## 5. Χρήση

**Μενού** (όπως η επιλογή 6 του ESP32): ρυθμίσεις, δοκιμή σύνδεσης, προεπισκόπηση, αποστολή, ιστορικό, ζωντανή λειτουργία.
```
py kaspar_logger_sim.py
```
Την πρώτη φορά δημιουργεί το `logger-sim.json` με παράδειγμα (5 χρονοσειρές: θερμοκρασία, υγρασία, βροχή, στάθμη, μπαταρία).

**Εντολές:**

| Εντολή | Τι κάνει |
|---|---|
| `py kaspar_logger_sim.py test` | Σύνδεση, έλεγχος fingerprint, login, λίστα του φακέλου. Δεν στέλνει τίποτα |
| `py kaspar_logger_sim.py preview` | Δείχνει το επόμενο αρχείο χωρίς να το στείλει |
| `py kaspar_logger_sim.py once` | Στέλνει τώρα τις γραμμές που περιμένουν (την πρώτη φορά: της τελευταίας περιόδου αποστολής) |
| `py kaspar_logger_sim.py backfill 7` | Ιστορικό 7 ημερών, ένα αρχείο ανά ημέρα· μετά η ζωντανή λειτουργία συνεχίζει από εκεί |
| `py kaspar_logger_sim.py run` | Ζωντανή λειτουργία μέχρι `Ctrl+C` |
| `py kaspar_logger_sim.py init` | Γράφει ένα `logger-sim.json` με το παράδειγμα |

**Επιλογές:**
- `--config ΑΡΧΕΙΟ`: άλλο αρχείο ρυθμίσεων, π.χ. ένα ανά logger.
- `--dry-run`: γράφει τα αρχεία στον φάκελο `out\` αντί να τα στείλει.
- `--verbose`: περισσότερα μηνύματα.

**Κωδικός:** μην τον αφήνετε στο αρχείο ρυθμίσεων. Ορίστε τη μεταβλητή περιβάλλοντος:
```powershell
$env:KASPAR_INBOX_PASSWORD = 'ο-κωδικός-της-κάρτας'
py kaspar_logger_sim.py run
```
Αλλιώς, από το μενού σας τον ζητά σε κάθε εκκίνηση.

**Ως υπηρεσία:** στα Windows, με το Task Scheduler («At startup», ενέργεια `kaspar-logger-sim.exe run`, «Start in» = ο φάκελος). Στο Linux, με μια μονάδα `systemd` και `Restart=always`.

## 6. Ρυθμίσεις (`logger-sim.json`)

| Ενότητα / πεδίο | Προεπιλογή | Περιγραφή |
|---|---|---|
| `logger.name` | `sim-logger-1` | Όνομα του logger (στα ονόματα αρχείων) |
| `logger.state_file` / `log_file` / `output_dir` | `logger-sim.state.json` / `logger-sim.log` / `out` | Κατάσταση, log, φάκελος του `--dry-run` |
| `platform.protocol` | `sftp` | `sftp` (προτείνεται, μία θύρα) ή `ftps` (explicit TLS, passive) |
| `platform.host` / `port` | — / `2222` | Διεύθυνση της πλατφόρμας και θύρα της θυρίδας (FTPS: `2121`) |
| `platform.username` | — | Το κλειδί της συσκευής |
| `platform.password` / `password_env` | κενό / `KASPAR_INBOX_PASSWORD` | Κωδικός· προτιμήστε τη μεταβλητή περιβάλλοντος |
| `platform.sftp_fingerprint` / `ftps_fingerprint` | κενό | Από την κάρτα της συσκευής. Κενό: στο μενού σας ρωτά στην πρώτη σύνδεση· στις εντολές σταματά |
| `platform.trust_on_first_use` | `false` | `true` = δέχεται το πρώτο fingerprint χωρίς ερώτηση (μόνο για δοκιμές) |
| `platform.remote_dir` / `timeout_s` | `/` / `30` | Φάκελος (η θυρίδα δέχεται μόνο `/`) και χρονικό όριο |
| `file.format` | `csv` | `csv`, `hydras3`, `toa5`, `mis`, `zrxp` (§2) |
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

Τα `min`/`max` κόβουν τις τιμές. Στον τυχαίο περίπατο λειτουργούν ως «τοίχοι» που ανακλούν την τιμή.

## 7. Αντιμετώπιση προβλημάτων

| Μήνυμα | Τι κάνετε |
|---|---|
| `cannot reach host:port` / timeout | Λάθος διεύθυνση ή θύρα, η θυρίδα κλειστή, ή κόβει το firewall (της πλατφόρμας ή του παρόχου, π.χ. το firewall του VPS) |
| `the SFTP identity … does not match` | Το fingerprint δεν είναι το ίδιο με της κάρτας. Αν η θυρίδα εγκαταστάθηκε από την αρχή, βάλτε το νέο· **αλλιώς μη συνδεθείτε** |
| `the … fingerprint is not set` | Βάλτε το fingerprint της κάρτας στο `platform.sftp_fingerprint` / `ftps_fingerprint`, ή συνδεθείτε μία φορά από το μενού |
| `login refused` | Χρήστης = κλειδί συσκευής ακριβώς· σωστός κωδικός· συσκευή ενεργή· λογαριασμός όχι κλειδωμένος («Νέος κωδικός» στην κάρτα ξεκλειδώνει) |
| FTPS: συνδέεται αλλά κολλά στην αποστολή | Οι passive θύρες δεν περνούν από το firewall, ή λάθος «Διεύθυνση της θυρίδας». Ή χρησιμοποιήστε SFTP |
| Στην πλατφόρμα το αρχείο πάει στο `failed` | Οι ρυθμίσεις του προφίλ δεν ταιριάζουν με το αρχείο (§2): δοκιμάστε το αρχείο του `preview` στη «Δοκιμή με δείγμα» του προφίλ |
| Οι μετρήσεις φαίνονται 2 ώρες μετατοπισμένες | Η ζώνη ώρας του προφίλ δεν είναι ίδια με το `file.timezone` |

## 8. Ασφάλεια

- Το `logger-sim.json`, το `*.state.json` και το `*.log` είναι στο `.gitignore`. Μην ανεβάζετε ποτέ κωδικούς ή fingerprints μιας πραγματικής εγκατάστασης.
- Ο έλεγχος fingerprint προστατεύει από server που προσποιείται τη θυρίδα. Μην τον απενεργοποιείτε σε σύνδεση μέσω internet.
- Τα δεδομένα είναι **τεχνητά**. Μην τα στέλνετε σε σταθμό με πραγματικές μετρήσεις.

## 9. Δοκιμές (για προγραμματιστές)

```
py -m pip install -r requirements-dev.txt
py -m pytest tests
```

---

### English summary

A virtual datalogger for the SFTP / FTPS inbox of KasPar-IoT. It measures the series you define (daily cycle, random walk, rain events, constant, sine, step, counter, uniform), writes a file every `upload_every_min` minutes in one of the formats of the platform's file profile presets (generic CSV, HYDRAS 3 CSV, Campbell TOA5, OTT MIS, Kisters ZRXP), and uploads it as `*.part` + rename. It pins the server identity (SFTP host key `SHA256:…` or FTPS certificate SHA-256, both on the device card), keeps unsent rows for the next upload (store and forward), and can backfill days of history. Start with `python kaspar_logger_sim.py` for the interactive menu, or use `test`, `preview`, `once`, `backfill N`, `run`. License: MIT.
