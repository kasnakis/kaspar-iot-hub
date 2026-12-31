# LoRaWAN μέσω ChirpStack (1.11.0)

Οι συσκευές LoRaWAN φτάνουν στην KasPar-IoT μέσω του **δικού σας** ChirpStack v4. Το ChirpStack κρατά gateways, κλειδιά και
αποκωδικοποίηση. Η KasPar-IoT δέχεται τις τιμές και τις γράφει σε χρονοσειρές.

```
συσκευή → gateway → ChirpStack (codec) → HTTP integration → KasPar-IoT → κανάλια → χρονοσειρές
```

Ονόματα, διευθύνσεις και κλειδιά είναι παραδείγματα.

## 1. Διαλέξτε διάταξη

| Διάταξη | Πού είναι το ChirpStack | Διεύθυνση της KasPar-IoT | Πιστοποιητικό |
|---|---|---|---|
| **Α** | Στον ίδιο υπολογιστή ή το ίδιο δίκτυο | `http://host.docker.internal:18080` ή `http://192.168.1.60:18080` | Δεν χρειάζεται |
| **Β** | Σε άλλο δίκτυο, και ο server έχει [Let's Encrypt](../https/README.md) | `https://iot.example.org` (και `:θύρα`, αν δεν είναι η 443) | Τίποτα. Το ChirpStack το εμπιστεύεται ήδη |
| **Γ** | Σε άλλο δίκτυο, και ο server έχει μόνο την ιδιωτική CA | `https://203.0.113.10:18443` | Πρέπει να προσθέσετε τη CA στο ChirpStack (ενότητα 5) |

Μέσω internet χρησιμοποιήστε **μόνο HTTPS**. Σε κάθε μήνυμα ταξιδεύει το token της σύνδεσης. Μην προωθήσετε τη θύρα HTTP στον
router.

## 2. Στο ChirpStack: η συσκευή και ο codec

1. **Gateway:** online, στη συχνότητα της περιοχής σας (EU868 στην Ελλάδα).
2. **Device profile:** περιοχή, έκδοση LoRaWAN και OTAA όπως τα δίνει ο κατασκευαστής.
3. **Codec:** Payload codec → JavaScript functions. Μετατρέπει τα bytes της συσκευής σε τιμές. Παράδειγμα για 4 bytes:

   ```javascript
   // bytes 0-1: temperature x 100 (signed), bytes 2-3: humidity x 100 (unsigned), big endian
   function decodeUplink(input) {
     var b = input.bytes;
     if (b.length < 4) return { errors: ["expected 4 bytes, got " + b.length] };
     var t = (b[0] << 8) | b[1];
     if (t & 0x8000) t -= 0x10000;
     return { data: { temperature: t / 100, humidity: ((b[2] << 8) | b[3]) / 100 } };
   }
   ```
4. **Application → Add device:** DevEUI, device profile, και στα OTAA keys το Application key.

**Έλεγχος.** Στη συσκευή, καρτέλα **Events**, ανοίξτε ένα **up**. Πρέπει να έχει `object`:

```json
"object": { "temperature": 21.5, "humidity": 55.1 }
```

Χωρίς `object` η KasPar-IoT δεν παίρνει τιμές. Εξαίρεση είναι οι συσκευές με έτοιμο **device adapter** (π.χ. Milesight AT101), που
διαβάζει μόνος του τα bytes.

Για δοκιμές χωρίς δικό σας αισθητήρα, υπάρχει [firmware για Arduino MKR WAN 1310](../../firmware/KasparIoT_Universal_MKR1310/README.md)
με έτοιμο decoder.

## 3. Στην KasPar-IoT: νέα σύνδεση

**Συσκευές → LoRaWAN → Νέα σύνδεση** (διαχειριστής οργανισμού).

![Συνδέσεις και νέες συσκευές](images/01-syndeseis.png)

Δώστε όνομα. Εμφανίζονται το **endpoint** και το **token**. Το token φαίνεται **μία φορά**: αντιγράψτε το σε password manager.
Με «Νέο token» το προηγούμενο παύει αμέσως να ισχύει.

Από το endpoint κρατάτε πάντα το τελευταίο μέρος, `/integrations/chirpstack/v1/<id>`. Η αρχή του εξαρτάται από τη διάταξη.

## 4. Στο ChirpStack: HTTP integration

**Applications → η εφαρμογή → Integrations → HTTP.**

| Πεδίο | Τιμή |
|---|---|
| Payload encoding | **JSON** |
| Event endpoint URL(s) | `<διεύθυνση της διάταξης>/integrations/chirpstack/v1/<id>` |
| Headers | `Authorization` με τιμή `Bearer <token>`: η λέξη Bearer, ένα κενό, ολόκληρο το token |

- Το URL αρχίζει πάντα με `http://` ή `https://`. Χωρίς αυτό το ChirpStack δεν στέλνει τίποτα.
- **Διάταξη Α με Docker:** μέσα σε container το `localhost` είναι το ίδιο το container. Γράψτε `host.docker.internal`. Δοκιμή:

  ```
  docker run --rm curlimages/curl -s http://host.docker.internal:18080/ingest/health
  ```
- **Διάταξη Β:** η δοκιμή είναι

  ```
  docker run --rm curlimages/curl -s https://iot.example.org/ingest/health
  ```

Και στις δύο πρέπει να απαντήσει `{"status":"ok"}`. Από την 1.14.1 η απάντηση δεν έχει άλλες λεπτομέρειες.

Μετά το επόμενο uplink, η στήλη **Γεγονότα** της σύνδεσης ανεβαίνει και η συσκευή εμφανίζεται στις «Νέες συσκευές σε αναμονή».
Συνεχίστε στην ενότητα 6.

## 5. Μόνο για τη διάταξη Γ: η CA στο ChirpStack

Από τον φάκελο του chirpstack-docker, σε PowerShell.

1. Πάρτε το `kaspar-iot-ca.crt` από τον διαχειριστή της KasPar-IoT (**Συσκευές → Σύνδεση συσκευών**) και βάλτε το στον φάκελο
   `certs`. Είναι δημόσιο αρχείο, χωρίς κλειδί. Επιβεβαιώστε το SHA-256 του από άλλο κανάλι, π.χ. τηλέφωνο.
2. Δοκιμή:

   ```
   docker run --rm -v "${PWD}\certs:/c:ro" -e CURL_CA_BUNDLE=/c/kaspar-iot-ca.crt curlimages/curl -sS -m 10 https://203.0.113.10:18443/ingest/health
   ```
3. Αντίγραφο της λίστας CA του ChirpStack, με τη δική μας στο τέλος:

   ```
   docker compose cp chirpstack:/etc/ssl/certs/ca-certificates.crt certs\ca-bundle.crt
   ```
   ```
   Add-Content -Path certs\ca-bundle.crt -Value (Get-Content certs\kaspar-iot-ca.crt) -Encoding ascii
   ```
4. Νέο αρχείο `docker-compose.override.yml`, δίπλα στο `docker-compose.yml`:

   ```yaml
   services:
     chirpstack:
       environment:
         - SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
       volumes:
         - ./certs/ca-bundle.crt:/etc/ssl/certs/ca-certificates.crt:ro
   ```
5. ```
   docker compose up -d chirpstack
   ```

| Η δοκιμή απαντά | Σημαίνει |
|---|---|
| `{"status":"ok",…}` | Όλα σωστά |
| timeout ή `Could not connect` | Προώθηση θύρας ή firewall στην πλευρά της KasPar-IoT |
| `unable to get local issuer certificate` | Λάθος αρχείο CA |
| `no alternative certificate subject name matches` | Η διεύθυνση δεν είναι στο πιστοποιητικό. Προστίθεται από τη σελίδα «Πιστοποιητικά» |

Μετά από ενημέρωση του image του ChirpStack επαναλάβετε τα βήματα 3 και 5. Αν ο server αποκτήσει Let's Encrypt, περάστε στη
διάταξη Β και σβήστε το override.

## 6. Έγκριση της συσκευής

**Συσκευές → LoRaWAN → Νέες συσκευές σε αναμονή → Έγκριση.**

![Έγκριση με κανάλια](images/02-egkrisi.png)

1. Επιλέξτε σταθμό. Όνομα και κλειδί προτείνονται.
2. Για κάθε κλειδί του codec διαλέξτε χρονοσειρά του σταθμού, ή **+ νέα χρονοσειρά**.
3. **Έγκριση.** Συσκευή, χρονοσειρές και κανάλια γίνονται μαζί.

Κλειδιά που αφήσατε χωρίς κανάλι τα προσθέτετε αργότερα από την κάρτα της συσκευής. Όσα μηνύματα είχαν ήδη έρθει αποθηκεύονται με
**Επανεπεξεργασία**.

Συσκευή που δεν είναι δική σας: **Αγνόηση**.

## 7. Προαιρετικά: API του ChirpStack

Το κουμπί **API ChirpStack** της σύνδεσης ελέγχει το integration και εισάγει όλες τις συσκευές μιας εφαρμογής στην αναμονή. Θέλει
tenant API key του ChirpStack και ισχύει όταν η KasPar-IoT φτάνει το ChirpStack, δηλαδή συνήθως μόνο στη διάταξη Α. Για τις
μετρήσεις δεν χρειάζεται.

## 8. Συχνά προβλήματα

| Τι βλέπετε | Τι να ελέγξετε |
|---|---|
| Γεγονότα 0 | Το URL (`http://` ή `https://`, σωστή θύρα, όχι `localhost`) και αν έγινε uplink μετά τη ρύθμιση |
| `401` στα logs του ChirpStack | Παλιό token, ή λείπει το `Bearer ` |
| `403` | Η σύνδεση είναι απενεργοποιημένη στην KasPar-IoT |
| `415` | Payload encoding Protobuf. Αλλάξτε σε JSON |
| `UnknownIssuer`, `certificate` | Διάταξη Γ: η CA δεν έχει μπει στο ChirpStack (ενότητα 5) |
| Μηνύματα «χωρίς τιμές» | Λείπουν κανάλια. Η καρτέλα «Αντιστοιχίσεις» του σταθμού αφορά μόνο τις εισαγωγές CSV |
| Γεγονότα ανεβαίνουν, συσκευή δεν φαίνεται | Είναι ήδη εγκεκριμένη, ή στις αγνοημένες |
| «επανάληψη ×1» | Το ίδιο uplink ήρθε δύο φορές. Αποθηκεύτηκε μία |
| Η συσκευή δεν κάνει join | Application key, DevEUI, κεραία. Δείτε τα LoRaWAN frames του gateway |

Logs του ChirpStack: `docker compose logs --tail 50 chirpstack`.

## Ασφάλεια

- Token, Application key και API key μόνο σε password manager. Αν διαρρεύσει το token: **Νέο token** και αμέσως αλλαγή στο
  ChirpStack.
- Αλλάξτε τον αρχικό κωδικό `admin` του ChirpStack και μην ανοίξετε τη σελίδα του στο internet.
- Στην παραγωγή στέλνετε κάθε 5 έως 15 λεπτά, λόγω του ορίου εκπομπής (duty cycle) της ζώνης EU868.
