import urllib.request
from datetime import datetime

# Adres URL do pobrania danych (przykład dla Stooq - upewnij się, że ticker 'rbirl' jest aktywny)
url = "https://stooq.pl"

try:
    response = urllib.request.urlopen(url)
    lines = response.read().decode('utf-8').splitlines()
    
    # Ostatni wiersz zawiera najnowszą sesję
    latest_data = lines[-1] if len(lines) > 1 else "Brak nowych danych"
except Exception as e:
    latest_data = f"Błąd pobierania danych: {e}"

# Generowanie prostego pliku HTML z wynikiem
html_content = f"""<!DOCTYPE html>
<html lang="pl">
<head>
    <meta charset="UTF-8">
    <title>Raport RBIRL</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; }}
        .box {{ padding: 20px; border: 1px solid #ccc; border-radius: 5px; background: #f9f9f9; }}
    </style>
</head>
<body>
    <h2>Codzienny raport dla instrumentu: RBIRL (Raiffeisen)</h2>
    <div class="box">
        <p><strong>Ostatnia aktualizacja skryptu:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} UTC</p>
        <p><strong>Dane z ostatniej sesji (Data, Otwarcie, Max, Min, Zamknięcie, Wolumen):</strong></p>
        <code>{latest_data}</code>
    </div>
</body>
</html>
"""

with open("index.html", "w", encoding="utf-8") as file:
    file.write(html_content)
