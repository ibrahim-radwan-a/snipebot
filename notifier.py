"""
Module de notification Discord.

Envoie des messages embed riches via webhook Discord
lorsqu'une bonne affaire est détectée.
"""

import logging
import time
from typing import Any

import requests

import config

logger = logging.getLogger(__name__)


def _decote_color(decote: float) -> int:
    """
    Retourne la couleur de l'embed en fonction du niveau de décote.

    Args:
        decote: Pourcentage de décote (ex: 15.0 pour 15%).

    Returns:
        Couleur hexadécimale sous forme d'entier.
    """
    if decote >= 30:
        return 0xFF0000  # Rouge — affaire exceptionnelle
    elif decote >= 20:
        return 0xFF8C00  # Orange — très bonne affaire
    elif decote >= 15:
        return 0xFFD700  # Or — bonne affaire
    else:
        return 0x00CC00  # Vert — affaire correcte


def _build_embed(deal: dict[str, Any]) -> dict[str, Any]:
    """
    Construit un embed Discord riche pour une bonne affaire.

    Args:
        deal: Dictionnaire de la bonne affaire (voir analyzer.py).

    Returns:
        Dictionnaire de l'embed Discord.
    """
    decote = deal.get("decote", 0)
    color = _decote_color(decote)

    # Type de bien
    real_estate_type = deal.get("real_estate_type", "Bien")

    # Localisation
    location_parts = [deal.get("city", ""), deal.get("zipcode", "")]
    location_str = " ".join(p for p in location_parts if p)

    # Champs de l'embed
    fields = [
        {
            "name": "💶 Prix",
            "value": f"**{deal['price']:,.0f} €**".replace(",", " "),
            "inline": True,
        },
        {
            "name": "📐 Surface",
            "value": f"{deal['surface']} m²",
            "inline": True,
        },
        {
            "name": "📊 Prix/m²",
            "value": f"**{deal['prix_m2']:,.0f} €/m²**".replace(",", " "),
            "inline": True,
        },
        {
            "name": "📉 Décote",
            "value": f"**-{decote}%** vs réf ({deal['prix_m2_ref']:,.0f} €/m²)".replace(",", " "),
            "inline": True,
        },
        {
            "name": "💰 Économie estimée",
            "value": f"{deal.get('economie_totale', 0):,.0f} €".replace(",", " "),
            "inline": True,
        },
    ]

    if deal.get("nb_rooms"):
        fields.append({
            "name": "🏠 Pièces",
            "value": str(deal["nb_rooms"]),
            "inline": True,
        })

    if location_str:
        fields.append({
            "name": "📍 Localisation",
            "value": location_str,
            "inline": True,
        })

    fields.append({
        "name": "🏷️ Zone",
        "value": deal.get("zone_name", ""),
        "inline": True,
    })

    # Source de l'annonce
    source = deal.get("source", "leboncoin")
    source_label = "SeLoger Sniper" if source == "seloger" else "LeBonCoin Sniper"

    # Construction de l'embed
    embed = {
        "title": f"🔥 {deal.get('title', 'Annonce')}",
        "url": deal.get("url", ""),
        "description": f"**{real_estate_type}** à **-{decote}%** du prix de référence !",
        "color": color,
        "fields": fields,
        "footer": {
            "text": f"{source_label} • ID: {deal.get('id', '')}",
        },
    }

    # Thumbnail si disponible
    if deal.get("thumbnail"):
        embed["thumbnail"] = {"url": deal["thumbnail"]}

    # Timestamp
    if deal.get("first_publication_date"):
        embed["timestamp"] = deal["first_publication_date"]

    return embed


def send_deal_notification(deal: dict[str, Any], webhook_url: str | None = None) -> bool:
    """
    Envoie une notification Discord pour une bonne affaire.

    Le webhook utilisé est déterminé dans cet ordre de priorité :
      1. webhook_url passé en paramètre (ex: webhook spécifique à la règle)
      2. config.DISCORD_WEBHOOK_URL (canal par défaut)

    Args:
        deal:        Dictionnaire de la bonne affaire.
        webhook_url: URL du webhook Discord à utiliser (optionnel).
                     Si None, utilise config.DISCORD_WEBHOOK_URL.

    Returns:
        True si envoyé avec succès, False sinon.
    """
    # Sélection du webhook : règle > défaut
    target_webhook = webhook_url or config.DISCORD_WEBHOOK_URL

    if not target_webhook or "VOTRE_WEBHOOK" in target_webhook:
        logger.warning("⚠️ Webhook Discord non configuré ! Notification ignorée.")
        logger.info(f"  → Affaire : {deal.get('title')} — {deal.get('price')}€ — {deal.get('url')}")
        return False

    embed = _build_embed(deal)

    source = deal.get("source", "leboncoin")
    username = "🏠 SeLoger Sniper" if source == "seloger" else "🏠 LeBonCoin Sniper"
    payload = {
        "username": username,
        "embeds": [embed],
    }

    try:
        response = requests.post(
            target_webhook,
            json=payload,
            timeout=10,
        )

        if response.status_code == 204:
            logger.info(f"  ✅ Notification envoyée : {deal.get('title')}")
            return True

        elif response.status_code == 429:
            # Rate limited par Discord
            retry_after = response.json().get("retry_after", 5)
            logger.warning(f"  ⚠️ Rate limit Discord, attente de {retry_after}s...")
            time.sleep(retry_after)
            # Retry une fois
            response = requests.post(
                target_webhook,
                json=payload,
                timeout=10,
            )
            if response.status_code == 204:
                logger.info(f"  ✅ Notification envoyée (retry) : {deal.get('title')}")
                return True

        logger.error(f"  ❌ Erreur Discord {response.status_code}: {response.text[:200]}")
        return False

    except Exception as e:
        logger.error(f"  ❌ Erreur envoi Discord: {e}")
        return False


def send_summary_notification(zone_name: str, total_scanned: int, deals_found: int) -> bool:
    """
    Envoie un résumé de scan (optionnel, utile pour le debug).

    Args:
        zone_name: Nom de la zone scannée.
        total_scanned: Nombre total d'annonces scannées.
        deals_found: Nombre de bonnes affaires trouvées.

    Returns:
        True si envoyé avec succès.
    """
    if not config.DISCORD_WEBHOOK_URL or "VOTRE_WEBHOOK" in config.DISCORD_WEBHOOK_URL:
        return False

    # Ne pas spammer — n'envoie le résumé que s'il y a des deals
    if deals_found == 0:
        return True

    embed = {
        "title": f"📊 Résumé scan — {zone_name}",
        "description": (
            f"**{total_scanned}** annonces scannées\n"
            f"**{deals_found}** bonne(s) affaire(s) détectée(s)"
        ),
        "color": 0x5865F2,  # Bleu Discord
        "footer": {"text": "LeBonCoin Sniper"},
    }

    try:
        response = requests.post(
            config.DISCORD_WEBHOOK_URL,
            json={"username": "🏠 LeBonCoin Sniper", "embeds": [embed]},
            timeout=10,
        )
        return response.status_code == 204
    except Exception:
        return False
