"""Source Zone Euro : API de diffusion d'Eurostat (JSON-stat, accès public).

Documentation : https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access
Particularité : le code géographique de la zone euro change au fil des
élargissements (EA19 -> EA20 -> EA21…) et les anciens agrégats cessent d'être
alimentés. On interroge donc plusieurs codes candidats en une seule requête
et on retient celui dont les données sont les plus récentes.
"""

import datetime as dt
from typing import Dict, List

import pandas as pd

import utils
from .commun import SourceIndisponibleError, requete_http

ZONE = "Zone Euro"

URL_API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{dataset}"

# Codes zone euro par ordre de préférence à données également récentes :
# 'EA' (composition courante, la référence BCE) puis les compositions figées.
CODES_ZONE_EURO = ["EA", "EA21", "EA20", "EA19"]

FREQUENCES = {"Inflation": "M", "Chômage": "M"}


def _decoder_json_stat(donnees: dict) -> List[dict]:
    """Aplati une réponse JSON-stat 2.0 en liste d'observations.

    Chaque observation est un dict {nom_dimension: code, 'valeur': float}.
    Le format encode les valeurs dans un dict épars indexé par la position
    dans le produit cartésien des dimensions ; on « déplie » cet index.
    """
    dimensions = donnees["id"]
    tailles = donnees["size"]

    # Pour chaque dimension, la liste des codes dans l'ordre de leur index.
    codes_par_dimension = []
    for dimension in dimensions:
        index = donnees["dimension"][dimension]["category"]["index"]
        codes_par_dimension.append(sorted(index, key=index.get))

    # Pas (stride) de chaque dimension dans l'index aplati.
    pas = [1] * len(tailles)
    for i in range(len(tailles) - 2, -1, -1):
        pas[i] = pas[i + 1] * tailles[i + 1]

    observations = []
    for position, valeur in donnees.get("value", {}).items():
        position = int(position)
        observation = {"valeur": valeur}
        for i, dimension in enumerate(dimensions):
            observation[dimension] = codes_par_dimension[i][(position // pas[i]) % tailles[i]]
        observations.append(observation)
    return observations


def _charger_dataset(
    dataset: str, filtres: Dict[str, str], indicateur: str, debut: dt.date, fin: dt.date
) -> pd.DataFrame:
    """Interroge un dataset Eurostat et sélectionne le meilleur agrégat zone euro."""
    params = [("format", "JSON"), ("lang", "fr"), ("sinceTimePeriod", f"{debut:%Y-%m}")]
    params += list(filtres.items())
    params += [("geo", code) for code in CODES_ZONE_EURO]

    reponse = requete_http(URL_API.format(dataset=dataset), params=params)
    try:
        observations = _decoder_json_stat(reponse.json())
    except (ValueError, KeyError) as exc:
        raise SourceIndisponibleError(f"réponse JSON-stat illisible ({exc})") from exc

    # Regroupe par code géo, puis retient le code dont la dernière observation
    # est la plus récente (à égalité : l'ordre de CODES_ZONE_EURO prévaut).
    par_code: Dict[str, List[dict]] = {}
    for observation in observations:
        par_code.setdefault(observation["geo"], []).append(observation)

    meilleur, date_max = None, None
    for code in CODES_ZONE_EURO:
        serie = par_code.get(code)
        if not serie:
            continue
        derniere = max(pd.Timestamp(o["time"]) for o in serie)
        if date_max is None or derniere > date_max:
            meilleur, date_max = serie, derniere

    if meilleur is None:
        raise SourceIndisponibleError(
            f"aucun agrégat zone euro disponible dans {dataset} "
            f"(codes essayés : {', '.join(CODES_ZONE_EURO)})"
        )

    df = utils.construire_dataframe(
        [o["time"] for o in meilleur], [o["valeur"] for o in meilleur], ZONE, indicateur
    )
    return utils.filtrer_periode(df, debut, fin)


def get_inflation(debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Inflation zone euro : IPCH, taux de variation annuel (mensuel, en %)."""
    return _charger_dataset(
        "prc_hicp_manr",
        {"coicop": "CP00", "unit": "RCH_A"},
        "Inflation",
        debut,
        fin,
    )


def get_unemployment(debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Chômage zone euro : taux harmonisé, désaisonnalisé (mensuel, en %)."""
    return _charger_dataset(
        "une_rt_m",
        {"s_adj": "SA", "age": "TOTAL", "sex": "T", "unit": "PC_ACT"},
        "Chômage",
        debut,
        fin,
    )
