"""Registre des sources de données du dashboard.

Chaque source est un module qui expose la même interface :
- get_inflation(debut, fin)    -> DataFrame (date, valeur, zone, indicateur)
- get_unemployment(debut, fin) -> DataFrame (date, valeur, zone, indicateur)
- ZONE : nom de la zone tel qu'affiché dans l'interface
- FREQUENCES : dict indicateur -> 'M' (mensuel) ou 'T' (trimestriel)

Pour ajouter une zone (ex. Royaume-Uni via l'ONS, ou une source interne
comme MarketMap) :
1. créer data_sources/ma_source.py respectant l'interface ci-dessus ;
2. l'ajouter au dict SOURCES ci-dessous — l'interface la proposera
   automatiquement.

Pour ajouter un indicateur (ex. taux directeurs) :
1. ajouter une fonction get_xxx(debut, fin) dans chaque module source ;
2. déclarer l'indicateur dans INDICATEURS ci-dessous.
"""

import datetime as dt

import pandas as pd

from . import eurostat, fred, insee
from .commun import SourceIndisponibleError  # ré-export pour l'application

# Zone affichée -> module qui sait la servir.
SOURCES = {
    insee.ZONE: insee,
    eurostat.ZONE: eurostat,
    fred.ZONE: fred,
}

# Indicateur affiché -> nom de la fonction standardisée des modules sources.
INDICATEURS = {
    "Inflation": "get_inflation",
    "Chômage": "get_unemployment",
}


def charger(zone: str, indicateur: str, debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Point d'entrée unique : charge une série via le registre."""
    module = SOURCES[zone]
    fonction = getattr(module, INDICATEURS[indicateur])
    return fonction(debut, fin)


def frequence(zone: str, indicateur: str) -> str:
    """Fréquence de publication ('M' ou 'T') d'un couple zone/indicateur."""
    return SOURCES[zone].FREQUENCES.get(indicateur, "M")
