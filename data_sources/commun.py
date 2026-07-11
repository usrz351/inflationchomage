"""Éléments partagés par toutes les sources de données."""

import requests

# Délai maximal d'attente d'une réponse API, en secondes.
DELAI_REQUETE = 30

# En-tête d'identification : certaines APIs publiques rejettent les requêtes
# sans User-Agent explicite.
ENTETES = {"User-Agent": "macro-dashboard-family-office/1.0"}


class SourceIndisponibleError(Exception):
    """Levée quand une source ne répond pas ou renvoie des données inexploitables.

    L'application intercepte cette exception pour afficher un message clair à
    l'utilisateur sans faire planter les autres sources.
    """


def requete_http(url: str, params=None) -> requests.Response:
    """GET avec délai d'attente et conversion des erreurs réseau/HTTP.

    Toute erreur (délai dépassé, DNS, statut 4xx/5xx…) est convertie en
    SourceIndisponibleError avec un message exploitable.
    """
    try:
        reponse = requests.get(url, params=params, timeout=DELAI_REQUETE, headers=ENTETES)
        reponse.raise_for_status()
        return reponse
    except requests.RequestException as exc:
        raise SourceIndisponibleError(f"appel API en échec ({exc})") from exc
