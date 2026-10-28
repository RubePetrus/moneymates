"""
Berechnung der Kennzahlen und Diagrammdaten für eine Gruppe.

Grundregeln:
- Begleichungen (split_type='settlement') sind Geldflüsse zwischen Mitgliedern und
  keine Ausgaben. Sie werden nie zu Ausgabensummen addiert, sondern separat ausgewiesen.
- Offene Salden stammen unverändert aus calculate_balances() und beziehen sich immer
  auf den Gesamtstand der Gruppe (Filter wirken nur auf die Ausgabenauswertung).
- Alle Beträge sind ganze Zahlen in der kleinsten Einheit der Gruppenwährung.
"""
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, timedelta

from app.analytics.categories import CATEGORIES, get_category, is_valid_category
from app.analytics.formatting import format_amount, group_currency, number_format, to_major

SETTLEMENT = 'settlement'
DAILY_MAX_DAYS = 31
WEEKLY_MAX_DAYS = 182

MONTH_NAMES = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez']


@dataclass(frozen=True)
class Filters:
    start: date | None = None
    end: date | None = None
    category: str | None = None
    member_id: int | None = None

    @property
    def active(self):
        return any(v is not None for v in (self.start, self.end, self.category, self.member_id))

    def includes_date(self, day):
        return (self.start is None or day >= self.start) and (self.end is None or day <= self.end)


def parse_filters(args, member_ids):
    """
    Liest die Filter aus den Query-Parametern (from, to, category, member).
    Ungültige Werte werden ignoriert und als Hinweis zurückgegeben.
    """
    warnings = []

    def parse_day(name):
        raw = (args.get(name) or '').strip()
        if not raw:
            return None
        try:
            return date.fromisoformat(raw)
        except ValueError:
            warnings.append('Ungültiges Datum im Filter wurde ignoriert.')
            return None

    start, end = parse_day('from'), parse_day('to')
    if start and end and start > end:
        warnings.append('Das Startdatum lag nach dem Enddatum – die Daten wurden getauscht.')
        start, end = end, start

    category = (args.get('category') or '').strip() or None
    if category is not None and not is_valid_category(category):
        warnings.append('Unbekannte Kategorie im Filter wurde ignoriert.')
        category = None

    member_id = None
    raw_member = (args.get('member') or '').strip()
    if raw_member:
        try:
            member_id = int(raw_member)
        except ValueError:
            member_id = None
        if member_id not in member_ids:
            warnings.append('Unbekanntes Mitglied im Filter wurde ignoriert.')
            member_id = None

    return Filters(start, end, category, member_id), warnings


def _share_of(expense, user_id):
    return sum(p.share_cents for p in expense.participants if p.user_id == user_id)


def _involves(expense, user_id):
    return expense.paid_by == user_id or any(p.user_id == user_id for p in expense.participants)


def _week_start(day):
    return day - timedelta(days=day.weekday())


def _month_start(day):
    return day.replace(day=1)


def _next_month(day):
    return (day.replace(day=28) + timedelta(days=4)).replace(day=1)


def _timeline(expenses, value_of, filters, currency):
    """
    Summen pro Tag (bis 31 Tage Zeitraum), pro Woche (bis 26 Wochen) oder pro Monat,
    jeweils inklusive Perioden ohne Ausgaben.
    """
    if not expenses:
        return {'granularity': None, 'labels': [], 'values': [], 'cumulative': []}

    dates = [e.date for e in expenses]
    first = filters.start or min(dates)
    last = filters.end or max(dates)
    span = (last - first).days
    granularity = 'day' if span <= DAILY_MAX_DAYS else ('week' if span <= WEEKLY_MAX_DAYS else 'month')

    buckets = OrderedDict()
    if granularity == 'day':
        day = first
        while day <= last:
            buckets[day] = 0
            day += timedelta(days=1)
        key_of = lambda d: d
        label_of = lambda d: d.strftime('%d.%m.')
    elif granularity == 'week':
        week = _week_start(first)
        while week <= last:
            buckets[week] = 0
            week += timedelta(days=7)
        key_of = _week_start
        label_of = lambda d: f'KW {d.isocalendar()[1]:02d}/{d.isocalendar()[0] % 100:02d}'
    else:
        month = _month_start(first)
        while month <= last:
            buckets[month] = 0
            month = _next_month(month)
        key_of = _month_start
        label_of = lambda d: f'{MONTH_NAMES[d.month - 1]} {d.year}'

    for expense in expenses:
        key = key_of(expense.date)
        if key in buckets:
            buckets[key] += value_of(expense)

    values, cumulative, running = [], [], 0
    for amount in buckets.values():
        running += amount
        values.append(float(to_major(amount, currency)))
        cumulative.append(float(to_major(running, currency)))

    return {
        'granularity': granularity,
        'labels': [label_of(k) for k in buckets],
        'values': values,
        'cumulative': cumulative,  # nur im Tooltip, keine zweite Achse
    }


def build_group_analytics(group, filters, viewer_id, balances, suggested_payments):
    """
    Erstellt alle Kennzahlen für die Analyse-Seite.
    balances/suggested_payments sind die Ergebnisse von calculate_balances/-settlements.
    """
    currency = group_currency(group)
    members = sorted(((m.user_id, m.user.username) for m in group.members), key=lambda x: x[1].lower())
    names = dict(members)

    expenses = [e for e in group.expenses if e.split_type != SETTLEMENT]
    settlements = [e for e in group.expenses if e.split_type == SETTLEMENT]

    selected = [e for e in expenses
                if filters.includes_date(e.date)
                and (filters.category is None or (e.category or 'other') == filters.category)
                and (filters.member_id is None or _involves(e, filters.member_id))]

    # Bezugsgröße: ohne Mitgliedsfilter der Ausgabenbetrag, mit Filter der Anteil des Mitglieds
    if filters.member_id is None:
        value_of = lambda e: e.amount_cents
    else:
        value_of = lambda e: _share_of(e, filters.member_id)

    paid = {uid: 0 for uid, _ in members}
    share = {uid: 0 for uid, _ in members}
    for expense in selected:
        if expense.paid_by in paid:
            paid[expense.paid_by] += expense.amount_cents
        for p in expense.participants:
            if p.user_id in share:
                share[p.user_id] += p.share_cents

    total = sum(value_of(e) for e in selected)

    by_category = {c.key: 0 for c in CATEGORIES}
    for expense in selected:
        by_category[get_category(expense.category).key] += value_of(expense)
    # Feste Kategorienreihenfolge (nicht nach Betrag sortiert), damit Farben und
    # Nachbarschaften im Diagramm stabil bleiben
    category_rows = [
        {'key': c.key, 'label': c.label, 'icon': c.icon, 'color': c.color, 'color_dark': c.color_dark,
         'amount': by_category[c.key], 'amount_display': format_amount(by_category[c.key], currency),
         'percent': round(by_category[c.key] * 100 / total, 1) if total else 0}
        for c in CATEGORIES if by_category[c.key] > 0
    ]

    selected_settlements = [
        s for s in settlements
        if filters.includes_date(s.date) and (filters.member_id is None or _involves(s, filters.member_id))
    ]

    balance_by_name = dict(balances)
    viewer_name = names.get(viewer_id)
    max_abs_balance = max((abs(b) for _, b in balances), default=0)
    balance_rows = [
        {'name': name, 'amount': amount, 'amount_display': format_amount(amount, currency, signed=True),
         'width': round(abs(amount) * 100 / max_abs_balance) if max_abs_balance else 0,
         'is_viewer': name == viewer_name}
        for name, amount in balances
    ]

    kpis = {
        'total': total,
        'count': len(selected),
        'average': total // len(selected) if selected else 0,
        'viewer_paid': paid.get(viewer_id, 0),
        'viewer_share': share.get(viewer_id, 0),
        'viewer_balance': balance_by_name.get(viewer_name, 0),
        'open_total': sum(b for _, b in balances if b > 0),
        'settlement_count': len(selected_settlements),
        'settlement_total': sum(s.amount_cents for s in selected_settlements),
    }

    return {
        'currency': currency,
        'filters': filters,
        'members': members,
        'kpis': kpis,
        'kpis_display': {key: format_amount(value, currency, signed=(key == 'viewer_balance'))
                         for key, value in kpis.items() if key not in ('count', 'settlement_count')},
        'categories': category_rows,
        'balances': balance_rows,
        'suggested_payments': [
            {'from': debtor, 'to': creditor, 'amount_display': format_amount(amount, currency)}
            for debtor, creditor, amount in suggested_payments
        ],
        'member_rows': [
            {'name': name, 'paid': paid[uid], 'share': share[uid],
             'paid_display': format_amount(paid[uid], currency),
             'share_display': format_amount(share[uid], currency)}
            for uid, name in members
        ],
        'charts': {
            'currency': currency,
            'format': number_format(currency),
            'categories': {
                'labels': [row['label'] for row in category_rows],
                'values': [float(to_major(row['amount'], currency)) for row in category_rows],
                'colors': [row['color'] for row in category_rows],
                'colors_dark': [row['color_dark'] for row in category_rows],
            },
            'members': {
                'labels': [name for _, name in members],
                'paid': [float(to_major(paid[uid], currency)) for uid, _ in members],
                'share': [float(to_major(share[uid], currency)) for uid, _ in members],
            },
            'timeline': _timeline(selected, value_of, filters, currency),
        },
        'has_expenses': bool(expenses),
        'has_results': bool(selected),
    }


def build_personal_overview(groups, viewer_id, balances_for):
    """
    Übersicht über alle Gruppen eines Mitglieds. Beträge werden bewusst nicht über
    Gruppen hinweg addiert, da Gruppen unterschiedliche Währungen haben können.
    """
    rows = []
    for group in sorted(groups, key=lambda g: g.name.lower()):
        currency = group_currency(group)
        expenses = [e for e in group.expenses if e.split_type != SETTLEMENT]
        viewer_name = next((m.user.username for m in group.members if m.user_id == viewer_id), None)
        balance = dict(balances_for(group)).get(viewer_name, 0) if group.expenses else 0
        total = sum(e.amount_cents for e in expenses)
        paid = sum(e.amount_cents for e in expenses if e.paid_by == viewer_id)
        share = sum(_share_of(e, viewer_id) for e in expenses)
        rows.append({
            'group': group, 'currency': currency, 'count': len(expenses),
            'balance': balance,
            'total_display': format_amount(total, currency),
            'paid_display': format_amount(paid, currency),
            'share_display': format_amount(share, currency),
            'balance_display': format_amount(balance, currency, signed=True),
        })
    return rows
