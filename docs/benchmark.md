# Weekly solver benchmark

Run `python3 benchmark.py` from the repository root. The script uses only the standard library.

Measured locally on an Apple M5 Pro (15 CPU cores, 24 GiB RAM), macOS 26.5.2 arm64, CPython 3.14.7. The single-threaded benchmark makes one warm-up call per size, then reports the median wall time of five calls using `time.perf_counter()`. Timing covers input validation, filtering, search, scoring and retaining the best five. It excludes fixture construction, HTTP and storage. Each timed result must match its warm-up result.

| Courses | Bundles/course | Combinations | Visited | Found | Median ms | Status |
|--:|--:|--:|--:|--:|--:|:--|
| 3 | 3 | 27 | 30 | 6 | 0.040 | complete |
| 4 | 4 | 256 | 164 | 24 | 0.129 | complete |
| 5 | 5 | 3,125 | 1,030 | 120 | 0.658 | complete |
| 6 | 6 | 46,656 | 7,422 | 720 | 4.454 | complete |
| 7 | 7 | 823,543 | 50,000 | 4,157 | 30.042 | partial |
| 8 | 8 | 16,777,216 | 50,000 | 3,636 | 30.718 | partial |

Each of *n* synthetic courses offers the same *n* distinct 50-minute slots, cycling through Monday, Wednesday and Friday before moving one hour later. There are no blocks, every preference has weight one, and no random choices are used. Brute force would examine *n*ⁿ full combinations. Valid assignments must use distinct slots, so an exhaustive run finds *n*! schedules. The script checks that count when the search completes.

**Visited** counts attempted bundle choices at every recursion depth, including rejected choices and partial prefixes. This can exceed the number of full combinations on tiny inputs. **Found** counts conflict-free full assignments examined before the search stopped. The search continues after finding five so it can compare lower-ranked candidates. At the 50,000-attempt cap the displayed top five only describe the explored portion of the tree. The eight-course case finds fewer solutions than the seven-course case within that budget because more prefix checks are needed per solution.

These measurements characterize this fixture and machine. A larger number of required components, a different collision pattern, and system load can change runtimes.

## A two-course walkthrough

Try this fictional week in [the solver](../backend/solver.py). Every row is one indivisible option. A student takes one row from A and one from B.

| Option | Monday | Wednesday |
|:--|:--|:--|
| A1 | Lecture 9:00–9:50 | Lab 10:00–11:00 |
| A2 | Lecture 10:00–10:50 | Lab 11:00–12:00 |
| B1 | — | Seminar 10:30–11:00 |
| B2 | Seminar 9:30–10:00 | — |

A meeting occupies its start minute and ends just before its end minute. Intervals overlap on the same day when `a.start < b.end and b.start < a.end`. For A1 and B1 on Wednesday, both `600 < 660` and `630 < 660` are true. For A2 and B1, `660 < 660` is false, so the 11:00 handoff works.

1. First reject bundles that collide with a block or one of their own required meetings. Set aside bundles with unconfirmed times. Try courses with the fewest usable options first. A comes first here because the counts tie.
2. Choose A1. B1 collides with the lab and B2 with the lecture. Prune each branch immediately. If a third course existed there would be no reason to inspect its options under either pair.
3. Undo A1 and try A2. Both B1 and B2 fit. This undo-and-retry step is backtracking.
4. Rank both full assignments. The solver visited six candidates and found two schedules. Even with a result limit of one, it visits both leaves before declaring the best one.

With just the later-start weight enabled, A2/B1 earns 75 points for a 10:00 earliest start. A2/B2 earns 62.5 for 9:30. That utility rises linearly from 0 at 7:00 to 100 at 11:00 and stays within those bounds. The gap utility falls from 100 to 0 as weekly idle time grows from 0 to 600 minutes. The campus-day utility starts at 100 and loses ten per extra day. The weighted mean gives a score out of 100. With all weights zero each valid option scores 100. Ties use bundle IDs in deterministic search order.

### Cost and trade-offs

For *n* courses with at most *b* alternatives each, at most *b* + *b*² + … + *b*ⁿ bundle attempts are needed before the work cap. That is exponential for *b* ≥ 2. Each attempt compares at most *m* weekday intervals against up to *n·m* selected intervals. Scoring a full leaf sorts up to *n·m* intervals. Keeping a sorted top *k* costs up to *k* list shifts on insertion. Memory holds the filtered options, one depth-*n* search path and at most *k* results. Returning fewer schedules reduces storage but does little to cut search time. Filtering and ordering can save substantial work when options collide early. A strict attempt cap bounds search at the cost of losing a guarantee that the highest possible score was reached.

### Two exercises

1. Block Wednesday 11:45–12:00. Which bundle gets filtered out before recursion, and what status follows? What happens if B also has an option with an unconfirmed time?
2. Remove that block. Give gaps and campus days equal weight and turn off later starts. Which option wins and why?

<details>
<summary>Check your answers</summary>

1. A2's lab conflicts with the block. A1 still conflicts with both known B choices, so the search is infeasible. Adding an unknown B option changes the status to missing data because it could fit with A1.
2. Both schedules have zero gaps and two campus days. Each scores (100 + 90) / 2 = 95. A2/B1 wins the tie by bundle ID.

</details>
