"""
data_loader.py
==============
Moduł odpowiedzialny za pobieranie i wczytywanie danych o trzęsieniach Ziemi.
Jest całkowicie niezależny — nie importuje nic z innych plików projektu.

Funkcje:
    - pobierz_dane_z_internetu(url, sciezka_lokalna)  →  True / False
    - wczytaj_dane(sciezka_do_pliku)                  →  pandas.DataFrame
"""

import os
import requests
import pandas as pd


# ── Stałe ──────────────────────────────────────────────────────────────────────

URL_USGS = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_month.csv"
LOKALNY_PLIK = "all_month.csv"

# Kolumny, które muszą być obecne i niepuste, żeby wiersz był użyteczny
WYMAGANE_KOLUMNY = ["latitude", "longitude", "mag"]

# Minimalna magnituda — wiersze poniżej tego progu są odrzucane
# (trzęsienia < 0 to artefakty pomiarowe, nie prawdziwe zdarzenia)
MIN_MAGNITUDA = 0.0


# ── Funkcja 1: pobieranie danych z internetu ───────────────────────────────────

def pobierz_dane_z_internetu(url: str = URL_USGS,
                              sciezka_lokalna: str = LOKALNY_PLIK) -> bool:
    """
    Próbuje pobrać plik CSV z podanego adresu URL i zapisać go lokalnie.

    Parametry:
        url              – adres URL do pliku CSV (domyślnie USGS)
        sciezka_lokalna  – ścieżka, pod którą zapisać pobrany plik

    Zwraca:
        True   – jeśli pobieranie i zapis się powiodły
        False  – jeśli wystąpił jakikolwiek błąd (brak sieci, timeout itp.)
    """
    print(f"[INFO] Próba pobrania danych z:\n       {url}")

    try:
        # timeout=15 — czekamy maksymalnie 15 sekund na odpowiedź serwera
        odpowiedz = requests.get(url, timeout=15)

        # Jeśli serwer zwrócił błąd HTTP (np. 404, 500), rzuć wyjątek
        odpowiedz.raise_for_status()

        # Zapisz pobrany tekst do pliku (encoding UTF-8 dla bezpieczeństwa)
        with open(sciezka_lokalna, "w", encoding="utf-8") as plik:
            plik.write(odpowiedz.text)

        # Sprawdź, czy plik faktycznie powstał i nie jest pusty
        rozmiar = os.path.getsize(sciezka_lokalna)
        print(f"[OK]   Dane pobrane i zapisane jako '{sciezka_lokalna}' "
              f"({rozmiar / 1024:.1f} KB)")
        return True

    except requests.exceptions.ConnectionError:
        print("[BŁĄD] Brak połączenia z internetem.")
    except requests.exceptions.Timeout:
        print("[BŁĄD] Serwer nie odpowiedział w ciągu 15 sekund.")
    except requests.exceptions.HTTPError as e:
        print(f"[BŁĄD] Serwer zwrócił błąd HTTP: {e}")
    except OSError as e:
        print(f"[BŁĄD] Nie można zapisać pliku '{sciezka_lokalna}': {e}")

    return False


# ── Funkcja 2: wczytywanie i czyszczenie danych ────────────────────────────────

def wczytaj_dane(sciezka_do_pliku: str = LOKALNY_PLIK) -> pd.DataFrame:
    """
    Wczytuje plik CSV i zwraca oczyszczony DataFrame gotowy do wizualizacji.

    Wykonywane kroki czyszczenia:
        1. Sprawdzenie, czy plik istnieje
        2. Wczytanie CSV przez pandas
        3. Weryfikacja obecności wymaganych kolumn
        4. Usunięcie wierszy z brakującymi wartościami w kluczowych kolumnach
        5. Odfiltrowanie wierszy z magnitudą poniżej MIN_MAGNITUDA
        6. Rzutowanie kolumn numerycznych na typ float

    Parametry:
        sciezka_do_pliku – ścieżka do pliku CSV

    Zwraca:
        pandas.DataFrame z kolumnami: latitude, longitude, mag, place (i inne)

    Rzuca:
        FileNotFoundError – jeśli plik nie istnieje
        ValueError        – jeśli plik nie zawiera wymaganych kolumn
        pd.errors.ParserError – jeśli plik jest uszkodzony / nie jest CSV
    """
    print(f"[INFO] Wczytywanie danych z pliku: '{sciezka_do_pliku}'")

    # ── Krok 1: czy plik w ogóle istnieje? ──────────────────────────────────
    if not os.path.exists(sciezka_do_pliku):
        raise FileNotFoundError(
            f"Plik '{sciezka_do_pliku}' nie istnieje.\n"
            "Upewnij się, że masz połączenie z internetem lub dostarcz plik ręcznie."
        )

    # ── Krok 2: wczytanie CSV ────────────────────────────────────────────────
    try:
        df = pd.read_csv(sciezka_do_pliku)
    except pd.errors.ParserError as e:
        raise pd.errors.ParserError(
            f"Plik '{sciezka_do_pliku}' jest uszkodzony lub nie jest prawidłowym CSV.\n"
            f"Szczegóły: {e}"
        )

    print(f"[INFO] Wczytano {len(df)} wierszy, {len(df.columns)} kolumn.")

    # ── Krok 3: czy są wymagane kolumny? ────────────────────────────────────
    brakujace = [kol for kol in WYMAGANE_KOLUMNY if kol not in df.columns]
    if brakujace:
        raise ValueError(
            f"Plik CSV nie zawiera wymaganych kolumn: {brakujace}\n"
            f"Dostępne kolumny: {list(df.columns)}"
        )

    # ── Krok 4: usuń wiersze z brakującymi wartościami ───────────────────────
    przed = len(df)
    df = df.dropna(subset=WYMAGANE_KOLUMNY)
    usuniete = przed - len(df)
    if usuniete > 0:
        print(f"[INFO] Usunięto {usuniete} wierszy z brakującymi danymi.")

    # ── Krok 5: odfiltruj nierealistyczne magnitudy ──────────────────────────
    df = df[df["mag"] >= MIN_MAGNITUDA]
    print(f"[INFO] Po filtracji zostało {len(df)} zdarzeń "
          f"(mag >= {MIN_MAGNITUDA}).")

    # ── Krok 6: wymuś typy numeryczne ───────────────────────────────────────
    for kol in ["latitude", "longitude", "mag"]:
        df[kol] = pd.to_numeric(df[kol], errors="coerce")

    # Jeszcze raz usuń NaN, które mogły pojawić się po konwersji
    df = df.dropna(subset=WYMAGANE_KOLUMNY)

    # Dodaj kolumnę 'place' jeśli nie istnieje (zabezpieczenie)
    if "place" not in df.columns:
        df["place"] = "Nieznana lokalizacja"

    print(f"[OK]   Dane gotowe: {len(df)} trzęsień Ziemi do wyświetlenia.")
    print(f"       Zakres magnitud: {df['mag'].min():.1f} – {df['mag'].max():.1f}")

    return df


# ── Blok testowy (uruchamia się tylko gdy odpalisz ten plik bezpośrednio) ──────

if __name__ == "__main__":
    print("=" * 55)
    print("  TEST MODUŁU data_loader.py")
    print("=" * 55)

    sukces = pobierz_dane_z_internetu()

    if not sukces:
        print("\n[FALLBACK] Próba wczytania lokalnego pliku...")

    try:
        dane = wczytaj_dane()
        print("\nPierwsze 3 wiersze danych:")
        print(dane[["time", "latitude", "longitude", "mag", "place"]].head(3))
    except (FileNotFoundError, ValueError) as e:
        print(f"\n[KRYTYCZNY BŁĄD] {e}")
