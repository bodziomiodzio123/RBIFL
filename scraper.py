import urllib.request
import urllib.error
import re
from datetime import datetime

# ==========================================
# KONFIGURACJA SYMBOLI (PODMIEŃ NA AKTYWNE)
# ==========================================
TICKER_BIZNESRADAR = "RBIRL"           # Np. RBIFL9OIL10
TICKER_STOOQ = "rbirl"                 # Małe litery, np. rbifl9oil10
ISIN_GPW = "AT0000A2..."               # Kod ISIN instrumentu na GPW (wymagany w URL GPW)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}

def fetch_url(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as response:
        return response.read().decode('utf-8', errors='replace')

# ------------------------------------------
# 1. SCRAPER: BIZNESRADAR (Tabela transakcji)
# ------------------------------------------
def get_biznesradar():
    url = f"https://biznesradar.pl{TICKER_BIZNESRADAR}"
    try:
        html = fetch_url(url)
        # Szukamy tabeli z transakcjami
        match = re.search(r'(<table class="qTableFull">.*?</table>)', html, re.DOTALL)
        if match:
            return match.group(1)
        return f"<p class='warn'>Brak tabeli transakcji dla symbolu <b>{TICKER_BIZNESRADAR}</b> (instrument nieaktywny lub brak obrotów).</p>"
    except urllib.error.HTTPError as e:
        return f"<p class='err'>Błąd HTTP {e.code} – nie znaleziono symbolu <b>{TICKER_BIZNESRADAR}</b> w BiznesRadar.</p>"
    except Exception as e:
        return f"<p class='err'>Błąd połączenia z BiznesRadar: {e}</p>"

# ------------------------------------------
# 2. SCRAPER: STOOQ.PL (Dane dzienne CSV)
# ------------------------------------------
def get_stooq():
    # Endpoint CSV zwracający: Symbol,Data,Czas,Otwarcie,Najwyzszy,Najnizszy,Zamkniecie,Wolumen
    url = f"https://stooq.pl{TICKER_STOOQ}&f=sd2t2ohlcv&h&e=csv"
    try:
        csv_text = fetch_url(url).strip()
        lines = csv_text.splitlines()
        if len(lines) >= 2 and "B/D" not in lines[1]:
            headers = lines[0].split(",")
            values = lines[1].split(",")
            rows = "".join(f"<tr><th>{h}</th><td>{v}</td></tr>" for h, v in zip(headers, values))
            return f"<table>{rows}</table>"
        return f"<p class='warn'>Brak danych (B/D) dla symbolu <b>{TICKER_STOOQ}</b> na Stooq.pl.</p>"
    except Exception as e:
        return f"<p class='err'>Błąd pobierania danych ze Stooq: {e}</p>"

# ------------------------------------------
# 3. SCRAPER: GPW (Karta produktu strukturyzowanego)
# ------------------------------------------
def get_gpw():
    url = f"https://gpw.pl{ISIN_GPW}"
    try:
        html = fetch_url(url)
        # Wyciągamy podstawowe bloki danych z karty GPW (kurs odniesienia / ostatni / obrót)
        kurs_match = re.search(r'Kurs ostatni.*?<td[^>]*>(.*?)</td>', html, re.DOTALL | re.IGNORECASE)
        obrot_match = re.search(r'Obrót.*?<td[^>]*>(.*?)</td>', html, re.DOTALL | re.IGNORECASE)
        
        if kurs_match or obrot_match:
            kurs = re.sub(r'<[^>]+>', '', kurs_match.group(1)).strip() if kurs_match else "Brak"
            obrot = re.sub(r'<[^>]+>', '', obrot_match.group(1)).strip() if obrot_match else "Brak"
            return f"<table><tr><th>Kurs ostatni</th><td>{kurs}</td></tr><tr><th>Obrót</th><td>{obrot}</td></tr></table>"
        return f"<p class='warn'>Nie znaleziono notowań na GPW dla ISIN: <b>{ISIN_GPW}</b> (strona wymaga pełnego kodu ISIN lub ładuje dane dynamicznie).</p>"
    except Exception as e:
        return f"<p class='err'>Błąd połączenia z GPW: {e}</p>"

# ------------------------------------------
# GENEROWANIE RAPORTU HTML
# ------------------------------------------
br_html = get_biznesradar()
stooq_html = get_stooq()
gpw_html = get_gpw()

final_html = f"""<!DOCTYPE html>
<html lang="pl">
<head>
    <meta charset="UTF-8">
    <title>Raport notowań: {TICKER_BIZNESRADAR}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 30px; background: #f4f6f8; color: #222; }}
        .card {{ background: #fff; padding: 20px; margin-bottom: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.08); }}
        h2 {{ margin-top: 0; color: #0056b3; }}
        table {{ border-collapse: collapse; width: 100%; max-width: 700px; margin-top: 10px; }}
        th, td {{ border: 1px solid #ddd; padding: 8px 12px; text-align: left; }}
        th {{ background-color: #f0f2f5; }}
        .warn {{ color: #856404; background: #fff3cd; padding: 10px; border-radius: 4px; }}
        .err {{ color: #721c24; background: #f8d7da; padding: 10px; border-radius: 4px; }}
    </style>
</head>
<body>
    <h1>Raport instrumentu: {TICKER_BIZNESRADAR}</h1>
    <p>Wygenerowano automatycznie: <strong>{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} UTC</strong></p>

    <div class="card">
        <h2>1. BiznesRadar (Szczegóły transakcji)</h2>
        {br_html}
    </div>

    <div class="card">
        <h2>2. Stooq.pl (Podsumowanie sesji CSV)</h2>
        {stooq_html}
    </div>

    <div class="card">
        <h2>3. GPW (Dane giełdowe)</h2>
        {gpw_html}
    </div>
</body>
</html>
"""

with open("index.html", "w", encoding="utf-8") as f:
    f.write(final_html)
