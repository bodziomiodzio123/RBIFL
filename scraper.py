import urllib.request
import urllib.error
import re
import os
import csv
import json
import time
from datetime import datetime

env_symbols = os.environ.get("INPUT_SYMBOL", "").strip().upper()

if env_symbols:
    raw_list = env_symbols
    with open("ticker.txt", "w", encoding="utf-8") as f:
        f.write(raw_list)
elif os.path.exists("ticker.txt"):
    with open("ticker.txt", "r", encoding="utf-8") as f:
        raw_list = f.read().strip().upper() or "RBIFL3OIL1"
else:
    raw_list = "RBIFL3OIL1"

SYMBOLS = list(dict.fromkeys([s.strip() for s in re.split(r'[,\s;]+', raw_list) if s.strip()]))
SYMBOLS_STR = ", ".join(SYMBOLS)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'pl-PL,pl;q=0.9,en;q=0.8'
}

def fetch_url(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode('utf-8', errors='replace')

def evaluate_risk(symbol, html_text, kurs_str, zmiana_str, data_str):
    # 1. Rozpoznanie typu instrumentu po nazwie (Long/Wzrost vs Short/Spadek + Knock-out)
    profil = "Rynek kasowy (Wzrost)"
    knockout_risk = False
    if "FL" in symbol:
        profil = "Faktor LONG (gra na WZROST)"
    elif "FS" in symbol:
        profil = "Faktor SHORT (gra na SPADEK)"
    elif "TL" in symbol:
        profil = "Turbo LONG (WZROST + Knock-out)"
        knockout_risk = True
    elif "TS" in symbol:
        profil = "Turbo SHORT (SPADEK + Knock-out)"
        knockout_risk = True

    # 2. Sprawdzenie sygnałów Knock-out / Sold-out / Zawieszenia w treści strony
    low_html = html_text.lower()
    if any(w in low_html for w in ["wykluczony", "zawieszony", "knock-out", "wygaśnięcie", "umorzony"]):
        return "<span style='color:#721c24; font-weight:bold;'>KRYTYCZNE: Knock-out / Wykluczony</span>", "KRYTYCZNE: Knock-out / Wykluczony"

    # 3. Ocena płynności (Sold-out / brak kupujących) po dacie ostatniej transakcji
    brak_obrotu = False
    if data_str and ":" in data_str and not any(m in data_str.lower() for m in ["gru", "dziś"]):
        brak_obrotu = True

    # 4. Ocena dynamiki zmiany (wzrost vs spadek)
    trend_txt = "Trend boczny / Brak zmiany"
    try:
        clean_p = float(zmiana_str.replace("%", "").replace("+", "").replace("(", "").replace(")", "").replace(",", ".").strip())
        if clean_p >= 5.0:
            trend_txt = f"Silny WZROST (+{clean_p}%)"
        elif clean_p > 0:
            trend_txt = f"Umiarkowany WZROST (+{clean_p}%)"
        elif clean_p <= -5.0:
            trend_txt = f"Silny SPADEK ({clean_p}%)"
        elif clean_p < 0:
            trend_txt = f"Umiarkowany SPADEK ({clean_p}%)"
    except Exception:
        pass

    if brak_obrotu:
        label = f"{profil} | WYSOKIE RYZYKO PŁYNNOŚCI (brak obrotu od {data_str}) | {trend_txt}"
        html_badge = f"<span style='color:#856404; font-weight:bold;'>Ryzyko płynności (brak obrotu od {data_str})</span><br><small>{profil} &bull; {trend_txt}</small>"
    elif knockout_risk:
        label = f"{profil} | RYZYKO KNOCK-OUT | {trend_txt}"
        html_badge = f"<span style='color:#004085; font-weight:bold;'>{profil}</span><br><small>{trend_txt}</small>"
    else:
        label = f"{profil} | {trend_txt}"
        html_badge = f"<span style='color:#155724;'>{profil}</span><br><small>{trend_txt}</small>"

    return html_badge, label

timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

summary_rows_html = ""
new_records = []

for idx, sym in enumerate(SYMBOLS):
    if idx > 0:
        time.sleep(1.5)

    br_kurs = "B/D"
    br_zmiana = "-"
    br_data = "-"
    risk_html = "-"
    risk_plain = "-"
    url_br = "https://www." + "biznesradar.pl/notowania/" + sym
    url_stooq = "https://" + "stooq.pl/q/?s=" + sym.lower()

    try:
        h_br = fetch_url(url_br)
        price_m = re.search(r'<span class="q_ch_act"[^>]*>(.*?)</span>', h_br, re.DOTALL)
        perc_m = re.search(r'<span class="q_ch_per"[^>]*>(.*?)</span>', h_br, re.DOTALL)
        date_m = re.search(r'<time[^>]*>(.*?)</time>', h_br, re.DOTALL)

        if price_m:
            br_kurs = re.sub(r'<[^>]+>', '', price_m.group(1)).strip()
            br_zmiana = re.sub(r'<[^>]+>', '', perc_m.group(1)).strip() if perc_m else "-"
            br_data = re.sub(r'<[^>]+>', '', date_m.group(1)).strip() if date_m else "-"
            status_cell = f"<span style='color:#155724; font-weight:bold;'>{br_kurs} zł</span>"
            risk_html, risk_plain = evaluate_risk(sym, h_br, br_kurs, br_zmiana, br_data)
        else:
            status_cell = "<span style='color:#856404;'>Brak notowań</span>"
            risk_html = "<span style='color:#721c24;'>Brak kwotowań / Wygasły</span>"
            risk_plain = "Brak kwotowań / Wygasły"
    except urllib.error.HTTPError as e:
        if e.code == 404:
            status_cell = "<span style='color:#856404;'>Nie znaleziono (404)</span>"
            risk_html = "<span style='color:#721c24;'>Nie istnieje lub wycofany (404)</span>"
        else:
            status_cell = f"<span style='color:#721c24;'>Błąd serwera ({e.code})</span>"
    except Exception:
        status_cell = "<span style='color:#721c24;'>Błąd sieci</span>"

    summary_rows_html += f"""
    <tr>
        <td><strong>{sym}</strong></td>
        <td>{status_cell}</td>
        <td>{br_zmiana}</td>
        <td>{br_data}</td>
        <td>{risk_html}</td>
        <td>
            <a href="{url_br}" target="_blank">BiznesRadar</a> &bull; 
            <a href="{url_stooq}" target="_blank">Stooq</a>
        </td>
    </tr>
    """

    if br_kurs != "B/D":
        new_records.append({
            "data": timestamp,
            "symbol": sym,
            "stooq_kurs": br_kurs,
            "stooq_wolumen": br_zmiana,
            "biznesradar": br_data,
            "ryzyko": risk_plain,
            "gpw": "Aktywny"
        })

br_table_html = f"""
<table>
    <thead>
        <tr>
            <th>Symbol</th>
            <th>Ostatni kurs</th>
            <th>Zmiana</th>
            <th>Data ostatniego obrotu</th>
            <th>Ocena ryzyka (Sold-out / Wzrost / Spadek)</th>
            <th>Linki</th>
        </tr>
    </thead>
    <tbody>
        {summary_rows_html}
    </tbody>
</table>
"""

stooq_html = "<p>Kliknij <b>Stooq</b> przy wybranym instrumencie w tabeli powyżej, aby otworzyć wykres i dane CSV.</p>"
gpw_link = "https://www." + "gpw.pl/produkty-strukturyzowane"
gpw_html = f"<p>Katalog produktów strukturyzowanych: <a href='{gpw_link}' target='_blank'>Otwórz oficjalną tabelę GPW &rarr;</a></p>"

current_data = {
    "data": timestamp,
    "symbol": SYMBOLS_STR,
    "br_html": br_table_html,
    "stooq_html": stooq_html,
    "gpw_html": gpw_html
}
with open("dane.json", "w", encoding="utf-8") as f:
    json.dump(current_data, f, ensure_ascii=False, indent=2)

# Archiwizacja do historia.csv
csv_file = "historia.csv"
exists = os.path.exists(csv_file)
if new_records:
    with open(csv_file, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        if not exists:
            w.writerow(["Data_UTC", "Symbol", "Kurs", "Zmiana", "Data_Obrotu", "Ocena_Ryzyka"])
        for rec in new_records:
            w.writerow([rec["data"], rec["symbol"], rec["stooq_kurs"], rec["stooq_wolumen"], rec["biznesradar"], rec["ryzyko"]])

if os.path.exists(csv_file):
    with open(csv_file, "r", encoding="utf-8") as f:
        lines = f.readlines()
    clean_lines = [lines[0]] + [
        line for line in lines[1:]
        if ";B/D;" not in line and "Błąd połączenia" not in line
    ]
    with open(csv_file, "w", encoding="utf-8") as f:
        f.writelines(clean_lines)

# Archiwizacja do historia.json
json_file = "historia.json"
hist = []
if os.path.exists(json_file):
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            hist = json.load(f)
    except Exception:
        hist = []

for rec in reversed(new_records):
    hist.insert(0, rec)

clean_hist = [
    row for row in hist
    if row.get("stooq_kurs") not in ("B/D", "", None)
    and "Błąd" not in str(row.get("biznesradar", ""))
]

with open(json_file, "w", encoding="utf-8") as f:
    json.dump(clean_hist[:1000], f, ensure_ascii=False, indent=2)
