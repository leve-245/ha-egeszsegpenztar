"""Állandók."""
from datetime import timedelta

DOMAIN = "egeszsegpenztar_hu"
CONF_FUND = "fund"
INTERVAL = timedelta(hours=6)
RETRY_INTERVAL = timedelta(hours=1)
MAX_UNCLEAR = 3  # ennyi kétes belépés után jelszót kérünk
STORE_VERSION = 1
