"""Fonctions utilitaires partagées : normalisation, formatage et export Excel.

Ce module ne dépend ni de Streamlit ni des sources de données : il peut être
testé isolément et réutilisé dans d'autres contextes (scripts, notebooks…).
"""

import datetime as dt
from io import BytesIO
from typing import Dict, Iterable, Tuple

import pandas as pd

# Schéma commun à toutes les sources : chaque fonction get_* renvoie un
# DataFrame avec exactement ces colonnes, dans cet ordre.
COLONNES_STANDARD = ["date", "valeur", "zone", "indicateur"]

# Noms de mois français (on n'utilise pas locale.setlocale : la locale fr_FR
# n'est pas garantie sur toutes les machines, notamment Streamlit Cloud).
MOIS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def construire_dataframe(dates: Iterable, valeurs: Iterable, zone: str, indicateur: str) -> pd.DataFrame:
    """Construit un DataFrame au schéma standard à partir de listes brutes.

    Les valeurs non numériques (ex. "." chez FRED) sont écartées, et les
    observations sont triées par date croissante.
    """
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(list(dates)),
            "valeur": pd.to_numeric(list(valeurs), errors="coerce"),
        }
    )
    df["zone"] = zone
    df["indicateur"] = indicateur
    df = df.dropna(subset=["valeur"]).sort_values("date").reset_index(drop=True)
    return df[COLONNES_STANDARD]


def filtrer_periode(df: pd.DataFrame, debut: dt.date, fin: dt.date) -> pd.DataFrame:
    """Restreint un DataFrame standard à l'intervalle [debut, fin] inclus."""
    masque = (df["date"] >= pd.Timestamp(debut)) & (df["date"] <= pd.Timestamp(fin))
    return df.loc[masque].reset_index(drop=True)


def agreger_frequence(df: pd.DataFrame, frequence: str) -> pd.DataFrame:
    """Agrège un DataFrame standard par trimestre ('T') ou par année ('A').

    Les valeurs sont moyennées sur la période (pertinent pour des taux) et
    datées au premier jour de la période. Une période en cours est la
    moyenne des mois déjà publiés.
    """
    df = df.copy()
    periodes = df["date"].dt.to_period("Q" if frequence == "T" else "Y")
    df["date"] = periodes.dt.start_time
    agrege = df.groupby(["zone", "indicateur", "date"], as_index=False)["valeur"].mean()
    return (
        agrege[COLONNES_STANDARD]
        .sort_values(["indicateur", "zone", "date"])
        .reset_index(drop=True)
    )


def glissement_annuel(df: pd.DataFrame) -> pd.DataFrame:
    """Transforme une série d'indice mensuel en variation sur un an (en %).

    Utilisé pour le CPI américain : FRED publie l'indice brut, on calcule
    nous-mêmes le glissement annuel (valeur du mois vs même mois n-1).
    """
    df = df.sort_values("date").reset_index(drop=True)
    df["valeur"] = (df["valeur"] / df["valeur"].shift(12) - 1) * 100
    return df.dropna(subset=["valeur"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Formatage à la française
# ---------------------------------------------------------------------------

def formater_pourcentage(valeur: float) -> str:
    """3.14 -> '3,1 %'"""
    return f"{valeur:.1f}".replace(".", ",") + " %"


def formater_variation(valeur: float) -> str:
    """Écart en points de pourcentage, signe explicite : 0.2 -> '+0,2 pt'."""
    return f"{valeur:+.1f}".replace(".", ",") + " pt"


def libelle_periode(date: pd.Timestamp, frequence: str) -> str:
    """Libellé lisible d'une période : 'juin 2026' (M), 'T2 2026' (T) ou '2026' (A)."""
    if frequence == "A":
        return str(date.year)
    if frequence == "T":
        trimestre = (date.month - 1) // 3 + 1
        return f"T{trimestre} {date.year}"
    return f"{MOIS_FR[date.month - 1]} {date.year}"


def tableau_recapitulatif(df: pd.DataFrame, frequences: Dict[Tuple[str, str], str]) -> pd.DataFrame:
    """Tableau des dernières valeurs connues par zone/indicateur.

    Pour chaque couple (zone, indicateur) : dernière valeur, période
    correspondante et variation par rapport à la période précédente.
    `frequences` associe (zone, indicateur) -> 'M' ou 'T' pour libeller
    correctement la période.
    """
    lignes = []
    for (indicateur, zone), groupe in df.groupby(["indicateur", "zone"], sort=True):
        groupe = groupe.sort_values("date")
        derniere = groupe.iloc[-1]
        variation = (
            derniere["valeur"] - groupe.iloc[-2]["valeur"] if len(groupe) >= 2 else None
        )
        lignes.append(
            {
                "Indicateur": indicateur,
                "Zone": zone,
                "Dernière valeur": formater_pourcentage(derniere["valeur"]),
                "Période": libelle_periode(derniere["date"], frequences.get((zone, indicateur), "M")),
                "Variation vs période précédente": (
                    formater_variation(variation) if variation is not None else "—"
                ),
            }
        )
    return pd.DataFrame(lignes)


# ---------------------------------------------------------------------------
# Export Excel
# ---------------------------------------------------------------------------

def exporter_excel(df: pd.DataFrame) -> bytes:
    """Génère un classeur .xlsx en mémoire à partir des données affichées.

    Une feuille par indicateur (tableau croisé dates x zones, prêt à
    présenter) plus une feuille « Données brutes » au format long pour
    retraitement éventuel.
    """
    tampon = BytesIO()
    with pd.ExcelWriter(
        tampon, engine="xlsxwriter", datetime_format="dd/mm/yyyy"
    ) as writer:
        classeur = writer.book
        format_nombre = classeur.add_format({"num_format": "0.0"})

        for indicateur, groupe in df.groupby("indicateur", sort=True):
            croise = groupe.pivot_table(index="date", columns="zone", values="valeur")
            croise.index.name = "Date"
            croise.to_excel(writer, sheet_name=indicateur)
            feuille = writer.sheets[indicateur]
            feuille.set_column(0, 0, 12)  # colonne des dates
            feuille.set_column(1, len(croise.columns), 14, format_nombre)
            feuille.freeze_panes(1, 1)

        df_brut = df.rename(
            columns={"date": "Date", "valeur": "Valeur (%)", "zone": "Zone", "indicateur": "Indicateur"}
        )
        df_brut.to_excel(writer, sheet_name="Données brutes", index=False)
        feuille = writer.sheets["Données brutes"]
        feuille.set_column(0, 0, 12)
        feuille.set_column(1, 1, 12, format_nombre)
        feuille.set_column(2, 3, 16)
        feuille.freeze_panes(1, 0)

    return tampon.getvalue()
