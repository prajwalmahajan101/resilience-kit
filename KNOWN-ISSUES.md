<!-- commit: e991210 | created: 2026-06-24 | updated: 2026-12-02 -->
# Known Issues — `resilience-kit`

> Live catalog of **open defects and gaps in existing behaviour**, from the four-lens audit
> (`audit/RKIT-L{1,2,3,4}-*.md`) and the dogfooding reports. New capabilities are in
> [`NEW-FEATURES.md`](./NEW-FEATURES.md). Closed issues are removed once shipped; their full
> history lives in `CHANGELOG.md`, the ADRs, and git.
>
> **Status legend:** `open` · `in-progress` · `fixed` (removed on release) · `wontfix` · `deferred`
>
> **GH column:** GitHub issue number when filed. Empty = not yet on the tracker.
>
> Update protocol: any PR that changes status here must touch this file in the same commit.

---

## Resolved in v0.2.0

**29 of the original 35 audit issues are fixed and shipped in v0.2.0**: all of
Lane A (#A1–#A14), Lane B (#B1–#B8), Lane C (#C1–#C6), and the Lane D hardening
subset (#D1 shared Redis client, #D2 sync-breaker loop-rebind, #D4 Hypothesis
property tests, #D5 SBOM, #D6 signed releases). See [`CHANGELOG.md`](./CHANGELOG.md)
`[0.2.0]` and ADRs 0012–0017 for the detail.

**27 items remain open:** 10 issues here (#D28 closed by ADR-0018, #D33 added), 15 features in
[`NEW-FEATURES.md`](./NEW-FEATURES.md), and 2 items that need a person
rather than code (#D3, #D11, below).

---

## Severity legend

| Tag | Meaning |
|

---

## Order of implementation (2026-12-02)

Layer the kit inside its single package first, then adopt it in `db-connect`. Do not split it into several PyPI packages yet. Reasons and steps: see the delivery plan at the end of this file.

### Impact vs effort

Impact and Effort use the 1–5 scale of the entries below; Priority = Impact ÷ Effort. Size: S ≤ half day, M 1–2 days, L > 2 days.

| ID | Issue | Impact | Effort | Priority | Size | Tier |
|---|---|:-:|:-:|:-:|:-:|:-:|
| #D19 | Public `from_exception` and `code` projection | 3 | 1 | 3.00 | S | T1 |
| #D17 | Recovery hysteresis | 4 | 2 | 2.00 | S | T1 |
| #D30 | `KeyboardInterrupt` / `SystemExit` counted as failures | 2 | 1 | 2.00 | S | T1 |
| #D32 | `pybreaker` hard dependency vs README extra | 2 | 1 | 2.00 | S | T1 |
| #D27 | `details` as an attribute | 2 | 1 | 2.00 | S | T2 |
| #D14 | Coverage floor 68 → 85 | 3 | 2 | 1.50 | S | T2 |
| #D26 | Sync provider footguns | 3 | 2 | 1.50 | M | T2 |
| #D33 | `retry_on_failure` rebuilds policy per call | 1 | 1 | 1.00 | S | T3 |
| #D18 | Breaker "open wins" reconciliation | 3 | 3 | 1.00 | M | T2 |
| #D20 | Contract-test and env-alias helpers | 2 | 2 | 1.00 | S | T3 |
| #D11 | Announcement post (needs a person) | 4 | 2 | 2.00 | — | — |
| #D3 | Co-maintainer (needs a person) | 5 | 4 | 1.25 | — | — |

#D26 is sized M, not S: making `await get_breaker(...)` fail loudly needs an awaitable-guard wrapper; a docs note plus typed overloads alone would be S.

Spot-checked against the code at `main` on 2026-12-02: `except BaseException` at `circuit_breaker/redis_impl.py:141` and `memory_impl.py:125` (#D30); `details` is a `@property` at `exceptions/base.py:42` (#D27); `pybreaker>=1.2` in `pyproject.toml:42` with a `[pybreaker]` extra only in `README.md:56` (#D32); `adapters/__init__.py` exports nothing (#D19); no `consecutive_ok` or `op_timeout` in `src` (#D17); `_fallback` used only on the degraded path in `redis_impl.py` (#D18); `--cov-fail-under=68` at `Makefile:32` (#D14).

### Waves

Risk first, with cheap independent fixes run alongside. One branch per item.

1. **Wave 0: measure (W1). Done 2026-12-02.** #D28 closed by [ADR-0018](./docs/adr/0018-redis-breaker-overhead.md): two round trips cost about 1.2 ms at p95 per call (0.6% of the 200 ms budget), so no mitigation, and #D18 is not constrained by it. First slice of #D13 shipped (`benchmarks/run.py`, `benchmarks/baseline.json`).
2. **Wave 1: quick wins, in parallel with Wave 0.**
   1. #D30: correctness bug. Also check the exclusion list in `pybreaker_impl.py`.
   2. #D19: unblocks both boilerplates.
   3. #D32: also step 4 of the layering plan, so it lands before Wave 2.
   4. #D27.
3. **Wave 2: layering (W2).** The remaining steps of the delivery plan W2: `HealthSnapshot` to core, config split from breaker construction, pluggable settings sections, import-rule test.
4. **Wave 3: recovery correctness (W3).** #D17, then #D18. Both touch `try_recover` and the Redis breaker, so keep them in sequence. The flap test needs a minimal slice of #D12 (chaos suite).
5. **Wave 4: adoption blockers (W4, in `NEW-FEATURES.md`).** #D29, #D21, #D22.
6. **Wave 5: hygiene.**
   1. #D14: after Waves 0 and 3 add Redis-backed tests, so the combined number means something.
   2. #D26.
   3. #D33: cheap, found by the Wave 0 benchmark.
   4. #D20: only when a consumer needs it.
7. **Outside code, any time.** #D11 has the best leverage of the person-only items; #D3 is the largest long-term risk.

Then cut the release (W5).

### Relation to the earlier recommendation

This order keeps the earlier recommendation (four steps, riskiest first) and its sequence. It adds the defects that recommendation did not schedule and moves two items earlier.

| Earlier step | Earlier content | Where it is now | Change and reason |
|---|---|---|---|
| 1 | #D28 with #D13: measure breaker overhead | Wave 0 | Unchanged. Done: ADR-0018. |
| 2 | Layering: #D32 and W2 | #D32 in Wave 1, rest of W2 in Wave 2 | #D32 is a one-line dependency move with no design risk, so it runs with the quick wins. It still lands before the other layering steps, as W2 step 4 requires. |
| 3 | #D17 and #D18 with a Valkey flap test | Wave 3 | Unchanged. #D17 before #D18. |
| 4 | #D29, #D19, #D21, #D22: adoption blockers | #D19 in Wave 1, the rest in Wave 4 | #D19 has effort 1 and the top priority (3.00), and both boilerplates import the private path today. Waiting for Wave 4 bought nothing. |
| — | Not scheduled | Wave 1: #D30, #D27. Wave 5: #D14, #D26, #D20 | These were in the deferred table. #D30 is a correctness bug at effort 1, so it is scheduled. #D14 waits for the Redis tests from Waves 0 and 3. #D20 stays trigger-gated. |

The physical-split decision is unchanged: stay in one package until a service needs the core without audit, crypto or an adapter, a second maintainer appears, or a feature needs its own release cadence.

---

## Index

- [#D14 — Raise coverage floor with a Redis-backed CI job](#d14--raise-coverage-floor-with-a-redis-backed-ci-job)
- [#D17 — Recovery hysteresis (N consecutive ok probes)](#d17--recovery-hysteresis-n-consecutive-ok-probes)
- [#D18 — Breaker "open wins" reconciliation across local and shared state](#d18--breaker-open-wins-reconciliation-across-local-and-shared-state)
- [#D19 — Public envelope bridge path and projection gaps](#d19--public-envelope-bridge-path-and-projection-gaps)
- [#D20 — Contract-test and env-alias helper ergonomics](#d20--contract-test-and-env-alias-helper-ergonomics)
- [#D26 — Sync provider footguns (`get_cache`, `get_throttle`, `get_breaker`)](#d26--sync-provider-footguns-get_cache-get_throttle-get_breaker)
- [#D27 — `ResilienceKitError.details` as an attribute](#d27--resiliencekiterrordetails-as-an-attribute)
- [#D33 — `retry_on_failure` rebuilds the retry policy on every call](#d33--retry_on_failure-rebuilds-the-retry-policy-on-every-call)
- [#D30 — Breaker records `KeyboardInterrupt` / `SystemExit` as failures](#d30--breaker-records-keyboardinterrupt--systemexit-as-failures)
- [#D32 — `pybreaker` is a hard dependency and the README lists a `[pybreaker]` extra that does not exist](#d32--pybreaker-is-a-hard-dependency-and-the-readme-lists-a-pybreaker-extra-that-does-not-exist)

Needs a person, not code:

- [#D3 — Bus-factor 1: name a co-maintainer](#d3--bus-factor-1--name-a-co-maintainer)
- [#D11 — Announcement post + adoption signal](#d11--announcement-post--adoption-signal)

---

## Issues

### #D14 🟡 Raise coverage floor with a Redis-backed CI job

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 2 · **Priority:** 1.50 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `.github/workflows/ci.yml`; `pyproject.toml` `[tool.coverage]`

**Problem.** The `--cov-fail-under` floor is **68** (set in #A7), not 85, because the gated unit job runs without Redis so the Redis backends (~30% of the code) are uncovered there. The Redis paths *are* exercised in `integration.yml`, but that coverage isn't merged into the gate.

**Fix.** Add a Redis/Postgres-service coverage job (or fold the integration run's `coverage.xml` into a combined report via `coverage combine`), then raise the floor toward 85. Follow-up to #A7's own note.

**Acceptance.** Combined coverage across unit + integration is measured in CI and the `--cov-fail-under` floor is raised to ≥85 without excluding the Redis backends.

---

### #D17 🟡 Recovery hysteresis (N consecutive ok probes)

**Severity:** MEDIUM · **Impact:** 4 · **Effort:** 2 · **Priority:** 2.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `src/resilience_kit/recovery.py`; `try_recover` in `circuit_breaker/redis_impl.py`, `throttle/redis_impl.py`, `cache/redis_impl.py`; new setting `recovery.consecutive_ok` (and `recovery.op_timeout_ms`)

**Problem.** A degraded backend flips back to primary on the **first** successful probe (`try_recover` clears `_degraded_since`). A Redis/Valkey node that flaps (up, down, up) makes breaker, throttle and cache oscillate between shared and per-pod state, so counters diverge on every flip. The Go `document-service` (ADR-0003, `internal/platform/resilience/tier.go`) flips to fallback on the first failure but returns only after N consecutive ok pings (default 3), with a short per-probe timeout.

**Fix.**
1. Keep fail-fast: the first Redis error still marks the backend degraded (already true via `_mark_degraded`).
2. Require `recovery.consecutive_ok` (default 3) successful probes in a row before flipping back; any failure resets the streak.
3. Give the probe its own short timeout (`recovery.op_timeout_ms`), independent of request-path timeouts.
4. Add a regression test that a Redis/Valkey error on the request path is never counted as a dependency failure by the breaker (the current code routes `RedisError` to `_mark_degraded`, not to the failure counter).

**Acceptance.** A fault-injection test (flap up/down/up/down) shows the backend stays degraded until N consecutive ok probes, then recovers once. Defaults keep existing behaviour documented in the changelog. Pairs with #D12.

**Reference.** `document-service/docs/adr/0003-two-tier-resilience-state.md`.

---

### #D18 🟡 Breaker "open wins" reconciliation across local and shared state

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 3 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0 (gap confirmed by reading `redis_impl.py`)

**Where:** `src/resilience_kit/circuit_breaker/redis_impl.py`, `memory_impl.py`

**Problem.** Confirmed in `RedisAsyncBreaker.call`: while Redis is healthy, outcomes go only to Redis and the in-memory `_fallback` is never fed. When Redis degrades, the fallback starts CLOSED with no failure history, so a dependency that was already failing is treated as healthy until the fallback re-counts failures. The Go service mirrors every outcome into its in-memory breaker and, while on the shared tier, re-sets the shared `open` key if the local breaker is open ("open wins").

**Fix.**
1. Mirror each recorded outcome into `_fallback` while healthy (cheap, in-process).
2. While healthy, if the local breaker is open, re-assert the shared `open` state.
3. Document the accepted race (brief over-limit window across pods), as in the Go ADR.

**Acceptance.** A two-pod test shows that a dependency failing on pod A opens pod B's view of the breaker within one probe interval, including after a shared-state flap.

**Reference.** Same ADR as #D17.

---

### #D19 🟡 Public envelope bridge path and projection gaps

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 1 · **Priority:** 3.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `src/resilience_kit/adapters/_envelope.py`; `adapters/__init__.py`

**Problem.** The only public way to re-wrap kit exceptions is `resilience_kit.adapters._envelope.from_exception`; the leading underscore reads as private (both boilerplates import it, `fastapi_boilerplate/src/core/exceptions/handlers.py:23`). With `envelope_cls=...` the projection writes list items as `{field, message}` only, so an envelope whose error item requires `code` fails validation (the FastAPI boilerplate dropped `envelope_cls` and builds its envelope by hand). Still true in 0.2.0: `__all__ = ["from_exception"]` in a private module.

**Fix.** Re-export `from_exception` from `resilience_kit.adapters` (keep the old path as an alias). Project `code=exc.error_code` onto list items when the target model declares it.

**Acceptance.** `from resilience_kit.adapters import from_exception` works; a test projects onto an envelope whose error item requires `code`.

**Source:** dogfooding X1, F1.

---

### #D20 🟡 Contract-test and env-alias helper ergonomics

**Severity:** MEDIUM · **Impact:** 2 · **Effort:** 2 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `resilience_kit/testing/contract.py`; `resilience_kit/runtime.py`

**Problem.** `verify_envelope_contract` raises one flat `AssertionError`, so a failure names only the first broken class (X2). `legacy_env_alias(aliases=...)` replaces the default table, so an adopter with extra legacy names must copy the whole default dict (X3). No `EnvelopeContractResult` or `extra_aliases` exists in `src` (checked by search).

**Fix.** Return a structured `EnvelopeContractResult` (`(exc_class, ok, reason)` rows) and assert on it. Add `extra_aliases=` that merges into the defaults.

**Acceptance.** One failing run lists every broken exception class; an adopter extends the aliases without copying the defaults.

**Source:** dogfooding X2, X3.

---

### #D26 🟡 Sync provider footguns (`get_cache`, `get_throttle`, `get_breaker`)

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 2 · **Priority:** 1.50 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `cache/provider.py`; `throttle/provider.py`; `circuit_breaker/provider.py`

**Problem.** The providers are sync and `get_breaker` and `get_throttle` take keyword-only arguments. The FastAPI boilerplate's health probe awaited them and passed a positional name; a swallowing `except` hid the failure until runtime (v0.2 upgrade report, pain point 1). Same in 0.1.0.

**Fix.** Raise a clear `TypeError` when a provider's return value is awaited (return an object whose `__await__` fails loudly), or document with a typed overload. Add the call shape to `docs/`.

**Acceptance.** A test shows `await get_breaker(...)` fails with an actionable message.

**Source:** v0.2 FastAPI upgrade report.

---

### #D27 🟡 `ResilienceKitError.details` as an attribute

**Severity:** LOW · **Impact:** 2 · **Effort:** 1 · **Priority:** 2.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `src/resilience_kit/exceptions/base.py:42`

**Problem.** `details` is a read-only `@property`, so the Django bridge had to shadow it with its own attribute (django_boilerplate report 5.2). Still a property at `base.py:42`.

**Fix.** Store `details` as an instance attribute (or add a setter) without breaking the locked API.

**Acceptance.** A subclass assigns `details` with no override; existing tests pass.

**Source:** django_boilerplate rc1 integration report.

---

### #D33 🟢 `retry_on_failure` rebuilds the retry policy on every call

**Severity:** LOW · **Impact:** 1 · **Effort:** 1 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `src/resilience_kit/retry/decorator.py` (`retry_on_failure`, async and sync wrappers); `registry.py` (`get_config`)

**Problem.** Each call through `@resilient` / `@retry_on_failure` calls `registry.get_config(service_name)`, which builds a fresh `RetryPolicy`, `BreakerConfig` and `ServiceConfig`, then builds a new `retry(...)` decorator around `func` (with `functools.wraps`). Measured in `benchmarks/baseline.json`: `resilient_memory` adds 19.7 µs at p50 against 3.8 µs for `breaker_memory` alone. A cProfile run shows `functools.update_wrapper` and `get_config` once per call. Negligible against a 200 ms budget; it is waste on the hot path.

**Fix.** Cache the built retry wrapper per service and invalidate it when `register_service` changes that service's config (the registry already pops the cached breaker there). Keep the lazy read, so late registration still works.

**Acceptance.** `resilient_memory` in `benchmarks/run.py` drops to within 2× `breaker_memory` at p50, and a test shows a `register_service` after decoration still takes effect.

**Source:** benchmark and cProfile run on 2026-12-02 (ADR-0018).

---

### #D30 🟢 Breaker records `KeyboardInterrupt` / `SystemExit` as failures

**Severity:** LOW · **Impact:** 2 · **Effort:** 1 · **Priority:** 2.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `circuit_breaker/redis_impl.py` (`call`, `except BaseException`)

**Problem.** Only `CancelledError` and `excluded_exceptions` skip the failure path; any other `BaseException`, including `KeyboardInterrupt` and `SystemExit`, counts toward opening the breaker. Check `memory_impl.py` for the same pattern.

**Fix.** Exclude `KeyboardInterrupt`, `SystemExit` and `GeneratorExit` from the failure count.

**Acceptance.** A unit test shows these do not move the failure counter.

**Source:** code read.

---

### #D32 🟢 `pybreaker` is a hard dependency and the README lists a `[pybreaker]` extra that does not exist

**Severity:** LOW · **Impact:** 2 · **Effort:** 1 · **Priority:** 2.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `pyproject.toml:42` (`dependencies`); `README.md:56` (extras table); `src/resilience_kit/circuit_breaker/pybreaker_impl.py:19`

**Problem.** `pybreaker>=1.2` is a core dependency, but it is imported only by the optional `pybreaker` breaker backend. The README documents a `[pybreaker]` extra, and a search of `pyproject.toml` finds no such extra.

**Fix.** Move `pybreaker` to a `[pybreaker]` extra and raise the kit's missing-extra error when the backend is selected without it. Update the README to match.

**Acceptance.** The unit suite passes in an environment without `pybreaker`, and the README extras table matches `pyproject.toml`.

**Source:** code read on 2026-12-02. Part of the layering plan (delivery plan W2 step 4, below).

---

## Needs a person, not code

### #D3 🟠 Bus-factor 1 — name a co-maintainer

**Severity:** HIGH · **Impact:** 5 · **Effort:** 4 · **Priority:** 1.25 · **GH:** _unfiled_ · **Status:** `deferred` → v0.3.0 (needs a real co-maintainer + repo-admin grant; not a code change)

**Where:** New `MAINTAINERS.md`; update `CONTRIBUTING.md` + `CODEOWNERS`

**Problem.** 105 of 107 commits by one author. No external contributors. No co-maintainer. CODEOWNERS = `@prajwalmahajan101`. Most Fortune-500 procurement requires stated maintainer succession or corporate-foundation backing.

If author becomes unreachable: dependabot PRs queue indefinitely, CVEs sit in `gh security advisories` without anyone with merge rights, library forks into private custody.

**Fix.**
1. Identify a candidate co-maintainer (technical peer with public OSS history).
2. Write `MAINTAINERS.md` with named successor, escalation path, "if I'm unreachable for >30 days, @X may release security patches."
3. Grant repo admin to co-maintainer.
4. Document the protocol in CONTRIBUTING.md.

**Acceptance.** Repo has at least 2 admins with active commit access. `MAINTAINERS.md` documents the succession.

---

### #D11 🔵 Announcement post + adoption signal

**Severity:** ECOSYSTEM · **Impact:** 4 · **Effort:** 2 · **Priority:** 2.00 · **GH:** _unfiled_ · **Status:** `deferred` → v0.3.0 (external publishing + adoption signal; not a code change)

**Where:** External — Hashnode / dev.to / Medium; cross-link from README

**Problem.** Library has 1 star and minimal PyPI download count. The work is in the 95th percentile of solo Python OSS; the discoverability is in the 5th. **The marketing/discoverability gap is the only dimension where a senior reviewer would say "why did you build this and not promote it?"**

**Fix.** Ship the planned post: *"Circuit-breaker placement is different in async than sync — here's why."* Include:
1. The ServiceUnavailableError-filter design (the quietly-excellent piece).
2. The DNS-pin TOCTOU closure with the integration test as proof.
3. The protocol-not-ABC trade-off (ADR-0001).
4. A working FastAPI example.

Cross-post: HackerNews `Show HN`, Reddit `r/Python`, Lobste.rs.

**Acceptance.** Post live. README links it. Repo has ≥10 stars from non-author sources within 30 days, OR explicit feedback identifies why the framing failed.

---

## Snapshot table: open issues

| ID | Severity | Title | Impact | Effort | Priority | Lane | GH | Status |
|---|:---:|---|:---:|:---:|:---:|:---:|---|---|
| #D14 | 🟡 | Coverage floor → 85 (Redis CI) | 3 | 2 | 1.50 | v0.3 | _-_ | open |
| #D17 | 🟡 | Recovery hysteresis (N consecutive ok) | 4 | 2 | 2.00 | v0.3 | _-_ | open |
| #D18 | 🟡 | Breaker "open wins" reconciliation | 3 | 3 | 1.00 | v0.3 | _-_ | open |
| #D19 | 🟡 | Public envelope bridge path and projection gaps | 3 | 1 | 3.00 | v0.3 | _-_ | open |
| #D20 | 🟡 | Contract-test and env-alias helper ergonomics | 2 | 2 | 1.00 | v0.3 | _-_ | open |
| #D26 | 🟡 | Sync provider footguns (`get_cache`, `get_throttle`, `get_breaker`) | 3 | 2 | 1.50 | v0.3 | _-_ | open |
| #D27 | 🟡 | `ResilienceKitError.details` as an attribute | 2 | 1 | 2.00 | v0.3 | _-_ | open |
| #D33 | 🟢 | `retry_on_failure` rebuilds the retry policy per call | 1 | 1 | 1.00 | v0.3 | _-_ | open |
| #D30 | 🟢 | Breaker records `KeyboardInterrupt` / `SystemExit` as failures | 2 | 1 | 2.00 | v0.3 | _-_ | open |
| #D32 | 🟢 | pybreaker hard dependency vs README extra | 2 | 1 | 2.00 | v0.3 | _-_ | open |
| #D3 | 🟠 | Bus factor — co-maintainer | 5 | 4 | 1.25 | D | _-_ | deferred → v0.3.0 |
| #D11 | 🔵 | Announcement post | 4 | 2 | 2.00 | D | _-_ | deferred → v0.3.0 |

---

## Delivery plan

Replaces the former `TODO.md`. Context: `resilience-kit` is the resilience layer under `fastkernel`, a small Python framework (core plus optional libraries) planned in `db-connect/docs/PRD.md`. The reference app, `db-connect`, will adopt the kit for retry, breaker, throttle and cache, with Valkey as standard infrastructure. The plan below orders the issues and gives the reasons. Facts below marked *verified* were read from the code at `ccb4c0e` on 2026-12-02. Items marked *hypothesis* are unmeasured.

### Why layer first and not split

Do this work before `db-connect` adopts the kit, in this order, riskiest first. Layer the kit inside its single package. Do not split it into several PyPI packages yet.

Reasons:
- `db-connect` adoption depends on gaps in the kit (breaker overhead, recovery flapping, a cold fallback breaker, process-wide singletons). Finding them during adoption costs more than fixing them first.
- The same changes (move shared types into core, pluggable settings, import rules) are required for a split and give the benefit of clear boundaries without one. The split can then be mechanical.
- The heavy dependencies are already optional extras, so separate packages would save little install weight (*hypothesis*, install size not measured). The kit declares its API locked until 1.0 (PRD §5.4, LLD §2), and a split risks that promise. With one maintainer, many packages multiply CI and version-matrix work for little gain.

Impact H | Effort L (more than 2 days) | Tier T1.

Revisit the physical split when any of these happens:
- a service needs the core without audit, crypto or an adapter;
- a second maintainer appears;
- a feature needs its own release cadence.

### Working rules

- One branch per workstream, named `<type>/<snake_case_function>` (for example `refactor/layer_core_and_features`). No commits to `main`.
- Gate before each commit: `make gate` (targets: `lint`, `types`, `test`, `audit`, `lock-check`, `dead-symbols`).
- Every change gets a `CHANGELOG.md` entry under `[Unreleased]`. `db-connect` pins an exact kit version, so a kit change can never break the reference app silently.
- Every fix removes its section from `KNOWN-ISSUES.md` in the same commit, as that file's update protocol says.
- Existing import paths keep working (re-exports) until 1.0.

### W1. Measure breaker overhead (#D28, #D13): done 2026-12-02

Outcome: [ADR-0018](./docs/adr/0018-redis-breaker-overhead.md) keeps the two round trips. Step 1 used a stdlib timing script (`benchmarks/run.py`) instead of `pytest-benchmark`, which reports quartiles but not p95 or p99. Steps as planned:

Why first: the design of the Redis breaker may have to change depending on the result, so this is the highest-uncertainty item. `RedisAsyncBreaker.call` runs two Lua round trips per protected call (`is_available`, then `record_success` or `record_failure`; *verified* in `circuit_breaker/redis_impl.py`). `db-connect` has a p95 budget of 200ms and a measured baseline of p95 107.64ms at 8 workers.

Steps:
1. Add `benchmarks/` with `pytest-benchmark` micro-benchmarks for `@resilient`, the memory breaker, the Redis breaker (against Valkey 8, the image already used in `integration.yml`), the throttle `check` and the cache `get` and `set`.
2. Compare each against a bare coroutine call to get the per-call overhead at p50, p95 and p99.
3. Commit the numbers in `benchmarks/baseline.json`. Do not add a CI regression gate yet; wait until the numbers are stable on the CI runner.
4. Decide on the data: keep as is, add a short local cache of the CLOSED state, or fold the record call into the next availability check. Write the decision as an ADR.

Done when: the p50 and p95 per-call overhead for each backend is published in the repo, and the ADR states the chosen mitigation or why none is needed.

### W2. Layering inside the single package

Why: the module graph has coupling that blocks both a clean core and any future split. *Verified* by an import scan of `src/resilience_kit`:

- `HealthSnapshot` lives in `circuit_breaker/base.py` but is imported from nine places in `cache`, `throttle`, `health` and `recovery`. Cache and throttle cannot be installed without the breaker module.
- `registry.py` imports `circuit_breaker`, and `retry` imports `registry`, so retry reaches the breaker through the config registry.
- `settings.py` holds one `ResilienceSettings` model with sections for retry, breaker, throttle, crypto, audit, SSRF and recovery.
- `testing` imports audit, cache, crypto, throttle and tasks.
- `pybreaker` is a hard dependency (`pyproject.toml:42`) but is imported only by `circuit_breaker/pybreaker_impl.py:19`.

Steps, in order:
1. **Move `HealthSnapshot` into core.** Define it in a core module (for example `health.py` or a small `_types.py`), re-export it from `circuit_breaker.base`, and update the nine import sites. Reason: removes the cache and throttle to breaker dependency. Done when: `rg "circuit_breaker.base import HealthSnapshot" src` finds only the compatibility re-export.
2. **Split config from breaker construction in `registry.py`.** Keep `RetryPolicy`, `ServiceConfig` and the override merge in a core module. Keep the breaker cache with the breaker. Reason: retry stops depending on the breaker. Done when: the import-rule test (step 5) allows no `retry` to `circuit_breaker` edge.
3. **Make settings sections pluggable.** The core settings object holds a registry of sections. Each feature registers its own pydantic model. All existing environment variable names (`RESILIENCE_*__*`) and `legacy_env_alias` behaviour stay byte-identical. Reason: this is the hardest part and the design `fastkernel`'s single settings entry point also needs. Done when: a contract test loads every documented environment variable and gets the same resolved values as before, and a third-party section registers without editing core.
4. **Make `pybreaker` an extra** (`[pybreaker]`), raising the kit's existing missing-extra error when the backend is selected without it. Reason: core dependencies shrink to `pydantic` and `pydantic-settings`. Also fixes the README and `pyproject.toml` mismatch (#D32). Done when: the unit suite passes in an environment without `pybreaker`.
5. **Add the import-rule test.** A plain AST test, in the same style as `db-connect`'s fitness test, with no new dependency. Layers: core, then features (`retry`, `circuit_breaker`, `throttle`, `cache`, `ssrf`, `crypto`, `audit`, `http_client`), then adapters and middleware. A feature may not import another feature's internals, except edges listed in the test (for example `http_client` to `ssrf`). Reason: enforce boundaries mechanically; this is the same discipline the framework relies on. Done when: the test fails on a deliberate bad import in a scratch branch and passes on `main`.
6. **Make `resilience_kit/__init__.py` lazy** (module `__getattr__`) so `import resilience_kit` does not import audit and crypto. Keep every re-exported name. Reason: the core must be importable alone. Optional for this milestone. Do it only if step 5 shows eager imports cause forbidden edges.
7. **Split the `testing` helpers by feature** so each helper imports its feature lazily.

W2 risk test: the unit suite stays green (437 passed, 37 skipped without Redis, 14 deselected on 2026-12-02), the integration suite stays green on both `redis:7` and `valkey/valkey:8`, and `make gate` passes.

### W3. Recovery behaviour (#D17, #D18)

Why: these are the two behaviours the Go `document-service` has (ADR-0003) that the kit lacks, and both affect correctness when Valkey misbehaves. *Verified*: `RedisAsyncBreaker.try_recover` flips back after one successful `ping()`, and the healthy path never feeds the in-memory fallback, so the fallback starts CLOSED with no history.

Steps:
1. Add `recovery.consecutive_ok` (default 3) and `recovery.op_timeout_ms`. Require N consecutive ok probes before flipping back, and reset the streak on any failure. Apply to breaker, throttle and cache.
2. While healthy, mirror each outcome into the in-memory fallback, and re-assert the shared `open` state when the local breaker is open.
3. Add a regression test that a Valkey error is never counted as a dependency failure. The current code already routes `RedisError` to `_mark_degraded`, not to the failure counter (*verified*).
4. Add a flap test (up, down, up, down) and a two-pod test on the Valkey container.
5. Record the accepted race (a brief over-limit window across pods) in an ADR.

Done when: a flapping Valkey leaves the backend degraded until N consecutive probes succeed, and a dependency that was failing before the outage is still open on the fallback.

### W5. Release and adoption handshake

1. Cut the release from `main` after W1 to W4 merge. Pre-1.0 and additive, so a minor version bump (decide at release).
2. `db-connect` pins that exact version and uses it in its resilience adoption spike (milestone M2 in its `TODO.md`).
3. Defects found during adoption go into `KNOWN-ISSUES.md` with an acceptance test before they are fixed.

W4 (adoption blockers) is in [`NEW-FEATURES.md`](./NEW-FEATURES.md).

### Deferred, with revisit triggers

| Item | Why deferred | Revisit when |
|---|---|---|
| Physical split into several packages | Layering gives the boundaries first; one maintainer. | A trigger in "Why layer first and not split" fires. |
| #D20 | Found by reading, not yet needed by a use. | `db-connect` or a library needs the behaviour. |
| #D3, #D11 (co-maintainer, announcement) | Need a person, not code. | Public release of `fastkernel`. |

### Open questions

- What overhead per protected call is acceptable? Answered by ADR-0018: about 1.2 ms at p95 per Redis-breaker call is accepted; revisit triggers are in the ADR.
- Should the breaker's per-process state be per-app or per-process by default (#D29)? Default per-process, injectable.
- Should settings sections register by entry point or by an explicit function call? Decide in the W2 step 3 ADR.

---

## Source audits

This catalog is the consolidated view of:

- `audit/RKIT-L1-code-quality.md` — implementation correctness (B+, 7.8/10)
- `audit/RKIT-L2-architecture.md` — protocol & design discipline (7.6/10)
- `audit/RKIT-L3-resilience-security.md` — primitives + threat model (7.9/10)
- `audit/RKIT-L4-process-release.md` — engineering process (8.6/10)
- `audit/NEXT-STEPS-gaps-and-adoption.md` — coverage gaps + adoption sequencing
- `audit/RATINGS-and-impact-effort.md` — impact-vs-effort scoring (canonical)
- `audit/PRAISE-vs-GRILL-and-engineer-read.md` — paired praise/critique

Last updated: 2026-12-02 (split into known issues and new features; TODO folded in).
