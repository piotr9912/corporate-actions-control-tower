# Projekt 10 · Beacon

## Uruchomienie na Windowsie

1. Rozpakuj cały ZIP. W VS Code wybierz File → Open Folder i wskaż folder zawierający start_windows.bat.
2. Otwórz Terminal → New Terminal. W PowerShell wpisz `py -3 --version`. Zalecam Python 3.12–3.14.
3. Wpisz `.\start_windows.bat`. Pierwszy start wymaga internetu do instalacji bibliotek.
4. Poczekaj na „Uvicorn running” i wejdź na http://127.0.0.1:8010. Zostaw terminal otwarty. Ctrl+C zatrzyma program.

Jeżeli PowerShell nie widzi skryptu, sprawdź przez `dir`, czy jesteś w katalogu z plikiem start_windows.bat. Nie otwieraj podfolderu desk ani .github jako katalogu głównego.

## Twoja pierwsza sprawa

Zegar symulacji jest ustawiony na 14 grudnia 2026, godz. 10:00 UTC. Wszystkie dane są fikcyjne. Opcja Mark ready oznacza wewnętrzne zakończenie kontroli. Program nie wysyła instrukcji.

1. Wybierz Baltic Renewables (CA-4101). Termin to 11:30 UTC. Liczba jednostek się zgadza. Wpisz „Sprawdziłem stan i dyspozycję” i kliknij Mark ready.
2. Kliknij Import notice i Analyze & import. Domyślna próbka zmienia termin na 09:30. EXPIRED oznacza przekroczony termin, a STALE wskazuje, że dyspozycja dotyczy poprzedniej wersji.
3. Otwórz Review history. Zobacz, że wcześniejsza akceptacja pozostała w historii. Wpisz uzasadnienie i kliknij Escalate.
4. Wybierz Import notice → Rev 3 · Reconfirmed → Analyze & import. Nowy termin i potwierdzona dyspozycja pozwalają ponownie ocenić sprawę. Kliknij Export JSON.
5. Aby powtórzyć prezentację, zatrzymaj serwer i w PowerShell wpisz kolejno poniższe polecenia. Poprzednie dane zostaną zachowane.

```powershell
$env:BEACON_FILE = "demo-$([guid]::NewGuid()).sqlite3"
.\start_windows.bat
```

## Ćwiczenie z Pythona

W desk/flow.py znajdź funkcję deadlines. Liczba 7200 oznacza dwie godziny w sekundach. Otwórz tests/test_beacon.py i sprawdź, co robi test_two_hours. Zmień oba progi w deadlines na 3600 i przewidź wynik testu. Uruchom w nowym terminalu:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

Przywróć 7200 i uruchom testy ponownie. Zastanów się, jak zastąpić obie liczby jedną stałą. Stare wpisy w bazie przechowują wynik z chwili analizy.

## Jak o tym opowiedzieć po angielsku

“Imagine a custodian moves a deadline after a review. I can show which decision became stale, what changed and why the case reopened. The model can prioritize one follow-up. Only the reviewer can record readiness, and the system rejects a decision made against an old version.”
