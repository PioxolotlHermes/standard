# standard - roadmapa

Wspólny standard kodu repo PioxolotlHermes: checker `standard`, konfiguracje, katalog bibliotek, krok Woodpeckera.

Stan na 2026-11-28 (dowody: git, HomeAutoLab, zadania).

## Stan
- Używany przez repo przez `STANDARD_REF`; 30 commitów na `master` od 2026-11-25, ostatni 7926d5f (2026-11-28, T-169: diff guard toleruje nie-UTF-8).
- 2026-11-28: progi per repo (`[overrides.<rule>]`, ADR 0002), stałe ignorowanie sprawdzonych fałszywych alarmów sekretów, osobny venv kroku.

## Dalej
Tylko pozycje z otwartych zadań (`uv run tasks`, pole `projekt`):
- T-169 diff guard i nie-UTF-8 - kod na `master` (7926d5f), zadanie w eksporcie jeszcze aktywne; do zamknięcia przez właściciela
