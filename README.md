# Dashboard macroéconomique

Dashboard Streamlit qui compare l'**inflation** (glissement annuel des prix à
la consommation) et le **taux de chômage** de la **France**, de la **Zone
Euro** et des **États-Unis** depuis 2016. Conçu pour donner du contexte macro
aux analyses de portefeuille du family office.

## Fonctionnalités

- Sélection multiple des zones pour comparaison, choix de l'indicateur
  (inflation, chômage, les deux côte à côte, ou **vue croisée** superposant
  les deux sur un même graphique) et de la période (avec raccourcis
  1 an / 3 ans / 5 ans / tout l'historique).
- Ligne de référence à 2 % sur les graphiques d'inflation (cible BCE/Fed).
- Lecture par mois, trimestre ou année (moyennes de période) et repères des
  événements marquants (Covid-19, invasion de l'Ukraine, 1ʳᵉ hausse BCE,
  droits de douane américains) — liste éditable dans `EVENEMENTS` (app.py).
- Graphiques interactifs Plotly (zoom, survol pour les valeurs précises).
- Tableau des dernières valeurs connues avec variation vs période précédente.
- Export Excel (.xlsx) des données affichées : une feuille par indicateur
  (tableau croisé dates × zones) + une feuille de données brutes.
- Cache d'une heure sur les appels API : la navigation dans l'interface ne
  redéclenche aucun téléchargement.
- Résilience : si une source est en panne, un message l'indique et les autres
  zones restent affichées.

## Sources de données

| Zone | Source | Inflation | Chômage |
|---|---|---|---|
| France | [API BDM de l'INSEE](https://www.insee.fr/fr/information/2862759) (SDMX, sans clé) | IPC base 2025, glissement annuel, mensuel (idbank `011814632`) | Taux BIT hors Mayotte, CVS, **trimestriel** (idbank `001688527`) |
| Zone Euro | [API Eurostat](https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access) (JSON, sans clé) | IPCH `prc_hicp_manr`, mensuel | Taux harmonisé `une_rt_m`, mensuel |
| États-Unis | [FRED](https://fred.stlouisfed.org/) (clé facultative) | CPI `CPIAUCSL` (glissement annuel calculé), mensuel | `UNRATE`, mensuel |

Notes :

- Le code géographique de la zone euro change à chaque élargissement
  (EA19 → EA20 → EA21…). L'application interroge plusieurs codes et retient
  automatiquement celui dont les données sont les plus récentes.
- Sans clé FRED, l'application utilise l'export CSV public de FRED ; la clé
  (gratuite) est recommandée pour un usage régulier.

## Lancer en local

Prérequis : Python ≥ 3.9 (3.11+ recommandé).

```bash
cd macro-dashboard

# 1. Créer et activer un environnement virtuel
python3 -m venv .venv
source .venv/bin/activate

# 2. Installer les dépendances
pip install -r requirements.txt

# 3. (Facultatif) Configurer la clé FRED
cp .env.example .env
# puis renseigner FRED_API_KEY dans .env

# 4. Lancer l'application
streamlit run app.py
```

L'application s'ouvre sur http://localhost:8501.

## Déployer sur Streamlit Community Cloud

1. Pousser ce dossier sur un dépôt GitHub (le `.gitignore` fourni exclut déjà
   `.env` et les secrets).
2. Sur [share.streamlit.io](https://share.streamlit.io), créer une app en
   pointant vers le dépôt, avec `macro-dashboard/app.py` comme fichier
   principal (adapter si le dossier est à la racine du dépôt).
3. (Facultatif) Renseigner la clé FRED dans **Settings → Secrets** de l'app :

   ```toml
   FRED_API_KEY = "votre_cle"
   ```

   Streamlit Cloud expose les secrets comme variables d'environnement,
   l'application la lit sans autre configuration.

## Architecture et extension

```
macro-dashboard/
├── app.py                  # interface Streamlit (sélecteurs, graphiques, export)
├── utils.py                # normalisation, formatage FR, export Excel
├── data_sources/
│   ├── __init__.py         # registre SOURCES / INDICATEURS + point d'entrée charger()
│   ├── commun.py           # HTTP partagé + exception SourceIndisponibleError
│   ├── insee.py            # France (SDMX BDM)
│   ├── eurostat.py         # Zone Euro (JSON-stat)
│   └── fred.py             # États-Unis (API ou CSV public)
├── .streamlit/config.toml  # thème sobre
├── requirements.txt
├── .env.example            # modèle de configuration (clé FRED)
└── .gitignore
```

Chaque source expose la même interface : `get_inflation(debut, fin)` et
`get_unemployment(debut, fin)` renvoient un DataFrame aux colonnes
normalisées `date, valeur, zone, indicateur`, plus deux attributs de module
(`ZONE`, `FREQUENCES`).

- **Ajouter une zone** (ex. Royaume-Uni, ou une source interne type
  MarketMap) : créer `data_sources/ma_source.py` respectant cette interface,
  puis l'enregistrer dans le dict `SOURCES` de `data_sources/__init__.py`.
  Rien d'autre à modifier : l'interface la propose automatiquement.
- **Ajouter un indicateur** (ex. taux directeurs) : ajouter une fonction
  `get_xxx(debut, fin)` dans chaque module source et déclarer l'indicateur
  dans le dict `INDICATEURS`.
