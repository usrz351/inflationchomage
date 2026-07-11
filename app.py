"""Dashboard macroéconomique — contexte pour les analyses de portefeuille.

Compare l'inflation et le taux de chômage de la France, de la Zone Euro et
des États-Unis depuis 2016. Lancement : `streamlit run app.py`.
"""

import datetime as dt
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

import utils
from data_sources import INDICATEURS, SOURCES, SourceIndisponibleError, charger, frequence

# Charge .env (clé FRED éventuelle) avant tout appel aux sources.
load_dotenv()

# Début de l'historique récupéré ; le filtrage plus fin se fait en mémoire.
DATE_DEBUT_MIN = dt.date(2016, 1, 1)

# Une couleur franche par zone : les courbes doivent rester distinguables
# même en vue croisée (6 traits) ou en salle de réunion sur projecteur.
COULEURS_ZONES = {
    "France": "#2563eb",       # bleu vif
    "Zone Euro": "#f59e0b",    # ambre
    "États-Unis": "#dc2626",   # rouge vif
}

st.set_page_config(
    page_title="Inflation et chômage au cours du temps",
    page_icon="📊",
    layout="wide",
)


def charger_style():
    """Injecte la feuille de style de l'application (style.css)."""
    css = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


charger_style()


@st.cache_data(ttl=3600, show_spinner=False)
def charger_series(zone: str, indicateur: str) -> pd.DataFrame:
    """Historique complet (2016 -> aujourd'hui) d'un couple zone/indicateur.

    Mis en cache une heure : changer la période ou la sélection ne
    redéclenche aucun appel API, le filtrage se fait en mémoire.
    En cas d'échec l'exception se propage (Streamlit ne met pas en cache
    les erreurs, la source sera retentée au prochain rechargement).
    """
    return charger(zone, indicateur, DATE_DEBUT_MIN, dt.date.today())


# Style de trait par indicateur dans la vue croisée (extensible : les
# indicateurs supplémentaires piocheront dans la suite de la liste).
STYLES_TRAITS = ["solid", "dash", "dot", "dashdot"]

# Événements marquants affichés en repères verticaux sur les graphiques.
# Liste éditable : ajouter un couple (date, libellé court) suffit.
EVENEMENTS = [
    (dt.date(2020, 3, 1), "Covid-19"),
    (dt.date(2022, 2, 1), "Invasion de l'Ukraine"),
    (dt.date(2022, 7, 1), "1ʳᵉ hausse de taux BCE"),
    (dt.date(2025, 4, 1), "Droits de douane US"),
]


def ajouter_evenements(fig, debut: dt.date, fin: dt.date):
    """Repères verticaux des événements marquants situés dans la période affichée."""
    for date_evenement, libelle in EVENEMENTS:
        if debut <= date_evenement <= fin:
            fig.add_vline(
                x=pd.Timestamp(date_evenement),
                line_dash="dot",
                line_width=1,
                line_color="#b0b7c3",
                annotation_text=libelle,
                annotation_position="top left",
                annotation_textangle=-90,
                annotation_font={"size": 11, "color": "#8a93a3"},
            )


def ajouter_cible_inflation(fig, libelle="Cible 2 %"):
    """Ligne de référence à 2 % : la cible d'inflation de la BCE et de la Fed.

    Gris neutre pour ne pas se confondre avec les couleurs des zones.
    """
    fig.add_hline(
        y=2,
        line_dash="dot",
        line_width=1.5,
        line_color="#64748b",
        annotation_text=libelle,
        annotation_position="top left",
        annotation_font={"size": 11, "color": "#64748b"},
    )


def tracer_vue_croisee(df: pd.DataFrame, avec_points: bool = False):
    """Inflation et chômage superposés sur un même graphique.

    Les deux indicateurs partagent la même unité (%) : l'inflation est en
    trait plein, le chômage en tirets, une couleur par zone. Les croisements
    de courbes se lisent directement (ex. l'inflation qui dépasse le taux de
    chômage aux États-Unis en 2022). Traces construites une à une pour que
    la légende nomme chaque couple « zone — indicateur ».
    `avec_points` marque chaque observation (utile en vue annuelle, peu dense).
    """
    fig = go.Figure()
    # Ordre du registre (et non du DataFrame) : l'attribution des styles de
    # trait doit rester stable, Inflation en plein, Chômage en tirets.
    presents = set(df["indicateur"])
    indicateurs = [i for i in INDICATEURS if i in presents]
    indicateurs += sorted(presents - set(indicateurs))
    for zone in df["zone"].unique():
        for indicateur in indicateurs:
            extrait = df[(df["zone"] == zone) & (df["indicateur"] == indicateur)]
            if extrait.empty:
                continue
            fig.add_trace(
                go.Scatter(
                    x=extrait["date"],
                    y=extrait["valeur"],
                    name=f"{zone} — {indicateur}",
                    legendgroup=zone,
                    mode="lines+markers" if avec_points else "lines",
                    line={
                        # couleur inconnue (zone future) : plotly en choisit une
                        "color": COULEURS_ZONES.get(zone),
                        "dash": STYLES_TRAITS[indicateurs.index(indicateur) % len(STYLES_TRAITS)],
                        "width": 2.5,
                    },
                    hovertemplate="%{y:.1f} %",
                )
            )
    fig.update_layout(
        template="plotly_white",
        hovermode="x unified",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
        margin={"l": 40, "r": 20, "t": 70, "b": 30},
        height=520,
        font={"color": "#475467"},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_yaxes(ticksuffix=" %", gridcolor="#eef2f6", zeroline=False)
    fig.update_xaxes(gridcolor="#f4f6f8")
    if "Inflation" in indicateurs:
        ajouter_cible_inflation(fig, "Cible d'inflation 2 %")
    return fig


def tracer_indicateur(df: pd.DataFrame, titre: str, avec_points: bool = False):
    """Graphique en ligne sobre et interactif pour un indicateur donné."""
    fig = px.line(
        df,
        x="date",
        y="valeur",
        color="zone",
        color_discrete_map=COULEURS_ZONES,
        template="plotly_white",
        labels={"date": "", "valeur": "", "zone": ""},
        markers=avec_points,
    )
    fig.update_traces(line_width=2.5, hovertemplate="%{y:.1f} %")
    fig.update_layout(
        title={"text": titre, "font": {"size": 16, "color": "#101828"}},
        hovermode="x unified",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
        margin={"l": 40, "r": 20, "t": 70, "b": 40},
        height=430,
        font={"color": "#475467"},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_yaxes(ticksuffix=" %", gridcolor="#eef2f6", zeroline=False)
    fig.update_xaxes(gridcolor="#f4f6f8")
    if titre == "Inflation":
        ajouter_cible_inflation(fig)
    return fig


# Barre d'outils Plotly masquée : le zoom à la souris et le double-clic pour
# réinitialiser restent actifs, sans encombrer le visuel.
CONFIG_PLOTLY = {"displayModeBar": False}


# ---------------------------------------------------------------------------
# Barre latérale : sélection zones / indicateur / période
# ---------------------------------------------------------------------------

zones_choisies = st.sidebar.multiselect(
    "Zones géographiques",
    options=list(SOURCES),
    default=list(SOURCES),
    help="Sélectionnez une ou plusieurs zones pour les comparer.",
)

mode_indicateur = st.sidebar.radio(
    "Indicateur",
    options=["Vue croisée", "Côte à côte", *INDICATEURS],
    help="« Vue croisée » superpose inflation et chômage sur un même graphique "
    "(même unité : %) ; « Côte à côte » les affiche sur deux graphiques séparés.",
)
indicateurs_choisis = (
    [mode_indicateur] if mode_indicateur in INDICATEURS else list(INDICATEURS)
)

# Fréquence d'affichage : au mois (données natives), ou moyennes par
# trimestre / par année.
FREQUENCES_AFFICHAGE = {"Mois": None, "Trimestre": "T", "Année": "A"}
choix_frequence = st.sidebar.segmented_control(
    "Fréquence d'affichage",
    options=list(FREQUENCES_AFFICHAGE),
    default="Mois",
    help="Trimestre et Année affichent la moyenne des valeurs de la période "
    "(moyenne partielle pour la période en cours). Le chômage France est "
    "trimestriel à la source.",
)
# .get(...) : la désélection du contrôle renvoie None -> retour au mois
code_frequence = FREQUENCES_AFFICHAGE.get(choix_frequence)

aujourdhui = dt.date.today()

# Raccourcis de période : nombre d'années en arrière (None = tout l'historique).
RACCOURCIS_PERIODE = {"1 an": 1, "3 ans": 3, "5 ans": 5, "Tout": None}


def appliquer_raccourci(annees):
    """Callback des boutons de raccourci : repositionne les deux sélecteurs.

    Exécuté avant le rechargement du script, ce qui permet de modifier l'état
    des date_input via leur clé de session.
    """
    if annees is None:
        st.session_state["date_debut"] = DATE_DEBUT_MIN
    else:
        try:
            cible = aujourdhui.replace(year=aujourdhui.year - annees)
        except ValueError:  # 29 février d'une année bissextile
            cible = aujourdhui.replace(year=aujourdhui.year - annees, day=28)
        st.session_state["date_debut"] = max(DATE_DEBUT_MIN, cible)
    st.session_state["date_fin"] = aujourdhui


# Valeurs initiales des sélecteurs (pilotés par st.session_state pour que
# les raccourcis puissent les modifier).
st.session_state.setdefault("date_debut", DATE_DEBUT_MIN)
st.session_state.setdefault("date_fin", aujourdhui)

for colonne, (libelle, annees) in zip(
    st.sidebar.columns(len(RACCOURCIS_PERIODE)), RACCOURCIS_PERIODE.items()
):
    colonne.button(libelle, on_click=appliquer_raccourci, args=(annees,))

date_debut = st.sidebar.date_input(
    "Début de période",
    min_value=DATE_DEBUT_MIN,
    max_value=aujourdhui,
    format="DD/MM/YYYY",
    key="date_debut",
)
date_fin = st.sidebar.date_input(
    "Fin de période",
    min_value=DATE_DEBUT_MIN,
    max_value=aujourdhui,
    format="DD/MM/YYYY",
    key="date_fin",
)

afficher_evenements = st.sidebar.toggle(
    "Événements marquants",
    value=True,
    help="Repères verticaux sur les graphiques : Covid-19, invasion de "
    "l'Ukraine, 1ʳᵉ hausse de taux BCE, droits de douane américains.",
)

if st.sidebar.button(
    "Actualiser les données",
    help="Vide le cache et retélécharge les séries auprès des APIs. "
    "Sinon, les données sont automatiquement rafraîchies toutes les heures.",
):
    charger_series.clear()
    st.rerun()

if date_debut > date_fin:
    st.sidebar.error("La date de début doit précéder la date de fin.")
    st.stop()
if not zones_choisies:
    st.info("Sélectionnez au moins une zone dans la barre latérale.")
    st.stop()

# ---------------------------------------------------------------------------
# Chargement des données (chaque source est indépendante : une panne
# n'empêche pas l'affichage des autres)
# ---------------------------------------------------------------------------

series, echecs = [], []
with st.spinner("Chargement des données…"):
    for zone in zones_choisies:
        for indicateur in indicateurs_choisis:
            try:
                historique = charger_series(zone, indicateur)
                series.append(utils.filtrer_periode(historique, date_debut, date_fin))
            except SourceIndisponibleError as exc:
                echecs.append(f"**{zone} — {indicateur}** : {exc}")
            except Exception as exc:  # filet de sécurité : jamais de crash
                echecs.append(f"**{zone} — {indicateur}** : erreur inattendue ({exc})")

if echecs:
    st.warning(
        "Certaines séries n'ont pas pu être chargées, les autres restent affichées :\n\n- "
        + "\n- ".join(echecs)
    )

donnees = pd.concat([s for s in series if not s.empty], ignore_index=True) if series else pd.DataFrame()
if donnees.empty:
    st.error("Aucune donnée disponible pour la sélection courante. Réessayez plus tard ou élargissez la période.")
    st.stop()

# Agrégation éventuelle en moyennes trimestrielles ou annuelles : elle
# s'applique à tout ce qui est affiché (graphiques, cartes, export).
if code_frequence:
    donnees = utils.agreger_frequence(donnees, code_frequence)
vue_annuelle = code_frequence == "A"

# ---------------------------------------------------------------------------
# En-tête
# ---------------------------------------------------------------------------

st.title("Inflation et chômage au cours du temps")
st.caption(
    "Inflation (glissement annuel des prix à la consommation) et taux de chômage. "
    "Sources : INSEE (France), Eurostat (Zone Euro), FRED (États-Unis)."
)

# ---------------------------------------------------------------------------
# Graphiques : vue croisée (superposition), ou un graphique par indicateur
# ---------------------------------------------------------------------------

# NB : pas d'argument de largeur ici — st.plotly_chart occupe déjà toute la
# largeur par défaut, et Streamlit 1.50 ne connaît pas encore width="stretch"
# pour ce composant (l'argument serait pris pour de la config Plotly).
if mode_indicateur == "Vue croisée":
    fig = tracer_vue_croisee(donnees, avec_points=vue_annuelle)
    if afficher_evenements:
        ajouter_evenements(fig, date_debut, date_fin)
    st.plotly_chart(fig, config=CONFIG_PLOTLY)
    st.caption("Trait plein : inflation · Tirets : taux de chômage.")
else:
    colonnes = st.columns(len(indicateurs_choisis))
    for colonne, indicateur in zip(colonnes, indicateurs_choisis):
        extrait = donnees[donnees["indicateur"] == indicateur]
        with colonne:
            if extrait.empty:
                st.info(f"Aucune donnée pour l'indicateur « {indicateur} ».")
            else:
                fig = tracer_indicateur(extrait, indicateur, avec_points=vue_annuelle)
                if afficher_evenements:
                    ajouter_evenements(fig, date_debut, date_fin)
                st.plotly_chart(fig, config=CONFIG_PLOTLY)

# ---------------------------------------------------------------------------
# Dernières valeurs : cartes par zone, tableau détaillé en volet dépliable
# ---------------------------------------------------------------------------

st.subheader("Dernières valeurs connues")

# Fréquence de libellé des périodes : celle de l'agrégation si active,
# sinon la fréquence native de chaque série.
frequences = {
    (zone, indicateur): code_frequence or frequence(zone, indicateur)
    for zone in zones_choisies
    for indicateur in indicateurs_choisis
}

for indicateur in indicateurs_choisis:
    extrait = donnees[donnees["indicateur"] == indicateur]
    if extrait.empty:
        continue
    if len(indicateurs_choisis) > 1:
        st.markdown(f'<p class="etiquette">{indicateur}</p>', unsafe_allow_html=True)
    zones_presentes = [z for z in zones_choisies if z in set(extrait["zone"])]
    for colonne, zone in zip(st.columns(len(zones_presentes)), zones_presentes):
        groupe = extrait[extrait["zone"] == zone].sort_values("date")
        derniere = groupe.iloc[-1]
        variation = (
            derniere["valeur"] - groupe.iloc[-2]["valeur"] if len(groupe) >= 2 else None
        )
        colonne.metric(
            label=f"{zone} · {utils.libelle_periode(derniere['date'], frequences[(zone, indicateur)])}",
            value=utils.formater_pourcentage(derniere["valeur"]),
            delta=utils.formater_variation(variation) if variation is not None else None,
            # une hausse d'inflation ou de chômage s'affiche en rouge ;
            # une variation quasi nulle reste neutre (grise)
            delta_color="off" if variation is not None and abs(variation) < 0.05 else "inverse",
        )

with st.expander("Tableau détaillé"):
    st.dataframe(
        utils.tableau_recapitulatif(donnees, frequences),
        hide_index=True,
        width="stretch",
    )

# ---------------------------------------------------------------------------
# Export Excel des données affichées
# ---------------------------------------------------------------------------

st.download_button(
    label="Exporter les données affichées (Excel)",
    data=utils.exporter_excel(donnees),
    file_name=f"indicateurs_macro_{date_debut:%Y%m%d}_{date_fin:%Y%m%d}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    help="Classeur .xlsx : une feuille par indicateur + données brutes.",
    type="primary",
)

# ---------------------------------------------------------------------------
# Notes de lecture
# ---------------------------------------------------------------------------

notes = [
    "Les séries sont mises en cache une heure : chaque ouverture de l'application "
    "recharge automatiquement les dernières publications.",
]
if code_frequence:
    notes.append(
        "Vue "
        + ("annuelle" if vue_annuelle else "trimestrielle")
        + " : moyennes des valeurs de la période ; la période en cours est une moyenne partielle."
    )
notes += [
    "France : IPC (INSEE, base 2025) ; chômage BIT trimestriel, France hors Mayotte.",
    "Zone Euro : IPCH et chômage harmonisé (Eurostat), agrégat à composition courante.",
    "États-Unis : CPI (glissement annuel calculé) et taux de chômage (FRED).",
]
if not os.getenv("FRED_API_KEY"):
    notes.append(
        "Données américaines chargées via l'accès public FRED : configurez "
        "FRED_API_KEY dans un fichier .env pour utiliser l'API officielle (recommandé)."
    )
st.caption(" \n".join(f"• {note}" for note in notes))
