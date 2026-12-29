"""Állandók."""
from datetime import timedelta

DOMAIN = "egeszsegpenztar_hu"
CONF_FUND = "fund"
CONF_TOTP = "totp_secret"
CONF_SHOW_NAMES = "show_names"
INTERVAL = timedelta(hours=6)
RETRY_INTERVAL = timedelta(hours=1)
MAX_UNCLEAR = 3  # ennyi kétes belépés után jelszót kérünk
STORE_VERSION = 1
SEEDS = f"{DOMAIN}_seeds"  # a beállításkor lekért egyenleg, hogy ne kelljen azonnal új kód
