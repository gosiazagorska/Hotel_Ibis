# Hotel Ibis

Aplikacja konsolowa do rezerwacji pokoi w hotelu Ibis. 
Interfejs tekstowy
wykorzystuje gramatykę CFG z biblioteki Lark, a dane są przechowywane w lokalnej bazie SQLite.

## Autor

Małgorzata Zagórska

## Wymagania

- Python 3.14 lub nowszy
- [uv](https://docs.astral.sh/uv/)

## Instalacja

uv sync

## Uruchomienie

uv run hotel-ibis

Po uruchomieniu wpisz nazwę konta. Dostępne są dwa konta startowe:

- `admin` - administrator,
- `anna` - użytkownik zwykły.

Po zalogowaniu aplikacja wyświetla dostępne polecenia. Wpisz `help`, aby
ponownie zobaczyć instrukcję. Polecenia możesz wpisywać bez rozróżniania
wielkości liter. Strzałki góra/dół przywołują poprzednie polecenia, a lewo/prawo pozwalają poruszać się po edytowanym wierszu. Aplikację zakończ poleceniem `exit` lub `quit`.

Gdy chatbot nie zrozumie polecenia, poprosi o doprecyzowanie i zasugeruje wpisanie `help`.

## Rozpoznawane polecenia

Polecenia nie rozróżniają wielkości liter. Wszystkie daty podawaj w formacie
`RRRR-MM-DD`, a końcowa data musi być późniejsza niż początkowa.

```text
help
how much is room 101
how much is the room 101
is room 101 available from 2027-12-20 to 2027-12-22
which rooms are available from 2027-12-20 to 2027-12-22
book room 101 from 2027-12-20 to 2027-12-22
show my reservations
cancel reservation 3
cancel my reservation
cancel reservation
```

Polecenia administracyjne są dostępne tylko po zalogowaniu jako `admin`:

```text
add user marta
remove user marta
add room 302 double 299.99
remove room 302
show all reservations
```

## Przydatne informacje

- Przy pierwszym uruchomieniu baza jest tworzona pod adresem
  `local/hotel_ibis.db`.
- Początkowa baza zawiera pokoje 101, 102, 201, 202 i 301 oraz konta `admin` i `anna`.
- Rezerwację można anulować tylko dla zalogowanego użytkownika.
- Administrator może usuwać użytkowników i pokoje, dopóki nie są powiązane z rezerwacjami.

## Struktura projektu

- `src/hotel_ibis/hotel_ibis.py` - logika aplikacji, baza danych, parser i obsługa poleceń,
- `src/hotel_ibis/static/grammar.txt` - gramatyka poleceń CFG,
- `src/hotel_ibis/__init__.py` - punkt eksportu programu,
- `local/hotel_ibis.db` - lokalna baza danych SQLite,
- `pyproject.toml` - konfiguracja projektu i zależności,
- `uv.lock` - zablokowane wersje zależności.

## Kontrola jakości

Projekt zawiera narzędzia `pytest`, `coverage`, `ruff`, `mypy` i `pylint`:

```bash
uv run pytest
uv run ruff check .
uv run mypy src
uv run pylint src/hotel_ibis
```