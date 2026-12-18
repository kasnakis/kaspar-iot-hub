# Συσκευές Shelly με MQTT (1.12.0)

Ρελέ και μετρητές ενέργειας Shelly, Gen2 και νεότερα, στέλνουν κατευθείαν στην KasPar-IoT με MQTT και κρυπτογράφηση TLS. Δεν
χρειάζεται το cloud της Shelly.

> **Προσοχή:** τα Shelly συνδέονται σε τάση δικτύου. Η ηλεκτρολογική σύνδεση γίνεται από ηλεκτρολόγο, με κομμένο το ρεύμα. Ο
> οδηγός αφορά μόνο τις ρυθμίσεις.

Τα ονόματα, τα κλειδιά και οι διευθύνσεις είναι παραδείγματα.

## 1. Adapter ή script;

| | Adapter | Script στη συσκευή |
|---|---|---|
| Για | Shelly 1PM Mini Gen3 | Κάθε άλλο μοντέλο, ή δικά σας κλειδιά |
| Προφίλ στην KasPar-IoT | **Device adapter (κατάλογος)** → `shelly/1pm-mini-gen3` | Μεταφορά **MQTT**, μορφή **KasPar JSON** |
| Πότε στέλνει | Σε κάθε αλλαγή και κάθε λεπτό | Κάθε πότε ορίζει το script |
| «Generic status update over MQTT» | Ανοιχτό | Κλειστό |

Μην τα συνδυάσετε στην ίδια συσκευή. Με προφίλ adapter, τα μηνύματα του script αγνοούνται.

![Τα κανάλια του adapter](images/01-adapter.png)

## 2. Στην KasPar-IoT

1. **Συσκευές → Προφίλ συσκευών → Νέο προφίλ**, όπως στον πίνακα. Αναμενόμενο διάστημα `60` δευτερόλεπτα.
2. **Διαχείριση σταθμού → Συσκευές → Νέα συσκευή** με αυτό το προφίλ → **Ενεργοποίηση**. Σημειώστε το **κλειδί συσκευής**, π.χ.
   `demo-shelly-d1`.
3. **Νέο token → Αντιγραφή.** Δίνεται μία φορά.

   ![Νέο token](images/03-token.png)
4. **Συσκευές → Σύνδεση συσκευών:** κατεβάστε το **`kaspar-iot-ca.crt`** και σημειώστε διεύθυνση και θύρα του broker. Το
   `ca_cert.h` είναι μόνο για ESP32.

Η CA χρειάζεται ακόμη και αν η εφαρμογή έχει πιστοποιητικό Let's Encrypt. Εκείνο αφορά τη σελίδα, όχι τον broker MQTT.

## 3. Στο Shelly

Ανοίξτε τη σελίδα του από το τοπικό δίκτυο. Τα ονόματα των πεδίων μπορεί να διαφέρουν λίγο ανάλογα με το firmware.

![Οι οδηγίες της εφαρμογής](images/02-odigies.png)

1. **Firmware:** ενημερώστε το πρώτα.
2. **Πιστοποιητικά TLS:** ανεβάστε το `kaspar-iot-ca.crt` στο **Custom certificate authority (CA) PEM bundle** → **Upload**. Τα δύο
   πεδία «client» μένουν κενά.
3. **Settings → MQTT:**

| Πεδίο | Τιμή |
|---|---|
| Enable | Ναι |
| Connection type | **User TLS** |
| MQTT prefix | `kaspar/v1/devices/demo-shelly-d1`, **χωρίς** `/telemetry` στο τέλος |
| Server | `iot.example.org:8883`, όπως στη σελίδα «Σύνδεση συσκευών» |
| Client ID, Username | Το κλειδί συσκευής |
| Password | Το token |
| Enable RPC over MQTT, RPC status notifications | Κλειστά |
| Generic status update over MQTT | Ανοιχτό με adapter, κλειστό με script |

4. **Save** και επανεκκίνηση.

Με στατική IP συμπληρώστε και **Gateway** και **DNS**. Χωρίς DNS το Shelly δεν βρίσκει τον server.

### Ασφάλεια της συσκευής

- Βάλτε κωδικό στη σελίδα του Shelly και κλείστε το δικό του Access Point.
- Κλείστε το MQTT debug log αφού τελειώσετε.
- **Ρελέ που δεν έχει διακόπτη τοίχου:** βάλτε την είσοδο σε **detached** και ορίστε τι κάνει μετά από διακοπή ρεύματος (off ή
  restore last). Μια ασύνδετη είσοδος σε λειτουργία «follow» μπορεί να αλλάξει το ρελέ μόνη της.

## 4. Κανάλια

Μετά το πρώτο μήνυμα: κάρτα συσκευής → **Κανάλια από τα κλειδιά της συσκευής**.

![Κανάλια από τα κλειδιά](images/04-kanalia.png)

Ελέγξτε ονόματα και μονάδες και πατήστε **Δημιουργία**. Φτιάχνονται μαζί κανάλια και χρονοσειρές, και αποθηκεύονται και οι τιμές
που έχουν ήδη έρθει.

Η ενέργεια (`energy_total`, `total_energy`) είναι **μετρητής σε Wh** που μεγαλώνει συνέχεια. Μετά από ενημέρωση firmware μπορεί να
πέσει κατά λιγότερο από 1 Wh, λόγω στρογγύλευσης.

Επόμενα βήματα, από την 1.12.0:

- **Κατανάλωση ανά ώρα και ημέρα, και ON / OFF αντί για 1 / 0:** με adapter γίνονται μόνα τους σε νέα κανάλια. Με script ορίστε το
  **Είδος** των χρονοσειρών `total_energy` και `relay_on` ([οδηγός](../devices/README.md)).
- **Έτοιμη Οθόνη:** κάρτα συσκευής → Δημιουργία Οθόνης (με adapter).
- **Alarm «ρελέ ON χωρίς κατανάλωση», υπέρταση, υπερθέρμανση:** [οδηγός alarms](../alarms/README.md).

Για ενεργό ισχύ από τάση, ένταση και συντελεστή ισχύος υπάρχει έτοιμος [τύπος υπολογισμού](../calculations/README.md).

## 5. Script για μοντέλα χωρίς adapter

**Scripts → Create script.** Το παράδειγμα είναι για μετρητή με δύο κανάλια μέτρησης (Shelly EM Gen3: `em1:0`, `em1:1`). Αλλάξτε το
κλειδί συσκευής και τον πίνακα.

```javascript
// KasPar-IoT: one flat JSON message per minute. [key in KasPar-IoT, component of the Shelly, field, sub-field]
let KEY = "demo-shelly-d1";
let EVERY_MS = 60000;
let FIELDS = [
  ["voltage", "em1:0", "voltage"],
  ["frequency", "em1:0", "freq"],
  ["current_1", "em1:0", "current"],
  ["active_power_1", "em1:0", "act_power"],
  ["power_factor_1", "em1:0", "pf"],
  ["total_energy_1", "em1data:0", "total_act_energy"],
  ["current_2", "em1:1", "current"],
  ["active_power_2", "em1:1", "act_power"],
  ["power_factor_2", "em1:1", "pf"],
  ["total_energy_2", "em1data:1", "total_act_energy"]
];

function send() {
  if (!MQTT.isConnected()) { print("MQTT offline"); return; }
  let out = {}, n = 0;
  for (let i = 0; i < FIELDS.length; i++) {
    let f = FIELDS[i], s = Shelly.getComponentStatus(f[1]);
    if (!s) continue;
    let v = s[f[2]];
    if (f.length > 3 && v) v = v[f[3]];
    if (typeof v === "number" || typeof v === "boolean") { out[f[0]] = v; n++; }
  }
  if (n === 0) { print("no values: check the component names"); return; }
  MQTT.publish("kaspar/v1/devices/" + KEY + "/telemetry", JSON.stringify(out), 1, false);
}

Timer.set(EVERY_MS, true, send);
send();
```

Για ρελέ με μέτρηση (component `switch:0`) ο πίνακας είναι:

```javascript
let FIELDS = [
  ["voltage", "switch:0", "voltage"],
  ["current", "switch:0", "current"],
  ["active_power", "switch:0", "apower"],
  ["total_energy", "switch:0", "aenergy", "total"],
  ["relay_on", "switch:0", "output"],
  ["device_temperature", "switch:0", "temperature", "tC"]
];
```

- **Save → Start**, και ενεργοποιήστε το **Run on startup**.
- Ποια components έχει το μοντέλο σας: `http://<IP του Shelly>/rpc/Shelly.GetStatus` στον browser.
- Η ώρα της μέτρησης είναι η ώρα λήψης. Αν η σύνδεση λείπει, οι τιμές εκείνου του διαστήματος χάνονται. Ο μετρητής ενέργειας
  συνεχίζει κανονικά.

Το script έχει δοκιμαστεί σε προσομοίωση και όχι σε κάθε μοντέλο. Ελέγξτε τις πρώτες τιμές με αυτές που δείχνει η σελίδα του
Shelly.

## 6. Συχνά προβλήματα

| Τι βλέπετε | Τι να ελέγξετε |
|---|---|
| `Failed to resolve` στο Debug log | DNS. Με στατική IP συμπληρώστε Gateway και DNS |
| Σφάλμα TLS ή πιστοποιητικού | Ανεβάσατε το `kaspar-iot-ca.crt`; Η διεύθυνση είναι ακριβώς αυτή της σελίδας «Σύνδεση συσκευών»; |
| `Not authorized` | Username ίδιο με το κλειδί συσκευής, Password το τελευταίο token, συσκευή ενεργή |
| Συνδέεται, αλλά δεν αποθηκεύεται τίποτα | Λείπουν κανάλια (ενότητα 4) |
| Συνδέεται, αλλά δεν έρχονται μηνύματα | Adapter: το «Generic status update» ανοιχτό και το prefix χωρίς `/telemetry`. Script: τρέχει; |
| Σταμάτησε μετά από διακοπή ρεύματος | Script: λείπει το «Run on startup» |
