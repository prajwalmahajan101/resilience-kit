<!-- commit: e991210 | created: 2026-12-02 | updated: 2026-12-02 -->
# 0018 — Redis breaker keeps two round trips per call

Status: accepted  ·  Date: 2026-12-02  ·  Milestone: v0.3.0 (#D28, first slice of #D13)

## Context

`RedisAsyncBreaker.call` runs two Lua scripts on Redis/Valkey for every protected
call: `is_available` before the call, then `record_success` or `record_failure`
after it (`circuit_breaker/redis_impl.py`). The cost had never been measured, and
`db-connect` (the first adopter) has a p95 budget of 200 ms with a measured
baseline of p95 107.64 ms at 8 workers. Three options were on the table:

1. Keep the two round trips.
2. Cache the CLOSED state locally for a short time, so most calls skip
   `is_available`.
3. Fold the record into the next availability check (one round trip per call).

## Measurement

`benchmarks/run.py` times each primitive per call on one event loop and
compares it with a bare coroutine call. Results are in `benchmarks/baseline.json`.

Run conditions: Python 3.12.12, Linux x86_64, 12 cores, load average about 2.4,
Valkey 8.1.12 in Docker on loopback (`docker-proxy` port mapping), 20 000 calls
after 2 000 warm-up calls. Overhead over the bare call, in microseconds:

| Scenario | p50 | p95 | p99 |
|---|--:|--:|--:|
| `breaker_memory` | 3.8 | 4.1 | 4.3 |
| `resilient_memory` (retry + breaker, memory) | 19.7 | 21.6 | 23.9 |
| `redis_ping` (one raw round trip) | 123 | 215 | 410 |
| `throttle_redis` (one Lua call) | 261 | 948 | 1 337 |
| `breaker_redis` (two Lua calls) | 397 | 1 217 | 1 632 |
| `resilient_redis` (retry + breaker, Redis) | 505 | 1 594 | 2 129 |

A `py-spy record --idle` profile of 40 000 `breaker_redis` calls splits the time
into about 45% waiting on the socket and about 50% in the `redis-py` client
(command packing, RESP3 parsing, its own retry wrapper). The kit's own code in
`RedisAsyncBreaker.call`, outside `_eval`, is under 1% of samples. The cost is
the two round trips and the client work per round trip, not kit logic.

## Decision

Keep the two round trips (option 1). No mitigation now.

At the measured p95, one protected call costs about 1.2 ms, or 0.6% of the
200 ms budget. A request would need about 16 Redis-breaker calls before the
breaker took 10% of the budget. Options 2 and 3 both weaken the breaker's
shared-state guarantee (a pod keeps admitting calls after another pod opened
the breaker, for up to the cache TTL or one call), which is the same race #D18
is about to narrow. Dropping one of the two round trips would save about 0.14 ms at
p50 and 0.27 ms at p95 (the gap between `breaker_redis` and the one-Lua-call
`throttle_redis`). That is not worth weakening the breaker at this size.

## Consequences

- Every Redis-backed protected call pays two round trips. On a real network the
  cost scales with RTT: about `2 × (RTT + ~150 µs client work)`.
- The benchmark is a script, not a CI gate. Loopback numbers on a shared laptop
  are noisy (p95 moved by about 2× between runs); a regression gate waits for
  stable numbers on the CI runner (#D13).
- `resilient_memory` costs about 5× `breaker_memory`. `retry_on_failure` rebuilds
  the retry policy and its decorator on every call (`retry/decorator.py`,
  `registry.get_config`). At 20 µs it does not matter against the budget; it is
  tracked as #D33.

## Revisit when

- An adopter's request path makes more than 8 Redis-breaker calls per request, or
- a production trace shows the breaker above 5% of the endpoint's p95, or
- the breaker runs against Redis across a network with RTT above 2 ms.

Then re-run `benchmarks/run.py` against that deployment and pick option 2 or 3.

## Usage

```bash
docker run -d --rm --name rkit-bench-valkey -p 127.0.0.1:56379:6379 valkey/valkey:8
make bench REDIS_URL=redis://127.0.0.1:56379/0
docker stop rkit-bench-valkey
```

Profile one scenario with the `py-spy` dev dependency (run the venv Python
directly; `py-spy` cannot follow `uv run`):

```bash
.venv/bin/py-spy record --idle -o profile.svg -- .venv/bin/python <script>
```
