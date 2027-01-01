<p align="center"><img src="assets/logo.svg" alt="KasPar-IoT" width="360"></p>

<p align="center"><b>Από τον αισθητήρα στην απόφαση · From sensor to decision</b></p>

<p align="center">
  <a href="https://kaspar-labs.github.io/kaspar-iot-hub/">🌐 Ιστοσελίδα / Website</a> ·
  <a href="#ελληνικά">Ελληνικά</a> ·
  <a href="#english">English</a>
</p>

---

## Ελληνικά

Δημόσιο repository υποστήριξης της πλατφόρμας **KasPar-IoT**, μιας πλατφόρμας IoT πολλών οργανισμών για περιβαλλοντική, υδρολογική, μετεωρολογική, γεωτεχνική και βιομηχανική τηλεμετρία.

Εδώ θα βρείτε οδηγούς, firmware δοκιμών, decoders, βοηθητικά εργαλεία και υλικό παρουσίασης. **Ο πηγαίος κώδικας της πλατφόρμας δεν περιλαμβάνεται.**

### Αρχές σχεδιασμού

1. **Απομόνωση οργανισμών στη βάση:** η PostgreSQL επιβάλλει με Row-Level Security ποιος βλέπει τι, όχι μόνο η εφαρμογή.
2. **Ταυτότητα συσκευής με ACL στον broker:** κάθε συσκευή έχει δικό της token και δημοσιεύει μόνο στο δικό της topic· η ανάκληση ισχύει αμέσως.
3. **Idempotency, `seq` και επιβεβαίωση:** οι επαναλήψεις δεν γράφονται δύο φορές· ένα μήνυμα επιβεβαιώνεται μόνο αφού αποθηκευτεί, και η προώθηση σε τρίτους κρατά κάθε τιμή στην ουρά μέχρι να την επιβεβαιώσει ο παραλήπτης.
4. **Το ακατέργαστο μήνυμα μένει:** κάθε μήνυμα φυλάσσεται όπως ήρθε και ξαναεπεξεργάζεται όταν αλλάξει η αντιστοίχιση ή ο decoder.
5. **Ποιότητα στον πυρήνα:** κανόνες, σημαίες ποιότητας, διορθώσεις με έγκριση και alarms είναι μέρος της ροής κάθε μέτρησης.

Νέοι τύποι συσκευών προστίθενται με **adapters**: ένα πακέτο με κανάλια, μονάδες, κανόνες απόρριψης, alarms και δοκιμαστικά μηνύματα, που η πλατφόρμα ελέγχει πριν το δεχτεί, χωρίς αλλαγή κώδικα. Ο adapter προτείνει τα κανάλια στην έγκριση της συσκευής, κρατά συμβάντα και στοιχεία της συσκευής, γράφει το ιστορικό της με τη δική του ώρα και δείχνει ως προειδοποίηση ό,τι απέρριψε. Πρώτοι: Milesight AT101 (LoRaWAN), Shelly 1PM Mini Gen3 (MQTT) και insigh.io MET.io (μέσω ThingsBoard, με την ώρα του datalogger).

Από την έκδοση **1.10.0**, **οθόνες πολλών σταθμών** δείχνουν μαζί τελευταίες τιμές και γραφήματα από έως 30 σταθμούς. Ο ρόλος «Βάρδια» τις ανοίγει μόνιμα σε αίθουσα ελέγχου, χωρίς πρόσβαση σε τίποτε άλλο ([οδηγός](guides/screens/README.md)).

Από την έκδοση **1.11.0**, **υπολογισμοί με τύπους** φτιάχνουν νέες χρονοσειρές από υπάρχουσες, π.χ. παροχή από στάθμη και ταχύτητα. Ο διαχειριστής γράφει ή διαλέγει τον τύπο, βλέπει προεπισκόπηση στα δικά του δεδομένα και τον ενεργοποιεί, χωρίς κώδικα ([οδηγός](guides/calculations/README.md)).

Από την έκδοση **1.12.0**, **alarms με συνθήκη** ειδοποιούν για όσα δεν φαίνονται σε ένα μόνο όριο, π.χ. «ρελέ ON χωρίς κατανάλωση για 2 λεπτά» ([οδηγός](guides/alarms/README.md)). Οι μετρητές δείχνουν **κατανάλωση** ανά ώρα, ημέρα ή μήνα, οι καταστάσεις δείχνουν **ON / OFF** αντί για 1 / 0, και οι συσκευές με GPS τη **διαδρομή** τους στον χάρτη ([οδηγός](guides/devices/README.md)).

Από την έκδοση **1.13.0**, **έγκαιρη προειδοποίηση**: η στάθμη έχει τρία επίπεδα (Προειδοποίηση, Συναγερμός, Κρίσιμο), και ο **ρυθμός ανόδου** ειδοποιεί πριν φτάσει στο όριο ([οδηγός](guides/alarms/README.md)). Άλλα συστήματα διαβάζουν σταθμούς και μετρήσεις με **κλειδί API** ([οδηγός](guides/api/README.md)). Η αποστολή **SMS** μέσω παρόχου είναι σε δοκιμαστική χρήση.

Από την έκδοση **1.14.0**, **αναφορές** σε σελίδα, Excel και PDF: ποιες συσκευές σταμάτησαν, τι πήγε στραβά, m³ και kWh ανά σταθμό με σύγκριση, και κάθε μέτρηση ενός σταθμού ανά ημέρα. Στέλνονται μόνες τους με email, και κάθε παραλήπτης λαμβάνει μόνο τους σταθμούς που βλέπει. Τα κενά στα δεδομένα γράφονται, δεν συμπληρώνονται ([οδηγός](guides/reports/README.md)).

Από την έκδοση **1.14.1**, ένας νέος διαχειριστής στήνει τη **σύνδεση δύο βημάτων** μόνο με κωδικό ενεργοποίησης μίας χρήσης που του δίνει άλλος διαχειριστής ([οδηγός](guides/two-factor/README.md)).

Από την έκδοση **1.15.0**, κάθε σταθμός έχει **δική του καρτέλα**: στοιχεία, φωτογραφίες, εξοπλισμό και ιστορικό επισκέψεων. Τηλέφωνα, οδηγίες πρόσβασης και σειριακοί δεν φαίνονται σε όσους έχουν μόνο προβολή, και από τις φωτογραφίες αφαιρείται η θέση GPS. Ένα κανάλι αλλάζει χρονοσειρά με μία ενέργεια, μαζί με τις τιμές του ([οδηγός](guides/stations/README.md)).

| Φάκελος | Περιεχόμενο |
|---|---|
| [`index.html`](index.html) | Η σελίδα παρουσίασης (GitHub Pages), δίγλωσση |
| [`firmware/KasparIoT_Universal_ESP32`](firmware/KasparIoT_Universal_ESP32) | ESP32 MQTT client με TLS/mTLS και ρύθμιση από μενού Serial |
| [`firmware/KasparIoT_Universal_MKR1310`](firmware/KasparIoT_Universal_MKR1310) | LoRaWAN client για Arduino MKR WAN 1310 + decoder ChirpStack v4 |
| [`guides`](guides) | Οδηγοί σύνδεσης και εγκατάστασης |
| [`tools/KasparIoT_Logger_Simulator`](tools/KasparIoT_Logger_Simulator) | Εικονικός datalogger για τον υπολογιστή: αρχεία στη θυρίδα SFTP / FTPS (Python, Windows .exe) |
| [`tools`](tools) | Βοηθητικά εργαλεία για τον υπολογιστή |
| [`marketing`](marketing) | Infographics και υλικό παρουσίασης |
| [`assets`](assets) | Λογότυπα και εικονίδια |

### Εργαλεία δοκιμών

Ένα εργαλείο για κάθε τρόπο που φτάνουν τα δεδομένα στην πλατφόρμα. Στο `firmware/` είναι ό,τι φορτώνεται σε πλακέτα· στο `tools/` ό,τι τρέχει στον υπολογιστή.

| Εργαλείο | Δοκιμάζει | Τρέχει σε | Οδηγός |
|---|---|---|---|
| Universal ESP32 MQTT Client | MQTT με TLS / mTLS | ESP32 / ESP32-S3 | [οδηγός](firmware/KasparIoT_Universal_ESP32/README.md) |
| Universal LoRaWAN Client | LoRaWAN (OTAA, EU868) μέσω ChirpStack | Arduino MKR WAN 1310 | [οδηγός](firmware/KasparIoT_Universal_MKR1310/README.md) |
| Logger Simulator | Αρχεία dataloggers (CSV, HYDRAS 3, TOA5, MIS, ZRXP) μέσω SFTP / FTPS | Windows (.exe) ή Python | [οδηγός](tools/KasparIoT_Logger_Simulator/README.md) · [λήψη .exe](https://github.com/kaspar-labs/kaspar-iot-hub/releases) |

> ⚠️ Τα εργαλεία δοκιμών είναι **πειραματικές εκδόσεις**. Μην χρησιμοποιείτε παραγωγικά κλειδιά ή κωδικούς σε κοινόχρηστες πλακέτες, και μη στέλνετε τεχνητά δεδομένα σε σταθμούς με πραγματικές μετρήσεις.

## English

Public companion repository for **KasPar-IoT**, a multi-tenant IoT platform for environmental, hydrological, meteorological, geotechnical and industrial telemetry.

It holds guides, test firmware, decoders, helper tools and presentation material. **The platform's source code is not included.**

### Design principles

1. **Tenant isolation in the database:** PostgreSQL enforces who sees what with Row-Level Security, not only the application.
2. **Device identity with broker ACLs:** every device has its own token and publishes only to its own topic; revocation is immediate.
3. **Idempotency, `seq` and acknowledgement:** retries are never stored twice; a message is acknowledged only after it is stored, and forwarding keeps each value queued until the receiver confirms it.
4. **The raw message is kept:** every message is stored as it arrived and is reprocessed when a mapping or decoder changes.
5. **Quality at the core:** rules, quality flags, approved corrections and alarms are part of every measurement's path.

New device types are added with **adapters**: a package of channels, units, discard rules, alarms and test messages that the platform checks before accepting it, with no code change. The adapter proposes the channels when a device is approved, keeps device events and attributes, stores the device's own history with its timestamps and shows what it discarded as a warning. First adapters: Milesight AT101 (LoRaWAN), Shelly 1PM Mini Gen3 (MQTT) and insigh.io MET.io (via ThingsBoard, with the datalogger's own timestamps).

Since version **1.10.0**, **multi-station screens** show latest values and charts from up to 30 stations together. A control-room role keeps them open permanently, with access to nothing else ([guide, in Greek](guides/screens/README.md)).

Since version **1.11.0**, **formula calculations** create new time series from existing ones, e.g. discharge from water level and flow velocity. An administrator writes or picks the formula, previews it on real data and activates it, with no code ([guide, in Greek](guides/calculations/README.md)).

Since version **1.12.0**, **condition alarms** report what a single limit cannot show, e.g. "relay ON without consumption for 2 minutes" ([guide, in Greek](guides/alarms/README.md)). Meters show **consumption** per hour, day or month, states read **ON / OFF** instead of 1 / 0, and devices with GPS show their **track** on the map ([guide, in Greek](guides/devices/README.md)).

Since version **1.13.0**, **early warning**: a water level has three steps (warning, alert, critical), and the **rate of rise** reports before the limit is reached ([guide, in Greek](guides/alarms/README.md)). Other systems read stations and measurements with an **API key** ([guide, in Greek](guides/api/README.md)). **SMS** through a provider is in trial use.

Since version **1.14.0**, **reports** as a page, Excel and PDF: which devices stopped, what went wrong, m³ and kWh per station with a comparison, and every measurement of a station per day. They are sent by email on a schedule, and each recipient gets only the stations they can see. Gaps in the data are stated, not filled in ([guide, in Greek](guides/reports/README.md)).

Since version **1.14.1**, a new administrator sets up **two-factor login** only with a single-use activation code from another administrator ([guide, in Greek](guides/two-factor/README.md)).

Since version **1.15.0**, every station has **its own record**: details, photos, equipment and a history of visits. Phone numbers, access instructions and serial numbers are hidden from view-only users, and the GPS position is removed from photos. A channel moves to another time series in one step, together with its values ([guide, in Greek](guides/stations/README.md)).

| Folder | Contents |
|---|---|
| [`index.html`](index.html) | Bilingual showcase page (GitHub Pages) |
| [`firmware/KasparIoT_Universal_ESP32`](firmware/KasparIoT_Universal_ESP32) | ESP32 MQTT client with TLS/mTLS and serial-menu configuration |
| [`firmware/KasparIoT_Universal_MKR1310`](firmware/KasparIoT_Universal_MKR1310) | LoRaWAN client for the Arduino MKR WAN 1310 + ChirpStack v4 decoder |
| [`guides`](guides) | Connection and installation guides |
| [`tools/KasparIoT_Logger_Simulator`](tools/KasparIoT_Logger_Simulator) | Virtual datalogger for your computer: files to the SFTP / FTPS inbox (Python, Windows .exe) |
| [`tools`](tools) | Helper tools for your computer |
| [`marketing`](marketing) | Infographics and presentation material |
| [`assets`](assets) | Logos and icons |

### Test tools

One tool for every way data reaches the platform. `firmware/` holds what runs on a board; `tools/` holds what runs on your computer.

| Tool | Tests | Runs on | Guide |
|---|---|---|---|
| Universal ESP32 MQTT Client | MQTT with TLS / mTLS | ESP32 / ESP32-S3 | [guide](firmware/KasparIoT_Universal_ESP32/README.md) |
| Universal LoRaWAN Client | LoRaWAN (OTAA, EU868) via ChirpStack | Arduino MKR WAN 1310 | [guide](firmware/KasparIoT_Universal_MKR1310/README.md) |
| Logger Simulator | Datalogger files (CSV, HYDRAS 3, TOA5, MIS, ZRXP) over SFTP / FTPS | Windows (.exe) or Python | [guide](tools/KasparIoT_Logger_Simulator/README.md) · [download .exe](https://github.com/kaspar-labs/kaspar-iot-hub/releases) |

> ⚠️ The test tools are **experimental**. Do not use production keys or passwords on shared boards, and do not send synthetic data to stations with real measurements. The guides are currently in Greek.

## Άδεια / License

- Κώδικας / Code: [MIT](LICENSE)
- Τεκμηρίωση και υλικό παρουσίασης / Documentation and presentation material: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- Το όνομα και το λογότυπο KasPar-IoT δεν καλύπτονται από τις παραπάνω άδειες. / The KasPar-IoT name and logo are not covered by these licenses.
