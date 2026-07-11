"""Source États-Unis : FRED (Federal Reserve Economic Data, St. Louis Fed).

Deux modes d'accès :
- avec une clé API (variable d'environnement FRED_API_KEY, cf. .env) :
  API officielle https://fred.stlouisfed.org/docs/api/fred/ ;
- sans clé, ou si l'API échoue : repli automatique sur l'export CSV public
  de fredgraph, qui ne nécessite aucune authentification.
L'application fonctionne donc immédiatement, la clé restant recommandée
pour un usage régulier (quotas plus confortables, service garanti).
"""

import datetime as dt
import os
from io import StringIO

import pandas as pd

import utils
from .commun import SourceIndisponibleError, requete_http

ZONE = "États-Unis"

URL_API = "https://api.stlouisfed.org/fred/series/observations"
URL_CSV_PUBLIC = "https://fred.stlouisfed.org/graph/fredgraph.csv"

# CPI toutes composantes, corrigé des variations saisonnières (indice mensuel).
SERIE_CPI = "CPIAUCSL"
# Taux de chômage, corrigé des variations saisonnières (mensuel, en %).
SERIE_CHOMAGE = "UNRATE"

FREQUENCES = {"Inflation": "M", "Chômage": "M"}


def _charger_via_api(serie: str, debut: dt.date, cle: str) -> pd.DataFrame:
    """Télécharge une série via l'API officielle (clé requise)."""
    reponse = requete_http(
        URL_API,
        params={
            "series_id": serie,
            "api_key": cle,
            "file_type": "json",
            "observation_start": f"{debut:%Y-%m-%d}",
            "sort_order": "asc",
        },
    )
    try:
        observations = reponse.json()["observations"]
    except (ValueError, KeyError) as exc:
        raise SourceIndisponibleError(f"réponse FRED illisible ({exc})") from exc
    if not observations:
        raise SourceIndisponibleError(f"aucune observation pour la série {serie}")
    return pd.DataFrame(
        {
            "date": [o["date"] for o in observations],
            # FRED encode les valeurs manquantes par "." ; construire_dataframe
            # les écartera via la conversion numérique.
            "valeur": [o["value"] for o in observations],
        }
    )


def _charger_via_csv(serie: str, debut: dt.date) -> pd.DataFrame:
    """Télécharge une série via l'export CSV public (sans clé)."""
    reponse = requete_http(URL_CSV_PUBLIC, params={"id": serie, "cosd": f"{debut:%Y-%m-%d}"})
    try:
        brut = pd.read_csv(StringIO(reponse.text))
        brut.columns = ["date", "valeur"]
    except Exception as exc:  # CSV vide ou page d'erreur HTML
        raise SourceIndisponibleError(f"export CSV FRED illisible ({exc})") from exc
    if brut.empty:
        raise SourceIndisponibleError(f"aucune observation pour la série {serie}")
    return brut


def _charger_serie(serie: str, indicateur: str, debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Charge une série FRED : API si clé disponible, sinon CSV public.

    Si l'API échoue (clé invalide, quota…), on tente le repli CSV avant
    d'abandonner, pour que la zone États-Unis reste affichée autant que possible.
    """
    cle = os.getenv("FRED_API_KEY", "").strip()
    brut = None
    if cle:
        try:
            brut = _charger_via_api(serie, debut, cle)
        except SourceIndisponibleError:
            brut = None  # on retente sans clé ci-dessous
    if brut is None:
        brut = _charger_via_csv(serie, debut)

    df = utils.construire_dataframe(brut["date"], brut["valeur"], ZONE, indicateur)
    if df.empty:
        raise SourceIndisponibleError(f"aucune valeur exploitable pour la série {serie}")
    return df


def get_inflation(debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Inflation USA : glissement annuel du CPI (mensuel, en %).

    FRED publie l'indice brut : on télécharge 13 mois de plus en amont pour
    pouvoir calculer la variation sur un an dès la date de début demandée.
    """
    debut_etendu = dt.date(debut.year - 1, debut.month, 1) - dt.timedelta(days=31)
    df = _charger_serie(SERIE_CPI, "Inflation", debut_etendu, fin)
    df = utils.glissement_annuel(df)
    return utils.filtrer_periode(df, debut, fin)


def get_unemployment(debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Chômage USA : taux de chômage désaisonnalisé (mensuel, en %)."""
    df = _charger_serie(SERIE_CHOMAGE, "Chômage", debut, fin)
    return utils.filtrer_periode(df, debut, fin)
