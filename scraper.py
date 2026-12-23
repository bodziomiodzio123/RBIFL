import urllib.request
import re
import os
import csv
import json
from datetime import datetime

env_symbol = os.environ.get("INPUT_SYMBOL", "").strip().upper()

if env_symbol:
    TICKER = env_symbol
    with open("ticker.txt", "w", encoding="utf-8") as f:
        f.write(TICKER)
elif os.path.exists("ticker.txt"):
    with open("ticker.txt", "r", encoding="utf-8") as f:
        TICKER = f.read().strip().upper() or "RBIFL3OIL1"
else:
    TICKER = "RBIFL3OIL1"

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'pl-PL,pl;q=0.9,en;q=0.8'
}

def fetch_url(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode('utf-8', errors='replace')

timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

# 1. BiznesRadar - Pewne źródło ostatniego kursu i daty transakcji (bez blokady JS)
br_html = ""
br_kurs = "B/D"
br_info = "Brak danych"
url_br = "https://www." + "biznesradar.pl/notowania/" + TICKER

try:
    h_br = fetch_url(url_br)
    price_m = re.search(r'<span class="q_ch_act"[^>]*>(.*?)</span>', h_br, re.DOTALL)
    perc_m = re.search(r'<span class="q_ch_per"[^>]*>(.*?)</span>', h_br, re.DOTALL)
    date_m = re.search(r'<time[^>]*>(.*?)</time>', h_br, re.DOTALL)
    
    if price_m:
        p_val = re.sub(r'<[^>]+>', '', price_m.group(1)).strip()
        p_per = re.sub(r'<[^>]+>', '', perc_m.group(1)).strip() if perc_m else ""
        p_dat = re.sub(r'<[^>]+>', '', date_m.group(1)).strip() if date_m else ""
        br_kurs = p_val
        br_info = f"{p_per} | {p_dat}".strip(" |")
        br_html = f"""
        <div class='ok'>
            <strong>Ostatnia transakcja ({TICKER}):</strong> {p_val} zł {p_per}<br>
            <strong>Data ostatniego obrotu:</strong> {p_dat}<br>
            <a href='{url_br}' target='_blank'>Otwórz pełny profil na BiznesRadar &rarr;</a>
        </div>
        """
    else:
        br_html = f"<p class='warn'>Nie znaleziono kursu dla <b>{TICKER}</b>. <a href='{url_br}' target='_blank'>Sprawdź na BiznesRadar &rarr;</a></p>"
except Exception as e:
    br_html = f"<p class='err'>Błąd BiznesRadar: {e}</p>"
    br_info = "Błąd połączenia"

# 2. Stooq.pl - Próba pobrania pliku CSV (jeśli serwer nie wymaga weryfikacji JS)
stooq_html = ""
stooq_sym = TICKER.lower()
stooq_page = "https://" + "stooq.pl/q/?s=" + stooq_sym
stooq_csv_url = "https://" + "stooq.pl/q/d/l/?s=" + stooq_sym + "&i=d"

try:
    csv_raw = fetch_url(stooq_csv_url).strip()
    lines = csv_raw.splitlines()
    if len(lines) >= 2 and "Data" in lines[0]:
        hdrs = lines[0].split(",")
        rows_data = [line.split(",") for line in lines[1:] if len(line.split(",")) >= 5]
        if rows_data:
            active = [r for r in rows_data if len(r) > 5 and r[5].strip() and float(r[5]) > 0]
            last_act = active[-1][0] if active else rows_data[-1][0]
            stooq_html = f"<p class='ok'>Pobrano CSV ze Stooq! Ostatni obrót: <b>{last_act}</b> (sesji z obrotem: {len(active)} z {len(rows_data)}).</p>"
            stooq_html += "<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in hdrs) + "</tr></thead><tbody>"
            stooq_html += "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in reversed(rows_data[-10:]))
            stooq_html += "</tbody></table>"
    else:
        stooq_html = f"<p class='warn'>Stooq wymaga weryfikacji JavaScript z chmury GitHub. <a href='{stooq_page}' target='_blank'>Otwórz wykres i dane CSV bezpośrednio na Stooq.pl &rarr;</a></p>"
except Exception as e:
    stooq_html = f"<p class='warn'>Stooq niedostępny automatycznie ({e}). <a href='{stooq_page}' target='_blank'>Otwórz Stooq.pl &rarr;</a></p>"

# 3. GPW
gpw_link = "https://www." + "gpw.pl/produkty-strukturyzowane"
gpw_html = f"<p>Katalog produktów strukturyzowanych: <a href='{gpw_link}' target='_blank'>Otwórz oficjalną tabelę GPW &rarr;</a></p>"

# Zapis bieżącego wyniku do dane.json
current_data = {
    "data": timestamp, "symbol": TICKER,
    "br_html": br_html, "stooq_html": stooq_html, "gpw_html": gpw_html
}
with open("dane.json", "w", encoding="utf-8") as f:
    json.dump(current_data, f, ensure_ascii=False, indent=2)

# Dopisanie do historia.csv
csv_file = "historia.csv"
exists = os.path.exists(csv_file)
with open(csv_file, "a", newline="", encoding="utf-8") as f:
    w = csv.writer(f, delimiter=";")
    if not exists:
        w.writerow(["Data_UTC", "Symbol", "Kurs", "Szczegoly", "Zrodlo"])
    w.writerow([timestamp, TICKER, br_kurs, br_info, "BiznesRadar"])

# Dopisanie do historia.json
json_file = "historia.json"
hist = []
if os.path.exists(json_file):
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            hist = json.load(f)
    except Exception:
        hist = []

hist.insert(0, {
    "data": timestamp, "symbol": TICKER, "stooq_kurs": br_kurs,
    "stooq_wolumen": "-", "biznesradar": br_info, "gpw": "Link aktywny"
})
with open(json_file, "w", encoding="utf-8") as f:
    json.dump(hist[:500], f, ensure_ascii=False, indent=2)
# Jednorazowe czyszczenie starych wierszy testowych (B/D i błędów)
if os.path.exists("historia.json"):
    with open("historia.json", "r", encoding="utf-8") as f:
        clean_hist = [
            row for row in json.load(f)
            if row.get("stooq_kurs") not in ("B/D", "", None)
            and "Błąd" not in str(row.get("biznesradar", ""))
        ]
    with open("historia.json", "w", encoding="utf-8") as f:
        json.dump(clean_hist, f, ensure_ascii=False, indent=2)

if os.path.exists("historia.csv"):
    with open("historia.csv", "r", encoding="utf-8") as f:
        lines = f.readlines()
    clean_lines = [lines[0]] + [
        line for line in lines[1:]
        if ";B/D;" not in line and "Błąd połączenia" not in line
    ]
    with open("historia.csv", "w", encoding="utf-8") as f:
        f.writelines(clean_lines)
