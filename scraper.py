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
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode('utf-8', errors='replace')

timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

# 1. BiznesRadar (Ostatni kurs + Transakcje z sesji + Archiwum notowań)
br_html = ""
br_summary = "Brak danych"
br_last_price = "B/D"

try:
    # A. Pobieramy profil/notowania (ostatni kurs i data transakcji)
    url_not = "https://www." + "biznesradar.pl/notowania/" + TICKER
    h_not = fetch_url(url_not)
    
    # Szukamy głównej ceny instrumentu w nagłówku
    price_m = re.search(r'<span class="q_ch_act"[^>]*>(.*?)</span>', h_not, re.DOTALL)
    perc_m = re.search(r'<span class="q_ch_per"[^>]*>(.*?)</span>', h_not, re.DOTALL)
    date_m = re.search(r'<time[^>]*>(.*?)</time>', h_not, re.DOTALL)
    
    if price_m:
        p_val = re.sub(r'<[^>]+>', '', price_m.group(1)).strip()
        p_per = re.sub(r'<[^>]+>', '', perc_m.group(1)).strip() if perc_m else ""
        p_dat = re.sub(r'<[^>]+>', '', date_m.group(1)).strip() if date_m else ""
        br_last_price = f"{p_val} ({p_per})" if p_per else p_val
        br_summary = f"Ostatni kurs: {br_last_price} [{p_dat}]"
        br_html += f"<p class='ok'><strong>Ostatnia transakcja ({TICKER}):</strong> {p_val} zł {p_per} &mdash; data: <b>{p_dat}</b></p>"

    # B. Pobieramy tabelę z Archiwum notowań (ostatnie sesje historyczne)
    url_arch = "https://www." + "biznesradar.pl/archiwum-notowan/" + TICKER
    h_arch = fetch_url(url_arch)
    arch_m = re.search(r'(<table class="qTableFull">.*?</table>)', h_arch, re.DOTALL)
    if arch_m:
        br_html += "<h3>Archiwum notowań (ostatnie sesje):</h3>" + arch_m.group(1)
    else:
        br_html += f"<p class='warn'>Brak tabeli archiwum dla <b>{TICKER}</b>.</p>"

except Exception as e:
    br_html = f"<p class='err'>Błąd BiznesRadar: {e}</p>"
    br_summary = "Błąd połączenia"

# 2. Stooq.pl
stooq_html, stooq_close, stooq_vol = "", "B/D", "B/D"
stooq_sym = TICKER.lower()
try:
    csv_t = fetch_url("https://" + "stooq.pl/q/l/?s=" + stooq_sym + "&f=sd2t2ohlcv&h&e=csv").strip()
    lines = csv_t.splitlines()
    if len(lines) >= 2 and "B/D" not in lines[1]:
        hdrs, vals = lines[0].split(","), lines[1].split(",")
        stooq_close = vals[6] if len(vals) > 6 else "B/D"
        stooq_vol = vals[7] if len(vals) > 7 else "B/D"
        stooq_html = "<table>" + "".join(f"<tr><th>{h}</th><td>{v}</td></tr>" for h, v in zip(hdrs, vals)) + "</table>"
    else:
        stooq_html = f"<p class='warn'>Brak bieżących danych (B/D) dla <b>{stooq_sym}</b> na Stooq.pl (brak obrotu na dzisiejszej sesji).</p>"
except Exception as e:
    stooq_html = f"<p class='err'>Błąd Stooq: {e}</p>"

# 3. GPW
gpw_html, gpw_status = "", "Brak danych"
try:
    h_gpw = fetch_url("https://www." + "gpw.pl/produkty-strukturyzowane")
    if TICKER in h_gpw:
        gpw_status = "Aktywny na GPW"
        gpw_html = f"<p class='ok'>Znaleziono <b>{TICKER}</b> na liście GPW.</p>"
    else:
        gpw_status = "Nie znaleziono w HTML GPW"
        gpw_html = f"<p class='warn'>Brak bezpośredniego dopasowania dla <b>{TICKER}</b> w statycznym HTML GPW.</p>"
except Exception:
    gpw_status = "Blokada IP GPW"
    gpw_html = f"<p class='warn'>Serwer GPW blokuje zapytania z chmury GitHub – dane pobierane z BiznesRadar.</p>"

# Wybieramy najlepszy dostępny kurs do bazy (Stooq lub BiznesRadar)
kurs_do_bazy = stooq_close if stooq_close != "B/D" else br_last_price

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
        w.writerow(["Data_UTC", "Symbol", "Kurs", "Stooq_Wolumen", "BiznesRadar", "GPW"])
    w.writerow([timestamp, TICKER, kurs_do_bazy, stooq_vol, br_summary, gpw_status])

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
    "data": timestamp, "symbol": TICKER, "stooq_kurs": kurs_do_bazy,
    "stooq_wolumen": stooq_vol, "biznesradar": br_summary, "gpw": gpw_status
})
with open(json_file, "w", encoding="utf-8") as f:
    json.dump(hist[:500], f, ensure_ascii=False, indent=2)
