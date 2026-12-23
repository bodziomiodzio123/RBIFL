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
    'Accept': 'text/csv,text/html,application/xhtml+xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'pl-PL,pl;q=0.9,en;q=0.8'
}

def fetch_url(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode('utf-8', errors='replace')

timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

# 1. Stooq.pl - Główny silnik danych CSV + Analiza płynności
stooq_html = ""
stooq_close = "B/D"
stooq_vol = "0"
stooq_sym = TICKER.lower()
stooq_csv_url = "https://" + "stooq.pl/q/d/l/?s=" + stooq_sym + "&i=d"

try:
    csv_raw = fetch_url(stooq_csv_url).strip()
    if "Brak danych" in csv_raw or len(csv_raw.splitlines()) < 2:
        csv_raw_pl = fetch_url("https://" + "stooq.pl/q/d/l/?s=" + stooq_sym + ".pl&i=d").strip()
        if len(csv_raw_pl.splitlines()) >= 2 and "<html" not in csv_raw_pl.lower():
            csv_raw = csv_raw_pl
            stooq_sym = stooq_sym + ".pl"

    lines = csv_raw.splitlines()
    if len(lines) >= 2 and "Data" in lines[0]:
        hdrs = lines[0].split(",")
        rows_data = [line.split(",") for line in lines[1:] if len(line.split(",")) >= 5]
        
        if rows_data:
            last_row = rows_data[-1]
            last_date_str = last_row[0]
            stooq_close = last_row[4]
            stooq_vol = last_row[5] if (len(last_row) > 5 and last_row[5].strip()) else "0"
            
            active_sessions = []
            total_vol = 0
            for r in rows_data:
                try:
                    v = float(r[5]) if len(r) > 5 and r[5].strip() else 0
                    if v > 0:
                        active_sessions.append(r)
                        total_vol += v
                except ValueError:
                    pass

            avg_vol = round(total_vol / len(active_sessions), 1) if active_sessions else 0
            last_active_date = active_sessions[-1][0] if active_sessions else last_date_str
            
            try:
                last_dt = datetime.strptime(last_active_date, "%Y-%m-%d")
                days_since = (datetime.now() - last_dt).days
            except Exception:
                days_since = -1

            if days_since > 30:
                risk_badge = f"<span style='color:#721c24; font-weight:bold;'>WYSOKIE RYZYKO PŁYNNOŚCI (brak obrotu od {days_since} dni)</span>"
            elif days_since > 7:
                risk_badge = f"<span style='color:#856404; font-weight:bold;'>UMIARKOWANE RYZYKO PŁYNNOŚCI (ostatni obrót {days_since} dni temu)</span>"
            else:
                risk_badge = f"<span style='color:#155724; font-weight:bold;'>AKTYWNY INSTRUMENT (ostatni obrót {days_since} dni temu)</span>"

            stooq_html = f"""
            <div class='ok' style='margin-bottom:12px;'>
                <strong>Analiza płynności ze Stooq ({stooq_sym}):</strong><br>
                &bull; Ostatnia sesja z obrotem: <b>{last_active_date}</b> (Kurs: <b>{stooq_close}</b>)<br>
                &bull; Liczba sesji z transakcjami: <b>{len(active_sessions)}</b> z {len(rows_data)} notowanych dni<br>
                &bull; Średni wolumen (gdy był obrót): <b>{avg_vol} szt.</b><br>
                &bull; Ocena płynności: {risk_badge}
            </div>
            <h3>Ostatnie 15 sesji z pliku CSV Stooq:</h3>
            <table>
                <thead><tr>{"".join(f"<th>{h}</th>" for h in hdrs)}</tr></thead>
                <tbody>
                    {"".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in reversed(rows_data[-15:]))}
                </tbody>
            </table>
            """
    else:
        stooq_html = f"<p class='warn'>Chwilowy limit zapytań na Stooq dla <b>{stooq_sym}</b> (odczekaj 2–3 minuty przed kolejnym testem).</p>"
except Exception as e:
    stooq_html = f"<p class='err'>Błąd pobierania CSV ze Stooq: {e}</p>"

# 2. Linki bezpośrednie (zamiast blokowanych zapytań HTML)
br_link = "https://www." + "biznesradar.pl/archiwum-notowan/" + TICKER
gpw_link = "https://www." + "gpw.pl/produkty-strukturyzowane"

br_html = f"<p>Podgląd ręczny na BiznesRadar: <a href='{br_link}' target='_blank'>Otwórz archiwum notowań {TICKER} &rarr;</a></p>"
gpw_html = f"<p>Podgląd ręczny na GPW: <a href='{gpw_link}' target='_blank'>Otwórz tabelę produktów strukturyzowanych GPW &rarr;</a></p>"

# Zapis bieżącego wyniku do dane.json
current_data = {
    "data": timestamp, "symbol": TICKER,
    "br_html": br_html, "stooq_html": stooq_html, "gpw_html": gpw_html
}
with open("dane.json", "w", encoding="utf-8") as f:
    json.dump(current_data, f, ensure_ascii=False, indent=2)

# Dopisanie do historia.csv (tylko gdy udało się pobrać kurs, aby nie zaśmiecać bazy B/D)
csv_file = "historia.csv"
exists = os.path.exists(csv_file)
if stooq_close != "B/D":
    with open(csv_file, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        if not exists:
            w.writerow(["Data_UTC", "Symbol", "Kurs", "Wolumen", "Zrodlo"])
        w.writerow([timestamp, TICKER, stooq_close, stooq_vol, "Stooq CSV"])

# Dopisanie do historia.json
json_file = "historia.json"
hist = []
if os.path.exists(json_file):
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            hist = json.load(f)
    except Exception:
        hist = []

if stooq_close != "B/D":
    hist.insert(0, {
        "data": timestamp, "symbol": TICKER, "stooq_kurs": stooq_close,
        "stooq_wolumen": stooq_vol, "biznesradar": "CSV OK", "gpw": "Stooq CSV"
    })
    with open(json_file, "w", encoding="utf-8") as f:
        json.dump(hist[:500], f, ensure_ascii=False, indent=2)
