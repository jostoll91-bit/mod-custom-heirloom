"""Splits the budget of a whole set into few stats per item.

Item budgets are not linear: an item with budget B may have any stats with (sum of (value * cost)^e)^(1/e) = B.
Spreading the same budget over more stats therefore yields more points in total.
"""

from math import log

PRIMARY = ("strength", "agility", "intellect")
MIN_SLOTS_PER_STAT = 2


def norm(points, exponent):
    return sum(value ** exponent for value in points) ** (1 / exponent)


def fixed_stats(weights):
    """Stamina and the main primary stat are on every item."""
    main = max((name for name in PRIMARY if name in weights), key=weights.get)
    return ["stamina", main]


def solve(budgets, stats_of_slot, weights, exponent, rounds=200):
    """Points per slot and stat: every slot hits its budget, the totals of the set follow the weights."""
    active = sorted({name for names in stats_of_slot.values() for name in names})
    total_weight = sum(weights[name] for name in active)
    scale = {name: weights[name] for name in active}
    points = {}
    for _ in range(rounds):
        totals = dict.fromkeys(active, 0.0)
        for slot, names in stats_of_slot.items():
            factor = budgets[slot] / norm([scale[name] for name in names], exponent)
            points[slot] = {name: scale[name] * factor for name in names}
            for name, value in points[slot].items():
                totals[name] += value
        total = sum(totals.values())
        error = {name: weights[name] / total_weight / (totals[name] / total) for name in active}
        if max(abs(value - 1) for value in error.values()) < 1e-4:
            break
        for name in active:
            scale[name] *= error[name]
    return points, scale


def _counts(weights, names, places, slots):
    """Number of slots per stat, proportional to its weight."""
    counts = {name: min(MIN_SLOTS_PER_STAT, slots) for name in names}
    while sum(counts.values()) < places and any(count < slots for count in counts.values()):
        name = max((n for n in names if counts[n] < slots), key=lambda n: (weights[n] / counts[n], n))
        counts[name] += 1
    return counts


def assign_secondaries(slots, weights, min_levels, max_stats, exponent):
    """Slot -> secondary stats, the same for all tiers. Depends only on sets.yaml, not on the database."""
    fixed = fixed_stats(weights)
    names = [name for name in weights if name not in fixed]
    per_slot = min(max_stats - len(fixed), len(names))
    if per_slot < 1:
        return {slot: [] for slot in slots}
    if len(names) * MIN_SLOTS_PER_STAT > per_slot * len(slots):
        raise SystemExit("Zu viele Sekundärwerte für max_stats_per_item")
    counts = _counts(weights, names, per_slot * len(slots), len(slots))
    budgets = {slot: definition["slot_factor"] for slot, definition in slots.items()}

    chosen = {slot: set() for slot in slots}
    for name in sorted(names, key=lambda n: (-counts[n], n)):
        for _ in range(counts[name]):
            slot = max((s for s in slots if name not in chosen[s]),
                       key=lambda s: (per_slot - len(chosen[s]), budgets[s]))
            chosen[slot].add(name)

    first_unlock = min(min_levels.get(name, 1) for name in names)
    early = {name for name in names if min_levels.get(name, 1) == first_unlock}

    def cost(candidate):
        # Equal scales mean that a stat is about equally large wherever it appears
        _, scale = solve(budgets, {slot: fixed + sorted(candidate[slot]) for slot in slots}, weights, exponent, 60)
        logs = [log(scale[name]) for name in names]
        mean = sum(logs) / len(logs)
        return sum((value - mean) ** 2 for value in logs) + sum(not candidate[slot] & early for slot in slots)

    best = cost(chosen)
    improved = True
    while improved:
        improved = False
        for a in slots:
            for b in slots:
                for x in sorted(chosen[a] - chosen[b]):
                    for y in sorted(chosen[b] - chosen[a]):
                        if a >= b or x not in chosen[a] or y not in chosen[b] or x in chosen[b] or y in chosen[a]:
                            continue
                        candidate = {**chosen, a: chosen[a] - {x} | {y}, b: chosen[b] - {y} | {x}}
                        value = cost(candidate)
                        if value < best - 1e-9:
                            chosen, best, improved = candidate, value, True
    return {slot: [name for name in names if name in chosen[slot]] for slot in slots}


def build_stats(tiers, budgets, secondaries, weights, costs, min_levels, exponent):
    """(slot, tier) -> {stat: value}. No value is ever lower than on the tier before."""
    fixed = fixed_stats(weights)
    result = {}
    previous = {slot: {} for slot in secondaries}
    for tier in tiers:
        names = {slot: fixed + [name for name in extra if tier >= min_levels.get(name, 1)]
                 for slot, extra in secondaries.items()}
        points, _ = solve({slot: budgets[slot, tier] for slot in names}, names, weights, exponent)
        for slot in names:
            values = {name: max(1, round(points[slot][name] / costs.get(name, costs["default"])),
                                previous[slot].get(name, 0)) for name in names[slot]}
            result[slot, tier] = previous[slot] = values
    return result
