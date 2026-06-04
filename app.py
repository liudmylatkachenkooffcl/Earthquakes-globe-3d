"""
app.py
======
Główny moduł interfejsu użytkownika — buduje aplikację Dash z:
    - Globusem 3D (globe.py)
    - Panelem statystyk (Top 10, Recently, zegar)
    - Kontrolkami obrotu (auto / manualny)

Używany przez: skrypt.py
Importuje z:   globe.py

Uruchomienie serwera: app.uruchom(df, segmenty_plyt)
Dostęp w przeglądarce: http://localhost:8050
"""

import datetime
import pandas as pd
from dash import Dash, html, dcc, Input, Output, State, callback_context
import plotly.graph_objects as go

import globe


# ── Stałe ──────────────────────────────────────────────────────────────────────

KOLOR_TLA          = "#020810"
KOLOR_PANEL        = "#060f1e"
KOLOR_PANEL_BORDER = "#0d2137"
KOLOR_AKCENT1      = "#00d4ff"   # cyjan — nagłówki, aktywne elementy
KOLOR_AKCENT2      = "#ff6b35"   # pomarańczowy — alerty, silne trzęsienia
KOLOR_AKCENT3      = "#a855f7"   # fiolet — akcenty drugorzędne
KOLOR_TEKST        = "#c8dff0"
KOLOR_TEKST_DIM    = "#4a6a8a"
KOLOR_WIERSZ_A     = "#060f1e"
KOLOR_WIERSZ_B     = "#091520"

PORT = 8050

# Interwały czasowe (ms)
INTERVAL_ZEGAR     = 1_000    # zegar odświeżany co sekundę
INTERVAL_OBROT     = 80       # obrót auto co 80ms → ~12.5 klatek/s
KROK_OBROTU        = 1.5      # stopnie na krok obrotu

# Google Fonts — styl naukowy / sci-fi
FONT_URL = (
    "https://fonts.googleapis.com/css2?"
    "family=Orbitron:wght@400;600;700&"
    "family=Share+Tech+Mono&"
    "family=Exo+2:wght@300;400;500&"
    "display=swap"
)


# ── Funkcja główna (publiczna) ─────────────────────────────────────────────────

def uruchom(df: pd.DataFrame, segmenty_plyt: list) -> None:
    """
    Buduje i uruchamia aplikację Dash.

    Parametry:
        df              – DataFrame trzęsień (z data_loader)
        segmenty_plyt   – lista segmentów płyt (z tectonic_loader)
    """
    print("[INFO] Buduję interfejs Dash...")

    app = Dash(
        __name__,
        title="SeismoGlobe — Trzęsienia Ziemi",
        external_stylesheets=[FONT_URL],
        suppress_callback_exceptions=True,
    )

    # Zbuduj globus raz przy starcie — to drogie obliczeniowo
    print("[INFO] Generuję globus 3D (może chwilę potrwać)...")
    fig_globus = globe.zbuduj_globus(df, segmenty_plyt)

    # Przygotuj dane do paneli statystyk
    top10    = _przygotuj_top10(df)
    recently = _przygotuj_recently(df)

    # Layout aplikacji
    app.layout = _zbuduj_layout(fig_globus, top10, recently, df)

    # Zarejestruj callbacki (interaktywność)
    _rejestruj_callbacki(app, fig_globus)

    print(f"[OK]   Aplikacja gotowa. Otwieram przeglądarkę...")
    print(f"       → http://localhost:{PORT}")
    print(f"       Aby zatrzymać: Ctrl+C")
    print("=" * 55)

    # Otwórz przeglądarkę ręcznie (open_browser usunięte w Dash 4.x)
    import threading, webbrowser
    threading.Timer(1.5, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()

    app.run(
        debug=False,
        port=PORT,
        host="127.0.0.1",
    )


# ── Przygotowanie danych do paneli ────────────────────────────────────────────

def _przygotuj_top10(df: pd.DataFrame) -> pd.DataFrame:
    """Zwraca 10 najsilniejszych trzęsień, posortowanych malejąco wg mag."""
    kolumny = ["mag", "place", "time", "latitude", "longitude"]
    dostepne = [k for k in kolumny if k in df.columns]
    top = df[dostepne].sort_values("mag", ascending=False).head(10).reset_index(drop=True)
    return top


def _przygotuj_recently(df: pd.DataFrame) -> pd.DataFrame:
    """Zwraca 8 najnowszych trzęsień, posortowanych wg czasu malejąco."""
    kolumny = ["mag", "place", "time"]
    dostepne = [k for k in kolumny if k in df.columns]
    if "time" in df.columns:
        recent = (df[dostepne]
                  .sort_values("time", ascending=False)
                  .head(8)
                  .reset_index(drop=True))
    else:
        recent = df[dostepne].head(8).reset_index(drop=True)
    return recent


# ── Layout ────────────────────────────────────────────────────────────────────

def _zbuduj_layout(fig_globus, top10, recently, df):
    """
    Zwraca kompletny layout aplikacji Dash.

    Struktura:
        [HEADER]
        [GLOBUS 3D  |  PANEL STATYSTYK]
        [FOOTER]
    """

    # Statystyki ogólne do nagłówka
    total      = len(df)
    mag_max    = df["mag"].max() if len(df) > 0 else 0
    mag_sr     = df["mag"].mean() if len(df) > 0 else 0
    m5_plus    = len(df[df["mag"] >= 5.0]) if len(df) > 0 else 0

    return html.Div([

        # ── Interwały (niewidoczne timery) ───────────────────────────────────
        dcc.Interval(id="interval-zegar",  interval=INTERVAL_ZEGAR,  n_intervals=0),
        dcc.Interval(id="interval-obrot",  interval=INTERVAL_OBROT,  n_intervals=0,
                     disabled=True),  # domyślnie wyłączony (tryb manualny)

        # Przechowuje aktualny kąt obrotu i stan przycisku
        dcc.Store(id="store-kat",    data={"kat": 0.0}),
        dcc.Store(id="store-tryb",   data={"auto": False}),

        # ── HEADER ───────────────────────────────────────────────────────────
        html.Div([
            html.Div([
                html.Span("SEISMO", style={
                    "color": KOLOR_AKCENT1,
                    "fontFamily": "Orbitron, monospace",
                    "fontSize": "26px",
                    "fontWeight": "700",
                    "letterSpacing": "6px",
                }),
                html.Span("GLOBE", style={
                    "color": KOLOR_TEKST,
                    "fontFamily": "Orbitron, monospace",
                    "fontSize": "26px",
                    "fontWeight": "400",
                    "letterSpacing": "6px",
                }),
                html.Span(" ◆ ", style={"color": KOLOR_AKCENT2, "margin": "0 12px"}),
                html.Span("TRZĘSIENIA ZIEMI — OSTATNIE 30 DNI", style={
                    "color": KOLOR_TEKST_DIM,
                    "fontFamily": "Share Tech Mono, monospace",
                    "fontSize": "11px",
                    "letterSpacing": "2px",
                    "verticalAlign": "middle",
                }),
            ], style={"display": "flex", "alignItems": "center"}),

            # Statystyki w nagłówku
            html.Div([
                _stat_box("ZDARZENIA", f"{total:,}", KOLOR_AKCENT1),
                _stat_box("MAX MAG",   f"M {mag_max:.1f}", KOLOR_AKCENT2),
                _stat_box("ŚREDNIA",   f"M {mag_sr:.2f}", KOLOR_AKCENT3),
                _stat_box("M5+",       f"{m5_plus}", "#ff4444"),
            ], style={"display": "flex", "gap": "2px"}),

        ], style={
            "display": "flex",
            "justifyContent": "space-between",
            "alignItems": "center",
            "padding": "12px 20px",
            "background": f"linear-gradient(90deg, {KOLOR_PANEL} 0%, #050d1a 100%)",
            "borderBottom": f"1px solid {KOLOR_PANEL_BORDER}",
            "boxShadow": f"0 2px 20px rgba(0,212,255,0.08)",
        }),

        # ── GŁÓWNA TREŚĆ ─────────────────────────────────────────────────────
        html.Div([

            # ── GLOBUS (lewa strona, ~70%) ────────────────────────────────
            html.Div([
                dcc.Graph(
                    id="globus-3d",
                    figure=fig_globus,
                    style={"height": "100%", "width": "100%"},
                    config={
                        "scrollZoom":     True,
                        "displaylogo":    False,
                        "modeBarButtonsToRemove": ["toImage"],
                    },
                ),
            ], style={
                "flex": "1 1 0",
                "minWidth": "0",
                "height": "calc(100vh - 110px)",
                "position": "relative",
            }),

            # ── PANEL BOCZNY (prawa strona, stała szerokość) ──────────────
            html.Div([

                # Zegar
                html.Div([
                    html.Div("◈  CZAS UTC", style=_styl_etykiety()),
                    html.Div(id="zegar-wyswietlacz", style={
                        "fontFamily":  "Share Tech Mono, monospace",
                        "fontSize":    "22px",
                        "color":       KOLOR_AKCENT1,
                        "letterSpacing": "2px",
                        "margin":      "4px 0 2px",
                    }),
                    html.Div(id="data-wyswietlacz", style={
                        "fontFamily":  "Share Tech Mono, monospace",
                        "fontSize":    "11px",
                        "color":       KOLOR_TEKST_DIM,
                        "letterSpacing": "1px",
                    }),
                ], style=_styl_karty()),

                # Kontrolki obrotu
                html.Div([
                    html.Div("◈  OBRÓT GLOBUSA", style=_styl_etykiety()),
                    html.Div([
                        html.Button(
                            "⟳  AUTO",
                            id="btn-auto",
                            n_clicks=0,
                            style=_styl_przycisku(aktywny=False),
                        ),
                        html.Button(
                            "✋  MANUALNY",
                            id="btn-manual",
                            n_clicks=0,
                            style=_styl_przycisku(aktywny=True),
                        ),
                    ], style={"display": "flex", "gap": "8px", "marginTop": "8px"}),
                    html.Div(id="status-obrotu", style={
                        "fontFamily":  "Share Tech Mono, monospace",
                        "fontSize":    "10px",
                        "color":       KOLOR_TEKST_DIM,
                        "marginTop":   "6px",
                    }, children="● Tryb manualny — obracaj myszką"),
                ], style=_styl_karty()),

                # Top 10
                html.Div([
                    html.Div("◈  TOP 10 NAJSILNIEJSZYCH", style=_styl_etykiety()),
                    html.Div(
                        _zbuduj_tabele_top10(top10),
                        style={"marginTop": "8px"},
                    ),
                ], style={**_styl_karty(), "flex": "1 1 auto", "overflow": "hidden"}),

                # Recently
                html.Div([
                    html.Div("◈  OSTATNIE ZDARZENIA", style=_styl_etykiety()),
                    html.Div(
                        _zbuduj_liste_recently(recently),
                        style={"marginTop": "8px"},
                    ),
                ], style=_styl_karty()),

            ], style={
                "width":          "320px",
                "flexShrink":     "0",
                "height":         "calc(100vh - 110px)",
                "overflowY":      "auto",
                "display":        "flex",
                "flexDirection":  "column",
                "gap":            "1px",
                "background":     KOLOR_TLA,
                "borderLeft":     f"1px solid {KOLOR_PANEL_BORDER}",
                # Subtelny scrollbar
                "scrollbarWidth": "thin",
                "scrollbarColor": f"{KOLOR_AKCENT1}22 transparent",
            }),

        ], style={
            "display":  "flex",
            "flex":     "1",
            "overflow": "hidden",
        }),

        # ── FOOTER ───────────────────────────────────────────────────────────
        html.Div([
            html.Span("Źródło: USGS Earthquake Hazards Program  |  "
                      "earthquake.usgs.gov  |  "
                      "Płyty tektoniczne: Peter Bird (2002) PB2002",
                      style={
                          "fontFamily":  "Share Tech Mono, monospace",
                          "fontSize":    "9px",
                          "color":       KOLOR_TEKST_DIM,
                          "letterSpacing": "0.5px",
                      }),
        ], style={
            "padding":     "5px 20px",
            "background":  KOLOR_PANEL,
            "borderTop":   f"1px solid {KOLOR_PANEL_BORDER}22",
            "textAlign":   "center",
        }),

    ], style={
        "background":   KOLOR_TLA,
        "minHeight":    "100vh",
        "display":      "flex",
        "flexDirection":"column",
        "fontFamily":   "Exo 2, sans-serif",
        "color":        KOLOR_TEKST,
        "overflow":     "hidden",
    })


# ── Komponenty pomocnicze ─────────────────────────────────────────────────────

def _stat_box(etykieta: str, wartosc: str, kolor: str) -> html.Div:
    """Mały box ze statystyką w nagłówku."""
    return html.Div([
        html.Div(etykieta, style={
            "fontFamily": "Share Tech Mono, monospace",
            "fontSize":   "8px",
            "color":      KOLOR_TEKST_DIM,
            "letterSpacing": "1px",
        }),
        html.Div(wartosc, style={
            "fontFamily": "Orbitron, monospace",
            "fontSize":   "15px",
            "fontWeight": "600",
            "color":      kolor,
        }),
    ], style={
        "padding":        "6px 14px",
        "background":     f"{kolor}11",
        "border":         f"1px solid {kolor}33",
        "borderRadius":   "3px",
        "textAlign":      "center",
        "minWidth":       "75px",
    })


def _zbuduj_tabele_top10(top10: pd.DataFrame) -> html.Div:
    """Buduje tabelę Top 10 jako wiersze HTML."""
    wiersze = []
    for i, row in top10.iterrows():
        mag   = row.get("mag",   0)
        place = row.get("place", "Nieznana lokalizacja")
        czas  = row.get("time",  "")

        # Kolor magnitudy
        if mag >= 7.0:
            kolor_mag = "#ff2244"
        elif mag >= 6.0:
            kolor_mag = "#ff6b35"
        elif mag >= 5.0:
            kolor_mag = "#ffb347"
        else:
            kolor_mag = "#ffeda0"

        # Formatuj czas
        try:
            czas_fmt = pd.to_datetime(czas).strftime("%m-%d %H:%M")
        except Exception:
            czas_fmt = "—"

        # Skróć nazwę miejsca
        place_krot = place if len(place) <= 28 else place[:26] + "…"

        bg = KOLOR_WIERSZ_B if i % 2 == 0 else KOLOR_WIERSZ_A

        wiersze.append(html.Div([
            # Numer
            html.Span(f"{i+1:02d}", style={
                "fontFamily": "Share Tech Mono, monospace",
                "fontSize":   "10px",
                "color":      KOLOR_TEKST_DIM,
                "minWidth":   "22px",
            }),
            # Magnituda
            html.Span(f"M{mag:.1f}", style={
                "fontFamily": "Orbitron, monospace",
                "fontSize":   "12px",
                "fontWeight": "600",
                "color":      kolor_mag,
                "minWidth":   "42px",
                "background": f"{kolor_mag}18",
                "padding":    "1px 4px",
                "borderRadius": "2px",
                "border":     f"1px solid {kolor_mag}44",
            }),
            # Miejsce i czas
            html.Div([
                html.Div(place_krot, style={
                    "fontFamily": "Exo 2, sans-serif",
                    "fontSize":   "10px",
                    "color":      KOLOR_TEKST,
                    "fontWeight": "400",
                    "lineHeight": "1.2",
                }),
                html.Div(czas_fmt, style={
                    "fontFamily": "Share Tech Mono, monospace",
                    "fontSize":   "9px",
                    "color":      KOLOR_TEKST_DIM,
                }),
            ], style={"flex": "1", "minWidth": "0"}),
        ], style={
            "display":     "flex",
            "alignItems":  "center",
            "gap":         "8px",
            "padding":     "5px 8px",
            "background":  bg,
            "borderRadius": "2px",
            "marginBottom": "1px",
        }))

    return html.Div(wiersze)


def _zbuduj_liste_recently(recently: pd.DataFrame) -> html.Div:
    """Buduje listę ostatnich zdarzeń."""
    elementy = []
    for i, row in recently.iterrows():
        mag   = row.get("mag",   0)
        place = row.get("place", "Nieznana lokalizacja")
        czas  = row.get("time",  "")

        if mag >= 5.0:
            kolor_mag = KOLOR_AKCENT2
            ikona     = "⚠"
        elif mag >= 3.0:
            kolor_mag = "#ffb347"
            ikona     = "●"
        else:
            kolor_mag  = KOLOR_TEKST_DIM
            ikona      = "·"

        try:
            czas_fmt = pd.to_datetime(czas).strftime("%Y-%m-%d %H:%M UTC")
        except Exception:
            czas_fmt = "—"

        place_krot = place if len(place) <= 30 else place[:28] + "…"

        elementy.append(html.Div([
            html.Span(ikona, style={
                "color":     kolor_mag,
                "fontSize":  "12px",
                "minWidth":  "14px",
            }),
            html.Div([
                html.Div([
                    html.Span(place_krot, style={
                        "fontFamily": "Exo 2, sans-serif",
                        "fontSize":   "10px",
                        "color":      KOLOR_TEKST,
                    }),
                    html.Span(f" M{mag:.1f}", style={
                        "fontFamily": "Orbitron, monospace",
                        "fontSize":   "10px",
                        "fontWeight": "600",
                        "color":      kolor_mag,
                    }),
                ]),
                html.Div(czas_fmt, style={
                    "fontFamily": "Share Tech Mono, monospace",
                    "fontSize":   "9px",
                    "color":      KOLOR_TEKST_DIM,
                }),
            ], style={"flex": "1", "minWidth": "0"}),
        ], style={
            "display":      "flex",
            "alignItems":   "flex-start",
            "gap":          "6px",
            "padding":      "5px 0",
            "borderBottom": f"1px solid {KOLOR_PANEL_BORDER}",
        }))

    return html.Div(elementy)


# ── Style pomocnicze ──────────────────────────────────────────────────────────

def _styl_karty() -> dict:
    return {
        "background":   KOLOR_PANEL,
        "padding":      "12px 14px",
        "borderBottom": f"1px solid {KOLOR_PANEL_BORDER}",
    }


def _styl_etykiety() -> dict:
    return {
        "fontFamily":    "Share Tech Mono, monospace",
        "fontSize":      "9px",
        "color":         KOLOR_AKCENT1,
        "letterSpacing": "2px",
        "marginBottom":  "4px",
    }


def _styl_przycisku(aktywny: bool) -> dict:
    return {
        "fontFamily":    "Share Tech Mono, monospace",
        "fontSize":      "10px",
        "letterSpacing": "1px",
        "padding":       "6px 12px",
        "border":        f"1px solid {KOLOR_AKCENT1 if aktywny else KOLOR_TEKST_DIM}",
        "background":    f"{KOLOR_AKCENT1}22" if aktywny else "transparent",
        "color":         KOLOR_AKCENT1 if aktywny else KOLOR_TEKST_DIM,
        "cursor":        "pointer",
        "borderRadius":  "2px",
        "flex":          "1",
        "transition":    "all 0.2s",
    }


# ── Callbacki (interaktywność) ────────────────────────────────────────────────

def _rejestruj_callbacki(app: Dash, fig_globus: go.Figure) -> None:
    """Rejestruje wszystkie callbacki Dash."""

    # ── Callback 1: Zegar UTC ────────────────────────────────────────────────
    @app.callback(
        Output("zegar-wyswietlacz", "children"),
        Output("data-wyswietlacz",  "children"),
        Input("interval-zegar",     "n_intervals"),
    )
    def aktualizuj_zegar(n):
        teraz = datetime.datetime.utcnow()
        return (
            teraz.strftime("%H:%M:%S"),
            teraz.strftime("%A, %d %B %Y"),
        )

    # ── Callback 2: Przyciski trybu obrotu ───────────────────────────────────
    @app.callback(
        Output("interval-obrot",  "disabled"),
        Output("btn-auto",        "style"),
        Output("btn-manual",      "style"),
        Output("status-obrotu",   "children"),
        Output("store-tryb",      "data"),
        Input("btn-auto",         "n_clicks"),
        Input("btn-manual",       "n_clicks"),
        State("store-tryb",       "data"),
        prevent_initial_call=True,
    )
    def przelacz_tryb(klik_auto, klik_manual, tryb_data):
        ctx = callback_context
        if not ctx.triggered:
            raise Exception("no trigger")

        klikniety = ctx.triggered[0]["prop_id"].split(".")[0]
        tryb_auto = (klikniety == "btn-auto")

        status = (
            "▶ Tryb auto — globus obraca się automatycznie"
            if tryb_auto else
            "● Tryb manualny — obracaj myszką"
        )
        return (
            not tryb_auto,                        # interval disabled = nie auto
            _styl_przycisku(aktywny=tryb_auto),   # styl btn-auto
            _styl_przycisku(aktywny=not tryb_auto),  # styl btn-manual
            status,
            {"auto": tryb_auto},
        )

    # ── Callback 3: Automatyczny obrót globusa ───────────────────────────────
    @app.callback(
        Output("globus-3d",    "figure"),
        Output("store-kat",    "data"),
        Input("interval-obrot","n_intervals"),
        State("store-kat",     "data"),
        State("globus-3d",     "figure"),
        prevent_initial_call=True,
    )
    def obracaj_globus(n, kat_data, fig_current):
        """
        Obrót przez zmianę pozycji kamery w układzie sferycznym.

        Kamera krąży wokół kuli po okręgu na stałej wysokości.
        Zamiast modyfikować całą figurę (wolne), używamy
        plotly partial updates — aktualizujemy tylko scenę.
        """
        kat_st = kat_data.get("kat", 0.0)
        kat_st = (kat_st + KROK_OBROTU) % 360

        import math
        # Odległość kamery od centrum (stała)
        r_kamery   = 1.8
        wys_kamery = 0.5

        kat_rad = math.radians(kat_st)
        eye_x   = r_kamery * math.cos(kat_rad)
        eye_y   = r_kamery * math.sin(kat_rad)
        eye_z   = wys_kamery

        # Aktualizuj tylko kamerę — reszta figury bez zmian
        fig_current["layout"]["scene"]["camera"] = {
            "eye":    {"x": eye_x,  "y": eye_y,  "z": eye_z},
            "up":     {"x": 0,      "y": 0,       "z": 1},
            "center": {"x": 0,      "y": 0,       "z": 0},
        }

        return fig_current, {"kat": kat_st}


# ── Blok testowy ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 55)
    print("  TEST MODUŁU app.py (dane testowe)")
    print("=" * 55)

    import numpy as np
    import sys

    try:
        import tectonic_loader
    except ImportError:
        print("[BŁĄD] Brak tectonic_loader.py")
        sys.exit(1)

    np.random.seed(42)
    n = 300
    df_test = pd.DataFrame({
        "latitude":  np.random.uniform(-70,  70, n),
        "longitude": np.random.uniform(-180, 180, n),
        "mag":       np.clip(np.random.exponential(1.5, n), 0.5, 8.5),
        "place":     [f"Lokalizacja testowa {i}" for i in range(n)],
        "time":      pd.date_range("2025-01-01", periods=n, freq="3h"),
    })

    try:
        segmenty = tectonic_loader.wczytaj_plyty()
    except FileNotFoundError:
        print("[OSTRZEŻENIE] Brak pliku płyt — uruchamiam bez płyt.")
        segmenty = []

    uruchom(df_test, segmenty)
