import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import compose
import manual

ROOT = os.path.dirname(HERE)
OUTPUT_NAME = "panduan-rakit"

PICTURE_WORDS = {
    "ESP32-S3-DevKitC-1 layout shown. Check the labels printed on your board.":
        "Gambar memakai tata letak ESP32-S3-DevKitC-1. Ikuti tulisan di papan Anda.",
    "Dashed = already on the engine.": "Putus-putus = sudah terpasang di mesin.",
    "Screw order: follow your tape marks from B1 and B2.": "Urutan sekrup: ikuti tanda COM dan NO Anda.",
    "All six screws stay empty.": "Keenam sekrup tetap kosong.",
    "The thick motor cable is not touched.": "Kabel motor yang tebal tidak disentuh.",
    "No power bank: the battery feeds everything.": "Tanpa power bank: semua dari aki.",
    "Button: use the two pins that beep only while it is pressed. The third pin stays empty.": "Tombol: pakai dua pin yang bunyi hanya saat ditekan. Pin ketiga dibiarkan kosong.",
    "which 2 pins? beeper test": "2 pin yang mana? tes buzzer",
    "Wiper: the screw that changes against both others when the knob turns.":
        "Wiper: sekrup yang nilainya berubah terhadap dua sekrup lain saat knob diputar.",
    "Throttle runs backwards: swap the two end wires.": "Gas terbalik: tukar dua kabel ujung.",
    "wiper screw ? check with the meter": "sekrup wiper ? cek dengan meter",
    "CDI switch": "saklar CDI",
    "starter button": "tombol starter",
    "end": "ujung",
    "throttle": "gas",
    "push button": "tombol tekan",
    "spark must stay the same with this board connected ?": "percikan harus tetap sama dengan papan ini terpasang ?",
    "tap signal and ground only, never the supply wire ?": "sadap sinyal dan ground saja, jangan kabel catu ?",
    "No resistor needed: the ESP32 pulls pin 5 up by itself.": "Tanpa resistor: ESP32 menarik pin 5 ke atas sendiri.",
    "probe tip": "ujung sensor",
    "reading falls when heated: swap these two ?": "angka turun saat dipanaskan: tukar dua kabel ini ?",
    "Never feed the module from 5 V: its signal goes straight to the ESP32.": "Jangan beri modul 5 V: sinyalnya langsung ke ESP32.",
    "fuse 3 A": "sekring 3 A",
    "fuse 5 A": "sekring 5 A",
    "fuse 10 A": "sekring 10 A",
    "arm switch": "saklar pengaman",
    "stop button": "tombol stop",
    "empty": "kosong",
    "signal wire only": "kabel sinyal saja",
    "black sensor cable": "kabel sensor hitam",
    "starter control wire ?": "kabel kontrol starter ?",
    "CDI label says 12 V max ?": "label CDI: maks 12 V ?",
    "CDI supply": "catu CDI",
    "R ? (from M1)": "R ? (dari hasil ukur)",
    "step-down, set to 5.0 V": "step-down, setel 5,0 V",
    "step-down, set to 5.0 V first": "step-down, setel 5,0 V dulu",
    "USB: power bank or computer": "USB: sumber daya",
    "USB power": "daya USB",
    "jumper cap removed": "jumper dilepas",
    "ignition": "pengapian",
    "throttle": "gas",
    "CDI red wire, at relay 2 NO": "merah CDI, di relay 2 NO",
    "servo red wire, at step-down OUT+": "merah servo, di step-down OUT+",
    "+ stays empty": "+ kosong",
    "GND screw stays empty": "sekrup GND kosong",
    "over 16 V on a lead ? do not connect it": "kabel di atas 16 V ? jangan disambung",
    "On both modules the + pin and the GND screw stay empty.": "Di kedua modul, pin + dan sekrup GND dibiarkan kosong.",
    "Feed the sensor from 3V3, never 5 V or 12 V: its signal goes straight to the ESP32.":
        "Beri sensor 3V3, jangan 5 V atau 12 V: sinyalnya langsung ke ESP32.",
    "signal": "sinyal",
    "wire colours ? ask the seller": "warna kabel ? tanya penjual",
    "bolt this end down": "baut ujung ini",
    "tank sits on this end": "tangki di ujung ini",
    "E+ red": "E+ merah",
    "A+ green": "A+ hijau",
    "Feed the HX711 from 3V3, never 5 V.": "Beri HX711 3V3, jangan 5 V.",
    "Load cell side: red, black, white, green.": "Sisi load cell: merah, hitam, putih, hijau.",
    "red": "merah",
    "black": "hitam",
    "fuel hose from the tank": "selang bensin dari tangki",
    "to the carburettor": "ke karburator",
    "The arrow on the sensor points to the carburettor.": "Panah di sensor menghadap karburator.",
    "petrol-proof ? check for leaks every run": "tahan bensin ? cek bocor tiap kali jalan",
}

EXTRA_CSS = """
  .cover { height: auto; display: block; }
  .cover h1 { font-size: 22pt; }
  .cover .sub { margin-bottom: 8pt; }
  .cover h3 { margin: 9pt 0 4pt; }
  .cover table { font-size: 9.2pt; margin-bottom: 4pt; }
  .cover th, .cover td { padding: 2.2pt 7pt 2.2pt 0; }
  .rules li { margin: 0 0 4pt; }
  .card .note { border: 1.5px solid var(--warning); border-radius: 8px; padding: 5pt 9pt; margin: 0 0 7pt; font-size: 9.8pt; }
  .card .note b { color: var(--warning); }
  .who.build { border-color: var(--warning); color: var(--warning); }
  .who.test { border-color: var(--success); color: var(--success); }
"""

RULES = [
    "Kerjakan satu kartu sampai selesai. Centang tiap langkah. Urutan: R1, K1, X1, S1, N2, T1, R2, R3, lalu V1, W1, F2. F1 tidak wajib. N1 hanya cadangan.",
    "Pasang kabel menurut tulisan di papan, bukan menurut posisi di gambar.",
    "Hanya modul lama memakai jumper JD-VCC. Jangan sambungkan jalur 12 V lama ke modul SLA-05VDC.",
    "Sekring di setiap kabel dari aki +, sedekat mungkin ke aki.",
    "Keenam sekrup relay kosong sampai kartu R2 dan R3.",
    "Keran bensin tutup di semua kartu.",
    "Kartu yang memutar mesin: kedua busi dilepas, dipasang di cop-nya, ditaruh di logam mesin.",
    "Tangan, lengan baju dan alat jauh dari ring gear dan hub baling-baling.",
    "Relay klik sendiri: putuskan sumber daya starter dan CDI secara terpisah. Mencabut ESP32 saja tidak aman.",
]

EDGE_PINS = [
    ("`5V`", "Relay `VCC`", "R1"),
    ("`7`", "Relay `IN1`, relay starter", "R1, R3"),
    ("`9`", "Tombol stop di mesin", "X1"),
    ("`10`", "Relay `IN2`, relay pengapian", "R1, R2"),
    ("`18`", "Servo, kabel oranye", "S1"),
    ("`5`", "Optocoupler `V1`, sensor RPM", "N2"),
    ("`11`, `12`, `13`", "Modul sensor suhu: `CS`, `SCK`, `SO`", "T1"),
    ("`2`", "Modul sensor tegangan 1, pin `S` (tegangan CDI)", "V1"),
    ("`3`", "Modul sensor tegangan 2, pin `S` (tegangan servo)", "V1"),
    ("`14`", "Sensor angin, kabel sinyal", "W1"),
    ("`15`", "Sensor aliran bensin, kabel sinyal", "F2"),
    ("`16`, `17`", "Tidak wajib: modul timbangan HX711: `DT`, `SCK`", "F1"),
    ("`3V3`", "Modul sensor suhu `VCC`, sensor angin `VCC`, sensor aliran bensin merah, HX711 `VCC`", "T1, W1, F2, F1"),
    ("`4`", "Cadangan: colokan 3-pin CDI, kabel kuning, lewat resistor", "N1"),
    ("`G`", "Servo cokelat, optocoupler `G`, step-down `OUT−`, modul sensor suhu `GND`, modul sensor tegangan `-`, sensor angin `GND`, sensor aliran bensin hitam, HX711 `GND`", "S1, N2, T1, V1, W1, F2, F1"),
]

CONTROL_PINS = [
    ("`13`", "Tombol starter (modul tombol, pin pertama hasil tes buzzer)", "K1"),
    ("`12`", "Saklar CDI, terminal pertama", "K1"),
    ("`4`", "Knob gas, sekrup wiper", "K1"),
    ("`3V3`", "Knob gas, sekrup ujung, lewat resistor 3,3 kΩ", "K1"),
    ("`G`", "Modul tombol pin kedua hasil tes buzzer, saklar CDI terminal kedua, knob gas sekrup ujung lainnya", "K1"),
]

CARDS = [
    {
        "id": "R1", "layout": "R1", "title": "Modul relay ke ESP32 edge", "tag": "relay lama saja · bukan SLA-05VDC",
        "note": "<b>Status:</b> R1 sudah jalan dengan `VCC` dari step-down. Itu hanya boleh selama sekrup kosong. Sebelum R2, kerjakan langkah 2 dan 3.",
        "build": [
            "Lepas jumper kecil di header 3-pin relay (`JD-VCC`, `VCC`, `GND`). Simpan.",
            "Solder jadi satu kedua pad `IN-OUT` di bawah papan ESP32 edge. Pad tidak ada: stop, lapor.",
            "ESP32 `5V` → relay `VCC`. Lepas kabel `VCC` dari step-down.",
            "ESP32 `7` → relay `IN1` (starter).",
            "ESP32 `10` → relay `IN2` (pengapian).",
            "Aki + → sekring 5 A → relay `JD-VCC`.",
            "Aki − → relay `GND` di header 3-pin.",
            "Keenam sekrup relay tetap kosong.",
        ],
        "check": [
            "ESP32 `5V` ke `G`, hanya daya USB: [blank] V. Harus sekitar 5 V.",
            "`JD-VCC` ke `GND`: [blank] V. Harus sekitar 12 V.",
            "Aki tersambung, USB ESP32 dicabut: relay tidak klik, LED relay mati.",
            "USB dipasang lagi: relay tetap tidak klik.",
        ],
        "stop": "relay klik sendiri, atau LED relay menyala saat ESP32 tanpa daya.",
    },
    {
        "id": "K1", "layout": "K1", "title": "Saklar CDI, tombol starter dan knob gas ke ESP32 kontrol", "tag": "di meja komputer",
        "build": [
            "Modul tombol starter 3 pin: buzzer, cari dua pin yang bunyi hanya saat tombol ditekan. Pin: [blank] dan [blank].",
            "Pin pertama → ESP32 `13`. Pin kedua → ESP32 `G`.",
            "Pin ketiga dibiarkan kosong, walau bertulisan `VCC`. Modul ini tidak disambung ke `3V3` atau `5V`.",
            "Saklar CDI: buzzer, cari dua terminal yang bunyi hanya di posisi `I`. Terminal ketiga (lampu) dibiarkan kosong.",
            "Terminal pertama → ESP32 `12`. Terminal kedua → ESP32 `G`.",
            "Ohmmeter di sekrup papan knob, dua-dua, sambil knob diputar. Pasangan yang tetap sekitar 10 kΩ = dua ujung. Sekrup ketiga = wiper: sekrup [blank].",
            "Sekrup ujung pertama → resistor 3,3 kΩ → ESP32 `3V3`. Jangan ke 5 V.",
            "Sekrup wiper → ESP32 `4`.",
            "Sekrup ujung kedua → ESP32 `G`.",
        ],
        "check": [
            "ESP32 diberi daya. Voltmeter dari `G` ke sekrup wiper, knob habis ke bawah: [blank] V. Harus di bawah 0,15 V.",
            "Knob habis ke atas: [blank] V. Harus antara 2,0 dan 2,7 V.",
            "Tegangan turun saat knob diputar naik: tukar dua kabel ujung.",
            "Buzzer dari ESP32 `12` ke `G`: bunyi di posisi `I`, diam di posisi `O`.",
        ],
        "stop": "tegangan wiper di atas 2,8 V. Resistor 3,3 kΩ belum terpasang, atau kabel `G` lepas.",
    },
    {
        "id": "X1", "layout": "A7", "title": "Tombol stop di mesin", "tag": "di mesin · gas ke idle saat ditekan",
        "build": [
            "Pasang tombol tekan di tempat yang mudah dijangkau dari samping mesin, jauh dari baling-baling.",
            "Satu kaki tombol → ESP32 `9`.",
            "Kaki yang lain → ESP32 `G`.",
        ],
        "check": [
            "Buzzer dari ESP32 `9` ke `G`: bunyi hanya saat tombol ditekan.",
        ],
        "stop": "buzzer bunyi terus tanpa tombol ditekan.",
    },
    {
        "id": "S1", "layout": "A6", "title": "Servo gas dan catu 5 V", "tag": "di mesin · kabel gas dilepas dulu",
        "build": [
            "Lepas clevis kabel gas dari lengan servo.",
            "Aki + → sekring 5 A → step-down `IN+`. Aki − → step-down `IN−`.",
            "Sebelum servo disambung: putar sekrup step-down sampai keluaran 5,0 V. Terbaca: [blank] V",
            "Step-down `OUT+` → kabel merah servo. `OUT−` → kabel cokelat servo.",
            "Kabel cokelat servo juga → ESP32 `G`.",
            "ESP32 `18` → kabel oranye servo.",
            "Kapasitor 470 µF di `OUT+` dan `OUT−`, sisi bergaris ke `OUT−`.",
        ],
        "check": [
            "Servo diam, tidak berdengung, tidak panas.",
            "Kabel merah servo ke cokelat: [blank] V. Harus 5,0 V.",
        ],
        "stop": "servo berdengung keras atau panas, atau ESP32 restart saat servo bergerak.",
    },
    {
        "id": "N2", "layout": "N2", "title": "Sensor RPM lewat optocoupler", "tag": "di mesin · saluran 1 papan optocoupler",
        "build": [
            "Mesin mati, CDI mati. Sadap kabel sensor hall di colokan hitamnya. Jangan potong kabel.",
            "Kabel sinyal sensor → sekrup `IN1` di papan optocoupler. Ikuti tulisan di papan.",
            "Kabel ground sensor → `G` di sebelah `IN1`. Kabel catu sensor tidak disadap.",
            "Sekrup `V1`, di seberang `IN1` → ESP32 `5`.",
            "`G` di sebelah `V1` → ESP32 `G`.",
            "Tidak ada resistor, tidak ada 5 V atau 3,3 V ke papan ini.",
        ],
        "check": [
            "CDI hidup, hub diputar tangan: lampu kecil saluran 1 berkedip sekali tiap putaran.",
            "Penguji menghitung pulsa: 5 putaran = 5 pulsa. Kalau 0: tukar dua kabel di sisi `IN1`.",
            "Busi di luar, di logam mesin: percikan sama kuat dengan papan terpasang dan dilepas.",
        ],
        "stop": "percikan melemah atau tidak teratur dengan papan terpasang. Lepas dua kabel di sisi `IN1`, lapor.",
    },
    {
        "id": "T1", "layout": "T1", "title": "Sensor suhu (termokopel) ke ESP32 edge", "tag": "di mesin · modul jauh dari panas",
        "build": [
            "Buzzer dari ujung logam sensor ke tiap kabelnya. Bunyi: ya / tidak [blank]. Kalau bunyi: lapor dulu, ujung sensor harus diisolasi dari logam mesin.",
            "Dua kabel sensor ke terminal sekrup modul, `+` dan `−`. Kabel yang ditarik magnet = `−`.",
            "Modul `VCC` → ESP32 `3V3`. Jangan ke 5 V.",
            "Modul `GND` → ESP32 `G`.",
            "Modul `SCK` → ESP32 `12`.",
            "Modul `CS` → ESP32 `11`.",
            "Modul `SO` → ESP32 `13`.",
            "Pasang modul jauh dari mesin dan knalpot: modul hanya tahan 85 °C.",
            "Kabel sensor jauh dari kabel busi dan CDI.",
            "Pasang ujung sensor di kepala silinder. Posisi: [blank]",
        ],
        "check": [
            "Modul `VCC` ke `GND`: [blank] V. Harus sekitar 3,3 V.",
            "Penguji membaca suhu, mesin dingin: [blank] °C. Harus kira-kira suhu ruangan.",
            "Ujung sensor digenggam: angka naik. Kalau turun: tukar dua kabel sensor.",
        ],
        "stop": "angka turun saat dipanaskan, terbaca 0 terus, atau loncat-loncat saat mesin hidup.",
    },
    {
        "id": "R2", "layout": "C4", "title": "Relay pengapian ke kabel daya CDI", "tag": "relay lama saja · bukan SLA-05VDC",
        "note": "<b>Syarat:</b> relay `VCC` sudah dari pin `5V` ESP32 (kartu R1 langkah 2 dan 3).",
        "build": [
            "Buzzer di tiga sekrup relay 2, tanpa daya: dua yang bunyi = `COM` dan `NC`. Yang ketiga = `NO`. Tandai `NO`.",
            "Minta penguji menyalakan relay 2: sekrup yang sekarang bunyi dengan `NO` = `COM`. Tandai `COM`.",
            "Lepas kabel merah CDI dari sumbernya sekarang.",
            "Catu + → sekring 3 A → relay 2 `COM`.",
            "Relay 2 `NO` → kabel merah CDI. Kabel hitam CDI tetap.",
        ],
        "check": [
            "Relay 2 mati: CDI merah ke hitam: [blank] V. Harus 0 V.",
            "Relay 2 hidup: [blank] V. Tidak boleh di atas 12 V.",
        ],
        "stop": "CDI terbaca di atas 12 V, atau ada tegangan saat relay 2 mati.",
    },
    {
        "id": "R3", "layout": "C6", "title": "Relay starter dan saklar pengaman", "tag": "relay lama saja · bukan SLA-05VDC",
        "build": [
            "Cari kabel kontrol starter yang tipis, yang biasanya ke tombol start. Bukan kabel motor yang tebal.",
            "Aki dilepas. Ukur kabel itu ke aki −: [blank] Ω. Harus di atas 2 Ω.",
            "Tandai `COM` dan `NO` relay 1 seperti di kartu R2.",
            "Aki + → sekring 10 A → saklar pengaman → relay 1 `COM`.",
            "Relay 1 `NO` → kabel kontrol starter.",
            "Saklar pengaman tetap OFF.",
        ],
        "check": [
            "Bensin tutup, busi dilepas dan di logam mesin, tangan jauh dari ring gear.",
            "Saklar pengaman OFF, penguji menekan start: relay 1 klik, mesin tidak bergerak.",
            "Saklar pengaman ON, penguji menekan start: mesin berputar, berhenti sendiri dalam 4 detik.",
        ],
        "stop": "starter berputar lebih dari 4 detik. Langsung matikan saklar pengaman.",
    },
    {
        "id": "V1", "layout": "V1", "title": "Tegangan CDI dan servo ke ESP32 edge", "tag": "di mesin · dua modul kecil",
        "build": [
            "Sebelum menyambung: ukur dengan meter. CDI merah ke hitam, pengapian hidup: [blank] V. Servo merah ke cokelat: [blank] V. Kalau salah satu di atas 16 V: modulnya jangan disambung, lapor.",
            "Modul 1: sekrup `VCC` → kabel merah CDI, di sekrup `NO` relay 2.",
            "Modul 1: pin `S` → ESP32 `2`. Pin `-` → ESP32 `G`.",
            "Modul 2: sekrup `VCC` → kabel merah servo, di step-down `OUT+`.",
            "Modul 2: pin `S` → ESP32 `3`. Pin `-` → ESP32 `G`.",
            "Di kedua modul: pin `+` dan sekrup `GND` dibiarkan kosong.",
        ],
        "check": [
            "Modul 1, pin `S` ke `G`, pengapian hidup: [blank] V. Harus seperlima tegangan CDI, di bawah 3,3 V.",
            "Modul 2, pin `S` ke `G`: [blank] V. Harus sekitar 1 V.",
            "Penguji membaca kedua tegangan di layar: selisih dengan meter paling banyak 0,5 V.",
        ],
        "stop": "pin `S` terbaca di atas 3,3 V. Lepas kabel `VCC` modul itu.",
    },
    {
        "id": "W1", "layout": "W1", "title": "Sensor kecepatan angin ke ESP32 edge", "tag": "di stand · sensor hanya 3V3",
        "build": [
            "Pasang sensor tegak dan dibaut kuat, di tempat yang tidak bisa mengenai baling-baling kalau lepas. Posisi: [blank]",
            "Warna kabel tiap penjual berbeda: ikuti lembar dari penjual. `VCC`: [blank]. `GND`: [blank]. Sinyal: [blank].",
            "Sensor `VCC` → ESP32 `3V3`. Jangan ke 5 V atau 12 V.",
            "Sensor `GND` → ESP32 `G`.",
            "Kabel sinyal sensor → ESP32 `14`.",
            "Catat rumus dari penjual, atau jumlah pulsa per putaran: [blank]",
        ],
        "check": [
            "Sensor `VCC` ke `GND`: [blank] V. Harus sekitar 3,3 V.",
            "Mangkuk diam: penguji membaca 0. Mangkuk diputar tangan: angka naik, lalu kembali 0.",
        ],
        "stop": "angka di atas 0 saat mangkuk ditahan diam, atau loncat saat mesin hidup.",
    },
    {
        "id": "F2", "layout": "F2", "title": "Sensor aliran bensin di selang bensin", "tag": "sensor lama saja · bukan OF05ZAT",
        "build": [
            "Keran bensin tutup, mesin dingin, nampan dan lap di bawah selang. Tidak ada api atau percikan di dekatnya.",
            "Potong selang bensin di antara saringan bensin dan karburator. Panah di sensor menghadap karburator.",
            "Masukkan selang penuh ke kedua nipel, pasang klem di masing-masing.",
            "Pasang sensor mendatar di tempat yang terlihat, jauh dari knalpot dan silinder.",
            "Kabel merah sensor → ESP32 `3V3`. Jangan ke 5 V atau 12 V.",
            "Kabel hitam sensor → ESP32 `G`.",
            "Kabel sinyal sensor (biasanya kuning) → ESP32 `15`.",
        ],
        "check": [
            "Buka keran bensin, lihat kedua nipel selama satu menit: kering total.",
            "Sensor merah ke hitam: [blank] V. Harus sekitar 3,3 V.",
            "Penguji mengukur: alirkan tepat 200 mL lewat sensor ke gelas ukur, lalu pasang dan klem selang lagi.",
            "Mesin hidup: langsam dan tarikan sama seperti sebelum sensor dipasang.",
        ],
        "stop": "bensin merembes di mana pun, badan sensor melunak, keruh atau retak, atau mesin tersendat. Lepas sensor, sambung selang lagi.",
    },
    {
        "id": "F1", "layout": "F1", "title": "Tidak wajib: timbangan bensin di bawah tangki", "tag": "di samping mesin · bukan di rangka mesin",
        "build": [
            "Baut ujung load cell tempat kabel keluar ke alas yang kokoh. Alas tidak boleh berdiri di rangka mesin. Panah di ujung load cell menghadap ke bawah.",
            "Baut pelat datar di ujung yang lain. Tangki berdiri di pelat itu.",
            "Tidak ada yang boleh menyentuh tangki atau pelat selain selang bensin. Selang menggantung longgar.",
            "Load cell merah → HX711 `E+`. Hitam → `E-`. Putih → `A-`. Hijau → `A+`.",
            "HX711 `VCC` → ESP32 `3V3`. Jangan ke 5 V.",
            "HX711 `GND` → ESP32 `G`.",
            "HX711 `DT` → ESP32 `16`.",
            "HX711 `SCK` → ESP32 `17`.",
            "Empat kabel tipis load cell jauh dari kabel busi dan CDI.",
        ],
        "check": [
            "HX711 `VCC` ke `GND`: [blank] V. Harus sekitar 3,3 V.",
            "Tangki kosong di pelat. Penguji menyetel nol.",
            "Taruh beban yang beratnya diketahui, misalnya kemasan 1 kg tertutup. Penguji menyetel 1000 g.",
            "Beban diangkat: sekitar 0 g. Ditaruh lagi: sekitar 1000 g.",
        ],
        "stop": "angka bergeser lebih dari 20 g tanpa disentuh, atau loncat saat mesin hidup: tangki atau selang menyentuh sesuatu, atau alas bergetar.",
    },
    {
        "id": "N1", "layout": "C2", "title": "Cadangan: colokan RPM CDI ke ESP32", "tag": "hanya kalau kartu N2 mengganggu percikan",
        "build": [
            "CDI diberi daya, mesin diam. Probe hitam di kabel cokelat colokan 3-pin CDI. Probe merah di merah: [blank] V. Di kuning: [blank] V.",
            "Laporkan dua angka itu. Tunggu nilai resistornya: [blank]",
            "Kabel kuning → resistor itu → ESP32 `4`.",
            "Kabel cokelat → ESP32 `G`. Kabel merah dibiarkan kosong.",
        ],
        "check": [
            "ESP32 `4` ke `G`, ESP32 hidup: [blank] V. Harus di bawah 3,3 V.",
            "Sama, USB ESP32 dicabut: [blank] V. Harus di bawah 3,3 V.",
        ],
        "stop": "pin `4` terbaca di atas 3,3 V. Lepas kabel kuning.",
    },
]


def inline(text):
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text.replace("[blank]", '<span class="blank"></span>')


def translated(layout):
    for group in ("tags", "labels"):
        for item in layout.get(group, []):
            item["text"] = PICTURE_WORDS.get(item["text"], item["text"])
    return layout


def picture(layout_id, instance):
    layout = translated(json.load(open(os.path.join(ROOT, "layouts", layout_id + ".json"))))
    layout["id"] = instance
    svg, warnings = compose.compose(layout)
    for warning in warnings:
        print("%s WARNING %s" % (instance, warning))
    return svg, float(layout["height"]) > float(layout["width"])


def checklist(items):
    rows = "".join('<li><label><input type="checkbox"><span>%s</span></label></li>' % inline(item) for item in items)
    return "<ol>%s</ol>" % rows


def card(spec):
    svg, _ = picture(spec["layout"], "ID" + spec["id"])
    note = '<p class="note">%s</p>' % inline(spec["note"]) if "note" in spec else ""
    return """  <article class="card">
    <header><span class="num">%s</span><h4>%s</h4><span class="tag">%s</span></header>
    <div class="body">
      %s
      <div class="steps">
        %s
        <span class="who build">Pasang</span>
        %s
        <span class="who test">Ukur dan cek</span>
        %s
        <p class="stop"><b>Stop kalau</b> %s</p>
      </div>
    </div>
  </article>
""" % (spec["id"], spec["title"], spec["tag"], svg, note, checklist(spec["build"]), checklist(spec["check"]),
       inline(spec["stop"]))


def pin_table(title, rows):
    body = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % tuple(inline(cell) for cell in row) for row in rows)
    return "<h3>%s</h3><table><tr><th>Pin</th><th>Ke</th><th>Kartu</th></tr>%s</table>" % (title, body)


def body():
    full_svg, _ = picture("FULL", "IDFULL")
    rules = "".join('<li><label><input type="checkbox"><span>%s</span></label></li>' % inline(rule) for rule in RULES)
    return """
<section class="cover">
  <div class="kicker">Panduan rakit · perangkat keras saja</div>
  <h1>Stand uji mesin<br>ESP32 untuk start, stop dan gas</h1>
  <div class="sub"><b>Modul baru: lihat R1B dan F2B.</b> Jangan gunakan jalur relay 12 V atau kabel F2 lama.</div>
  <h3>Aturan di stand</h3>
  <div class="steps rules"><ol>%s</ol></div>
  %s
  %s
  <div class="meta">Acuan prototipe %s · Rangkaian baru belum diuji pada perangkat.</div>
</section>
<section class="chapter">
  <h2>R1B · Modul relay pengganti 5 V</h2>
  %s
  <p>Putuskan daya starter, CDI dan relay sebelum menyalakan ESP32. Lepaskan sambungan mekanis servo. Persetujuan lama bisa tetap tersimpan. Jangan sambungkan jalur JD-VCC 12 V lama.</p>
  <p>Periksa polaritas catu, COM sinyal, kedua jumper dan kontak dengan beban uji. Gambar hanya untuk dua masukan aktif rendah dengan penggerak pembalik. Jika ada kontak menutup sendiri saat daya dipasang, dicabut atau direset, hentikan pengujian.</p>
</section>
<section class="chapter">
  <h2>F2B · Sensor aliran pengganti OF05ZAT</h2>
  %s
  <p>Pastikan tipe AR atau MR dan telusuri setiap kabel. Jangan menebak fungsi kabel kuning. Uji bentuk pulsa sebelum menghubungkan GPIO15. Posisi label tegak, panah searah aliran.</p>
  <p>Gunakan cairan uji yang disetujui dan tidak mudah terbakar. Kesesuaian dengan bensin dan oli 2T belum terbukti. Sensor tidak tahan ledakan. Pembacaan nol juga bisa berarti kabel terlepas.</p>
</section>
<section class="chapter">
  <h2>Rangkaian prototipe lama · bukan untuk SLA-05VDC</h2>
  <div class="figure tall">%s<p class="caption">Kartu relay, servo, RPM dan tombol stop jadi satu. Garis putus-putus sudah terpasang di mesin. Papan kontrol ada di kartu K1. Sensor suhu, tegangan, angin dan timbangan bensin ada di kartu T1, V1, W1, F2 dan F1.</p></div>
</section>
%s
""" % (rules, pin_table("Pin ESP32 edge (di mesin)", EDGE_PINS), pin_table("Pin ESP32 kontrol (di meja)", CONTROL_PINS),
       manual.git_revision(), manual.build_guide.retrofit("relay-5v"), manual.build_guide.retrofit("flow-of05"),
       full_svg, "".join(card(spec) for spec in CARDS))


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else ROOT
    html = ('<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>Panduan rakit stand uji mesin</title>\n'
            "<style>%s%s</style>\n</head>\n<body>%s</body>\n</html>\n" % (manual.CSS, EXTRA_CSS, body()))
    html_path = os.path.join(out_dir, OUTPUT_NAME + ".html")
    pdf_path = os.path.join(out_dir, OUTPUT_NAME + ".pdf")
    open(html_path, "w").write(html)
    subprocess.run([manual.CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--print-to-pdf=" + pdf_path, "file://" + html_path],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    print("wrote %s (%d bytes) and %s (%d bytes)" % (
        html_path, os.path.getsize(html_path), pdf_path, os.path.getsize(pdf_path)))


if __name__ == "__main__":
    main()
