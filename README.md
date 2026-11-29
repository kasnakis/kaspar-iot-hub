<p align="center"><img src="assets/logo.svg" alt="KasPar-IoT" width="360"></p>

<p align="center"><b>Από τον αισθητήρα στην απόφαση · From sensor to decision</b></p>

<p align="center">
  <a href="https://kasnakis.github.io/kaspar-iot-hub/">🌐 Ιστοσελίδα / Website</a> ·
  <a href="#ελληνικά">Ελληνικά</a> ·
  <a href="#english">English</a>
</p>

---

## Ελληνικά

Δημόσιο repository υποστήριξης της πλατφόρμας **KasPar-IoT**, μιας πλατφόρμας IoT πολλών οργανισμών για περιβαλλοντική, υδρολογική, μετεωρολογική, γεωτεχνική και βιομηχανική τηλεμετρία.

Εδώ θα βρείτε οδηγούς, firmware δοκιμών, decoders, βοηθητικά εργαλεία και υλικό παρουσίασης. **Ο πηγαίος κώδικας της πλατφόρμας δεν περιλαμβάνεται.**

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
| Logger Simulator | Αρχεία dataloggers (CSV, HYDRAS 3, TOA5, MIS, ZRXP) μέσω SFTP / FTPS | Windows (.exe) ή Python | [οδηγός](tools/KasparIoT_Logger_Simulator/README.md) · [λήψη .exe](https://github.com/kasnakis/kaspar-iot-hub/releases) |

> ⚠️ Τα εργαλεία δοκιμών είναι **πειραματικές εκδόσεις**. Μην χρησιμοποιείτε παραγωγικά κλειδιά ή κωδικούς σε κοινόχρηστες πλακέτες, και μη στέλνετε τεχνητά δεδομένα σε σταθμούς με πραγματικές μετρήσεις.

## English

Public companion repository for **KasPar-IoT**, a multi-tenant IoT platform for environmental, hydrological, meteorological, geotechnical and industrial telemetry.

It holds guides, test firmware, decoders, helper tools and presentation material. **The platform's source code is not included.**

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
| Logger Simulator | Datalogger files (CSV, HYDRAS 3, TOA5, MIS, ZRXP) over SFTP / FTPS | Windows (.exe) or Python | [guide](tools/KasparIoT_Logger_Simulator/README.md) · [download .exe](https://github.com/kasnakis/kaspar-iot-hub/releases) |

> ⚠️ The test tools are **experimental**. Do not use production keys or passwords on shared boards, and do not send synthetic data to stations with real measurements. The guides are currently in Greek.

## Άδεια / License

- Κώδικας / Code: [MIT](LICENSE)
- Τεκμηρίωση και υλικό παρουσίασης / Documentation and presentation material: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- Το όνομα και το λογότυπο KasPar-IoT δεν καλύπτονται από τις παραπάνω άδειες. / The KasPar-IoT name and logo are not covered by these licenses.
