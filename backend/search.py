"""Deterministic quarter search: the fastest placement, proven where the limit allows.

The check callback receives (course, term, courses in earlier quarters,
all courses this quarter). It is shared between construction and validation.

The goal, in order: the earliest quarter the student can apply (the first
regular quarter after the last priority course, via `apply_after`), then the
earliest finish, then the earliest last priority course, then an even load.

The greedy construction runs first, so there is always an answer. Then a
branch-and-bound search proves no faster placement exists, or stops at the
limit and says so. The balanced style keeps its own search: small instances
enumerate every subset, including a deliberately empty term, and large ones
reopen a few greedy choices.

The branch-and-bound relies on one property of the check: adding courses to
earlier quarters, or to the same quarter, never makes a course unready.
Prerequisites, unit minimums and writing order all behave this way. So a
quarter is only ever filled as full as it can go (anything that fits and is
ready moves earlier without delaying anything else), and these lower bounds
are safe:

* a course can only go in a quarter where it would be ready with every other
  course already taken (offering seasons, cutoffs);
* a course that is never ready without another one in an earlier quarter must
  come strictly after it;
* the units left must fit the room left.

`caps` gives single quarters a higher limit than `cap`: {quarter: units}.

`room_for(course, others this quarter)` is a second kind of room, like at most two classes from one
subject. It only limits what the search adds. Like units, a full quarter stays the best quarter.
"""
from itertools import combinations
from math import ceil


def schedule(terms, loads, cap, ready, *, fixed=None, frozen=(), breaks=(), priority=(),
             rank=None, limit=2000, balance_until=None, apply_after=None, room_for=None, caps=None):
    terms = tuple(terms)
    frozen, breaks, priority = set(frozen), set(breaks), set(priority)
    fixed = {t: tuple((fixed or {}).get(t, ())) for t in terms}
    pinned = {c for q in fixed.values() for c in q}
    movable = frozenset(loads) - pinned
    last_pin = max((i for i, t in enumerate(terms) if fixed[t]), default=-1)
    rank = rank or (lambda c, t: (c not in priority, c))
    apply_after = apply_after or (lambda last: last)
    room_for = room_for or (lambda c, chosen: True)
    caps = {t: max(cap, (caps or {}).get(t, 0)) for t in terms}
    visited, limited, best, best_key = 0, False, None, None
    budget = max(1, limit)
    blocked = ""

    def result(status, detail):
        return best, dict(status=status, visited=visited, limit=budget, detail=detail)

    for t, courses in fixed.items():
        if courses and t in breaks:
            return result("infeasible", f"Release the lock in {t} or remove that break.")
        if sum(loads[c] for c in courses) > caps[t]:
            return result("infeasible", f"Locks in {t} exceed {caps[t]} units. Unlock a course or raise the load.")
    if any(n > max(caps.values()) for n in loads.values()):
        return result("infeasible", "A required registration exceeds the quarter limit. Raise the load.")
    capacity = sum(caps[t] for t in terms if t not in breaks and t not in frozen)
    capacity += sum(sum(loads[c] for c in q) for t, q in fixed.items() if t in frozen)
    if sum(loads.values()) > capacity:
        return result("infeasible", "The required units exceed the available quarters. Add summer, release a lock or raise the load.")

    def record(rows):
        nonlocal best, best_key
        finish = max((i for i, q in enumerate(rows) if q), default=-1)
        prep = max((i for i, q in enumerate(rows) if priority.intersection(q)), default=-1)
        spread = sum(sum(loads[c] for c in q) ** 2 for q in rows)
        if balance_until is None:
            key = (apply_after(prep), finish, prep, spread)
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
                bound = caps[t]
                if balance_until is not None and i < balance_until:
                    future = [q for q in terms[i:balance_until+1] if q not in breaks and q not in frozen]
                    units = sum(loads[c] for c in pending) + sum(loads[c] for q in future for c in fixed[q])
                    bound = min(caps[t], max(5, 4 * ceil(units / max(1, 4 * len(future)))))
                order = sorted(pending, key=lambda c: rank(c, t))
                avoid = None
                while order:
                    eligible = (c for c in order if loads[c] + used <= bound and room_for(c, chosen)
                                and ready(c, t, earlier, chosen))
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

    def improve():
        """Branch and bound from the greedy incumbent. See the module notes."""
        n = len(terms)
        everything = set(movable) | pinned
        open_terms = [i for i, t in enumerate(terms) if t not in frozen and t not in breaks]
        room = [caps[t] - sum(loads[c] for c in fixed[t]) if t not in frozen and t not in breaks else 0 for t in terms]
        pinned_at = {c: i for i, t in enumerate(terms) for c in fixed[t]}
        # Quarters where each course could ever be ready, and what must come strictly first.
        # Earlier and this quarter never overlap: the most generous state for a
        # course is every other course earlier and only itself this quarter.
        possible = {c: [i for i in open_terms if ready(c, terms[i], everything - {c}, {c})] for c in movable}
        stuck = sorted(c for c, q in possible.items() if not q)
        if stuck:
            return result("infeasible", "No quarter in the plan works for " + ", ".join(stuck) +
                          ". Check prerequisites, offering seasons and unit minimums.")
        after = {c: {d for d in everything - {c}
                     if not any(ready(c, terms[i], everything - {c, d}, {c, d}) for i in possible[c])}
                 for c in movable}
        order, marks = [], {}

        def visit(c):
            if marks.get(c) == 2:
                return True
            if marks.get(c) == 1:
                return False
            marks[c] = 1
            if not all(visit(d) for d in sorted(after[c] & movable)):
                return False
            marks[c] = 2
            order.append(c)
            return True

        if not all(visit(c) for c in sorted(movable)):
            return result("infeasible", "Some of these courses each need the other first. Check the prerequisites.")
        ancestors = {}
        for c in order:
            ancestors[c] = set().union(*({d} | ancestors[d] for d in after[c] & movable))
        prio = frozenset(priority & movable)
        prio_pinned = [i for c, i in pinned_at.items() if c in priority]

        def fits(i, units):
            """The first quarter by which `units` fit in the room from quarter i on (n if never)."""
            if units <= 0:
                return -1
            for j in open_terms:
                if j >= i:
                    units -= room[j]
                    if units <= 0:
                        return j
            return n

        def bound(i, pending):
            """Lower bounds on (last priority quarter, finish) for any completion from quarter i."""
            start = {}
            for c in order:
                if c in pending:
                    floor = i
                    for d in after[c]:
                        if d in pending:
                            floor = max(floor, start[d] + 1)
                        elif pinned_at.get(d, -1) >= i:
                            floor = max(floor, pinned_at[d] + 1)
                    start[c] = next((j for j in possible[c] if j >= floor), n)
            finish = max([fits(i, sum(loads[c] for c in pending)), *start.values(),
                          *(j for j in pinned_at.values() if j >= i)], default=-1)
            first = pending & prio
            needed = first.union(*(ancestors[c] & pending for c in first))
            prep = max([fits(i, sum(loads[c] for c in needed)), *(start[c] for c in first),
                        *(j for j in prio_pinned if j >= i)], default=-1)
            return prep, finish

        def key3(prep, finish):
            return (apply_after(prep), finish, prep)

        floor = key3(*bound(0, movable))
        if floor[1] >= n:
            return result("infeasible", blocked or "The required courses do not fit in the selected quarters.")
        if best is not None and best_key[:3] == floor:
            return result("optimal", "Fastest possible: no placement of these courses applies or finishes sooner.")
        explored = {}

        def choices(i, t, pending, earlier):
            base = list(fixed[t])
            cands = sorted((c for c in pending if loads[c] <= room[i] and i in possible[c]
                            and ready(c, t, earlier, set(base) | pending)), key=lambda c: rank(c, t))
            picked = []

            def walk(k, left):
                if k == len(cands):
                    chosen = base + picked
                    if not all(ready(c, t, earlier, chosen) for c in chosen):
                        return
                    # Full quarters only: a course that still fits and is ready goes now.
                    if not any(loads[d] <= left and d not in picked and room_for(d, chosen) and ready(d, t, earlier, chosen + [d])
                               for d in cands):
                        yield tuple(picked)
                    return
                c = cands[k]
                if loads[c] <= left and room_for(c, base + picked):
                    picked.append(c)
                    yield from walk(k + 1, left - loads[c])
                    picked.pop()
                yield from walk(k + 1, left)

            return walk(0, room[i])

        def dive(i, pending, earlier, rows, prep, finish):
            """True once the incumbent provably can't be beaten, or the limit is hit."""
            nonlocal visited, limited
            if not pending:
                rows = list(rows)
                for t in terms[i:]:
                    if any(not ready(c, t, earlier, list(fixed[t])) for c in fixed[t]):
                        return False
                    rows.append(list(fixed[t]))
                    earlier = earlier | set(fixed[t])
                record(rows)
                return best_key[:3] == floor
            seen = explored.get((i, pending))
            if seen and seen[0] <= prep and seen[1] <= finish:
                return False
            low_prep, low_finish = bound(i, pending)
            if low_finish >= n or (best_key is not None and
                                   key3(max(prep, low_prep), max(finish, low_finish)) >= best_key[:3]):
                return False
            t = terms[i]
            for subset in ([()] if t in frozen or t in breaks else choices(i, t, pending, earlier)):
                if visited >= budget:
                    limited = True
                    return True
                visited += 1
                chosen = list(fixed[t]) + list(subset)
                if not subset and any(not ready(c, t, earlier, chosen) for c in chosen):
                    continue
                if dive(i + 1, pending - set(subset), earlier | set(chosen), rows + [chosen],
                        i if priority.intersection(chosen) else prep, i if chosen else finish):
                    return True
            explored[(i, pending)] = (prep, finish)
            return False

        dive(0, frozenset(movable), frozenset(), [], -1, -1)
        if limited:
            return result("best_found" if best is not None else "insufficient_information",
                          "Search limit reached. A faster schedule may exist." if best is not None else
                          "Search limit reached before a complete route was found. Increase the search limit.")
        if best is None:
            return result("infeasible", blocked or "No feasible schedule for this course set within the selected terms.")
        return result("optimal", "Fastest possible: no placement of these courses applies or finishes sooner.")

    greedy()
    if balance_until is None:
        return improve()
    if len(movable) > 7:
        # The balanced style trades speed for an even load, so it keeps the
        # quick construction. Report this bound even when the caller
        # supplied a larger absolute budget.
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
                if sum(loads[c] for c in chosen) > caps[t] or any(not room_for(c, chosen) for c in subset) or any(not ready(c, t, earlier, chosen) for c in chosen):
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


CROWDED = 2  # More minor-only classes than this in one quarter only happens when there's no other way.


def _uneven(courses, kinds):
    """How far one quarter is from "a major class, a minor class and a GE". 0 is best."""
    count = {k: sum(kinds.get(c) == k for c in courses) for k in ("major", "minor", "ge")}
    cost = 1000 * max(0, count["minor"] - CROWDED)
    if courses and not count["major"]:
        cost += 80
    if count["minor"]:
        cost += 100 * ((not count["major"]) + (not count["ge"])) + 10 * (count["minor"] - 1)
    return cost


def mix(terms, rows, loads, cap, ready, kinds, *, fixed=None, closed=(), priority=(), allowed=None, tries=400, room_for=None,
        caps=None):
    """Trade classes between quarters so minor classes sit next to major classes and GEs.

    It starts from a finished schedule and only makes trades that keep every class ready, stay
    under `cap` (or the quarter's own limit in `caps`), leave `fixed` classes and `closed` quarters alone, use no later quarter than the
    schedule already does, and don't end the `priority` classes later. So mixing never costs time.

    kinds: {class: "major", "minor" or "ge"}. allowed(class, term): False to keep a class out of a quarter.
    """
    plan = [list(rows.get(t, ())) for t in terms]
    room_for = room_for or (lambda c, chosen: True)
    pinned = {c for q in (fixed or {}).values() for c in q}
    most = [max(cap, (caps or {}).get(t, 0)) for t in terms]
    used = [i for i, q in enumerate(plan) if q and terms[i] not in closed]
    if not used:
        return {t: list(q) for t, q in zip(terms, plan)}
    last_first = max((i for i, q in enumerate(plan) if set(priority).intersection(q)), default=-1)
    # An upper-division class doesn't move ahead of the first quarter that has one now.
    high = next((i for i, q in enumerate(plan) if any(c.split()[-1].startswith("1") for c in q)), 0)

    def may(c, i):
        return not (c in priority and i > last_first or c.split()[-1].startswith("1") and i < high
                    or allowed and not allowed(c, terms[i]))

    def works(trial, low, top):
        """Is every class from quarter `low` to `top` still ready? Quarters outside don't change."""
        earlier = {c for q in trial[:low] for c in q}
        for i in range(low, top + 1):
            if not all(ready(c, terms[i], earlier, trial[i]) for c in trial[i]):
                return False
            earlier.update(trial[i])
        return True

    def trades():
        """Every trade that helps, best first: two classes change places, or one moves where there's room."""
        found = []
        units = [sum(loads[c] for c in q) for q in plan]
        cost = [_uneven(q, kinds) for q in plan]
        for n, i in enumerate(used):
            for j in used[n + 1:]:
                here, there = [[c for c in plan[k] if c not in pinned] for k in (i, j)]
                for a in [None, *here]:
                    for b in [None, *there]:
                        if a is b or kinds.get(a) == kinds.get(b) and a and b or a and not may(a, j) or b and not may(b, i):
                            continue
                        shift = (loads[b] if b else 0) - (loads[a] if a else 0)
                        if units[i] + shift > most[i] or units[j] - shift > most[j]:
                            continue
                        # A class moves on its own only if both quarters stay full-time, or were lighter already.
                        if not (a and b) and min(units[i] + shift, units[j] - shift) < min(12, units[i], units[j]):
                            continue
                        new_i = [c for c in plan[i] if c != a] + [b] * bool(b)
                        new_j = [c for c in plan[j] if c != b] + [a] * bool(a)
                        if a and not room_for(a, new_j) or b and not room_for(b, new_i):
                            continue
                        gain = cost[i] + cost[j] - _uneven(new_i, kinds) - _uneven(new_j, kinds)
                        if gain > 0:
                            found.append((-gain, abs(shift), j - i, i, j, a or "", b or "", new_i, new_j))
        return sorted(found, key=lambda x: x[:7])

    for _ in range(tries):
        for *_, i, j, _a, _b, new_i, new_j in trades():
            trial = list(plan)
            trial[i], trial[j] = new_i, new_j
            if works(trial, i, j):
                plan = trial
                break
        else:
            break
    return {t: list(q) for t, q in zip(terms, plan)}


def ease(terms, rows, loads, caps, ready, *, last, fixed=None, closed=(), priority=(), first_by=None, allowed=None,
         room_for=None, full=12, tries=400):
    """Take the extra units back out of a schedule that went over the student's units to end by quarter `last`.

    It moves one class, or trades two, as long as that lowers the units over `caps` ({quarter: the units the student
    wants}). Every class stays ready, `fixed` classes and `closed` quarters stay as they are, nothing goes after
    `last`, and the `priority` classes don't end after `first_by`. Units over are squared, so two quarters with a
    little extra beat one heavy quarter. A quarter under `full` units costs a little too.
    """
    plan = [list(rows.get(t, ())) for t in terms]
    room_for = room_for or (lambda c, chosen: True)
    pinned = {c for q in (fixed or {}).values() for c in q}
    open_terms = [i for i, t in enumerate(terms[:last + 1]) if t not in closed]
    prep = max((i for i, q in enumerate(plan) if set(priority).intersection(q)), default=-1)
    first_by = max(prep, -1 if first_by is None else first_by)
    # An upper-division class doesn't move ahead of the first quarter that has one now.
    high = next((i for i, q in enumerate(plan) if any(c.split()[-1].startswith("1") for c in q)), 0)

    def may(c, i):
        return not (c in priority and i > first_by or c.split()[-1].startswith("1") and i < high
                    or allowed and not allowed(c, terms[i]))

    def cost(i, units):
        return 100 * max(0, units - caps[terms[i]]) ** 2 + (max(0, full - units) ** 2 if units else 0)

    def works(trial, low, top):
        earlier = {c for q in trial[:low] for c in q}
        for i in range(low, top + 1):
            if not all(ready(c, terms[i], earlier, trial[i]) for c in trial[i]):
                return False
            earlier.update(trial[i])
        return True

    def changes():
        """Every move or trade that lowers the cost, the biggest drop first."""
        units, found = [sum(loads[c] for c in q) for q in plan], []
        for n, i in enumerate(open_terms):
            for j in open_terms[n + 1:]:
                was = cost(i, units[i]) + cost(j, units[j])
                here, there = [[c for c in plan[k] if c not in pinned] for k in (i, j)]
                for a in [None, *here]:
                    for b in [None, *there]:
                        shift = (loads[b] if b else 0) - (loads[a] if a else 0)
                        if not shift:
                            continue
                        gain = was - cost(i, units[i] + shift) - cost(j, units[j] - shift)
                        if gain > 0 and (not a or may(a, j)) and (not b or may(b, i)):
                            found.append((-gain, bool(a and b), j - i, i, j, a or "", b or ""))
        return sorted(found)

    for _ in range(tries):
        for *_rest, i, j, a, b in changes():
            trial = list(plan)
            trial[i], trial[j] = [c for c in plan[i] if c != a] + [b] * bool(b), [c for c in plan[j] if c != b] + [a] * bool(a)
            if (not a or room_for(a, trial[j])) and (not b or room_for(b, trial[i])) and works(trial, i, j):
                plan = trial
                break
        else:
            break
    return {t: list(q) for t, q in zip(terms, plan)}
