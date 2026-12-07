# Konfiguracja aplikacji
import os

# Zaktualizowany adres endpointu XSI Actions wg dokumentacji VPBX
API_BASE_URL = os.getenv("VPBX_API_URL", "https://xsi.vpbx.plus.pl/com.broadsoft.xsi-actions/v2.0")

# Ustawienia GUI
APP_TITLE = "VPBX Manager"
APP_GEOMETRY = "1200x780"
