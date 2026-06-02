"""
Module d'analyse des annonces immobilières.

Compare le prix au m² de chaque annonce avec le prix de référence
de la zone pour détecter les bonnes affaires.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)


def analyze_listing(listing: dict[str, Any], zone: dict[str, Any]) -> dict[str, Any] | None:
    """
    Analyse une annonce par rapport à la zone de référence.

    Args:
        listing: Annonce normalisée (voir scraper.py).
        zone: Configuration de la zone (voir config.py).

    Returns:
        Dictionnaire enrichi avec l'analyse si bonne affaire, sinon None.
    """
    prix_m2_ref = zone.get("prix_m2_ref", 0)
    seuil_decote = zone.get("seuil_decote", 0.15)
    max_surface = zone.get("max_surface", None)

    if prix_m2_ref <= 0:
        logger.warning(f"Prix de référence invalide pour la zone {zone.get('name')}")
        return None

    prix_m2 = listing.get("prix_m2", 0)
    if prix_m2 <= 0:
        return None

    # Filtre surface maximum (ex: studios ≤ 35 m²)
    if max_surface is not None:
        surface = listing.get("surface", 0)
        if surface > max_surface:
            return None

    # Calcul de la décote
    decote = (prix_m2_ref - prix_m2) / prix_m2_ref

    if decote >= seuil_decote:
        # C'est une bonne affaire !
        result = {
            **listing,
            "zone_name": zone.get("name", ""),
            "prix_m2_ref": prix_m2_ref,
            "decote": round(decote * 100, 1),  # En pourcentage
            "economie_m2": round(prix_m2_ref - prix_m2, 2),
            "economie_totale": round((prix_m2_ref - prix_m2) * listing.get("surface", 0), 2),
        }

        logger.info(
            f"  💰 Bonne affaire ! {listing['title']} — "
            f"{listing['price']}€ — {prix_m2}€/m² "
            f"(réf: {prix_m2_ref}€/m², décote: {result['decote']}%)"
        )

        return result

    return None


def analyze_zone_listings(
    listings: list[dict[str, Any]], zone: dict[str, Any]
) -> list[dict[str, Any]]:
    """
    Analyse toutes les annonces d'une zone et retourne les bonnes affaires.

    Args:
        listings: Liste d'annonces normalisées.
        zone: Configuration de la zone.

    Returns:
        Liste des bonnes affaires triées par décote décroissante.
    """
    zone_name = zone.get("name", "Zone inconnue")
    deals = []

    for listing in listings:
        result = analyze_listing(listing, zone)
        if result:
            deals.append(result)

    # Trier par décote décroissante (meilleure affaire en premier)
    deals.sort(key=lambda x: x.get("decote", 0), reverse=True)

    if deals:
        logger.info(f"  🎯 {len(deals)} bonne(s) affaire(s) trouvée(s) pour {zone_name}")
    else:
        logger.info(f"  ℹ️ Aucune bonne affaire pour {zone_name} ce scan")

    return deals
