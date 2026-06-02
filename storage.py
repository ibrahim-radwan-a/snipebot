"""
Module de stockage SQLite pour l'anti-doublons.

Garde en mémoire les annonces déjà notifiées pour éviter
d'envoyer plusieurs notifications pour la même annonce.
"""

import logging
import sqlite3
from datetime import datetime, timedelta
from typing import Optional

import config

logger = logging.getLogger(__name__)


class ListingStorage:
    """Gestionnaire de stockage des annonces vues."""

    def __init__(self, db_path: Optional[str] = None):
        """
        Initialise la connexion à la base SQLite.

        Args:
            db_path: Chemin vers le fichier de base de données.
                     Utilise config.DATABASE_PATH par défaut.
        """
        self.db_path = db_path or config.DATABASE_PATH
        self._init_db()

    def _init_db(self):
        """Crée la table si elle n'existe pas."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS seen_listings (
                        listing_id TEXT PRIMARY KEY,
                        zone_name TEXT,
                        title TEXT,
                        price REAL,
                        prix_m2 REAL,
                        decote REAL,
                        url TEXT,
                        first_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
                        notified_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_seen_at
                    ON seen_listings(first_seen_at)
                """)
                conn.commit()
            logger.debug("Base de données initialisée")
        except Exception as e:
            logger.error(f"Erreur initialisation DB: {e}")
            raise

    def is_seen(self, listing_id: str) -> bool:
        """
        Vérifie si une annonce a déjà été vue.

        Args:
            listing_id: Identifiant unique de l'annonce.

        Returns:
            True si l'annonce a déjà été notifiée.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    "SELECT 1 FROM seen_listings WHERE listing_id = ?",
                    (listing_id,),
                )
                return cursor.fetchone() is not None
        except Exception as e:
            logger.error(f"Erreur vérification DB: {e}")
            return False

    def mark_seen(self, deal: dict) -> bool:
        """
        Marque une annonce comme vue dans la base.

        Args:
            deal: Dictionnaire de la bonne affaire.

        Returns:
            True si l'insertion a réussi.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO seen_listings
                    (listing_id, zone_name, title, price, prix_m2, decote, url)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        deal.get("id", ""),
                        deal.get("zone_name", ""),
                        deal.get("title", ""),
                        deal.get("price", 0),
                        deal.get("prix_m2", 0),
                        deal.get("decote", 0),
                        deal.get("url", ""),
                    ),
                )
                conn.commit()
            return True
        except Exception as e:
            logger.error(f"Erreur insertion DB: {e}")
            return False

    def filter_new(self, listings: list[dict]) -> list[dict]:
        """
        Filtre une liste d'annonces pour ne garder que les nouvelles.

        Args:
            listings: Liste d'annonces.

        Returns:
            Liste contenant uniquement les annonces non encore vues.
        """
        new_listings = []
        for listing in listings:
            listing_id = listing.get("id", "")
            if listing_id and not self.is_seen(listing_id):
                new_listings.append(listing)

        if listings:
            logger.info(
                f"  📋 {len(new_listings)} nouvelle(s) annonce(s) "
                f"sur {len(listings)} (reste déjà vu)"
            )

        return new_listings

    def cleanup(self, days: int = 30):
        """
        Supprime les annonces vues il y a plus de N jours.

        Args:
            days: Nombre de jours de rétention (défaut 30).
        """
        try:
            cutoff = (datetime.now() - timedelta(days=days)).isoformat()
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    "DELETE FROM seen_listings WHERE first_seen_at < ?",
                    (cutoff,),
                )
                deleted = cursor.rowcount
                conn.commit()

            if deleted > 0:
                logger.info(f"🧹 Nettoyage : {deleted} annonce(s) anciennes supprimées")

        except Exception as e:
            logger.error(f"Erreur nettoyage DB: {e}")

    def get_stats(self) -> dict:
        """
        Retourne des statistiques sur les annonces stockées.

        Returns:
            Dictionnaire avec le nombre total et par zone.
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute("SELECT COUNT(*) FROM seen_listings")
                total = cursor.fetchone()[0]

                cursor = conn.execute(
                    "SELECT zone_name, COUNT(*) FROM seen_listings GROUP BY zone_name"
                )
                by_zone = {row[0]: row[1] for row in cursor.fetchall()}

            return {"total": total, "by_zone": by_zone}

        except Exception as e:
            logger.error(f"Erreur stats DB: {e}")
            return {"total": 0, "by_zone": {}}
