"""
Module de scraping SeLoger.

Utilise curl_cffi qui imite le fingerprint TLS de Chrome 120 pour
contourner la protection Datadome de SeLoger (sans CAPTCHA ni proxy).

Les pages de résultats sont du HTML server-side rendered (~1 Mo).
Les annonces sont extraites depuis :
  - L'attribut alt des images principales  →  prix, surface, ville, CP
  - Les covering links (data-testid)        →  URL + ID de l'annonce

IDs préfixés "sl_" pour éviter les collisions avec LeBonCoin dans la DB.
"""

import logging
import random
import re
import time
from typing import Any

try:
    from curl_cffi import requests as curl_req
    HAS_CURL_CFFI = True
except ImportError:
    HAS_CURL_CFFI = False
    import requests as curl_req  # fallback (moins fiable)

import config

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# MAPPINGS
# ---------------------------------------------------------------------------

# Département → slug URL SeLoger (format: {nom}-{code})
DEPT_SLUG: dict[str, str] = {
    "75": "paris-75",
    "77": "seine-et-marne-77",
    "78": "yvelines-78",
    "91": "essonne-91",
    "92": "hauts-de-seine-92",
    "93": "seine-saint-denis-93",
    "94": "val-de-marne-94",
    "95": "val-d-oise-95",
}

# Code postal Paris → slug URL SeLoger (arrondissement précis)
ZIPCODE_SLUG: dict[str, str] = {
    "75001": "paris-1er-75001",
    "75002": "paris-2eme-75002",
    "75003": "paris-3eme-75003",
    "75004": "paris-4eme-75004",
    "75005": "paris-5eme-75005",
    "75006": "paris-6eme-75006",
    "75007": "paris-7eme-75007",
    "75008": "paris-8eme-75008",
    "75009": "paris-9eme-75009",
    "75010": "paris-10eme-75010",
    "75011": "paris-11eme-75011",
    "75012": "paris-12eme-75012",
    "75013": "paris-13eme-75013",
    "75014": "paris-14eme-75014",
    "75015": "paris-15eme-75015",
    "75016": "paris-16eme-75016",
    "75017": "paris-17eme-75017",
    "75018": "paris-18eme-75018",
    "75019": "paris-19eme-75019",
    "75020": "paris-20eme-75020",
}

# Code LeBonCoin → slug type de bien SeLoger
TYPE_SLUG: dict[int, str] = {
    1: "maison",
    2: "appartement",
    6: "immeuble",
}

# ---------------------------------------------------------------------------
# SESSION
# ---------------------------------------------------------------------------

_session = None


def _get_session():
    """
    Crée (ou réutilise) une session curl_cffi avec fingerprint TLS Chrome 120.
    Visite la homepage SeLoger une fois pour récupérer les cookies.
    """
    global _session
    if _session is not None:
        return _session

    if not HAS_CURL_CFFI:
        logger.warning("⚠️ curl_cffi non installé. Faites: pip install curl_cffi")

    if HAS_CURL_CFFI:
        logger.info("  🛡️ Session curl_cffi (TLS Chrome120) créée pour SeLoger")
        _session = curl_req.Session(impersonate="chrome120")
    else:
        _session = curl_req.Session()

    _session.headers.update({
        "Accept-Language": "fr-FR,fr;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "DNT": "1",
        "Referer": "https://www.google.fr/",
    })

    try:
        logger.info("  🌐 Initialisation session SeLoger...")
        r = _session.get("https://www.seloger.com/", timeout=20)
        logger.info(f"  ✅ Session SeLoger initialisée (status: {r.status_code})")
        _session.headers.update({"Referer": "https://www.seloger.com/"})
        time.sleep(random.uniform(2, 4))
    except Exception as e:
        logger.warning(f"  ⚠️ Impossible d'initialiser la session SeLoger: {e}")

    return _session


# ---------------------------------------------------------------------------
# CONSTRUCTION DES URLs
# ---------------------------------------------------------------------------


def _build_search_urls(zone: dict[str, Any]) -> list[tuple[str, int]]:
    """
    Construit les URLs de recherche SeLoger depuis la config de zone.

    - Si la zone a des city_zipcodes avec un mapping connu → URL par arrondissement
    - Sinon → URL par département

    Format : https://www.seloger.com/recherche/achat/{type}/{location_slug}/ad02fr1

    Retourne une liste de (url, type_id).
    """
    types = zone.get("types", [2])
    dept_id = zone.get("location", {}).get("department_id", "75")
    city_zipcodes = zone.get("location", {}).get("city_zipcodes") or []

    # Choisir les slugs de localisation
    if city_zipcodes:
        location_slugs = [
            ZIPCODE_SLUG[czp["zipcode"]]
            for czp in city_zipcodes
            if czp.get("zipcode") in ZIPCODE_SLUG
        ]
        if not location_slugs:
            location_slugs = [DEPT_SLUG.get(dept_id, "france")]
    else:
        location_slugs = [DEPT_SLUG.get(dept_id, "france")]

    urls = []
    for type_id in types:
        type_slug = TYPE_SLUG.get(type_id, "appartement")
        for location_slug in location_slugs:
            url = (
                f"https://www.seloger.com/recherche/achat/{type_slug}"
                f"/{location_slug}/ad02fr1"
            )
            urls.append((url, type_id))

    return urls


# ---------------------------------------------------------------------------
# PARSING HTML
# ---------------------------------------------------------------------------

# Regex pour les covering links (URL + ID de l'annonce)
_RE_COVERING = re.compile(
    r'href="(https?://(?:www\.seloger|www\.selogerneuf)\.com/annonces/[^"]+)"'
    r'[^>]*data-testid="card-mfe-covering-link-testid"'
    r'|data-testid="card-mfe-covering-link-testid"[^>]*href="([^"]+)"',
    re.DOTALL,
)

# Regex pour l'alt text + src des images d'annonces principales
_RE_IMG = re.compile(
    r'alt="((?:Appartement|Maison|Immeuble)[^"]+?(?:à vendre|a vendre)[^"]+?m²[^"]*)"'
    r'[^>]*src="(https://mms\.seloger\.com/[^"?]+)',
    re.IGNORECASE | re.DOTALL,
)


def _parse_alt_text(alt: str) -> dict[str, Any] | None:
    """
    Extrait les données d'une annonce depuis l'attribut alt de l'image.

    Format SeLoger :
      "Appartement à vendre 990 000 € 2 pièces 1 chambre 46,6 m²
       étage 1/6 Saint Thomas d'Aquin Paris 7ème arrondissement 75007"
    """
    alt = alt.strip()

    # Type de bien
    type_match = re.match(r"^(Appartement|Maison|Immeuble)", alt, re.IGNORECASE)
    if not type_match:
        return None
    real_estate_type = type_match.group(1).capitalize()

    # Prix — accepte les espaces insécables (\u00a0, \u202f) entre chiffres
    price_match = re.search(r"([\d][\d\s\u00a0\u202f]*[\d])\s*[€$]", alt)
    if not price_match:
        return None
    price_str = re.sub(r"[\s\u00a0\u202f]", "", price_match.group(1))
    try:
        price = float(price_str)
    except ValueError:
        return None
    if price <= 0:
        return None

    # Surface — "46,6 m²" ou "150 m²"
    surface_match = re.search(r"([\d]+[,.][\d]+|[\d]+)\s*m²", alt)
    if not surface_match:
        return None
    try:
        surface = float(surface_match.group(1).replace(",", "."))
    except ValueError:
        return None
    if surface <= 0:
        return None

    # Nombre de pièces
    rooms_match = re.search(r"(\d+)\s*pi[èe]ce", alt)
    nb_rooms = int(rooms_match.group(1)) if rooms_match else None

    # Code postal (5 chiffres à la fin de l'alt)
    zip_match = re.search(r"(\d{5})\s*$", alt.rstrip())
    zipcode = zip_match.group(1) if zip_match else ""
    department = zipcode[:2] if zipcode else ""

    # Ville — ce qui se trouve après "m²" et avant le code postal
    city = ""
    if zipcode:
        before_zip = alt[: alt.rfind(zipcode)].strip()
        m2_pos = before_zip.rfind("m²")
        if m2_pos >= 0:
            city_raw = before_zip[m2_pos + 2 :].strip()
            # Supprimer "étage X/Y" et artefacts en début
            city_raw = re.sub(r"^[éeE]tage\s+\d+/\d+\s*", "", city_raw, flags=re.IGNORECASE)
            city_raw = re.sub(r"^[^\wÀ-ÿ]+", "", city_raw)
            city_raw = re.sub(r"\s+", " ", city_raw).strip()
            city = city_raw

    prix_m2 = round(price / surface, 2)
    title = f"{real_estate_type} {surface}m² — {city or zipcode}"

    return {
        "title": title,
        "price": price,
        "surface": surface,
        "prix_m2": prix_m2,
        "nb_rooms": nb_rooms,
        "real_estate_type": real_estate_type,
        "city": city,
        "zipcode": zipcode,
        "department": department,
        "first_publication_date": "",
        "index_date": "",
        "source": "seloger",
    }


def _is_excluded(title: str, real_estate_type: str | None) -> bool:
    """Filtre mots-clés et types de biens exclus (config.py)."""
    title_lower = title.lower()
    for kw in getattr(config, "EXCLUDED_KEYWORDS", []):
        if kw.lower() in title_lower:
            logger.debug(f"  🚫 [SeLoger] Annonce ignorée (mot-clé '{kw}'): {title}")
            return True
    if real_estate_type and real_estate_type in getattr(config, "EXCLUDED_REAL_ESTATE_TYPES", []):
        logger.debug(f"  🚫 [SeLoger] Annonce ignorée (type '{real_estate_type}'): {title}")
        return True
    return False


def _parse_html(html: str, zone: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Parse une page de résultats SeLoger et retourne les annonces normalisées.

    Appariement par index :
      - covering_links[i]  →  URL + ID de l'annonce i
      - img_matches[i]     →  alt text + thumbnail de l'annonce i
    """
    # 1. Covering links (URL des annonces)
    raw_links = _RE_COVERING.findall(html)
    covering_urls = [g1 or g2 for g1, g2 in raw_links if g1 or g2]

    # Fallback : chercher tous les hrefs seloger/selogerneuf
    if not covering_urls:
        covering_urls = re.findall(
            r'href="(https?://(?:www\.seloger|www\.selogerneuf)\.com/annonces/[^"]+)"',
            html,
        )

    # 2. Annonces via alt text des images
    img_matches = _RE_IMG.findall(html)

    logger.debug(f"  SeLoger HTML: {len(covering_urls)} liens | {len(img_matches)} images")

    # Filtres de la zone
    min_surface = zone.get("min_surface") or 0
    max_surface = zone.get("max_surface")
    max_price = zone.get("max_price")
    city_zipcodes = zone.get("location", {}).get("city_zipcodes") or []
    allowed_zips = {czp["zipcode"] for czp in city_zipcodes} if city_zipcodes else set()

    listings = []
    seen_ids: set[str] = set()

    for i, (alt_text, img_src) in enumerate(img_matches):
        listing = _parse_alt_text(alt_text)
        if listing is None:
            continue

        # URL + ID
        url = covering_urls[i] if i < len(covering_urls) else ""

        # Exclure les programmes neufs (selogerneuf.com)
        if "selogerneuf.com" in url:
            logger.debug(f"  🚫 [SeLoger] Programme neuf ignoré: {url}")
            continue

        id_match = re.search(r"/(\d{6,})(?:\.htm|/)?$", url)
        listing_id = f"sl_{id_match.group(1)}" if id_match else f"sl_pos{i}"

        if listing_id in seen_ids:
            continue
        seen_ids.add(listing_id)

        listing["id"] = listing_id
        listing["url"] = url
        listing["thumbnail"] = img_src  # déjà sans paramètres

        # --- Filtres locaux ---
        if min_surface and listing["surface"] < min_surface:
            continue
        if max_surface and listing["surface"] > max_surface:
            continue
        if max_price and listing["price"] > max_price:
            continue
        # Filtre géographique — SeLoger renvoie parfois des annonces hors zone
        if listing["zipcode"]:
            dept_id = zone.get("location", {}).get("department_id", "")
            if allowed_zips and listing["zipcode"] not in allowed_zips:
                logger.debug(f"  🚫 [SeLoger] Hors zone ({listing['zipcode']}): {listing['title']}")
                continue
            elif not allowed_zips and dept_id and listing["department"] != dept_id:
                logger.debug(f"  🚫 [SeLoger] Hors département ({listing['department']}): {listing['title']}")
                continue
        if _is_excluded(listing["title"], listing["real_estate_type"]):
            continue

        listings.append(listing)

    return listings


# ---------------------------------------------------------------------------
# POINT D'ENTRÉE PUBLIC
# ---------------------------------------------------------------------------


def search_listings(zone: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Recherche les annonces immobilières pour une zone donnée via SeLoger.

    Même interface que scraper.search_listings() — compatible avec
    analyzer.py, notifier.py et storage.py sans modification.

    Args:
        zone: Configuration de la zone (même format que pour LeBonCoin).

    Returns:
        Liste d'annonces normalisées avec IDs préfixés "sl_".
    """
    zone_name = zone.get("name", "Zone inconnue")
    logger.info(f"🔍 [SeLoger] Scan de la zone : {zone_name}")

    if not HAS_CURL_CFFI:
        logger.error("  ❌ [SeLoger] curl_cffi requis: pip install curl_cffi")
        return []

    search_urls = _build_search_urls(zone)
    session = _get_session()
    all_listings: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for url, type_id in search_urls:
        type_name = TYPE_SLUG.get(type_id, str(type_id))
        logger.info(f"  → [SeLoger] {type_name} : {url}")

        for attempt in range(1, config.MAX_RETRIES + 1):
            try:
                delay = random.uniform(config.REQUEST_DELAY_MIN, config.REQUEST_DELAY_MAX)
                time.sleep(delay)

                response = session.get(url, timeout=30)

                if response.status_code == 200:
                    listings = _parse_html(response.text, zone)
                    logger.info(
                        f"  → {len(listings)} annonces SeLoger [{type_name}] "
                        f"pour {zone_name}"
                    )
                    for listing in listings:
                        if listing["id"] not in seen_ids:
                            seen_ids.add(listing["id"])
                            all_listings.append(listing)
                    break  # Succès, passer au type suivant

                elif response.status_code in (403, 429):
                    logger.warning(
                        f"  ⚠️ [SeLoger] HTTP {response.status_code} pour {zone_name}, "
                        f"tentative {attempt}/{config.MAX_RETRIES}"
                    )
                    if attempt < config.MAX_RETRIES:
                        global _session
                        _session = None  # Reset de la session
                        wait = (2 ** attempt) * 3 + random.uniform(0, 2)
                        logger.info(f"  ⏳ [SeLoger] Nouvelle session dans {wait:.0f}s...")
                        time.sleep(wait)
                        session = _get_session()

                elif response.status_code == 410:
                    logger.warning(
                        f"  ⚠️ [SeLoger] URL invalide (410) pour {zone_name} — "
                        f"vérifiez le slug département dans DEPT_SLUG"
                    )
                    break

                else:
                    logger.error(
                        f"  ❌ [SeLoger] HTTP {response.status_code} pour {zone_name}"
                    )
                    break

            except Exception as e:
                logger.error(
                    f"  ❌ [SeLoger] Erreur pour {zone_name} (tentative {attempt}): {e}"
                )
                if attempt < config.MAX_RETRIES:
                    time.sleep(2 ** attempt)

    logger.info(
        f"  → {len(all_listings)} annonces SeLoger exploitables au total "
        f"pour {zone_name}"
    )
    return all_listings
