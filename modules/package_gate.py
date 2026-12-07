"""Show only the functions included in the subscriber's package.

A view using this mixin has ``app``, ``api_client``, ``cards`` (service →
dict with ``frame`` and ``title``) and ``package_note`` (a label). The check
is one read-only request, made when the view opens and on "Odśwież wszystkie".
If the list cannot be read, every card stays visible (previous behaviour) and
the note says so.
"""
from core import assigned as package
from core.tasks import WorkerThread
from core.theme import TEXT_SECONDARY, ACCENT_ORANGE


class PackageGate:
    assigned = None
    package_error = None

    def check_package(self, then=None, refresh=False):
        username, password = self.app.get_auth_data()
        target = self.app.get_target_user()
        if not all((username, password, target)):
            return False
        self.package_note.configure(text='Sprawdzanie usług w pakiecie abonenta…', text_color=TEXT_SECONDARY)

        def fetch():
            try:
                result = (self.api_client.get_assigned_services(username, password, target, refresh=refresh), None)
            except Exception as exc:
                result = (None, str(exc).splitlines()[0] if str(exc) else type(exc).__name__)
            self.app.after(0, self._package_checked, *result, then)
        WorkerThread(target=fetch, daemon=True).start()
        return True

    def _package_checked(self, assigned, error, then=None):
        self.assigned, self.package_error = assigned, error
        missing = []
        for key, card in self.cards.items():
            if package.has(assigned, key):
                card['frame'].grid()
            else:
                card['frame'].grid_remove()
                missing.append(card['title'])
        if error:
            text = (f'Nie udało się odczytać usług w pakiecie abonenta ({error}). '
                    'Pokazano wszystkie funkcje; nieprzypisane zwrócą błąd odczytu.')
            colour = ACCENT_ORANGE
        elif len(missing) == len(self.cards):
            text, colour = 'Żadna z funkcji tego ekranu nie jest dostępna w pakiecie abonenta.', ACCENT_ORANGE
        elif missing:
            text, colour = 'Niedostępne w pakiecie abonenta: ' + ', '.join(missing) + '.', TEXT_SECONDARY
        else:
            text, colour = 'Wszystkie funkcje tego ekranu są dostępne w pakiecie abonenta.', TEXT_SECONDARY
        self.package_note.configure(text=text, text_color=colour)
        if then:
            then()

    def available_services(self):
        return [key for key in self.cards if package.has(self.assigned, key)]
