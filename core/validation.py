"""Validation shared by manual event creation and CSV import."""
from datetime import date, datetime
import calendar


def validate_event(event):
    try:
        start_date = date.fromisoformat(event['start_date'])
        end_date = date.fromisoformat(event['end_date'])
    except (ValueError, KeyError):
        raise ValueError('Podaj poprawne daty początku i końca w formacie RRRR-MM-DD.') from None
    if end_date < start_date:
        raise ValueError('Data końca nie może poprzedzać daty początku.')
    if not event.get('allday'):
        try:
            start = datetime.strptime(event['start_time'], '%H:%M').time()
            end = datetime.strptime(event['end_time'], '%H:%M').time()
        except (ValueError, KeyError):
            raise ValueError('Podaj poprawne godziny początku i końca, np. 08:30.') from None
        if start_date == end_date and end <= start:
            raise ValueError('Koniec musi następować po początku. Dla wydarzenia nocnego wybierz kolejny dzień.')
    pattern = event.get('recur_pattern', 'Nigdy')
    if pattern == 'Nigdy':
        return
    if pattern not in ('Dziennie', 'Tygodniowo', 'Miesięcznie', 'Rocznie'):
        raise ValueError('Nieznany rodzaj powtarzania.')
    if int(event.get('recur_interval', 1)) < 1:
        raise ValueError('Odstęp powtórzeń musi wynosić co najmniej 1.')
    if pattern == 'Tygodniowo' and not event.get('recur_days'):
        raise ValueError('Wybierz przynajmniej jeden dzień tygodnia.')
    if pattern == 'Miesięcznie' and event.get('monthly_mode', 'day') == 'day':
        if not 1 <= int(event.get('monthly_day', 1)) <= 31:
            raise ValueError('Dzień miesiąca musi być liczbą od 1 do 31.')
    if pattern == 'Rocznie' and event.get('yearly_mode', 'day') == 'day':
        months = list(calendar.month_name)
        try:
            date(2000, months.index(event.get('yearly_month', 'January')), int(event.get('yearly_day', 1)))
        except ValueError:
            raise ValueError('Wybrany dzień nie istnieje w tym miesiącu.') from None
    if event.get('recur_end_mode') == 'count' and int(event.get('recur_end_count', 1)) < 1:
        raise ValueError('Liczba wystąpień musi wynosić co najmniej 1.')
    if event.get('recur_end_mode') == 'date':
        try:
            end = date.fromisoformat(event.get('recur_end_date', ''))
        except ValueError:
            raise ValueError('Podaj poprawną datę zakończenia powtórzeń.') from None
        if end < start_date:
            raise ValueError('Powtarzanie nie może kończyć się przed początkiem wydarzenia.')
