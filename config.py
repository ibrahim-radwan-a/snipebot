"""
Configuration du bot de snipping immobilier LeBonCoin.

Les webhooks Discord sont lus depuis les variables d'environnement
(fichier .env en local, Railway Dashboard en production).

=== COMMENT AJOUTER / MODIFIER UNE RÈGLE ===

Chaque règle dans REGLES définit un type de recherche :
  - name           : Nom affiché dans les logs et Discord
  - types          : Types de biens LeBonCoin
                       1 = Maison
                       2 = Appartement
                       6 = Immeuble (bâtiment entier)
  - departments    : Départements à scanner (codes INSEE)
  - zipcodes       : (optionnel) Liste de codes postaux pour restreindre à certains arrondissements
                       Ex: ["75005", "75006", "75008", "75016"] pour Paris 5/6/8/16 seulement
                       None ou absent = tous les codes postaux du département
  - seuil_decote   : Décote minimale pour déclencher l'alerte
                       0.10 = alerte si prix 10% sous le prix bas du marché
                       0.20 = alerte si prix 20% sous le prix bas du marché
  - min_surface    : Surface minimale en m² (0 = pas de limite)
  - max_surface    : Surface maximale en m² (None = pas de limite)
  - max_price      : Prix maximum en € (None = pas de limite)
  - ref_prix_key   : Clé du dictionnaire de référence à utiliser dans prix_reference.py
                       "appartements" = prix marché appartements/maisons
                       "immeubles"    = prix marché immeubles entiers
  - discord_webhook: URL du webhook Discord pour CE canal spécifique
                       → Créez un canal par catégorie dans votre serveur Discord
                       → Canal → Paramètres → Intégrations → Webhooks → Créer
                       → Si None, utilise DISCORD_WEBHOOK_URL (canal par défaut)
"""

import os

from dotenv import load_dotenv
load_dotenv()

# =============================================================================
# DISCORD — Canal par défaut (fallback si discord_webhook absent dans une règle)
# =============================================================================
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_DEFAULT", "")

# =============================================================================
# FRÉQUENCE DE SCAN
# =============================================================================
SCAN_INTERVAL = 1800  # En secondes (1800 = 30 minutes)

# =============================================================================
# BASE DE DONNÉES (anti-doublons)
# =============================================================================
# Chaque annonce déjà notifiée est enregistrée ici.
# Elle ne sera JAMAIS renvoyée deux fois sur Discord.
DATABASE_PATH = "seen_listings.db"

# =============================================================================
# RÈGLES DE RECHERCHE
# =============================================================================
REGLES = [

    # ------------------------------------------------------------------
    # RÈGLE 1 — Appartements Paris + 92
    # Alerte dès que le prix au m² est 10% sous le prix bas du marché
    # Canal Discord : #appartements-paris
    # ------------------------------------------------------------------
    {
        "id": "appartements_paris_92",
        "name": "🏠 Appartements Paris + 92",
        "types": [2],                          # Appartements uniquement
        "departments": ["75", "92"],           # Paris + Hauts-de-Seine
        "zipcodes": None,                      # Tous les arrondissements/villes
        "seuil_decote": 0.10,                  # -10% du prix bas
        "min_surface": 0,                      # Pas de surface minimum
        "max_surface": None,                   # Pas de surface maximum
        "max_price": None,                     # Pas de limite de prix
        "ref_prix_key": "appartements",
        "discord_webhook": os.getenv("DISCORD_WEBHOOK_APPARTEMENTS_PARIS_92"),
    },

    # ------------------------------------------------------------------
    # RÈGLE 2 — Immeubles Île-de-France
    # Alerte dès que le prix au m² est 20% sous le prix bas du marché
    # Surface minimum : 250 m²
    # Canal Discord : #immeubles-idf
    # ------------------------------------------------------------------
    {
        "id": "immeubles_idf",
        "name": "🏢 Immeubles Île-de-France",
        "types": [6],                          # Immeubles (bâtiment entier)
        "departments": ["75", "77", "78",      # Paris + Grande couronne
                        "91", "92", "93",      # + Petite couronne
                        "94", "95"],
        "zipcodes": None,                      # Tous les départements IDF
        "seuil_decote": 0.20,                  # -20% du prix bas
        "min_surface": 250,                    # Minimum 250 m²
        "max_surface": None,
        "max_price": None,
        "ref_prix_key": "immeubles",
        "discord_webhook": os.getenv("DISCORD_WEBHOOK_IMMEUBLES_IDF"),
    },

    # ------------------------------------------------------------------
    # RÈGLE 3 — Studios Paris intra-muros (12–35 m²)
    # Petits studios dans tout Paris, 10% sous le marché
    # Canal Discord : #studios-paris
    # ------------------------------------------------------------------
    {
        "id": "studios_paris",
        "name": "🛋️ Studios Paris (12–35m²)",
        "types": [2],                          # Appartements (studios inclus)
        "departments": ["75"],                 # Paris intra-muros uniquement
        "zipcodes": None,                      # Tous les arrondissements
        "seuil_decote": 0.10,                  # -10% du prix bas
        "min_surface": 12,                     # Minimum 12 m² (exclut les micro-biens)
        "max_surface": 35,                     # Maximum 35 m² (studios uniquement)
        "max_price": None,
        "ref_prix_key": "appartements",
        "discord_webhook": os.getenv("DISCORD_WEBHOOK_STUDIOS_PARIS"),
    },

    # ------------------------------------------------------------------
    # RÈGLE 4 — Grands appartements Paris 5e/6e/8e/16e (≥ 120 m²)
    # Beaux arrondissements, grands appartements familiaux, 10% sous marché
    # Canal Discord : #grands-apparts-paris
    # ------------------------------------------------------------------
    {
        "id": "grands_apparts_paris",
        "name": "🏛️ Grands Apparts Paris 5/6/8/16",
        "types": [2],                          # Appartements uniquement
        "departments": ["75"],                 # Paris uniquement
        "zipcodes": ["75005", "75006",         # Paris 5e, 6e
                     "75008", "75016"],        # Paris 8e, 16e
        "seuil_decote": 0.10,                  # -10% du prix bas
        "min_surface": 120,                    # Minimum 120 m²
        "max_surface": None,                   # Pas de maximum
        "max_price": None,
        "ref_prix_key": "appartements",
        "discord_webhook": os.getenv("DISCORD_WEBHOOK_GRANDS_APPARTS_PARIS"),
    },

]

# =============================================================================
# FILTRES GLOBAUX — Mots-clés et types à exclure de TOUTES les recherches
# =============================================================================

# Mots-clés à bannir dans le titre de l'annonce (insensible à la casse).
# Toute annonce dont le titre contient l'un de ces mots sera ignorée.
EXCLUDED_KEYWORDS = [
    "viager",        # Vente en viager (on n'achète pas le bien directement)
    "cave",          # Cave seule (pas un logement)
    "parking",       # Parking seul
    "garage",        # Garage seul
    "digicode",      # Souvent des arnaques ou biens atypiques
]

# Types de biens à exclure (valeur du champ real_estate_type retourné par l'API).
# Utile pour bloquer les maisons qui se glissent dans les résultats.
EXCLUDED_REAL_ESTATE_TYPES = [
    "Maison",        # On ne veut que des appartements ou immeubles
]

# =============================================================================
# PARAMÈTRES DU SCRAPER LEBONCOIN
# =============================================================================
REQUEST_DELAY_MIN = 2    # Délai minimum entre requêtes (secondes)
REQUEST_DELAY_MAX = 5    # Délai maximum entre requêtes (secondes)
MAX_LISTINGS_PER_ZONE = 50
MAX_RETRIES = 3

# =============================================================================
# LOGGING
# =============================================================================
LOG_FILE = "leboncoin_sniper.log"
LOG_LEVEL = "INFO"  # DEBUG, INFO, WARNING, ERROR
