"""Deterministic quarter search with a bounded large-plan mode.

The check callback receives (course, term, courses in earlier quarters,
all courses this quarter). It is shared between construction and validation.
Small instances enumerate every subset, including a deliberately empty term.
Large instances always run the constructive incumbent first, then reopen
earlier choices in the order in which they occur.
"""
from itertools import combinations
from math import ceil


def schedule(terms, loads, cap, ready, *, fixed=None, frozen=(), breaks=(), priority=(),
             rank=None, limit=2000, balance_until=None):
    terms = tuple(terms)
    frozen, breaks, priority = set(frozen), set(breaks), set(priority)
    fixed = {t: tuple((fixed or {}).get(t, ())) for t in terms}
    pinned = {c for q in fixed.values() for c in q}
    movable = frozenset(loads) - pinned
    last_pin = max((i for i, t in enumerate(terms) if fixed[t]), default=-1)
    rank = rank or (lambda c, t: (c not in priority, c))
    visited, limited, best, best_key = 0, False, None, None
    budget = max(1, limit)
    blocked = ""

    def result(status, detail):
        return best, dict(status=status, visited=visited, limit=budget, detail=detail)

    for t, courses in fixed.items():
        if courses and t in breaks:
            return result("infeasible", f"Release the lock in {t} or remove that break.")
        if sum(loads[c] for c in courses) > cap:
            return result("infeasible", f"Locks in {t} exceed {cap} units. Unlock a course or raise the load.")
    if any(n > cap for n in loads.values()):
        return result("infeasible", "A required registration exceeds the quarter limit. Raise the load.")
    capacity = sum(cap for t in terms if t not in breaks and t not in frozen)
    capacity += sum(sum(loads[c] for c in q) for t, q in fixed.items() if t in frozen)
    if sum(loads.values()) > capacity:
        return result("infeasible", "The required units exceed the available quarters. Add summer, release a lock or raise the load.")

    def record(rows):
        nonlocal best, best_key
        finish = max((i for i, q in enumerate(rows) if q), default=-1)
        prep = max((i for i, q in enumerate(rows) if priority.intersection(q)), default=-1)
        spread = sum(sum(loads[c] for c in q) ** 2 for q in rows)
        if balance_until is None:
            key = (prep, finish, spread)
        else:
            key = (max(0, finish - balance_until), spread, prep, finish)
        if best_key is None or key < best_key:
            best_key = key
            best = {t: list(rows[i]) if i < len(rows) else [] for i, t in enumerate(terms)}

    # One complete constructive path is one search candidate. Reopening a
    # choice always reruns all its dependents and checks future locks.
    def greedy(skip=-1):
        nonlocal visited, blocked
        visited += 1
        rows, pending, earlier = [], set(movable), set()
        for i, t in enumerate(terms):
            chosen = list(fixed[t])
            used = sum(loads[c] for c in chosen)
            if t not in frozen and t not in breaks:
                bound = cap
                if balance_until is not None and i < balance_until:
                    future = [q for q in terms[i:balance_until+1] if q not in breaks and q not in frozen]
                    units = sum(loads[c] for c in pending) + sum(loads[c] for q in future for c in fixed[q])
                    bound = min(cap, max(5, 4 * ceil(units / max(1, 4 * len(future)))))
                order = sorted(pending, key=lambda c: rank(c, t))
                avoid = None
                while order:
                    eligible = (c for c in order if loads[c] + used <= bound and ready(c, t, earlier, chosen))
                    first = next(eligible, None)
                    if first is None:
                        break
                    if skip == i and avoid is None:
                        avoid = first
                        # Defer the highest ranked candidate until the rest of
                        # this quarter has had a chance to fill the cap.
                        order.remove(avoid)
                        order.append(avoid)
                        continue
                    chosen.append(first)
                    used += loads[first]
                    pending.remove(first)
                    order.remove(first)
            if any(not ready(c, t, earlier, chosen) for c in fixed[t]):
                c = next(c for c in fixed[t] if not ready(c, t, earlier, chosen))
                blocked = f"Check prerequisites and offering season for locked {c} in {t}. Move it or unlock it."
                return
            rows.append(chosen)
            earlier.update(chosen)
            if not pending and i >= last_pin:
                record(rows)
                return
        if pending and not blocked:
            blocked = "Still open: " + ", ".join(sorted(pending)) + "."

    greedy()
    if len(movable) > 7:
        # Additional branches have diminishing returns for long plans. Report
        # this bound even when the caller supplied a larger absolute budget.
        for i, t in enumerate(terms):
            if visited >= min(budget, 5):
                break
            if t not in frozen and t not in breaks:
                greedy(i)
        bound = min(budget, 5)
        description = f"At most {bound} construction attempt" + ("s" if bound != 1 else "") + " per strategy."
        if best is not None:
            return result("best_found", "Best route found. " + description +
                          " Earlier schedules or other course choices may exist.")
        return result("insufficient_information", (blocked + " Check grades, unlock time or raise the load. " +
                      description + " Search did not establish that every pathway is impossible.").strip())

    def explore(i, pending, earlier, rows):
        nonlocal visited, limited
        if not pending and i > last_pin:
            record(rows)
            return
        if i >= len(terms):
            return
        t = terms[i]
        order = sorted(pending, key=lambda c: rank(c, t)) if t not in frozen and t not in breaks else []
        base = fixed[t]
        for n in range(len(order), -1, -1):
            for subset in combinations(order, n):
                if visited >= budget:
                    limited = True
                    return
                visited += 1
                chosen = base + subset
                if sum(loads[c] for c in chosen) > cap or any(not ready(c, t, earlier, chosen) for c in chosen):
                    continue
                explore(i + 1, pending.difference(subset), earlier.union(chosen), rows + [chosen])
                if limited:
                    return

    explore(0, movable, frozenset(), [])
    if limited:
        return result("best_found" if best is not None else "insufficient_information",
                      "Search limit reached. Earlier schedules may exist." if best is not None else
                      "Search limit reached before a complete route was found. Increase the search limit.")
    if best is None:
        return result("infeasible", blocked or "No feasible schedule for this course set within the selected terms.")
    return result("optimal", "Every placement for these courses was checked under the stated assumptions.")
