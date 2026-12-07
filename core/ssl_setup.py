"""
Certyfikaty systemowe (Windows/macOS/Linux) dla wszystkich połączeń HTTPS.

Używa biblioteki `truststore`, dzięki czemu działają też certyfikaty
wstrzykiwane przez firmowe firewalle i antywirusy.

Dlaczego nie pip-system-certs: ten pakiet przy starcie interpretera (plik .pth)
podmienia ssl.SSLContext na kopię truststore wbudowaną w pip. Biblioteki
używające samodzielnego `truststore` (np. huggingface_hub -> httpcore2, przez
które Wilga pobiera model) zapamiętują wtedy już podmienioną klasę jako
„oryginalną” i każde połączenie kończy się RecursionError. Dodatkowo plik .pth
nie działa w zbudowanym .exe. Dlatego cofamy tamtą podmianę i wstrzykujemy
jedną, wspólną kopię `truststore`.

Wywołaj `install()` jak najwcześniej, przed importem bibliotek sieciowych.
"""
import sys

_installed = False


def install() -> None:
    global _installed
    if _installed:
        return
    _installed = True

    # 1. Cofnij ewentualną podmianę wykonaną przez pip-system-certs.
    try:
        from pip._vendor import truststore as _pip_truststore
        _pip_truststore.extract_from_ssl()
    except Exception:
        pass

    # 2. Samodzielny truststore musi zostać zaimportowany dopiero teraz,
    #    gdy ssl.SSLContext jest znowu oryginalną klasą.
    if "truststore" in sys.modules:
        # Zaimportowany wcześniej mógł zapamiętać podmienioną klasę.
        del sys.modules["truststore"]
        for name in [m for m in sys.modules if m.startswith("truststore.")]:
            del sys.modules[name]
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception as exc:  # brak pakietu / nieobsługiwany system
        print("ssl_setup: certyfikaty systemowe niedostępne:", exc)
