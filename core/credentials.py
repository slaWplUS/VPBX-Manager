"""Secrets in the operating system's wallet (via the ``keyring`` library).

Windows: Credential Manager. Linux: Secret Service (GNOME Keyring / KWallet).
macOS: Keychain. Nothing is ever written to a file from here; when no wallet
is available the caller is told, so it can ask the user instead of silently
storing a secret in plain text.
"""

SERVICE = 'VPBX Manager'
API_PASSWORD = 'api-password'
ELEVENLABS_KEY = 'elevenlabs-api-key'


class StoreError(Exception):
    """The system wallet is missing, locked or refused the operation."""


def _keyring():
    """The keyring module when a real wallet backend is usable, else None."""
    try:
        import keyring
        from keyring.backends import fail, null
        backend = keyring.get_keyring()
    except Exception:
        return None
    if isinstance(backend, (fail.Keyring, null.Keyring)):
        return None
    return keyring


def available():
    return _keyring() is not None


def status():
    """Short Polish description for the settings window."""
    if available():
        return True, 'Hasło jest przechowywane w portfelu systemowym, nie w pliku.'
    return False, 'Portfel systemowy jest niedostępny — hasło nie zostanie zapamiętane.'


def read(name):
    """Stored secret, or '' when absent or when the wallet cannot be read."""
    keyring = _keyring()
    if keyring is None:
        return ''
    try:
        return keyring.get_password(SERVICE, name) or ''
    except Exception:
        return ''


def write(name, value):
    """Store ``value``; an empty value removes the entry. Raises StoreError."""
    keyring = _keyring()
    if keyring is None:
        raise StoreError('Portfel systemowy jest niedostępny.')
    try:
        if value:
            keyring.set_password(SERVICE, name, value)
        elif keyring.get_password(SERVICE, name) is not None:
            keyring.delete_password(SERVICE, name)
    except Exception as exc:
        raise StoreError(f'Portfel systemowy odrzucił operację: {exc}') from exc
