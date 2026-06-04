"""
globe.py
========
Moduł odpowiedzialny za budowanie interaktywnego globusa 3D w Plotly.
Tekstura kuli = NASA Blue Marble (pobierana z internetu).

Używany przez: app.py

Funkcje publiczne:
    - zbuduj_globus(df, segmenty_plyt)  →  plotly.graph_objects.Figure
"""

import io
import base64
import requests
import numpy as np
import pandas as pd
import plotly.graph_objects as go


# ── Stałe ──────────────────────────────────────────────────────────────────────

URLS_TEKSTURY = [
    "https://eoimages.gsfc.nasa.gov/images/imagerecords/74000/74117/world.200408.3x5400x2700.jpg",
    "https://eoimages.gsfc.nasa.gov/images/imagerecords/57000/57752/land_shallow_topo_2048.jpg",
    "https://upload.wikimedia.org/wikipedia/commons/thumb/2/23/Blue_Marble_2002.png/2048px-Blue_Marble_2002.png",
    "https://raw.githubusercontent.com/nvkelso/natural-earth-quick-start/master/10m_raster/HYP_HR_SR_OB_DR/HYP_HR_SR_OB_DR_1024_512.jpg",
]

LOKALNY_PLIK_TEKSTURY = "blue_marble.jpg"

R_KULA       = 1.0
R_PLYTY      = 1.002
R_TRZESIENIA = 1.015

KOLORY_PLYT = {
    "subduction": "#ff6b35",
    "ridge":      "#00d4ff",
    "transform":  "#a855f7",
    "unknown":    "#556688",
}
GRUBOSC_PLYT = {
    "subduction": 1.8,
    "ridge":      1.4,
    "transform":  1.2,
    "unknown":    0.8,
}

COLORSCALE_TRZESIENIA = [
    [0.0,  "#ffffcc"],
    [0.2,  "#ffeda0"],
    [0.4,  "#feb24c"],
    [0.6,  "#f03b20"],
    [0.8,  "#bd0026"],
    [1.0,  "#67000d"],
]

SKALA_ROZMIARU = 2.5
MIN_ROZMIAR    = 2.0
MAX_ROZMIAR    = 28.0
KOLOR_TLA_SCENY = "#020810"

# Rozdzielczość siatki kuli — kompromis jakość/wydajność
# 90x45 = bardzo szybkie, 180x90 = dobra jakość, 360x180 = wolne
W_SIATKI = 180
H_SIATKI = 90


# ── Funkcja główna ─────────────────────────────────────────────────────────────

def zbuduj_globus(df: pd.DataFrame, segmenty_plyt: list) -> go.Figure:
    """Buduje kompletną figurę Plotly z globusem 3D."""

    print("[INFO] Buduję globus 3D z teksturą Blue Marble...")

    fig = go.Figure()

    _dodaj_kule_z_tekstura(fig)
    _dodaj_plyty_tektoniczne(fig, segmenty_plyt)
    _dodaj_trzesienia(fig, df)
    _konfiguruj_scene(fig)

    print("[OK]   Globus zbudowany.")
    return fig


# ── Kula z teksturą ───────────────────────────────────────────────────────────

def _dodaj_kule_z_tekstura(fig: go.Figure) -> None:
    """
    Rysuje kulę ziemską z teksturą Blue Marble.

    Metoda: każdy piksel obrazka staje się jednym "kaflem" siatki go.Surface.
    surfacecolor to 2D array indeksów (0..N-1), colorscale to lista N kolorów
    odpowiadających pikselom. Zamiast luminancji używamy indeksu piksela
    w posortowanej tablicy — eliminuje problem interpolacji kolorów.

    Kluczowa optymalizacja vs poprzednia wersja:
    - Siatka 180x90 zamiast 360x180 → 4x mniej danych
    - Colorscale 200 kolorów zamiast 512 → 2.5x mniej
    - Łączny rozmiar JSON: ~0.5MB zamiast ~8MB
    """
    tekstura_bytes = _pobierz_teksture_bytes()

    if tekstura_bytes is not None:
        _powierzchnia_z_obrazkiem(fig, tekstura_bytes)
    else:
        _powierzchnia_fallback(fig)


def _pobierz_teksture_bytes() -> bytes | None:
    """
    Pobiera obrazek Blue Marble jako surowe bajty (nie base64).
    Używa lokalnego cache jeśli dostępny.
    """
    import os

    if os.path.exists(LOKALNY_PLIK_TEKSTURY):
        rozmiar = os.path.getsize(LOKALNY_PLIK_TEKSTURY)
        if rozmiar > 10_000:
            print(f"[INFO] Używam lokalnego cache: '{LOKALNY_PLIK_TEKSTURY}' "
                  f"({rozmiar // 1024} KB)")
            with open(LOKALNY_PLIK_TEKSTURY, "rb") as f:
                return f.read()

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
        ),
    }

    for i, url in enumerate(URLS_TEKSTURY):
        print(f"[INFO] Pobieranie tekstury ({i+1}/{len(URLS_TEKSTURY)}): {url[:60]}...")
        try:
            r = requests.get(url, headers=headers, timeout=30)
            r.raise_for_status()
            dane = r.content
            if dane[:2] == b'\xff\xd8' or dane[:8] == b'\x89PNG\r\n\x1a\n':
                with open(LOKALNY_PLIK_TEKSTURY, "wb") as f:
                    f.write(dane)
                print(f"[OK]   Pobrano {len(dane)//1024} KB, zapisano jako cache.")
                return dane
            else:
                print(f"[OSTRZEŻENIE] Odpowiedź nie jest obrazkiem.")
        except Exception as e:
            print(f"[BŁĄD] {type(e).__name__}: {e}")

    print("[OSTRZEŻENIE] Nie udało się pobrać tekstury — użyję fallback.")
    return None


def _powierzchnia_z_obrazkiem(fig: go.Figure, obrazek_bytes: bytes) -> None:
    """
    Nakłada fotografię na kulę 3D.

    Technika: każdy piksel → unikalny indeks w surfacecolor.
    Colorscale: lista dokładnych kolorów RGB dla każdego indeksu.
    Brak interpolacji — każdy piksel ma swój dokładny kolor.
    """
    print("[INFO] Nakładam teksturę Blue Marble na kulę...")
    try:
        from PIL import Image

        # Wczytaj i przeskaluj do siatki kuli
        img = Image.open(io.BytesIO(obrazek_bytes)).convert("RGB")
        img = img.resize((W_SIATKI, H_SIATKI), Image.LANCZOS)
        piksele = np.array(img)  # (H, W, 3) — uint8

        # Zredukuj paletę do N_KOLOROW unikalnych kolorów
        # Każdy piksel dostaje indeks 0..N_KOLOROW-1
        N_KOLOROW = 200

        # Kwantyzacja kolorów przez PIL
        img_kwant = img.quantize(colors=N_KOLOROW, method=Image.Quantize.MEDIANCUT)
        img_rgb   = img_kwant.convert("RGB")
        paleta_rgb = np.array(img_rgb)  # (H, W, 3)

        # Zbuduj paletę unikalnych kolorów
        # Każdy piksel → pojedynczy kolor hex
        piksele_flat = paleta_rgb.reshape(-1, 3)  # (H*W, 3)
        unikalne, indeksy = np.unique(piksele_flat, axis=0, return_inverse=True)
        # unikalne: (K, 3) — K <= N_KOLOROW unikalnych kolorów
        # indeksy:  (H*W,) — indeks każdego piksela w tablicy unikalnych

        K = len(unikalne)
        indeksy_2d = indeksy.reshape(H_SIATKI, W_SIATKI)  # (H, W)

        # Colorscale: K kolorów równomiernie rozłożonych na [0,1]
        colorscale = []
        for j, (r, g, b) in enumerate(unikalne):
            pos = j / max(K - 1, 1)
            colorscale.append([pos, f"rgb({r},{g},{b})"])

        # Siatka kuli
        # theta od -pi do pi → lon od -180° do +180° (zgodnie z obrazkiem Blue Marble)
        phi_t   = np.linspace(0, np.pi,   H_SIATKI + 1)
        theta_t = np.linspace(-np.pi, np.pi, W_SIATKI + 1)
        phi_g, theta_g = np.meshgrid(phi_t, theta_t)

        x_t = R_KULA * np.sin(phi_g) * np.cos(theta_g)
        y_t = R_KULA * np.sin(phi_g) * np.sin(theta_g)
        z_t = R_KULA * np.cos(phi_g)

        # Rozszerz indeksy do (H+1, W+1)
        idx_ext = np.hstack([indeksy_2d, indeksy_2d[:, :1]])   # (H, W+1)
        idx_ext = np.vstack([idx_ext, idx_ext[:1, :]])          # (H+1, W+1)
        surf_color = idx_ext.T.astype(float)                    # (W+1, H+1)

        # Normalizuj do [0,1]
        surf_color = surf_color / max(K - 1, 1)

        fig.add_trace(go.Surface(
            x=x_t, y=y_t, z=z_t,
            surfacecolor=surf_color,
            colorscale=colorscale,
            cmin=0.0,
            cmax=1.0,
            showscale=False,
            hoverinfo="skip",
            # ambient=1.0 wyłącza oświetlenie — kolory obrazka bez cieni
            lighting=dict(
                ambient=1.0,
                diffuse=0.0,
                specular=0.0,
                roughness=1.0,
                fresnel=0.0,
            ),
            name="Kula ziemska (Blue Marble)",
        ))
        print(f"[OK]   Tekstura nałożona ({K} unikalnych kolorów, "
              f"siatka {W_SIATKI}×{H_SIATKI}).")

    except ImportError:
        print("[OSTRZEŻENIE] Brak Pillow — pip install Pillow")
        _powierzchnia_fallback(fig)
    except Exception as e:
        print(f"[OSTRZEŻENIE] Błąd tekstury: {type(e).__name__}: {e}")
        _powierzchnia_fallback(fig)


def _powierzchnia_fallback(fig: go.Figure) -> None:
    """Fallback: kula z gradientem ląd/ocean bez fotografii."""
    print("[INFO] Rysuję kulę fallback (bez tekstury)...")

    phi_t   = np.linspace(0,   np.pi,  H_SIATKI + 1)
    theta_t = np.linspace(0, 2*np.pi, W_SIATKI + 1)
    phi_g, theta_g = np.meshgrid(phi_t, theta_t)

    lat = 90 - np.degrees(phi_g)
    lon = np.degrees(theta_g) - 180

    maska = np.zeros_like(lat)
    for (la_min, la_max, lo_min, lo_max) in [
        ( 25,  75, -168, -52), (-57,   8, -82, -35),
        ( 35,  71,  -10,  40), (-35,  37, -18,  52),
        ( 10,  75,   25, 145), (-44, -10, 113, 154),
        (-90, -65, -180, 180), ( 60,  84, -55,  -8),
    ]:
        maska[(lat >= la_min) & (lat <= la_max) &
              (lon >= lo_min) & (lon <= lo_max)] = 1.0

    x = R_KULA * np.sin(phi_g) * np.cos(theta_g)
    y = R_KULA * np.sin(phi_g) * np.sin(theta_g)
    z = R_KULA * np.cos(phi_g)

    fig.add_trace(go.Surface(
        x=x.T, y=y.T, z=z.T,
        surfacecolor=maska.T,
        colorscale=[[0, "#0a1628"], [0.5, "#1a3a5c"], [1, "#2d4a3e"]],
        showscale=False,
        hoverinfo="skip",
        lighting=dict(ambient=0.7, diffuse=0.5, specular=0.1),
        name="Kula ziemska",
    ))


# ── Płyty tektoniczne ─────────────────────────────────────────────────────────

def _dodaj_plyty_tektoniczne(fig: go.Figure, segmenty: list) -> None:
    """Rysuje granice płyt tektonicznych jako linie 3D."""
    if not segmenty:
        print("[INFO] Brak danych płyt — pomijam.")
        return

    print(f"[INFO] Rysuję {len(segmenty)} segmentów płyt tektonicznych...")

    grupy: dict[str, dict] = {}
    for seg in segmenty:
        typ = seg["typ"]
        if typ not in grupy:
            grupy[typ] = {"lon": [], "lat": []}
        if grupy[typ]["lon"]:
            grupy[typ]["lon"].append(None)
            grupy[typ]["lat"].append(None)
        grupy[typ]["lon"].extend(seg["lon"])
        grupy[typ]["lat"].extend(seg["lat"])

    nazwy = {
        "subduction": "Strefa subdukcji",
        "ridge":      "Grzbiet oceaniczny",
        "transform":  "Uskok transformacyjny",
        "unknown":    "Granica (nieznany typ)",
    }

    for typ, dane in grupy.items():
        x_list, y_list, z_list = [], [], []
        for lo, la in zip(dane["lon"], dane["lat"]):
            if lo is None:
                x_list.append(None)
                y_list.append(None)
                z_list.append(None)
            else:
                x, y, z = _lat_lon_na_xyz(np.array([la]), np.array([lo]), R_PLYTY)
                x_list.append(float(x[0]))
                y_list.append(float(y[0]))
                z_list.append(float(z[0]))

        fig.add_trace(go.Scatter3d(
            x=x_list, y=y_list, z=z_list,
            mode="lines",
            line=dict(
                color=KOLORY_PLYT.get(typ, "#556688"),
                width=GRUBOSC_PLYT.get(typ, 1.0),
            ),
            name=nazwy.get(typ, typ),
            hoverinfo="name",
            showlegend=True,
        ))

    print("[OK]   Płyty tektoniczne narysowane.")


# ── Trzęsienia Ziemi ──────────────────────────────────────────────────────────

def _dodaj_trzesienia(fig: go.Figure, df: pd.DataFrame) -> None:
    """Nanosi trzęsienia jako punkty 3D. Rozmiar i kolor = magnituda."""
    print("[INFO] Nanoszę punkty trzęsień ziemi...")

    df_s = df.sort_values("mag", ascending=True).reset_index(drop=True)

    x, y, z = _lat_lon_na_xyz(
        df_s["latitude"].values,
        df_s["longitude"].values,
        R_TRZESIENIA
    )

    mag = df_s["mag"].values
    rozmiary = np.clip(
        (np.maximum(mag, 0) * SKALA_ROZMIARU) ** 2,
        MIN_ROZMIAR, MAX_ROZMIAR
    )

    czas_str = (pd.to_datetime(df_s["time"]).dt.strftime("%Y-%m-%d %H:%M UTC")
                if "time" in df_s.columns
                else ["—"] * len(df_s))

    miejsce_str = (df_s["place"].fillna("Nieznana lokalizacja")
                   if "place" in df_s.columns
                   else ["Nieznana lokalizacja"] * len(df_s))

    tooltip = [
        f"<b>{mj}</b><br>Magnituda: <b>M {m:.1f}</b><br>Czas: {t}"
        for mj, m, t in zip(miejsce_str, mag, czas_str)
    ]

    fig.add_trace(go.Scatter3d(
        x=x, y=y, z=z,
        mode="markers",
        marker=dict(
            size=rozmiary,
            color=mag,
            colorscale=COLORSCALE_TRZESIENIA,
            cmin=0, cmax=8,
            colorbar=dict(
                title=dict(text="Magnituda", font=dict(color="#aac8e0", size=11)),
                tickfont=dict(color="#aac8e0", size=9),
                x=1.02, thickness=12, len=0.6,
                bgcolor="rgba(0,0,0,0)",
                bordercolor="#1a3a5c",
                tickvals=[0, 2, 4, 6, 8],
            ),
            opacity=0.85,
            line=dict(width=0.3, color="rgba(255,255,255,0.3)"),
        ),
        text=tooltip,
        hovertemplate="%{text}<extra></extra>",
        name="Trzęsienia Ziemi",
        showlegend=True,
    ))

    print(f"[OK]   Naniesiono {len(df_s):,} trzęsień.")


# ── Scena 3D ──────────────────────────────────────────────────────────────────

def _konfiguruj_scene(fig: go.Figure) -> None:
    """Ustawia tło, kamerę, osie i legendę sceny 3D."""
    os_ukryta = dict(
        showbackground=False, showgrid=False,
        showticklabels=False, showspikes=False,
        title="", zeroline=False,
    )
    fig.update_layout(
        paper_bgcolor=KOLOR_TLA_SCENY,
        plot_bgcolor=KOLOR_TLA_SCENY,
        scene=dict(
            xaxis=os_ukryta,
            yaxis=os_ukryta,
            zaxis=os_ukryta,
            bgcolor=KOLOR_TLA_SCENY,
            aspectmode="cube",
            camera=dict(
                eye=dict(x=1.4, y=0.8, z=0.5),
                up=dict(x=0, y=0, z=1),
                center=dict(x=0, y=0, z=0),
            ),
        ),
        legend=dict(
            x=0.01, y=0.99,
            bgcolor="rgba(2,8,16,0.75)",
            bordercolor="#1a3a5c", borderwidth=1,
            font=dict(color="#aac8e0", size=10, family="monospace"),
        ),
        margin=dict(l=0, r=0, t=0, b=0),
        modebar=dict(
            bgcolor="rgba(0,0,0,0)",
            color="#334466",
            activecolor="#aac8e0",
        ),
    )


# ── Matematyka ────────────────────────────────────────────────────────────────

def _lat_lon_na_xyz(lat, lon, r: float = 1.0):
    """Przelicza (lat°, lon°) → (x, y, z) na kuli promienia r."""
    lat_r = np.radians(lat)
    lon_r = np.radians(lon)
    x = r * np.cos(lat_r) * np.cos(lon_r)
    y = r * np.cos(lat_r) * np.sin(lon_r)
    z = r * np.sin(lat_r)
    return x, y, z


# ── Blok testowy ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 55)
    print("  TEST MODUŁU globe.py")
    print("=" * 55)

    import sys
    try:
        import tectonic_loader
        segmenty = tectonic_loader.wczytaj_plyty()
    except Exception:
        print("[OSTRZEŻENIE] Brak płyt — testuję bez nich.")
        segmenty = []

    np.random.seed(42)
    n = 300
    df_test = pd.DataFrame({
        "latitude":  np.random.uniform(-70,  70, n),
        "longitude": np.random.uniform(-180, 180, n),
        "mag":       np.clip(np.random.exponential(1.5, n), 0.5, 8.0),
        "place":     [f"Test {i}" for i in range(n)],
        "time":      pd.date_range("2025-01-01", periods=n, freq="2h"),
    })

    fig = zbuduj_globus(df_test, segmenty)
    print("[INFO] Otwieram przeglądarkę...")
    fig.show()
