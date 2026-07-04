# resilience-kit `0.1.0` → `0.2.0` migration report

- **Project:** `fastapi_boilerplate`
- **Date:** 2026-07-04
- **Pin moved:** `==0.1.0` → `==0.2.0` (added the `[prometheus]` extra)
- **Branch / PR:** `feature/resilience_kit_v0_2_0` / _PR pending_

## Outcome score (1-10)

Score: **8.5/10**. The surface is genuinely additive — the pin bump was
clean and the unit suite (292) stayed green on the first run. All four
targeted 0.2.0 capabilities were adoptable the same day: the
`india_fintech` redactor, `FernetCipher.rotate`, the Prometheus sink, and
`AsyncAPIClient` idempotency. Half-point deductions for: (a) the value
redactor has **no public string-scrub** — `sanitize()` only accepts a
`Mapping`, so scrubbing a serialised body string means the wrap-and-unwrap
dance `sanitize({"v": s})["v"]`; (b) the redactor classes are **not
re-exported** from `resilience_kit.audit`, so consumers must reach into
the `resilience_kit.audit.sanitizers` submodule; (c) `doctor migrate-key`
(#D9) is still unshipped, so the rotation sweep had to be hand-rolled
(the underlying `FernetCipher.rotate()` is clean, though).

## Blockers hit and resolved

No hard blockers — 0.2.0 is a pin-bump upgrade. The security-relevant
adjustment below was required before the audit gate went green:

- [x] **B1** — `pip-audit` failed after the bump on
  `pydantic-settings 2.14.1` (GHSA-4xgf-cpjx-pc3j) and `starlette 1.2.1`
  (PYSEC-2026-248/249).
  - Resolved by: lifting the boilerplate's **own** constraints
    (`pydantic-settings>=2.14.2`, `starlette>=1.3.1`). The kit's 0.2.0
    lockfile bumped these, but those bumps don't propagate to consumers —
    the kit's `install_requires` floors (`starlette>=0.36`) still admit
    the vulnerable versions. **Consider raising the kit's runtime floors**
    so a consumer inherits the fix on the pin bump.

## Helpers used

- [x] `resilience_kit.audit.sanitizers.RegexRedactor`
- [x] `resilience_kit.audit.sanitizers.IndiaFintechRedactor`
- [x] `resilience_kit.audit.sanitizers.GLOBAL_PII_PATTERNS`
- [x] `resilience_kit.audit.sanitizers.INDIA_PII_PATTERNS`
- [x] `resilience_kit.crypto.FernetCipher.rotate`
- [x] `resilience_kit.metrics.record_counter` / `record_duration` / `record_gauge`
- [x] `resilience_kit.metrics.prometheus:PrometheusMetricsSink` (via `RESILIENCE_METRICS_SINK=prometheus`)
- [x] `AsyncAPIClient(..., auto_idempotency_key=True)` (documented adoption pattern)

## Missing surface (kit wishlist)

- **`RegexRedactor.scrub_str(s: str) -> str`** (or accept a `str` in
  `sanitize`). A consumer with its own audit pipeline scrubs *serialised
  body strings*, not just mappings; today that needs
  `sanitize({"v": s})["v"]`. This is the single most-wanted addition.
- **Re-export the redactors from `resilience_kit.audit`.** They're only in
  `resilience_kit.audit.sanitizers`; every standalone consumer imports a
  submodule that reads as an internal.
- **A `create_health_router(checks=[...])` factory.** Still open from the
  0.1.0 report — and this upgrade produced concrete evidence for why it
  matters: our hand-rolled `healthcheck.py` calls the providers with the
  **wrong shape** (`await get_breaker(name)` — but `get_breaker` is sync,
  keyword-only, and requires `config`; likewise `await get_cache(alias)` /
  `await get_throttle()` on sync providers). It has silently reported
  cache/throttle/breaker as *unhealthy* via a swallowing `except` since
  0.1.0. We fixed it downstream during this upgrade (call the sync
  providers directly; resolve the breaker via `registry.get_breaker(name)`
  so the effective `BreakerConfig` is applied), but a kit-owned router
  bound to the real provider API would have made this class of drift
  impossible in the first place. **Strong dogfooding signal.**
- **`HTTPAuditEvent(AuditEvent)`** — still open. Because there's no
  HTTP-shaped audit event, we keep a parallel `api_log` pipeline, which is
  exactly why the `india_fintech` redactor had to be invoked standalone
  rather than through the kit `AuditBackend`.
- **Celery adapter (#D8)** — this repo runs Celery
  (`src/management/run_worker.py`); request-id propagation + audit on task
  failure would let us drop bespoke glue.
- **Partial win noted:** `BoundedMetricsSink` + `metrics_cardinality_budget`
  now exist (the prior report's "MetricsSink cardinality contract"
  finding). We still keep a local `_assert_bounded` because the kit budget
  *silently drops* labels, whereas our call-site guard *fails fast* in
  tests/CI. A kit "strict mode" that raises instead of dropping would let
  us delete the shim guard.

## Time spent per phase

| Phase | Hours | Notes |
|-------|-------|-------|
| Pin bump + relock + CVE constraints | 0.4 | pip-audit surfaced the two transitive CVEs; lifting our own pins fixed it |
| Key rotation (config + CLI + docs) | 0.6 | `FernetCipher.rotate()` clean; hand-rolled the SQL sweep (no `doctor migrate-key`) |
| Body-PII redaction (+ tests) | 0.5 | `sanitize({"v": s})["v"]` wrap was the only snag; 5 unit tests, first-run green |
| Idempotent outbound | 0.2 | filter kwargs + document; outbound path is dormant here |
| Prometheus sink + `/metrics` | 0.5 | shim forward + ASGI mount; verified exposition end-to-end |
| Docs sweep + ADR-0004 + CHANGELOG | 0.5 | key-rotation/security/observability/audit-trail + regenerated settings matrix |
| Writing this report | 0.4 | this document |
| **Total** | **~3.1h** | |

## Doc gaps

- `docs/key-rotation.md` (kit) is excellent, but the **`legacy_env_alias`
  interaction** deserves a callout: a legacy *scalar* `FIELD_ENCRYPTION_KEY`
  cannot be aliased onto the new *JSON-list* `FIELD_ENCRYPTION_KEYS`, so
  operators relying on `legacy_env_alias()` must set the plural directly.
  We documented this downstream; a kit-side note would save the discovery.
- The `india_fintech` sanitizer docs describe selection via
  `RESILIENCE_AUDIT__SANITIZER=india_fintech` (the `AuditBackend` path)
  but not the **standalone `RegexRedactor` usage** for consumers running
  their own audit pipeline. A short "using the redactor directly" snippet
  would have pointed us straight at the submodule import.

## Pain points

1. **Awaiting sync providers is an easy footgun.** `get_cache` /
   `get_throttle` / `get_breaker` are sync and (breaker/throttle)
   keyword-only. Our health probe `await`ed them and passed a positional
   `name` — it type-checks nowhere but only fails at runtime, and a
   swallowing `except` hid it. Not a 0.2.0 regression (identical in 0.1.0),
   but clearer typing (`-> AsyncBreaker`, never a coroutine) plus the
   health-router factory would remove the trap.
2. **Redactor `sanitize()` Mapping-only** — see wishlist #1.

## Suggested ROADMAP additions

For v0.2.x (small, additive):

- `RegexRedactor.scrub_str()` + re-export redactors from `resilience_kit.audit`.
- Raise the kit's runtime dependency floors (`starlette`, `pydantic-settings`)
  so consumers inherit CVE fixes on the pin bump, not just via their own lockfile.

For v0.3 (already partly tracked in KNOWN-ISSUES):

- `create_health_router(checks=[...])` FastAPI factory — dogfooded need,
  see Missing surface.
- Ship `resilience-kit doctor migrate-key` (#D9) — we hand-rolled it.
- `HTTPAuditEvent(AuditEvent)` so HTTP consumers stop keeping a parallel
  audit pipeline.
- Celery adapter (#D8) — request-id propagation + task-failure audit.

_(No `SUMMARY.md` exists yet for the v0.2 cycle; recommend creating
`docs/v0.2-upgrade-reports/SUMMARY.md` once the `django_boilerplate` report
lands, mirroring the `m8b-upgrade-reports/` structure. Confirm the intended
directory name with the maintainer.)_
