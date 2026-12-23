import urllib.request
import urllib.error
import re
import os
import csv
import json
import time
from datetime import datetime
import numpy as np
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

env_symbols = os.environ.get("INPUT_SYMBOL", "").strip().upper()

if env_symbols:
    raw_list = env_symbols
    with open("ticker.txt", "w", encoding="utf-8") as f:
        f.write(raw_list)
elif os.path.exists("ticker.txt"):
    with open("ticker.txt", "r", encoding="utf-8") as f:
        raw_list = f.read().strip().upper() or "RBIFL5OIL3"
else:
    raw_list = "RBIFL5OIL3"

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
def run_neural_network(symbol, data_str):
    closes, vols = [], []
    url_arch = "https://www." + "biznesradar.pl/archiwum-notowan/" + symbol
    try:
        time.sleep(2.0)
        html = fetch_url(url_arch)
        table_m = re.search(r'<table class="qTableFull">(.*?)</table>', html, re.DOTALL)
        if table_m:
            rows = re.findall(r'<tr[^>]*>(.*?)</tr>', table_m.group(1), re.DOTALL)
            for r in rows[1:]:
                cols = [re.sub(r'<[^>]+>', '', c).strip().replace(',', '.').replace(' ', '') for c in re.findall(r'<td[^>]*>(.*?)</td>', r, re.DOTALL)]
                if len(cols) >= 6:
                    try:
                        c_val = float(cols[4])
                        v_str = cols[-2] if len(cols) >= 7 else cols[5]
                        v_val = float(v_str) if v_str and v_str not in ('-', '') else 0.0
                        closes.append(c_val)
                        vols.append(v_val)
                    except ValueError:
                        continue
            closes = closes[::-1]
            vols = vols[::-1]
    except Exception:
        pass

    if len(closes) < 8 and os.path.exists("historia.json"):
        try:
            with open("historia.json", "r", encoding="utf-8") as f:
                saved = json.load(f)
            sym_rows = [r for r in saved if r.get("symbol") == symbol and r.get("stooq_kurs") not in ("B/D", "-", None)]
            for r in reversed(sym_rows):
                try:
                    closes.append(float(str(r["stooq_kurs"]).replace(',', '.')))
                    vols.append(0.0 if ":" in str(r.get("biznesradar", "")) else 1.0)
                except ValueError:
                    pass
        except Exception:
            pass

    if len(closes) < 8:
        brak_obrotu = bool(data_str and ":" in data_str and not any(m in data_str.lower() for m in ["gru", "dziś"]))
        soldout_est = 88.0 if brak_obrotu else 20.0
        lev_match = re.search(r'RBI[A-Z]{2}(\d+)', symbol)
        lev = int(lev_match.group(1)) if lev_match else 1
        if soldout_est >= 70:
            plain = f"Sold-out: {soldout_est}% | Dźwignia: {lev}x (brak archiwum BR)"
            html_out = f"<span style='color:#721c24; font-weight:bold;'>Sold-out: {soldout_est}%</span><br><small>Dźwignia {lev}x &bull; Zbieranie historii ({len(closes)}/8)</small>"
        else:
            plain = f"Sold-out: {soldout_est}% | Dźwignia: {lev}x"
            html_out = f"<span style='color:#155724; font-weight:bold;'>Sold-out: {soldout_est}%</span><br><small>Dźwignia {lev}x &bull; Zbieranie historii ({len(closes)}/8)</small>"
        return html_out, plain

    try:
        X, y = [], []
        for i in range(3, len(closes) - 1):
            ret_1 = (closes[i] - closes[i-1]) / (closes[i-1] + 1e-9)
            ret_2 = (closes[i] - closes[i-2]) / (closes[i-2] + 1e-9)
            volat = np.std(closes[i-3:i+1]) / (np.mean(closes[i-3:i+1]) + 1e-9)
            liq = 1.0 if vols[i] > 0 else 0.0
            X.append([ret_1, ret_2, volat, liq])
            y.append(1 if closes[i+1] > closes[i] else 0)

        X, y = np.array(X), np.array(y)
        zero_days = sum(1 for v in vols[-5:] if v == 0)
        soldout_prob = min(99.0, round((zero_days / 5.0) * 85.0 + (14.0 if ":" in data_str else 0.0), 1))

        if len(np.unique(y)) < 2:
            return f"<span style='color:#721c24; font-weight:bold;'>Sold-out: {soldout_prob}%</span><br><small>Kurs bez zmian w historii</small>", f"Sold-out: {soldout_prob}% (kurs bez zmian)"

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        mlp = MLPClassifier(hidden_layer_sizes=(12, 6), max_iter=500, random_state=42)
        mlp.fit(X_scaled, y)

        last_ret_1 = (closes[-1] - closes[-2]) / (closes[-2] + 1e-9)
        last_ret_2 = (closes[-1] - closes[-3]) / (closes[-3] + 1e-9)
        last_volat = np.std(closes[-4:]) / (np.mean(closes[-4:]) + 1e-9)
        last_liq = 1.0 if vols[-1] > 0 else 0.0

        X_now = scaler.transform([[last_ret_1, last_ret_2, last_volat, last_liq]])
        probs = mlp.predict_proba(X_now)[0]
        p_down = round(probs[0] * 100, 1)
        p_up = round(probs[1] * 100, 1)

        if soldout_prob >= 70:
            plain = f"Sold-out: {soldout_prob}% | Wzrost: {p_up}% / Spadek: {p_down}%"
            html_out = f"<span style='color:#721c24; font-weight:bold;'>Sold-out: {soldout_prob}%</span><br><small>MLP: Wzrost {p_up}% | Spadek {p_down}%</small>"
        elif p_up >= p_down:
            plain = f"Wzrost: {p_up}% | Spadek: {p_down}% | Sold-out: {soldout_prob}%"
            html_out = f"<span style='color:#155724; font-weight:bold;'>Szansa wzrostu: {p_up}%</span><br><small>Spadek: {p_down}% &bull; Sold-out: {soldout_prob}%</small>"
        else:
            plain = f"Spadek: {p_down}% | Wzrost: {p_up}% | Sold-out: {soldout_prob}%"
            html_out = f"<span style='color:#856404; font-weight:bold;'>Ryzyko spadku: {p_down}%</span><br><small>Wzrost: {p_up}% &bull; Sold-out: {soldout_prob}%</small>"

        return html_out, plain
    except Exception as e:
        return f"<span style='color:#666;'>Analiza MLP ({str(e)[:25]})</span>", "Analiza MLP"

def evaluate_risk(symbol, html_text, kurs_str, zmiana_str, data_str):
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

    low_html = html_text.lower()
    if any(w in low_html for w in ["wykluczony", "zawieszony", "knock-out", "wygaśnięcie", "umorzony"]):
        return "<span style='color:#721c24; font-weight:bold;'>KRYTYCZNE: Knock-out / Wykluczony</span>", "KRYTYCZNE: Knock-out / Wykluczony"

    brak_obrotu = bool(data_str and ":" in data_str and not any(m in data_str.lower() for m in ["gru", "dziś"]))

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

    br_kurs, br_zmiana, br_data = "B/D", "-", "-"
    risk_html, risk_plain, mlp_html, mlp_plain = "-", "-", "-", "-"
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
            mlp_html, mlp_plain = run_neural_network(sym, br_data)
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
        <td>{mlp_html}</td>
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
            "mlp": mlp_plain,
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
            <th>Ocena ryzyka (Reguły)</th>
            <th>Sieć neuronowa (MLP %)</th>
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

csv_file = "historia.csv"
exists = os.path.exists(csv_file)
if new_records:
    with open(csv_file, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        if not exists:
            w.writerow(["Data_UTC", "Symbol", "Kurs", "Zmiana", "Data_Obrotu", "Ocena_Ryzyka", "Siec_Neuronowa_MLP"])
        for rec in new_records:
            w.writerow([rec["data"], rec["symbol"], rec["stooq_kurs"], rec["stooq_wolumen"], rec["biznesradar"], rec["ryzyko"], rec["mlp"]])

if os.path.exists(csv_file):
    with open(csv_file, "r", encoding="utf-8") as f:
        lines = f.readlines()
    clean_lines = [lines[0]] + [
        line for line in lines[1:]
        if ";B/D;" not in line and "Błąd połączenia" not in line
    ]
    with open(csv_file, "w", encoding="utf-8") as f:
        f.writelines(clean_lines)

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
    and "Błąd MLP" not in str(row.get("mlp", ""))
]

with open(json_file, "w", encoding="utf-8") as f:
    json.dump(clean_hist[:1000], f, ensure_ascii=False, indent=2)
