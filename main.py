#!/usr/bin/env python3
"""
LeBonCoin Sniper — Bot de détection de bonnes affaires immobilières.

Règles actives (configurées dans config.py) :
  - 🏠 Appartements Paris + 92  → alerte à -10% du prix bas du marché
  - 🏢 Immeubles Île-de-France  → alerte à -20% du prix bas + 250m² min

Anti-doublons : chaque annonce notifiée est enregistrée en base.
Elle ne sera JAMAIS renvoyée sur Discord une deuxième fois.

Usage:
    python main.py              # Mode continu (scan toutes les 30 min)
    python main.py --once       # Un seul scan puis arrêt
    python main.py --show-prices  # Afficher les prix de référence
"""

import argparse
import logging
import signal
import sys
import time
from datetime import datetime

import config
from analyzer import analyze_zone_listings
from notifier import send_deal_notification
from prix_reference import (
    build_zone_configs_from_regles,
    get_all_reference_prices,
    print_reference_prices,
)
from scraper import search_listings as lbc_search_listings
import seloger_scraper
from storage import ListingStorage

# =============================================================================
# LOGGING
# =============================================================================


def setup_logging():
    """Configure le système de logging (console + fichier)."""
    log_level = getattr(logging, config.LOG_LEVEL.upper(), logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    console_handler.setLevel(log_level)

    file_handler = logging.FileHandler(config.LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.DEBUG)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)


logger = logging.getLogger(__name__)

# =============================================================================
# ARRÊT PROPRE (Ctrl+C)
# =============================================================================

_running = True


def _signal_handler(signum, frame):
    global _running
    logger.info("\n🛑 Arrêt demandé...")
    _running = False


signal.signal(signal.SIGINT, _signal_handler)
signal.signal(signal.SIGTERM, _signal_handler)

# =============================================================================
# SCAN PRINCIPAL
# =============================================================================


def run_scan(zone_configs: list[dict], storage: ListingStorage) -> dict:
    """
    Exécute un scan complet de toutes les zones configurées.

    Anti-doublons garanti :
      - Toutes les annonces vues sont enregistrées en base SQLite
      - storage.filter_new() élimine les annonces déjà traitées
      - Une annonce notifiée ne sera JAMAIS renvoyée sur Discord

    Args:
        zone_configs: Zones générées depuis les REGLES de config.py
        storage: Gestionnaire SQLite anti-doublons

    Returns:
        Dictionnaire de statistiques du scan
    """
    stats = {
        "total_scanned": 0,
        "total_new": 0,
        "total_deals": 0,
        "total_notified": 0,
        "zones_scanned": 0,
        "deals_by_regle": {},
    }

    logger.info(f"\n{'='*65}")
    logger.info(f"🔍 SCAN — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"   {len(zone_configs)} zone(s) | {len(config.REGLES)} règle(s) active(s)")

    # Afficher les règles actives
    for r in config.REGLES:
        logger.info(
            f"   • {r['name']} → "
            f"-{int(r['seuil_decote']*100)}% "
            f"{'| min ' + str(r['min_surface']) + 'm²' if r.get('min_surface') else ''}"
        )
    logger.info(f"{'='*65}\n")

    for zone in zone_configs:
        if not _running:
            break

        zone_name = zone.get("name", "?")
        regle_id = zone.get("regle_id", "?")
        seuil_pct = int(zone.get("seuil_decote", 0) * 100)
        logger.info(
            f"\n--- {zone_name} "
            f"(réf: {zone.get('prix_m2_ref', '?')}€/m² | alerte: -{seuil_pct}%) ---"
        )

        # 1. Récupérer les annonces LeBonCoin + SeLoger
        listings = lbc_search_listings(zone)
        listings += seloger_scraper.search_listings(zone)
        stats["total_scanned"] += len(listings)
        stats["zones_scanned"] += 1

        if not listings:
            continue

        # 2. ANTI-DOUBLONS — garder seulement les annonces jamais vues
        new_listings = storage.filter_new(listings)
        stats["total_new"] += len(new_listings)

        # Marquer TOUTES les annonces comme vues (même les non-deals)
        # → elles ne seront plus jamais traitées ni renvoyées
        for listing in new_listings:
            storage.mark_seen(listing)

        if not new_listings:
            logger.info("  ✅ Aucune nouvelle annonce (toutes déjà vues)")
            continue

        # 3. Analyser — détecter les bonnes affaires
        deals = analyze_zone_listings(new_listings, zone)
        stats["total_deals"] += len(deals)

        if regle_id not in stats["deals_by_regle"]:
            stats["deals_by_regle"][regle_id] = 0
        stats["deals_by_regle"][regle_id] += len(deals)

        # 4. Notifier sur Discord
        # Utilise le webhook spécifique à la règle si configuré, sinon le webhook par défaut
        rule_webhook = zone.get("discord_webhook") or None
        for deal in deals:
            if not _running:
                break

            success = send_deal_notification(deal, webhook_url=rule_webhook)
            if success:
                stats["total_notified"] += 1

            time.sleep(1)  # Respect du rate-limit Discord

    # Résumé du scan
    logger.info(f"\n{'='*65}")
    logger.info(f"📊 RÉSUMÉ")
    logger.info(f"   Zones scannées  : {stats['zones_scanned']}")
    logger.info(f"   Annonces vues   : {stats['total_scanned']}")
    logger.info(f"   Nouvelles       : {stats['total_new']}")
    logger.info(f"   Bonnes affaires : {stats['total_deals']}")
    logger.info(f"   Notifiées Discord: {stats['total_notified']}")
    if stats["deals_by_regle"]:
        for rid, count in stats["deals_by_regle"].items():
            if count > 0:
                logger.info(f"   • {rid}: {count} deal(s)")
    logger.info(f"{'='*65}\n")

    return stats


# =============================================================================
# AFFICHAGE DES RÈGLES
# =============================================================================


def show_config_summary():
    """Affiche un résumé des règles actives."""
    print("\n" + "=" * 65)
    print("  📋 RÈGLES ACTIVES")
    print("=" * 65)
    for regle in config.REGLES:
        type_labels = {1: "Maison", 2: "Appartement", 6: "Immeuble"}
        types_str = " + ".join(type_labels.get(t, str(t)) for t in regle.get("types", []))
        depts = ", ".join(regle.get("departments", []))
        print(f"\n  {regle['name']}")
        print(f"    Type     : {types_str}")
        print(f"    Dépts    : {depts}")
        print(f"    Seuil    : -{int(regle['seuil_decote']*100)}% sous le prix bas du marché")
        if regle.get("min_surface"):
            print(f"    Surface  : minimum {regle['min_surface']} m²")
        if regle.get("max_price"):
            print(f"    Prix max : {regle['max_price']:,} €".replace(",", " "))
    print("\n" + "=" * 65 + "\n")


# =============================================================================
# POINT D'ENTRÉE
# =============================================================================


def main():
    """Point d'entrée principal du bot."""
    parser = argparse.ArgumentParser(
        description="LeBonCoin Sniper — Détection de bonnes affaires immobilières"
    )
    parser.add_argument("--once", action="store_true", help="Un seul scan puis arrêt")
    parser.add_argument("--show-prices", action="store_true", help="Afficher les prix et quitter")
    args = parser.parse_args()

    setup_logging()

    logger.info("🏠 LeBonCoin Sniper — Démarrage")
    logger.info(f"   Intervalle : {config.SCAN_INTERVAL}s ({config.SCAN_INTERVAL // 60} min)")
    logger.info(f"   Règles actives : {len(config.REGLES)}")

    # 1. Afficher le résumé des règles
    show_config_summary()

    # 2. Charger les prix de référence (instantané — données hardcodées)
    logger.info("📊 Chargement des prix de référence...")
    all_prices = get_all_reference_prices()

    if args.show_prices:
        print_reference_prices(all_prices.get("appartements", {}))
        return

    # 3. Construire les zones à partir des REGLES
    zone_configs = build_zone_configs_from_regles(all_prices, config.REGLES)

    if not zone_configs:
        logger.error("❌ Aucune zone configurée. Vérifiez config.py → REGLES.")
        sys.exit(1)

    # 4. Initialiser la base SQLite (anti-doublons)
    storage = ListingStorage()
    storage.cleanup(days=60)  # Nettoyage des annonces > 60 jours
    db_stats = storage.get_stats()
    logger.info(f"💾 Base anti-doublons : {db_stats['total']} annonces déjà enregistrées")

    # 5. Vérification du webhook Discord
    if "VOTRE_WEBHOOK" in config.DISCORD_WEBHOOK_URL:
        logger.warning(
            "⚠️ Webhook Discord non configuré !\n"
            "   Éditez DISCORD_WEBHOOK_URL dans config.py"
        )

    # 6. Lancer les scans
    if args.once:
        logger.info("▶️  Mode scan unique (--once)")
        run_scan(zone_configs, storage)
    else:
        logger.info(f"▶️  Mode continu — Scan toutes les {config.SCAN_INTERVAL // 60} min")
        logger.info("   Appuyez sur Ctrl+C pour arrêter\n")

        scan_count = 0
        while _running:
            scan_count += 1
            logger.info(f"🔄 Scan #{scan_count}")
            run_scan(zone_configs, storage)

            if not _running:
                break

            logger.info(f"💤 Prochain scan dans {config.SCAN_INTERVAL // 60} minutes...")
            wait_start = time.time()
            while _running and (time.time() - wait_start) < config.SCAN_INTERVAL:
                time.sleep(1)

    # Fin
    final_stats = storage.get_stats()
    logger.info(f"👋 Arrêt. {final_stats['total']} annonces en base (anti-doublons).")


if __name__ == "__main__":
    main()
