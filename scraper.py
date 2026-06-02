"""
Module de scraping LeBonCoin.

Utilise cloudscraper + une session persistante pour contourner
la protection anti-bot de LeBonCoin.
"""

import logging
import random
import time
from typing import Any

try:
    import cloudscraper
    HAS_CLOUDSCRAPER = True
except ImportError:
    HAS_CLOUDSCRAPER = False
    import requests

import config

logger = logging.getLogger(__name__)

API_URL = "https://api.leboncoin.fr/finder/search"

# Session globale réutilisée entre les requêtes (cookies partagés)
_session = None


def _get_session():
    """
    Crée (ou réutilise) une session cloudscraper avec cookies LeBonCoin.
    La 1ère fois, visite leboncoin.fr pour récupérer les cookies de session.
    """
    global _session
    if _session is not None:
        return _session

    if HAS_CLOUDSCRAPER:
        logger.info("  🛡️ Session cloudscraper créée pour LeBonCoin")
        _session = cloudscraper.create_scraper(
            browser={"browser": "chrome", "platform": "windows", "desktop": True},
            delay=5,
        )
    else:
        logger.warning("⚠️ cloudscraper non installé ! Faites: pip install cloudscraper")
        import requests
        _session = requests.Session()

    # Headers complets Chrome / Windows
    _session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
        "Accept-Language": "fr-FR,fr;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Origin": "https://www.leboncoin.fr",
        "Referer": "https://www.leboncoin.fr/recherche?category=9",
        "Sec-Ch-Ua": '"Not A(Brand";v="99", "Google Chrome";v="121"',
        "Sec-Ch-Ua-Mobile": "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
        "Sec-Fetch-Site": "same-site",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
    })

    # Visite de la page d'accueil pour récupérer les cookies
    try:
        logger.info("  🌐 Initialisation session LeBonCoin (récupération cookies)...")
        resp = _session.get("https://www.leboncoin.fr/recherche?category=9", timeout=20)
        if resp.status_code == 200:
            logger.info(f"  ✅ Session LeBonCoin initialisée (cookies: {len(_session.cookies)} reçus)")
        time.sleep(random.uniform(2, 4))
    except Exception as e:
        logger.warning(f"  ⚠️ Impossible d'initialiser la session: {e}")

    return _session


def _build_search_payload(zone: dict[str, Any]) -> dict[str, Any]:
    """Construit le payload JSON pour l'API de recherche LeBonCoin."""
    filters = {
        "category": {"id": "9"},
        "enums": {
            "real_estate_type": [str(t) for t in zone.get("types", [1, 2])],
            "ad_type": ["offer"],
        },
        "ranges": {},
        "location": {},
    }

    location = zone.get("location", {})
    if "city_zipcodes" in location:
        filters["location"]["city_zipcodes"] = location["city_zipcodes"]
    if "department_id" in location:
        filters["location"]["department_id"] = location["department_id"]

    # Filtre surface min/max directement dans l'API (réduit le nombre de résultats)
    square_range = {}
    if zone.get("min_surface"):
        square_range["min"] = zone["min_surface"]
    if zone.get("max_surface"):
        square_range["max"] = zone["max_surface"]
    if square_range:
        filters["ranges"]["square"] = square_range

    if zone.get("max_price"):
        filters["ranges"]["price"] = {"max": zone["max_price"]}

    return {
        "limit": min(zone.get("max_listings", config.MAX_LISTINGS_PER_ZONE), 100),
        "limit_alu": 0,
        "filters": filters,
        "sort_by": "time",
        "sort_order": "desc",
    }


def _is_excluded(title: str, real_estate_type: str | None) -> bool:
    """
    Vérifie si une annonce doit être exclue en fonction :
      - des mots-clés interdits dans le titre (config.EXCLUDED_KEYWORDS)
      - du type de bien interdit (config.EXCLUDED_REAL_ESTATE_TYPES)

    Args:
        title: Titre de l'annonce (tel que retourné par l'API LeBonCoin).
        real_estate_type: Type de bien (ex: "Appartement", "Maison", "Immeuble").

    Returns:
        True si l'annonce doit être ignorée, False sinon.
    """
    title_lower = title.lower()

    # Filtre mots-clés
    excluded_keywords = getattr(config, "EXCLUDED_KEYWORDS", [])
    for kw in excluded_keywords:
        if kw.lower() in title_lower:
            logger.debug(f"  🚫 Annonce ignorée (mot-clé '{kw}'): {title}")
            return True

    # Filtre type de bien
    excluded_types = getattr(config, "EXCLUDED_REAL_ESTATE_TYPES", [])
    if real_estate_type and real_estate_type in excluded_types:
        logger.debug(f"  🚫 Annonce ignorée (type '{real_estate_type}'): {title}")
        return True

    return False


def _parse_listing(ad: dict[str, Any]) -> dict[str, Any] | None:
    """Parse une annonce brute de l'API en un dictionnaire exploitable."""
    try:
        listing_id = str(ad.get("list_id", ""))
        title = ad.get("subject", "Sans titre")
        price = ad.get("price", [None])[0] if isinstance(ad.get("price"), list) else ad.get("price")
        url = ad.get("url", f"https://www.leboncoin.fr/annonce/{listing_id}")

        surface = None
        nb_rooms = None
        real_estate_type = None

        for attr in ad.get("attributes", []):
            key = attr.get("key", "")
            value = attr.get("value", "")
            if key == "square":
                try:
                    surface = float(value)
                except (ValueError, TypeError):
                    pass
            elif key == "rooms":
                try:
                    nb_rooms = int(value)
                except (ValueError, TypeError):
                    pass
            elif key == "real_estate_type":
                real_estate_type = attr.get("value_label", value)

        if price is None or surface is None or surface <= 0:
            return None

        # Filtre mots-clés interdits et types de biens exclus
        if _is_excluded(title, real_estate_type):
            return None

        location_data = ad.get("location", {})
        city = location_data.get("city", "")
        zipcode = location_data.get("zipcode", "")
        department = location_data.get("department_name", "")

        prix_m2 = round(price / surface, 2)

        images = ad.get("images", {})
        thumb_url = ""
        if images and "urls_thumb" in images:
            urls = images["urls_thumb"]
            if urls:
                thumb_url = urls[0]

        return {
            "id": listing_id,
            "title": title,
            "price": price,
            "surface": surface,
            "prix_m2": prix_m2,
            "nb_rooms": nb_rooms,
            "real_estate_type": real_estate_type,
            "city": city,
            "zipcode": zipcode,
            "department": department,
            "url": url,
            "thumbnail": thumb_url,
            "first_publication_date": ad.get("first_publication_date", ""),
            "index_date": ad.get("index_date", ""),
        }

    except Exception as e:
        logger.warning(f"Erreur parsing annonce: {e}")
        return None


def search_listings(zone: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Recherche les annonces immobilières pour une zone donnée via l'API LeBonCoin.

    Args:
        zone: Configuration de la zone.

    Returns:
        Liste d'annonces normalisées.
    """
    zone_name = zone.get("name", "Zone inconnue")
    logger.info(f"🔍 Scan de la zone : {zone_name}")

    payload = _build_search_payload(zone)
    session = _get_session()
    listings = []

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            delay = random.uniform(config.REQUEST_DELAY_MIN, config.REQUEST_DELAY_MAX)
            time.sleep(delay)

            response = session.post(
                API_URL,
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "api_key": "ba0c2dad52b3ec",
                },
                json=payload,
                timeout=30,
            )

            if response.status_code == 200:
                data = response.json()
                ads = data.get("ads", [])
                logger.info(f"  → {len(ads)} annonces trouvées pour {zone_name}")

                location = zone.get("location", {})
                dept_id = location.get("department_id", "")
                city_zipcodes = location.get("city_zipcodes") or []
                allowed_zips = {czp["zipcode"] for czp in city_zipcodes} if city_zipcodes else set()

                for ad in ads:
                    parsed = _parse_listing(ad)
                    if not parsed:
                        continue
                    listing_zip = parsed.get("zipcode", "")
                    if listing_zip:
                        if allowed_zips and listing_zip not in allowed_zips:
                            logger.debug(f"  🚫 Hors zone ({listing_zip}): {parsed['title']}")
                            continue
                        elif not allowed_zips and dept_id and listing_zip[:2] != dept_id:
                            logger.debug(f"  🚫 Hors département ({listing_zip[:2]}): {parsed['title']}")
                            continue
                    listings.append(parsed)

                logger.info(f"  → {len(listings)} annonces exploitables (avec prix et surface)")
                return listings

            elif response.status_code == 403:
                logger.warning(
                    f"  ⚠️ Accès refusé (403) pour {zone_name}, tentative {attempt}/{config.MAX_RETRIES}"
                )
                if attempt < config.MAX_RETRIES:
                    # Réinitialiser la session et attendre plus longtemps
                    global _session
                    _session = None
                    wait = (2 ** attempt) * 3 + random.uniform(0, 2)
                    logger.info(f"  ⏳ Nouvelle session dans {wait:.0f}s...")
                    time.sleep(wait)
                    session = _get_session()

            elif response.status_code == 429:
                logger.warning(f"  ⚠️ Rate limit (429) pour {zone_name}")
                wait = (2 ** attempt) * 5 + random.uniform(0, 3)
                time.sleep(wait)

            else:
                logger.error(f"  ❌ Erreur HTTP {response.status_code} pour {zone_name}")
                logger.debug(f"  Réponse: {response.text[:300]}")
                break

        except Exception as e:
            logger.error(f"  ❌ Erreur pour {zone_name} (tentative {attempt}): {e}")
            if attempt < config.MAX_RETRIES:
                time.sleep(2 ** attempt)

    logger.warning(f"  ⚠️ Échec du scan pour {zone_name}")
    return listings
