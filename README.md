# LeBonCoin Sniper

Bot de détection automatique de bonnes affaires immobilières sur LeBonCoin.

Compare les prix au m² des annonces avec les données de **MeilleursAgents** et t'alerte sur **Discord** quand une annonce est **sous le prix le plus bas du marché**.

## Zones couvertes

- **Paris intra-muros** — 20 arrondissements
- **Hauts-de-Seine (92)** — 36 villes

## Comment ça marche

1. Le bot récupère les prix de référence au m² depuis MeilleursAgents (fourchette basse/moyenne/haute) pour chaque ville et arrondissement
2. Toutes les 30 minutes, il scanne les nouvelles annonces sur LeBonCoin
3. Si le prix/m² d'une annonce est **inférieur au prix le plus bas** de MeilleursAgents → notification Discord
4. Les annonces déjà vues sont stockées en base SQLite (pas de doublons)

## Installation

```bash
# Python 3.10+ requis
pip install -r requirements.txt
```

## Configuration

Éditez `config.py` :

```python
# Collez votre webhook Discord ici
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/VOTRE_ID/VOTRE_TOKEN"
```

### Créer un webhook Discord

1. Ouvrez les **Paramètres** de votre serveur Discord
2. Allez dans **Intégrations → Webhooks**
3. Cliquez **Nouveau webhook**
4. Choisissez le canal de destination
5. Copiez l'URL et collez-la dans `config.py`

## Utilisation

```bash
# Lancer le bot en mode continu (scan toutes les 30 min)
python main.py

# Un seul scan puis arrêt
python main.py --once

# Afficher les prix de référence MeilleursAgents
python main.py --show-prices

# Forcer le rafraîchissement des prix
python main.py --refresh
```

## Structure du projet

```
leboncoin-sniper/
├── config.py           # Configuration (webhook Discord, intervalles...)
├── prix_reference.py   # Scraping prix MeilleursAgents par zone
├── scraper.py          # Scraping annonces LeBonCoin
├── analyzer.py         # Comparaison prix vs référence
├── notifier.py         # Envoi des alertes Discord
├── storage.py          # Anti-doublons (SQLite)
├── main.py             # Orchestrateur principal
├── requirements.txt    # Dépendances Python
└── README.md           # Ce fichier
```

## Personnalisation

### Ajouter des zones

Éditez le dictionnaire `VILLES_92` ou `PARIS_ARRONDISSEMENTS` dans `prix_reference.py`. Vous pouvez ajouter n'importe quelle ville de France en suivant le même format.

### Modifier le seuil d'alerte

Par défaut, le bot alerte dès qu'un prix est sous le prix le plus bas de MeilleursAgents. Pour changer ce comportement, modifiez `seuil_decote` dans `prix_reference.py` → `build_zone_configs()`.

### Modifier la fréquence de scan

Changez `SCAN_INTERVAL` dans `config.py` (en secondes).

## Notes importantes

- Le bot fait des requêtes HTTP modérées avec des pauses aléatoires pour respecter les sites
- Les prix MeilleursAgents sont mis en cache 24h pour limiter les requêtes
- Utilisez ce bot de manière responsable et respectueuse des conditions d'utilisation des sites
