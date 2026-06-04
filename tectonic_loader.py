"""
tectonic_loader.py
==================
Moduł odpowiedzialny za pobieranie i wczytywanie danych granic płyt tektonicznych.
Jest całkowicie niezależny — nie importuje nic z innych plików projektu.

Źródło danych: Peter Bird (2002) — PB2002
    Plik GeoJSON z ~14 000 punktów granic 14 głównych płyt tektonicznych.
    Publicznie dostępny na GitHubie:
    https://github.com/fraxen/tectonicplates

Funkcje publiczne:
    - pobierz_plyty_z_internetu(url, sciezka_lokalna)  →  True / False
    - wczytaj_plyty(sciezka_do_pliku)                  →  lista słowników linii

Format zwracanych danych (lista słowników):
    [
        {
            "nazwa": "Pacific Plate",
            "typ":   "subduction",      # lub "ridge", "transform", "unknown"
            "lon":   [lon1, lon2, ...], # lista długości geograficznych
            "lat":   [lat1, lat2, ...], # lista szerokości geograficznych
        },
        ...
    ]
    Każdy słownik = jeden segment granicy płyty (jedna ciągła linia).
    None rozdziela segmenty — ważne dla Plotly (przerywa linię między segmentami).
"""

import os
import json
import requests


# ── Stałe ──────────────────────────────────────────────────────────────────────

# Granice płyt tektonicznych — plik GeoJSON z repozytorium fraxen/tectonicplates
URL_PLYTY = (
    "https://raw.githubusercontent.com/fraxen/tectonicplates/"
    "master/GeoJSON/PB2002_boundaries.json"
)

LOKALNY_PLIK_PLYTY = "PB2002_boundaries.json"

# Mapowanie typów granic płyt na czytelne nazwy
# (pole "type" w GeoJSON może być nieobecne — używamy "unknown" jako fallback)
TYPY_GRANIC = {
    "subduction": "Strefa subdukcji",    # jedna płyta wchodzi pod drugą
    "ridge":      "Grzbiet oceaniczny",  # płyty się rozchodzą
    "transform":  "Uskoki transformacyjne",  # płyty ślizgają się obok siebie
    "unknown":    "Nieznany typ",
}


# ── Funkcja 1: pobieranie danych z internetu ───────────────────────────────────

def pobierz_plyty_z_internetu(url: str = URL_PLYTY,
                               sciezka_lokalna: str = LOKALNY_PLIK_PLYTY) -> bool:
    """
    Próbuje pobrać plik GeoJSON z granicami płyt tektonicznych i zapisać lokalnie.

    Parametry:
        url              – adres URL do pliku GeoJSON
        sciezka_lokalna  – ścieżka, pod którą zapisać pobrany plik

    Zwraca:
        True   – jeśli pobieranie i zapis się powiodły
        False  – jeśli wystąpił jakikolwiek błąd
    """
    print(f"[INFO] Próba pobrania danych płyt tektonicznych z:\n       {url}")

    try:
        odpowiedz = requests.get(url, timeout=15)
        odpowiedz.raise_for_status()

        with open(sciezka_lokalna, "w", encoding="utf-8") as plik:
            plik.write(odpowiedz.text)

        rozmiar = os.path.getsize(sciezka_lokalna)
        print(f"[OK]   Dane płyt zapisane jako '{sciezka_lokalna}' "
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


# ── Funkcja 2: wczytywanie i parsowanie GeoJSON ───────────────────────────────

def wczytaj_plyty(sciezka_do_pliku: str = LOKALNY_PLIK_PLYTY) -> list:
    """
    Wczytuje plik GeoJSON i zwraca listę segmentów granic płyt gotową do rysowania.

    Dlaczego lista segmentów, a nie jeden obiekt?
    ─────────────────────────────────────────────
    Plik GeoJSON zawiera wiele osobnych linii (Features). Każda linia to
    oddzielny segment granicy — np. granica między płytą Pacyfiku a Nazca
    to kilka osobnych odcinków. Plotly musi wiedzieć gdzie jedna linia się
    kończy, a zaczyna następna — dlatego segmenty są oddzielone.

    Format zwracanych danych: lista słowników, każdy zawiera:
        "nazwa"  – nazwa płyty lub segmentu (str)
        "typ"    – typ granicy: subduction / ridge / transform / unknown (str)
        "lon"    – lista długości geograficznych punktów linii (list of float)
        "lat"    – lista szerokości geograficznych punktów linii (list of float)

    Parametry:
        sciezka_do_pliku – ścieżka do pliku GeoJSON

    Zwraca:
        Lista słowników z danymi segmentów płyt

    Rzuca:
        FileNotFoundError – jeśli plik nie istnieje
        ValueError        – jeśli plik nie jest prawidłowym GeoJSON
    """
    print(f"[INFO] Wczytywanie danych płyt tektonicznych z: '{sciezka_do_pliku}'")

    # ── Krok 1: czy plik istnieje? ───────────────────────────────────────────
    if not os.path.exists(sciezka_do_pliku):
        raise FileNotFoundError(
            f"Plik '{sciezka_do_pliku}' nie istnieje.\n"
            "Upewnij się, że masz połączenie z internetem lub dostarcz plik ręcznie."
        )

    # ── Krok 2: wczytaj JSON ─────────────────────────────────────────────────
    try:
        with open(sciezka_do_pliku, "r", encoding="utf-8") as plik:
            geojson = json.load(plik)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"Plik '{sciezka_do_pliku}' nie jest prawidłowym JSON.\n"
            f"Szczegóły: {e}"
        )

    # ── Krok 3: sprawdź strukturę GeoJSON ───────────────────────────────────
    if "features" not in geojson:
        raise ValueError(
            f"Plik '{sciezka_do_pliku}' nie zawiera klucza 'features'.\n"
            "Upewnij się, że to plik GeoJSON w formacie FeatureCollection."
        )

    # ── Krok 4: parsuj każdy Feature (segment granicy) ──────────────────────
    segmenty = []
    bledy = 0

    for i, feature in enumerate(geojson["features"]):
        try:
            segment = _parsuj_feature(feature)
            if segment is not None:
                segmenty.append(segment)
        except Exception as e:
            bledy += 1
            if bledy <= 3:  # pokaż max 3 błędy żeby nie zaśmiecać konsoli
                print(f"[OSTRZEŻENIE] Błąd parsowania segmentu {i}: {e}")

    if bledy > 3:
        print(f"[OSTRZEŻENIE] ... i {bledy - 3} więcej błędów parsowania.")

    print(f"[OK]   Wczytano {len(segmenty)} segmentów granic płyt tektonicznych.")
    if bledy > 0:
        print(f"       Pominięto {bledy} uszkodzonych segmentów.")

    return segmenty


# ── Funkcja pomocnicza: parsowanie pojedynczego Feature ───────────────────────

def _parsuj_feature(feature: dict) -> dict | None:
    """
    Parsuje pojedynczy obiekt Feature z GeoJSON na słownik segmentu.

    GeoJSON Feature może mieć geometrię typu:
        - LineString       – pojedyncza linia (lista punktów)
        - MultiLineString  – wiele linii w jednym Feature

    Parametry:
        feature – słownik reprezentujący jeden Feature z GeoJSON

    Zwraca:
        Słownik segmentu lub None jeśli Feature jest nieprawidłowy
    """
    geometria = feature.get("geometry")
    wlasciwosci = feature.get("properties", {})

    if geometria is None:
        return None

    typ_geom = geometria.get("type")
    wspolrzedne = geometria.get("coordinates", [])

    # Pobierz metadane segmentu z właściwości GeoJSON
    nazwa = (
        wlasciwosci.get("Name") or
        wlasciwosci.get("name") or
        wlasciwosci.get("LAYER") or
        "Granica płyt"
    )
    typ_granicy = (
        wlasciwosci.get("type") or
        wlasciwosci.get("Type") or
        "unknown"
    ).lower()

    # Normalizacja: jeśli typ nie jest w słowniku, użyj "unknown"
    if typ_granicy not in TYPY_GRANIC:
        typ_granicy = "unknown"

    # ── LineString: [[lon1,lat1], [lon2,lat2], ...] ──────────────────────────
    if typ_geom == "LineString":
        lon, lat = _wyciagnij_wspolrzedne(wspolrzedne)
        return {"nazwa": nazwa, "typ": typ_granicy, "lon": lon, "lat": lat}

    # ── MultiLineString: [[[lon1,lat1],...], [[lon1,lat1],...]] ──────────────
    elif typ_geom == "MultiLineString":
        # Łączymy wszystkie pod-linie w jedną, rozdzielone None
        # None w liście współrzędnych = przerwa w linii (Plotly to rozumie)
        lon_wszystkie = []
        lat_wszystkie = []

        for j, podlinia in enumerate(wspolrzedne):
            if j > 0:
                # Separator — przerywa linię między segmentami
                lon_wszystkie.append(None)
                lat_wszystkie.append(None)
            lon_pod, lat_pod = _wyciagnij_wspolrzedne(podlinia)
            lon_wszystkie.extend(lon_pod)
            lat_wszystkie.extend(lat_pod)

        return {"nazwa": nazwa, "typ": typ_granicy,
                "lon": lon_wszystkie, "lat": lat_wszystkie}

    else:
        # Nieznany typ geometrii — pomiń
        return None


def _wyciagnij_wspolrzedne(wspolrzedne: list) -> tuple:
    """
    Rozdziela listę par [lon, lat] na dwie osobne listy.

    GeoJSON przechowuje współrzędne jako [długość, szerokość] — uwaga:
    odwrotna kolejność niż intuicyjna (szerokość, długość)!

    Parametry:
        wspolrzedne – lista par [lon, lat] lub trójek [lon, lat, alt]

    Zwraca:
        (lista_lon, lista_lat) – dwie osobne listy float
    """
    lon = []
    lat = []
    for punkt in wspolrzedne:
        if len(punkt) >= 2:
            lon.append(float(punkt[0]))  # pierwsza wartość = długość geograficzna
            lat.append(float(punkt[1]))  # druga wartość  = szerokość geograficzna
    return lon, lat


# ── Funkcja pomocnicza: statystyki dla skryptu.py / diagnostyki ───────────────

def statystyki_plyt(segmenty: list) -> dict:
    """
    Zwraca słownik ze statystykami wczytanych płyt — przydatne do diagnostyki
    i wyświetlania w panelu informacyjnym aplikacji.

    Parametry:
        segmenty – lista słowników zwrócona przez wczytaj_plyty()

    Zwraca:
        Słownik z kluczami:
            "liczba_segmentow"  – całkowita liczba segmentów
            "liczba_punktow"    – całkowita liczba punktów współrzędnych
            "typy"              – słownik {typ: liczba_segmentów}
    """
    liczba_punktow = sum(
        len([x for x in s["lon"] if x is not None])
        for s in segmenty
    )

    typy = {}
    for s in segmenty:
        t = s["typ"]
        typy[t] = typy.get(t, 0) + 1

    return {
        "liczba_segmentow": len(segmenty),
        "liczba_punktow":   liczba_punktow,
        "typy":             typy,
    }


# ── Blok testowy ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 55)
    print("  TEST MODUŁU tectonic_loader.py")
    print("=" * 55)

    sukces = pobierz_plyty_z_internetu()

    if not sukces:
        print("\n[FALLBACK] Próba wczytania lokalnego pliku...")

    try:
        segmenty = wczytaj_plyty()

        stats = statystyki_plyt(segmenty)
        print(f"\nStatystyki:")
        print(f"  Segmentów granic : {stats['liczba_segmentow']}")
        print(f"  Punktów łącznie  : {stats['liczba_punktow']:,}")
        print(f"  Typy granic      :")
        for typ, liczba in stats["typy"].items():
            opis = TYPY_GRANIC.get(typ, typ)
            print(f"    {opis:<30} : {liczba} segmentów")

        print(f"\nPrzykładowy segment [0]:")
        s = segmenty[0]
        print(f"  Nazwa : {s['nazwa']}")
        print(f"  Typ   : {s['typ']}")
        print(f"  Punkty: {len(s['lon'])} (pierwsze 3 lon: {s['lon'][:3]})")

    except (FileNotFoundError, ValueError) as e:
        print(f"\n[KRYTYCZNY BŁĄD] {e}")
