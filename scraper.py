import urllib.request
import urllib.error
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
    'Accept-Language': 'pl-PL,pl;q=0.9,en;q=0.8',
    'Connection': 'keep-alive'
}

def fetch_url(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode('utf-8', errors='replace')

timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

# 1. BiznesRadar (Transakcje + profil notowań)
br_html, br_summary = "", "Brak transakcji"
try:
    h_br = fetch_url("https://www." + "biznesradar.pl/transakcje/" + TICKER)
    m = re.search(r'(<table class="qTableFull">.*?</table>)', h_br, re.DOTALL)
    if m:
        br_html = m.group(1)
        br_summary = f"Wierszy: {max(0, len(re.findall(r'<tr', br_html)) - 1)}"
    else:
        br_html = f"<p class='warn'>Brak tabeli transakcji w bieżącej sesji dla <b>{TICKER}</b>.</p>"
except Exception as e:
    br_html = f"<p class='err'>Błąd BiznesRadar: {e}</p>"
    br_summary = "Błąd połączenia"

# 2. Stooq.pl (Poprawiony symbol bez .pl dla bieżącej sesji)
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
        stooq_html = f"<p class='warn'>Brak danych z ostatniej sesji (B/D) dla <b>{stooq_sym}</b> na Stooq.pl.</p>"
except Exception as e:
    stooq_html = f"<p class='err'>Błąd Stooq: {e}</p>"

# 3. GPW (z zabezpieczeniem przed blokadą IP chmury GitHub)
gpw_html, gpw_status = "", "Brak danych"
try:
    h_gpw = fetch_url("https://www." + "gpw.pl/produkty-strukturyzowane")
    if TICKER in h_gpw:
        gpw_status = "Aktywny na GPW"
        gpw_html = f"<p class='ok'>Znaleziono <b>{TICKER}</b> na liście GPW.</p>"
    else:
        gpw_status = "Nie znaleziono na GPW"
        gpw_html = f"<p class='warn'>Brak bezpośredniego dopasowania dla <b>{TICKER}</b> w statycznym HTML GPW.</p>"
except Exception:
    gpw_status = "Blokada IP GPW (dane z BR)"
    gpw_html = f"<p class='warn'>Serwer GPW odrzucił połączenie z chmury GitHub (ochrona anty-botowa GPW). Dane giełdowe są pobierane z BiznesRadar oraz Stooq.</p>"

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
        w.writerow(["Data_UTC", "Symbol", "Stooq_Kurs", "Stooq_Wolumen", "BiznesRadar", "GPW"])
    w.writerow([timestamp, TICKER, stooq_close, stooq_vol, br_summary, gpw_status])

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
    "data": timestamp, "symbol": TICKER, "stooq_kurs": stooq_close,
    "stooq_wolumen": stooq_vol, "biznesradar": br_summary, "gpw": gpw_status
})
with open(json_file, "w", encoding="utf-8") as f:
    json.dump(hist[:500], f, ensure_ascii=False, indent=2)
