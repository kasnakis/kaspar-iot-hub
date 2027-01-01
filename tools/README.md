# Εργαλεία / Tools

Προγράμματα που τρέχουν στον υπολογιστή. Τα εργαλεία δοκιμών που φορτώνονται σε πλακέτα (ESP32, MKR WAN 1310) είναι στο [`firmware/`](../firmware). / Programs that run on your computer. The test tools that run on a board (ESP32, MKR WAN 1310) are in [`firmware/`](../firmware).

- **[KasparIoT_Logger_Simulator](KasparIoT_Logger_Simulator/README.md)** — εικονικός datalogger: μετρά, γράφει αρχεία (CSV, HYDRAS 3, Campbell TOA5, OTT MIS, Kisters ZRXP) και τα ανεβάζει στη θυρίδα SFTP / FTPS της πλατφόρμας, με ιστορικό ημερών, κενά και ακραίες τιμές για δοκιμές / a virtual datalogger that writes data files and uploads them to the SFTP / FTPS inbox of the platform (Python, Windows .exe: [Releases](https://github.com/kaspar-labs/kaspar-iot-hub/releases)).
- **LoRaWAN payload tester** — ενσωματωμένο στη [σελίδα](https://kaspar-labs.github.io/kaspar-iot-hub/#developers) / built into the [website](https://kaspar-labs.github.io/kaspar-iot-hub/#developers).

Δείτε επίσης / See also: [Universal ESP32 MQTT Client](../firmware/KasparIoT_Universal_ESP32/README.md) (MQTT/TLS) · [Universal LoRaWAN Client](../firmware/KasparIoT_Universal_MKR1310/README.md) (LoRaWAN).

Επόμενα / Planned: αποστολή τηλεμετρίας HTTP/MQTT από τον Logger Simulator, εργαλείο ελέγχου CSV πριν την εισαγωγή, Node-RED flows.
