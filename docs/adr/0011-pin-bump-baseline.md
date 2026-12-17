---
status: accepted
---

# ADR 0011: R7 - podbicie `STANDARD_REF` może zamrozić w baseline dług reguł nowych w tej wersji

Status: accepted (Piotrek, 2026-12-11/12, T-268: dług nowych języków i narzędzi zamrażamy w baseline, potem tylko
`--shrink` - pkt 3a ADR 0006, pkt 5 ADR 0007/0008, pkt 7 ADR 0009, pkt 8 ADR 0010); implementacja CORI 2026-12-16.
Data: 2026-12-16.

## Kontekst

Rollout pinu `7029827` (ADR 0006-0010) zablokował R7 `baseline grew ... needs Piotrek's decision` w 11 PR-ach
`cori/t268-pin` (forsped-www, 3drun, atlas, hankasmietanka-www, home, nauka, odplyw, piotr-www, snake, turystyka,
ObsidianHermes). Wzrost to wyłącznie nowe wpisy: R8 html-validate/stylelint/shellcheck, R3/R4 JS, R2 `.html`/`.css`,
`UNMEASURED shell` - od 9 (forsped-www) do 107 (nauka) wpisów na repo. Decyzja o zamrożeniu tego długu już zapadła, ale
wyjątek `[[exceptions]]` ma pole `adr`, a baseline nie ma jak jej zapisać, więc strażnik nie odróżniał adopcji nowych
reguł od ukrywania nowego długu.

Ryzyko, przed którym chroni: (1) każde podbicie pinu wymaga ręcznej decyzji o długu, który już jest zdecydowany, więc
rollout stoi albo strażnik jest obchodzony; (2) podbicie pinu staje się furtką na wzrost długu reguł, które stara wersja
już mierzyła. Mierzone przez: testy `tests/test_pin_bump.py` i liczbę wpisów R7 `baseline grew` na gałęziach
`cori/t268-pin` (przed: 9-107 na repo, po: 0).

## Decyzja

1. **Wzrost baseline przechodzi R7 tylko w diffie, który podbija pin.** Diff (`--base`) w `.woodpecker.yaml`,
   `.woodpecker.yml` albo `.woodpecker/` usuwa dokładnie jedną wartość `STANDARD_REF: <sha40>` i dodaje inną. Zwykły
   commit bez tej zmiany zachowuje się jak dotąd.
2. **I tylko dla klas wpisów, których stary pin nie mierzył.** `src/standard/pin_bump.py`: `ERAS` - klasy wpisów w
   kolejności, w jakiej standard zaczął je mierzyć:
   - 0006: `UNMEASURED` `kotlin`/`shell`/`js`, R2 (rozmiar) plików `.kt .kts .sh .bash .html .css`;
   - 0007: R3/R4 plików JS/TS/Svelte;
   - 0008: R3/R4 `.kt`/`.kts`, R8 `ktlint:*`;
   - 0009: R8 `shellcheck:*`, `UNMEASURED shell:R8`, R2 plików bez rozszerzenia (skrypty z shebangiem);
   - 0010: R8 `html-validate:*`/`stylelint:*`, `UNMEASURED html:R8`/`css:R8`.
   `PINS` mapuje opublikowane SHA standardu na liczbę er, które już mierzą (265da57 i 460ec41: 0, ..., 7029827: 5).
   Dozwolone są tylko klasy od ery starego pinu wzwyż.
3. **Stary pin spoza `PINS` nie pozwala na nic** (fail closed). Wzrost wpisów Pythona, R1, R5, R6, R2 `.py`/JS, R3
   Pythona, R8 adopcji narzędzi i znacznika R2 blokuje zawsze, także przy podbiciu pinu. Nowe znaczniki wyciszeń,
   nowe `[[exceptions]]` i nagłówki generated - bez zmian.
4. **Kolejna era = wpis w `ERAS`, SHA w `PINS` i ADR.** Commit, który dodaje nowe narzędzie, nie zna własnego SHA, więc
   pin z nową erą trafia do `PINS` w następnym commicie standardu (zanim repo podbiją pin z niego).

## Konsekwencje

- PR-y rolloutu muszą przypiąć wersję z tą zmianą (diff guard działa w wersji z nowego pinu), nie `7029827`.
- Pin w podrepo (root checkera poniżej toplevel gita) nie jest widziany (`git diff --relative`) - wtedy R7 blokuje jak
  dotąd.
- Lista `PINS` jest ręczna; pin, który nie jest na niej, wymaga decyzji Piotrka jak przed tą zmianą.
