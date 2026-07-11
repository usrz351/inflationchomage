"""Source France : API BDM de l'INSEE (SDMX, accès public sans clé).

Documentation : https://www.insee.fr/fr/information/2862759
Chaque série est identifiée par un « idbank » ; la réponse est du SDMX-ML
dont on extrait les couples (TIME_PERIOD, OBS_VALUE).
"""

import datetime as dt
import re
import xml.etree.ElementTree as ET

import pandas as pd

import utils
from .commun import SourceIndisponibleError, requete_http

ZONE = "France"

URL_BDM = "https://bdm.insee.fr/series/sdmx/data/SERIES_BDM/{idbank}"

# IPC base 2025 - Glissement annuel - Ensemble des ménages - France - Coicop 00.
# NB : les séries base 2015 (ex. 001759970) sont arrêtées depuis le passage
# en base 2025 ; en cas de nouveau changement de base, chercher le successeur
# dans le dataflow IPC-20xx de l'API BDM.
IDBANK_INFLATION = "011814632"

# Taux de chômage au sens du BIT - Ensemble - France hors Mayotte - CVS.
IDBANK_CHOMAGE = "001688527"

# Fréquence de publication par indicateur : M = mensuel, T = trimestriel.
# Sert au libellé des périodes dans le tableau récapitulatif.
FREQUENCES = {"Inflation": "M", "Chômage": "T"}


def _periode_en_date(periode: str) -> pd.Timestamp:
    """Convertit un TIME_PERIOD SDMX en date (début de période).

    Formats rencontrés : '2026-05' (mensuel) et '2026-Q2' (trimestriel).
    """
    correspondance = re.fullmatch(r"(\d{4})-Q(\d)", periode)
    if correspondance:
        annee, trimestre = int(correspondance.group(1)), int(correspondance.group(2))
        return pd.Timestamp(annee, (trimestre - 1) * 3 + 1, 1)
    return pd.Timestamp(periode)


def _charger_serie(idbank: str, indicateur: str, debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Télécharge une série BDM et la met au schéma standard."""
    reponse = requete_http(
        URL_BDM.format(idbank=idbank),
        # startPeriod à l'année : le filtrage fin se fait ensuite en pandas
        # (le paramètre accepte aussi les trimestres, l'année est plus sûre).
        params={"startPeriod": str(debut.year)},
    )

    try:
        racine = ET.fromstring(reponse.text)
    except ET.ParseError as exc:
        raise SourceIndisponibleError(f"réponse SDMX illisible ({exc})") from exc

    # Les balises <Obs> portent les attributs TIME_PERIOD et OBS_VALUE ;
    # on ignore le namespace en comparant la fin du nom de balise.
    dates, valeurs = [], []
    for element in racine.iter():
        if element.tag.endswith("Obs") and "OBS_VALUE" in element.attrib:
            dates.append(_periode_en_date(element.attrib["TIME_PERIOD"]))
            valeurs.append(element.attrib["OBS_VALUE"])

    if not dates:
        raise SourceIndisponibleError(f"aucune observation pour l'idbank {idbank}")

    df = utils.construire_dataframe(dates, valeurs, ZONE, indicateur)
    return utils.filtrer_periode(df, debut, fin)


def get_inflation(debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Inflation France : glissement annuel de l'IPC (mensuel, en %)."""
    return _charger_serie(IDBANK_INFLATION, "Inflation", debut, fin)


def get_unemployment(debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Chômage France : taux BIT, France hors Mayotte, CVS (trimestriel, en %)."""
    return _charger_serie(IDBANK_CHOMAGE, "Chômage", debut, fin)
