# Κλειδιά API: άλλο σύστημα διαβάζει τα δεδομένα σας (1.13.0)

Ένα SCADA, το Power BI, το Grafana ή η πλατφόρμα ενός Δήμου μπορεί να διαβάζει σταθμούς, μετρήσεις και ενεργά alarms χωρίς λογαριασμό χρήστη, με ένα
**κλειδί API**. Το κλειδί μόνο διαβάζει. Δεν αλλάζει τίποτα.

Οι εικόνες έχουν επινοημένους σταθμούς και τεχνητά δεδομένα.

## 1. Νέο κλειδί

**Διαχείριση → Κλειδιά API → Νέο κλειδί** (διαχειριστής οργανισμού).

![Νέο κλειδί](images/01-neo-kleidi.png)

- **Ένα κλειδί για κάθε σύστημα.** Έτσι, αν χρειαστεί να ανακαλέσετε ένα, τα άλλα συνεχίζουν.
- **Σταθμοί:** δώστε μόνο όσους χρειάζεται. «Όλοι» σημαίνει και όσοι προστεθούν αργότερα.
- **Διάρκεια:** έως 2 έτη. 30 ημέρες πριν λήξει, η λίστα το δείχνει με κόκκινο.

Το κλειδί φαίνεται **μόνο μία φορά**. Πατήστε **Αντιγραφή** και βάλτε το στο σύστημα που θα το χρησιμοποιεί.

![Το κλειδί φαίνεται μία φορά](images/02-mia-fora.png)

> Το κλειδί είναι κωδικός. Μην το στέλνετε με email ή chat και μην το γράφετε μέσα σε κοινόχρηστο αρχείο.

## 2. Χρήση

Η διεύθυνση των παραδειγμάτων είναι `https://iot.example.org`. Γράψτε τη δική σας. Το κλειδί πάει στην κεφαλίδα `Authorization`, ποτέ μέσα στη διεύθυνση.

| Τι | Διεύθυνση |
|---|---|
| Σταθμοί | `/api/v1/stations` |
| Χρονοσειρές σταθμού | `/api/v1/stations/{σταθμός}/timeseries` |
| Τελευταίες τιμές σταθμού | `/api/v1/stations/{σταθμός}/latest-values` |
| Μετρήσεις χρονοσειράς | `/api/v1/timeseries/{χρονοσειρά}/measurements?from=2026-12-01T00:00:00Z&limit=500` |
| Ενεργά alarms | `/api/v1/alarms` |

**Windows PowerShell:**

```powershell
$key = Read-Host "Key"
$h = @{ Authorization = "Bearer $key" }
(Invoke-RestMethod -Headers $h -Uri "https://iot.example.org/api/v1/stations").items | Select-Object id, name, code
```

**Linux / macOS:**

```bash
read -rs KASPAR_KEY
curl -H "Authorization: Bearer $KASPAR_KEY" "https://iot.example.org/api/v1/stations"
```

**Python**, όλες οι μετρήσεις από μια ημερομηνία:

```python
import os, time, requests

API = "https://iot.example.org/api/v1"
HEAD = {"Authorization": "Bearer " + os.environ["KASPAR_KEY"]}

def get(path, **params):
    while True:
        answer = requests.get(API + path, headers=HEAD, params=params, timeout=30)
        if answer.status_code != 429:
            answer.raise_for_status()
            return answer.json()
        time.sleep(int(answer.headers["Retry-After"]))

def measurements(series, since):
    cursor = None
    while True:
        params = {"from": since, "limit": 500}
        if cursor:
            params["cursor"] = cursor
        page = get(f"/timeseries/{series}/measurements", **params)
        yield from page["items"]
        cursor = page["next_cursor"]
        if not cursor:
            return
```

- **Οι ώρες είναι σε UTC.** Το `from` και το `to` θέλουν ζώνη ώρας, π.χ. `Z`.
- **Ποια τιμή ισχύει:** το `effective_value`. Έχει μέσα την εγκεκριμένη διόρθωση. Το `value` είναι η αρχική μέτρηση.
- **Έως 60 κλήσεις το λεπτό** ανά κλειδί. Για πολλούς σταθμούς ρωτήστε ανά 5 ή 15 λεπτά, όχι συνέχεια.

## 3. Παρακολούθηση και ανάκληση

![Τα κλειδιά του οργανισμού](images/03-lista.png)

Η λίστα δείχνει πότε και από ποια IP χρησιμοποιήθηκε κάθε κλειδί. Η **Ανάκληση** ισχύει αμέσως και δεν αναιρείται. Αν χαθεί ένα κλειδί, ανακαλέστε το και
φτιάξτε νέο. Σταθμοί και λήξη δεν αλλάζουν σε υπάρχον κλειδί.

## 4. Τι δεν δίνεται

Ονόματα χρηστών, σχόλια, σημειώσεις σταθμών, ονόματα αρχείων, συσκευές, μέλη, ιστορικό alarms, και η **θέση ή η διαδρομή** μιας συσκευής με GPS. Οι συντεταγμένες
των σταθμών δίνονται.

## 5. Συχνά ερωτήματα

| Απάντηση | Σημαίνει |
|---|---|
| 401 | Το κλειδί είναι λάθος, ανακλήθηκε ή έληξε. Το κείμενο της απάντησης λέει ποιο από όλα |
| 403 | Αυτή η διεύθυνση δεν διαβάζεται με κλειδί |
| 404 | Δεν υπάρχει, ή ο σταθμός δεν ανήκει στο κλειδί |
| 429 | Πάνω από 60 κλήσεις σε ένα λεπτό. Περιμένετε όσα δευτερόλεπτα λέει το `Retry-After` |
