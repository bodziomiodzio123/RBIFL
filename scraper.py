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

# 1. BiznesRadar (Ostatni kurs + Archiwum notowań)
br_html = ""
br_summary = "Brak danych"
br_last_price = "B/D"

try:
    url_not = "https://www." + "biznesradar.pl/notowania/" + TICKER
    h_not = fetch_url(url_not)
    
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

# 2. Stooq.pl - Pełny plik historyczny CSV (/q/d/l/) + Analiza płynności
stooq_html = ""
stooq_close = "B/D"
stooq_vol = "B/D"
stooq_sym = TICKER.lower()

# Budujemy bezpiecznie URL do pełnego pliku CSV
stooq_csv_url = "https://" + "stooq.pl/q/d/l/?s=" + stooq_sym + "&i=d"

try:
    csv_raw = fetch_url(stooq_csv_url).strip()
    
    # Sprawdzamy czy Stooq nie zwrócił strony z blokadą JS lub braku danych
    if "<html" in csv_raw.lower() or "javascript" in csv_raw.lower():
        stooq_html = f"<p class='warn'>Stooq wymaga weryfikacji JavaScript z serwera GitHub. <a href='https://stooq.pl{stooq_sym}' target='_blank'>Otwórz dane historyczne ręcznie &rarr;</a></p>"
    elif "Brak danych" in csv_raw or len(csv_raw.splitlines()) < 2:
        # Próba z dopiskiem .pl dla wybranych instrumentów
        csv_raw_pl = fetch_url("https://" + "stooq.pl/q/d/l/?s=" + stooq_sym + ".pl&i=d").strip()
        if len(csv_raw_pl.splitlines()) >= 2 and "<html" not in csv_raw_pl.lower():
            csv_raw = csv_raw_pl
            stooq_sym = stooq_sym + ".pl"

    lines = csv_raw.splitlines()
    if len(lines) >= 2 and "Data" in lines[0]:
        hdrs = lines[0].split(",")
        rows_data = [line.split(",") for line in lines[1:] if len(line.split(",")) >= 5]
        
        if rows_data:
            # Ostatni zapisany dzień w pliku CSV
            last_row = rows_data[-1]
            last_date_str = last_row[0]
            stooq_close = last_row[4]
            stooq_vol = last_row[5] if len(last_row) > 5 else "0"
            
            # Obliczamy ile dni minęło od ostatniej transakcji
            try:
                last_dt = datetime.strptime(last_date_str, "%Y-%m-%d")
                days_since = (datetime.now() - last_dt).days
            except Exception:
                days_since = -1

            # Filtrujemy sesje, na których był jakikolwiek wolumen > 0
            active_sessions = []
            total_vol = 0
            for r in rows_data:
                try:
                    v = float(r[5]) if len(r) > 5 and r[5] else 0
                    if v > 0:
                        active_sessions.append(r)
                        total_vol += v
                except ValueError:
                    pass

            avg_vol = round(total_vol / len(active_sessions), 1) if active_sessions else 0
            last_active_date = active_sessions[-1][0] if active_sessions else last_date_str
            
            # Ocena ryzyka płynności
            if days_since > 30:
                risk_badge = f"<span style='color:#721c24; font-weight:bold;'>WYSOKIE RYZYKO PŁYNNOŚCI (brak obrotu od {days_since} dni)</span>"
            elif days_since > 7:
                risk_badge = f"<span style='color:#856404; font-weight:bold;'>UMIARKOWANE RYZYKO PŁYNNOŚCI (ostatni obrót {days_since} dni temu)</span>"
            else:
                risk_badge = f"<span style='color:#155724; font-weight:bold;'>AKTYWNY INSTRUMENT (ostatni obrót {days_since} dni temu)</span>"

            stooq_html = f"""
            <div class='ok' style='margin-bottom:12px;'>
                <strong>Analiza płynności ze Stooq ({stooq_sym}):</strong><br>
                &bull; Ostatnia odnotowana sesja: <b>{last_active_date}</b> (Kurs: <b>{stooq_close}</b>, Wolumen: <b>{stooq_vol}</b>)<br>
                &bull; Liczba sesji z transakcjami w historii: <b>{len(active_sessions)}</b> z {len(rows_data)} notowanych dni<br>
                &bull; Średni wolumen na sesję (gdy był obrót): <b>{avg_vol} szt.</b><br>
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
            stooq_html = f"<p class='warn'>Plik CSV ze Stooq dla <b>{stooq_sym}</b> nie zawiera wierszy notowań.</p>"
    elif not stooq_html:
        stooq_html = f"<p class='warn'>Brak danych historycznych CSV dla <b>{stooq_sym}</b> na Stooq.pl.</p>"

except Exception as e:
    stooq_html = f"<p class='err'>Błąd pobierania CSV ze Stooq: {e}</p>"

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

# Wybieramy najlepszy dostępny kurs do bazy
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
