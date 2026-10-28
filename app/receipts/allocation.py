"""
Berechnung der Kostenanteile aus zugeordneten Belegpositionen.

- Artikel (kind='item') werden zu gleichen Teilen auf die zugeordneten Personen
  verteilt (Rest-Cent an die kleinste User-ID, wie bei der gleichmäßigen Aufteilung).
- Zusatzkosten (Trinkgeld, Gebühren, zusätzliche Steuern, Rabatte):
  * mit zugeordneten Personen: gleichmäßig auf diese verteilt
  * ohne Zuordnung: proportional zum Artikelanteil jeder Person verteilt
    (Largest-Remainder-Verfahren)
- Die Summe aller Anteile entspricht immer exakt dem Gesamtbetrag.
"""
from dataclasses import dataclass


class AllocationError(ValueError):
    pass


@dataclass(frozen=True)
class Line:
    description: str
    total_cents: int
    kind: str
    user_ids: tuple


def _split_evenly(amount, user_ids):
    ids = sorted(set(user_ids))
    sign = -1 if amount < 0 else 1
    base, rest = divmod(abs(amount), len(ids))
    return {uid: sign * (base + (rest if i == 0 else 0)) for i, uid in enumerate(ids)}


def _split_proportionally(amount, weights):
    weight_sum = sum(weights.values())
    sign = -1 if amount < 0 else 1
    total = abs(amount)
    result, remainders = {}, []
    for uid, weight in weights.items():
        quotient, remainder = divmod(total * weight, weight_sum)
        result[uid] = quotient
        remainders.append((-remainder, uid))
    for _, uid in sorted(remainders)[:total - sum(result.values())]:
        result[uid] += 1
    return {uid: sign * value for uid, value in result.items()}


def _add(target, shares):
    for uid, value in shares.items():
        target[uid] = target.get(uid, 0) + value


def compute_shares(lines):
    """Gibt (Gesamtbetrag, {user_id: Anteil in Cent}) zurück oder wirft AllocationError."""
    items = [line for line in lines if line.kind == 'item']
    extras = [line for line in lines if line.kind != 'item']
    if not items:
        raise AllocationError('Der Beleg muss mindestens einen Artikel enthalten.')

    shares = {}
    for line in items:
        if not line.user_ids:
            raise AllocationError(f'Die Position „{line.description}“ ist niemandem zugeordnet.')
        _add(shares, _split_evenly(line.total_cents, line.user_ids))

    item_shares = dict(shares)
    unassigned_extra = 0
    for line in extras:
        if line.user_ids:
            _add(shares, _split_evenly(line.total_cents, line.user_ids))
        else:
            unassigned_extra += line.total_cents

    if unassigned_extra:
        weights = {uid: value for uid, value in item_shares.items() if value > 0}
        if not weights:
            raise AllocationError('Zusatzkosten können nicht anteilig verteilt werden, da keine Artikelanteile vorhanden sind.')
        _add(shares, _split_proportionally(unassigned_extra, weights))

    total = sum(line.total_cents for line in lines)
    if total <= 0:
        raise AllocationError('Der Gesamtbetrag des Belegs muss größer als 0 sein.')
    if any(value < 0 for value in shares.values()):
        raise AllocationError('Nach Rabatten ergibt sich für mindestens eine Person ein negativer Anteil.')

    shares = {uid: value for uid, value in shares.items() if value != 0}
    assert sum(shares.values()) == total
    return total, shares
