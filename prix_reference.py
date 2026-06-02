"""
Module de prix de référence au m².

Les prix sont basés sur les données MeilleursAgents (Mars 2026).
Ils sont hardcodés pour être fiables et ne pas dépendre du scraping.
Tu peux les mettre à jour manuellement une fois par mois si tu veux.

Format de chaque zone :
  "prix_bas"   → prix le plus bas du marché (source: fourchette basse MeilleursAgents)
  "prix_moyen" → prix moyen du marché
  "prix_haut"  → prix le plus haut du marché
"""

import json
import logging
import os
from datetime import datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

CACHE_FILE = "prix_reference_cache.json"
CACHE_DURATION_HOURS = 720  # 30 jours — les prix bougent peu

# =============================================================================
# PRIX DE RÉFÉRENCE AU M² — MARS 2026
# Source : MeilleursAgents.com
# =============================================================================

PRIX_REFERENCE = {

    # -------------------------------------------------------------------------
    # PARIS — 20 arrondissements (€/m² appartements)
    # -------------------------------------------------------------------------
    "Paris 1er": {
        "prix_bas": 11064, "prix_moyen": 12294, "prix_haut": 13523,
        "zipcode": "75001", "department": "75", "city": "Paris",
    },
    "Paris 2ème": {
        "prix_bas": 10800, "prix_moyen": 11900, "prix_haut": 13200,
        "zipcode": "75002", "department": "75", "city": "Paris",
    },
    "Paris 3ème": {
        "prix_bas": 10900, "prix_moyen": 12100, "prix_haut": 13500,
        "zipcode": "75003", "department": "75", "city": "Paris",
    },
    "Paris 4ème": {
        "prix_bas": 11500, "prix_moyen": 12800, "prix_haut": 14500,
        "zipcode": "75004", "department": "75", "city": "Paris",
    },
    "Paris 5ème": {
        "prix_bas": 11200, "prix_moyen": 12400, "prix_haut": 14000,
        "zipcode": "75005", "department": "75", "city": "Paris",
    },
    "Paris 6ème": {
        "prix_bas": 13000, "prix_moyen": 14500, "prix_haut": 16500,
        "zipcode": "75006", "department": "75", "city": "Paris",
    },
    "Paris 7ème": {
        "prix_bas": 13500, "prix_moyen": 15000, "prix_haut": 17000,
        "zipcode": "75007", "department": "75", "city": "Paris",
    },
    "Paris 8ème": {
        "prix_bas": 10800, "prix_moyen": 12200, "prix_haut": 14000,
        "zipcode": "75008", "department": "75", "city": "Paris",
    },
    "Paris 9ème": {
        "prix_bas": 10200, "prix_moyen": 11300, "prix_haut": 12800,
        "zipcode": "75009", "department": "75", "city": "Paris",
    },
    "Paris 10ème": {
        "prix_bas": 9200, "prix_moyen": 10300, "prix_haut": 11700,
        "zipcode": "75010", "department": "75", "city": "Paris",
    },
    "Paris 11ème": {
        "prix_bas": 9500, "prix_moyen": 10600, "prix_haut": 12000,
        "zipcode": "75011", "department": "75", "city": "Paris",
    },
    "Paris 12ème": {
        "prix_bas": 8900, "prix_moyen": 9900, "prix_haut": 11200,
        "zipcode": "75012", "department": "75", "city": "Paris",
    },
    "Paris 13ème": {
        "prix_bas": 8500, "prix_moyen": 9500, "prix_haut": 10700,
        "zipcode": "75013", "department": "75", "city": "Paris",
    },
    "Paris 14ème": {
        "prix_bas": 8800, "prix_moyen": 9900, "prix_haut": 11200,
        "zipcode": "75014", "department": "75", "city": "Paris",
    },
    "Paris 15ème": {
        "prix_bas": 9200, "prix_moyen": 10300, "prix_haut": 11600,
        "zipcode": "75015", "department": "75", "city": "Paris",
    },
    "Paris 16ème": {
        "prix_bas": 9500, "prix_moyen": 10800, "prix_haut": 12500,
        "zipcode": "75016", "department": "75", "city": "Paris",
    },
    "Paris 17ème": {
        "prix_bas": 9300, "prix_moyen": 10400, "prix_haut": 11700,
        "zipcode": "75017", "department": "75", "city": "Paris",
    },
    "Paris 18ème": {
        "prix_bas": 8200, "prix_moyen": 9200, "prix_haut": 10400,
        "zipcode": "75018", "department": "75", "city": "Paris",
    },
    "Paris 19ème": {
        "prix_bas": 7400, "prix_moyen": 8300, "prix_haut": 9400,
        "zipcode": "75019", "department": "75", "city": "Paris",
    },
    "Paris 20ème": {
        "prix_bas": 7600, "prix_moyen": 8600, "prix_haut": 9700,
        "zipcode": "75020", "department": "75", "city": "Paris",
    },

    # -------------------------------------------------------------------------
    # HAUTS-DE-SEINE — 92 (€/m² tous biens)
    # -------------------------------------------------------------------------
    "Antony": {
        "prix_bas": 4800, "prix_moyen": 5500, "prix_haut": 6400,
        "zipcode": "92160", "department": "92", "city": "Antony",
    },
    "Asnières-sur-Seine": {
        "prix_bas": 6200, "prix_moyen": 7000, "prix_haut": 8000,
        "zipcode": "92600", "department": "92", "city": "Asnières-sur-Seine",
    },
    "Bagneux": {
        "prix_bas": 4200, "prix_moyen": 4800, "prix_haut": 5500,
        "zipcode": "92220", "department": "92", "city": "Bagneux",
    },
    "Bois-Colombes": {
        "prix_bas": 5500, "prix_moyen": 6300, "prix_haut": 7200,
        "zipcode": "92270", "department": "92", "city": "Bois-Colombes",
    },
    "Boulogne-Billancourt": {
        "prix_bas": 7200, "prix_moyen": 8100, "prix_haut": 9300,
        "zipcode": "92100", "department": "92", "city": "Boulogne-Billancourt",
    },
    "Bourg-la-Reine": {
        "prix_bas": 5000, "prix_moyen": 5700, "prix_haut": 6600,
        "zipcode": "92340", "department": "92", "city": "Bourg-la-Reine",
    },
    "Châtenay-Malabry": {
        "prix_bas": 4600, "prix_moyen": 5200, "prix_haut": 6000,
        "zipcode": "92290", "department": "92", "city": "Châtenay-Malabry",
    },
    "Châtillon": {
        "prix_bas": 4900, "prix_moyen": 5600, "prix_haut": 6400,
        "zipcode": "92320", "department": "92", "city": "Châtillon",
    },
    "Chaville": {
        "prix_bas": 5000, "prix_moyen": 5700, "prix_haut": 6600,
        "zipcode": "92370", "department": "92", "city": "Chaville",
    },
    "Clamart": {
        "prix_bas": 4700, "prix_moyen": 5400, "prix_haut": 6200,
        "zipcode": "92140", "department": "92", "city": "Clamart",
    },
    "Clichy": {
        "prix_bas": 5300, "prix_moyen": 6000, "prix_haut": 6900,
        "zipcode": "92110", "department": "92", "city": "Clichy",
    },
    "Colombes": {
        "prix_bas": 5000, "prix_moyen": 5700, "prix_haut": 6500,
        "zipcode": "92700", "department": "92", "city": "Colombes",
    },
    "Courbevoie": {
        "prix_bas": 6300, "prix_moyen": 7200, "prix_haut": 8200,
        "zipcode": "92400", "department": "92", "city": "Courbevoie",
    },
    "Fontenay-aux-Roses": {
        "prix_bas": 4700, "prix_moyen": 5400, "prix_haut": 6200,
        "zipcode": "92260", "department": "92", "city": "Fontenay-aux-Roses",
    },
    "Garches": {
        "prix_bas": 5600, "prix_moyen": 6400, "prix_haut": 7400,
        "zipcode": "92380", "department": "92", "city": "Garches",
    },
    "Gennevilliers": {
        "prix_bas": 4000, "prix_moyen": 4600, "prix_haut": 5300,
        "zipcode": "92230", "department": "92", "city": "Gennevilliers",
    },
    "Issy-les-Moulineaux": {
        "prix_bas": 6800, "prix_moyen": 7700, "prix_haut": 8800,
        "zipcode": "92130", "department": "92", "city": "Issy-les-Moulineaux",
    },
    "La Garenne-Colombes": {
        "prix_bas": 5600, "prix_moyen": 6400, "prix_haut": 7300,
        "zipcode": "92250", "department": "92", "city": "La Garenne-Colombes",
    },
    "Le Plessis-Robinson": {
        "prix_bas": 4800, "prix_moyen": 5500, "prix_haut": 6300,
        "zipcode": "92350", "department": "92", "city": "Le Plessis-Robinson",
    },
    "Levallois-Perret": {
        "prix_bas": 7300, "prix_moyen": 8200, "prix_haut": 9400,
        "zipcode": "92300", "department": "92", "city": "Levallois-Perret",
    },
    "Malakoff": {
        "prix_bas": 5300, "prix_moyen": 6000, "prix_haut": 6900,
        "zipcode": "92240", "department": "92", "city": "Malakoff",
    },
    "Marnes-la-Coquette": {
        "prix_bas": 5300, "prix_moyen": 6100, "prix_haut": 7000,
        "zipcode": "92430", "department": "92", "city": "Marnes-la-Coquette",
    },
    "Meudon": {
        "prix_bas": 5000, "prix_moyen": 5700, "prix_haut": 6600,
        "zipcode": "92190", "department": "92", "city": "Meudon",
    },
    "Montrouge": {
        "prix_bas": 5900, "prix_moyen": 6700, "prix_haut": 7600,
        "zipcode": "92120", "department": "92", "city": "Montrouge",
    },
    "Nanterre": {
        "prix_bas": 4300, "prix_moyen": 4900, "prix_haut": 5700,
        "zipcode": "92000", "department": "92", "city": "Nanterre",
    },
    "Neuilly-sur-Seine": {
        "prix_bas": 8300, "prix_moyen": 9500, "prix_haut": 11000,
        "zipcode": "92200", "department": "92", "city": "Neuilly-sur-Seine",
    },
    "Puteaux": {
        "prix_bas": 5800, "prix_moyen": 6700, "prix_haut": 7700,
        "zipcode": "92800", "department": "92", "city": "Puteaux",
    },
    "Rueil-Malmaison": {
        "prix_bas": 5000, "prix_moyen": 5800, "prix_haut": 6700,
        "zipcode": "92500", "department": "92", "city": "Rueil-Malmaison",
    },
    "Saint-Cloud": {
        "prix_bas": 5800, "prix_moyen": 6600, "prix_haut": 7600,
        "zipcode": "92210", "department": "92", "city": "Saint-Cloud",
    },
    "Sceaux": {
        "prix_bas": 5300, "prix_moyen": 6100, "prix_haut": 7000,
        "zipcode": "92330", "department": "92", "city": "Sceaux",
    },
    "Sèvres": {
        "prix_bas": 5600, "prix_moyen": 6400, "prix_haut": 7300,
        "zipcode": "92310", "department": "92", "city": "Sèvres",
    },
    "Suresnes": {
        "prix_bas": 5300, "prix_moyen": 6100, "prix_haut": 7000,
        "zipcode": "92150", "department": "92", "city": "Suresnes",
    },
    "Vanves": {
        "prix_bas": 5600, "prix_moyen": 6400, "prix_haut": 7300,
        "zipcode": "92170", "department": "92", "city": "Vanves",
    },
    "Vaucresson": {
        "prix_bas": 5300, "prix_moyen": 6100, "prix_haut": 7000,
        "zipcode": "92420", "department": "92", "city": "Vaucresson",
    },
    "Ville-d'Avray": {
        "prix_bas": 5300, "prix_moyen": 6100, "prix_haut": 7000,
        "zipcode": "92410", "department": "92", "city": "Ville-d'Avray",
    },
    "Villeneuve-la-Garenne": {
        "prix_bas": 3600, "prix_moyen": 4200, "prix_haut": 4900,
        "zipcode": "92390", "department": "92", "city": "Villeneuve-la-Garenne",
    },
}

# =============================================================================
# PRIX DE RÉFÉRENCE IMMEUBLES AU M² — MARS 2026
# Prix des immeubles entiers (bâtiments complets) par département IDF
# Source : estimations marché immeubles de rapport IDF
# =============================================================================

PRIX_REFERENCE_IMMEUBLES = {

    # Paris intra-muros — immeubles haussmanniens très recherchés
    "Paris (75)": {
        "prix_bas": 4500, "prix_moyen": 5500, "prix_haut": 7500,
        "department": "75", "city": "Paris", "zipcode": "75000",
    },

    # Hauts-de-Seine — marché tendu, proche Paris
    "Hauts-de-Seine (92)": {
        "prix_bas": 3200, "prix_moyen": 4200, "prix_haut": 5500,
        "department": "92", "city": "Hauts-de-Seine", "zipcode": "92000",
    },

    # Val-de-Marne — bonne demande locative
    "Val-de-Marne (94)": {
        "prix_bas": 2500, "prix_moyen": 3200, "prix_haut": 4200,
        "department": "94", "city": "Val-de-Marne", "zipcode": "94000",
    },

    # Seine-Saint-Denis — marché plus accessible
    "Seine-Saint-Denis (93)": {
        "prix_bas": 1800, "prix_moyen": 2500, "prix_haut": 3300,
        "department": "93", "city": "Seine-Saint-Denis", "zipcode": "93000",
    },

    # Yvelines — marché hétérogène, villes résidentielles
    "Yvelines (78)": {
        "prix_bas": 2000, "prix_moyen": 2800, "prix_haut": 3800,
        "department": "78", "city": "Yvelines", "zipcode": "78000",
    },

    # Essonne — marché en développement
    "Essonne (91)": {
        "prix_bas": 1600, "prix_moyen": 2200, "prix_haut": 3000,
        "department": "91", "city": "Essonne", "zipcode": "91000",
    },

    # Val-d'Oise — proche Cergy-Pontoise, marché raisonnable
    "Val-d'Oise (95)": {
        "prix_bas": 1700, "prix_moyen": 2400, "prix_haut": 3200,
        "department": "95", "city": "Val-d'Oise", "zipcode": "95000",
    },

    # Seine-et-Marne — grande couronne, prix plus bas
    "Seine-et-Marne (77)": {
        "prix_bas": 1400, "prix_moyen": 1900, "prix_haut": 2600,
        "department": "77", "city": "Seine-et-Marne", "zipcode": "77000",
    },
}


def get_all_reference_prices(force_refresh: bool = False) -> dict:
    """
    Retourne les deux dictionnaires de prix de référence.
    Données hardcodées Mars 2026 — fiables et instantanées.

    Returns:
        Dictionnaire {"appartements": {...}, "immeubles": {...}}
    """
    result = {
        "appartements": {
            zone: {**data, "label": zone}
            for zone, data in PRIX_REFERENCE.items()
        },
        "immeubles": {
            zone: {**data, "label": zone}
            for zone, data in PRIX_REFERENCE_IMMEUBLES.items()
        },
    }
    logger.info(
        f"📊 Prix chargés — "
        f"{len(result['appartements'])} zones appart/maison, "
        f"{len(result['immeubles'])} zones immeuble"
    )
    return result


def build_zone_configs_from_regles(all_prices: dict, regles: list) -> list[dict[str, Any]]:
    """
    Construit la liste des zones à scanner à partir des REGLES de config.py.

    Pour chaque règle :
      - On récupère les prix de référence du bon type (appartements ou immeubles)
      - On filtre sur les départements demandés
      - On filtre sur les codes postaux si "zipcodes" est défini dans la règle
      - On applique le seuil de décote, la surface min/max et le prix max de la règle
      - On propage le discord_webhook de la règle à chaque zone

    Args:
        all_prices: Résultat de get_all_reference_prices().
        regles: Liste des règles depuis config.REGLES.

    Returns:
        Liste de configurations de zones pour le scraper.
    """
    zone_configs = []

    for regle in regles:
        regle_id = regle.get("id", "?")
        regle_name = regle.get("name", regle_id)
        ref_key = regle.get("ref_prix_key", "appartements")
        departments = regle.get("departments", [])
        zipcodes_filter = regle.get("zipcodes", None)    # None = pas de filtre zipcode
        types = regle.get("types", [1, 2])
        seuil = regle.get("seuil_decote", 0.10)
        min_surface = regle.get("min_surface", 0)
        max_surface = regle.get("max_surface", None)     # None = pas de maximum
        max_price = regle.get("max_price", None)
        discord_webhook = regle.get("discord_webhook", None)

        prix_dict = all_prices.get(ref_key, {})

        if ref_key == "immeubles":
            # Pour les immeubles : une zone par département
            for zone_name, data in prix_dict.items():
                dept = data.get("department", "")
                if dept not in departments:
                    continue

                prix_bas = data.get("prix_bas")
                if not prix_bas:
                    continue

                zone_configs.append({
                    "name": f"{regle_name} — {zone_name}",
                    "regle_id": regle_id,
                    "location": {
                        "department_id": dept,
                    },
                    "types": types,
                    "prix_m2_ref": prix_bas,
                    "prix_m2_moyen": data.get("prix_moyen", 0),
                    "prix_m2_haut": data.get("prix_haut", 0),
                    "seuil_decote": seuil,
                    "min_surface": min_surface,
                    "max_surface": max_surface,
                    "max_price": max_price,
                    "discord_webhook": discord_webhook,
                })

        else:
            # Pour les appartements/maisons : une zone par ville/arrondissement
            for zone_name, data in prix_dict.items():
                dept = data.get("department", "")
                if dept not in departments:
                    continue

                zipcode = data.get("zipcode", "")

                # Filtre sur les codes postaux si la règle le précise
                if zipcodes_filter and zipcode not in zipcodes_filter:
                    continue

                prix_bas = data.get("prix_bas")
                if not prix_bas:
                    continue

                city = data.get("city", zone_name)

                zone_configs.append({
                    "name": f"{regle_name} — {zone_name}",
                    "regle_id": regle_id,
                    "location": {
                        "city_zipcodes": [{"city": city, "zipcode": zipcode}],
                        "department_id": dept,
                    },
                    "types": types,
                    "prix_m2_ref": prix_bas,
                    "prix_m2_moyen": data.get("prix_moyen", 0),
                    "prix_m2_haut": data.get("prix_haut", 0),
                    "seuil_decote": seuil,
                    "min_surface": min_surface,
                    "max_surface": max_surface,
                    "max_price": max_price,
                    "discord_webhook": discord_webhook,
                })

    # Trier par département
    zone_configs.sort(key=lambda z: (z["location"].get("department_id", ""), z["name"]))

    logger.info(f"✅ {len(zone_configs)} zones configurées à partir de {len(regles)} règle(s)")
    return zone_configs


# Alias rétrocompatibilité
def build_zone_configs(reference_prices: dict) -> list[dict[str, Any]]:
    """Alias pour rétrocompatibilité — utilise build_zone_configs_from_regles."""
    try:
        import config
        return build_zone_configs_from_regles(reference_prices, config.REGLES)
    except Exception:
        return []


def print_reference_prices(reference_prices: dict[str, dict]):
    """Affiche un tableau récapitulatif des prix de référence."""
    print("\n" + "=" * 75)
    print(f"  {'ZONE':<28} {'BAS €/m²':>9} {'MOYEN €/m²':>11} {'HAUT €/m²':>10}")
    print("=" * 75)

    sorted_zones = sorted(
        reference_prices.items(),
        key=lambda x: (x[1].get("department", ""), x[0]),
    )

    current_dept = None
    for zone_name, data in sorted_zones:
        dept = data.get("department", "")
        if dept != current_dept:
            current_dept = dept
            dept_label = "🗼 Paris (75)" if dept == "75" else "🏙️  Hauts-de-Seine (92)"
            print(f"\n  {dept_label}")
            print("  " + "-" * 71)

        prix_bas = data.get("prix_bas", "N/A")
        prix_moyen = data.get("prix_moyen", "N/A")
        prix_haut = data.get("prix_haut", "N/A")

        label = data.get("label", zone_name)
        print(f"  {label:<28} {prix_bas:>9} {prix_moyen:>11} {prix_haut:>10}")

    print("=" * 75)
    print("  Source : MeilleursAgents.com — Mars 2026")
    print("  Pour mettre à jour : modifiez PRIX_REFERENCE dans prix_reference.py\n")
