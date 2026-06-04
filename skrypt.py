"""
skrypt.py
=========
Główny plik projektu — punkt startowy całej aplikacji.
Uruchomienie: python skrypt.py

Kolejność działania:
    1. Pobierz dane trzęsień z USGS (lub użyj lokalnych)
    2. Pobierz dane płyt tektonicznych (lub użyj lokalnych)
    3. Uruchom interfejs Dash z globusem 3D

Importuje z:
    - data_loader.py      →  pobierz_dane_z_internetu(), wczytaj_dane()
    - tectonic_loader.py  →  pobierz_plyty_z_internetu(), wczytaj_plyty()
    - app.py              →  uruchom()
"""

import sys
import data_loader
import tectonic_loader
import app

SEPARATOR = "=" * 55


def main() -> None:
    print(SEPARATOR)
    print("  SEISMOGLOBE — TRZĘSIENIA ZIEMI 3D")
    print(SEPARATOR)

    # ── Krok 1: Dane trzęsień ────────────────────────────────────────────────
    print("\n[ KROK 1 ] Pobieranie danych trzęsień (USGS)...")
    data_loader.pobierz_dane_z_internetu()

    try:
        df = data_loader.wczytaj_dane()
    except FileNotFoundError as e:
        print(f"\n[BŁĄD KRYTYCZNY] {e}")
        print("  • Sprawdź połączenie z internetem")
        print(f"  • Lub pobierz ręcznie: {data_loader.URL_USGS}")
        print(f"  • Zapisz jako '{data_loader.LOKALNY_PLIK}'")
        sys.exit(1)
    except (ValueError, Exception) as e:
        print(f"\n[BŁĄD KRYTYCZNY] {type(e).__name__}: {e}")
        sys.exit(1)

    if df.empty:
        print("\n[BŁĄD] Brak danych po przetworzeniu.")
        sys.exit(1)

    # ── Krok 2: Dane płyt tektonicznych ──────────────────────────────────────
    print("\n[ KROK 2 ] Pobieranie danych płyt tektonicznych...")
    tectonic_loader.pobierz_plyty_z_internetu()

    try:
        segmenty_plyt = tectonic_loader.wczytaj_plyty()
    except FileNotFoundError as e:
        print(f"\n[OSTRZEŻENIE] {e}")
        print("  Kontynuuję bez płyt tektonicznych.")
        segmenty_plyt = []
    except (ValueError, Exception) as e:
        print(f"\n[OSTRZEŻENIE] Błąd wczytywania płyt: {e}")
        segmenty_plyt = []

    # ── Krok 3: Uruchom aplikację ─────────────────────────────────────────────
    print(f"\n[ KROK 3 ] Uruchamianie interfejsu...")
    print(f"           Trzęsień: {len(df):,}  |  "
          f"Segmentów płyt: {len(segmenty_plyt)}")

    try:
        app.uruchom(df, segmenty_plyt)
    except KeyboardInterrupt:
        print("\n[INFO] Zatrzymano przez użytkownika.")
    except Exception as e:
        print(f"\n[BŁĄD] {type(e).__name__}: {e}")
        print("Upewnij się że zainstalowano wszystkie biblioteki:")
        print("  pip install plotly dash requests pandas Pillow")
        sys.exit(1)


if __name__ == "__main__":
    main()
