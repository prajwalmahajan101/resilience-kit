<!-- commit: e991210 | created: 2026-12-02 | updated: 2026-12-02 -->
# New Features — `resilience-kit`

> Catalog of **open new capabilities**: adapters, tooling, API additions and test infrastructure.
> Defects and gaps in existing behaviour are in [`KNOWN-ISSUES.md`](./KNOWN-ISSUES.md), which
> also holds the severity legend, the delivery plan and the source audits.
>
> **Status legend:** `open` · `in-progress` · `shipped` (removed on release) · `wontfix` · `deferred`
>
> **GH column:** GitHub issue number when filed. Empty = not yet on the tracker.
>
> Update protocol: the PR that ships a feature removes its section and snapshot row here, in the
> same commit, and records it under the matching `CHANGELOG.md` version.

IDs keep the original `#D` numbering because the audit, the changelog and the boilerplate
reports cite them.

---

## Index

- [#D7 — Flask adapter](#d7--add-flask-adapter)
- [#D8 — Celery adapter](#d8--add-celery-adapter)
- [#D9 — `resilience-kit doctor` CLI](#d9--add-resilience-kit-doctor-cli)
- [#D10 — Hosted documentation site](#d10--hosted-documentation-site-sphinx-or-mkdocs)
- [#D12 — Chaos / fault-injection test suite](#d12--chaos--fault-injection-test-suite)
- [#D13 — Load / throughput benchmarks](#d13--load--throughput-benchmarks)
- [#D15 — Native Django sync + async adapters](#d15--native-django-sync--async-adapters)
- [#D16 — Flask + FastAPI adapters: sync/async parity](#d16--flask--fastapi-adapters-syncasync-parity)
- [#D21 — `create_health_router` for the FastAPI adapter](#d21--create_health_router-for-the-fastapi-adapter)
- [#D22 — Public shared Redis/Valkey client](#d22--public-shared-redisvalkey-client)
- [#D23 — CORS: exclude-list option](#d23--cors-exclude-list-option)
- [#D24 — Metrics: strict cardinality mode](#d24--metrics-strict-cardinality-mode)
- [#D25 — Request-id bridge as a built-in](#d25--request-id-bridge-as-a-built-in)
- [#D29 — Injectable registry and per-app lifecycle state](#d29--injectable-registry-and-per-app-lifecycle-state)
- [#D31 — Cache feature gaps: get-or-set, stampede control, typed values](#d31--cache-feature-gaps-get-or-set-stampede-control-typed-values)

---

## Features

The v0.3.0 items were requested for the next minor: deeper testing (chaos + load), first-class
sync/async parity across every adapter, and the APIs that `db-connect` and the boilerplates
work around today. Each carries acceptance criteria before a branch opens.

### #D7 🔵 Add Flask adapter

**Severity:** ECOSYSTEM · **Impact:** 4 · **Effort:** 5 · **Priority:** 0.80 · **GH:** _unfiled_ · **Status:** `open`

**Where:** New `src/resilience_kit/adapters/flask/`; new `src/resilience_kit/middleware/wsgi/`

**Problem.** Kit ships ASGI middleware only. Flask is WSGI. ROADMAP M9 noted "WSGI mirrors land alongside Flask adapter" — never delivered.

**Fix.** ~150 LOC of WSGI middleware (mirroring six ASGI classes) + ~100 LOC of Flask adapter (lifecycle wrapper via `before_first_request`/`teardown_appcontext`, `errorhandler` bridge, blueprint with `/healthz`/`/readyz`).

**Acceptance.** A Flask app installs `resilience-kit[flask]`, wires `init_resilience(app)`, and gets `/healthz`/`/readyz` + request-id middleware + rate-limit headers.

---

### #D8 🔵 Add Celery adapter

**Severity:** ECOSYSTEM · **Impact:** 3 · **Effort:** 4 · **Priority:** 0.75 · **GH:** _unfiled_ · **Status:** `open`

**Where:** New `src/resilience_kit/adapters/celery/`

**Problem.** No native Celery integration. `@retry` + `@circuit_breaker` work on Celery tasks but the task lifecycle (signals, soft-timeout, task-id propagation) isn't wired into the kit's ContextVar discipline.

**Fix.** Adapter that:
1. Propagates `request_id` from caller into task headers, restores on task entry.
2. Wires `task_failure` / `task_retry` signals into the kit's audit dispatcher.
3. Provides `@resilient_task` decorator combining `@app.task` + `@resilient(name)`.

**Acceptance.** A Celery task decorated `@resilient_task("downstream-api")` propagates request-id and emits audit events on failure.

---

### #D9 🔵 Add `resilience-kit doctor` CLI

**Severity:** ECOSYSTEM · **Impact:** 3 · **Effort:** 5 · **Priority:** 0.60 · **GH:** _unfiled_ · **Status:** `open`

**Where:** New `src/resilience_kit/cli/`; `pyproject.toml` `[project.scripts]`

**Problem.** Operators landing on the kit have no quick health-check. A `doctor` CLI that validates settings, probes Redis/Postgres connectivity, lists discovered backends, and dumps the effective config would dramatically reduce onboarding friction.

**Fix.** Click/Typer-based CLI:
- `resilience-kit doctor` — full health probe.
- `resilience-kit list-backends` — show resolved backends per subsystem.
- `resilience-kit settings` — dump effective config (redacted).
- `resilience-kit migrate-key --from=<sha256-key> --to=<fernet-key>` — key rotation (builds on the shipped #C1 `MultiFernet` support).

**Acceptance.** `resilience-kit doctor` exits 0 on a correctly-configured dev environment and exits 1 with actionable diagnostics on a misconfigured one.

---

### #D10 🔵 Hosted documentation site (Sphinx or MkDocs)

**Severity:** ECOSYSTEM · **Impact:** 3 · **Effort:** 4 · **Priority:** 0.75 · **GH:** _unfiled_ · **Status:** `open`

**Where:** New `docs/` site config; GitHub Pages workflow

**Problem.** `py.typed` + mypy-strict-clean codebase begs for auto-generated API reference. ROADMAP v0.4 parks "Sphinx + mkdocs-material."

**Fix.** MkDocs-material with `mkdocstrings[python]` for auto-API. Configure GitHub Pages publish via existing release.yml hook. Use existing `docs/*.md` as the navigation tree.

**Acceptance.** `https://prajwalmahajan101.github.io/resilience-kit/` (or custom domain) serves rendered docs.

---

### #D12 🟡 Chaos / fault-injection test suite

**Severity:** MEDIUM · **Impact:** 4 · **Effort:** 4 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** New `tests/chaos/`

**Problem.** The kit's headline promise is graceful degradation (fail-open cache/breaker/throttle, recovery re-probe, audit fire-and-forget). Today that path is covered by unit stubs (`_DeadRedis`) and a few integration tests — never under *sustained, randomised* fault injection: mid-flight Redis kills, latency spikes, connection resets, Postgres pool exhaustion, partial Lua failures, clock skew during a Sentinel failover.

**Fix.** A `tests/chaos/` suite (testcontainers + a fault-injection proxy such as Toxiproxy, or `pumba` against the Redis/Postgres containers) that asserts the kit's invariants hold while the backend is actively degrading: no dropped recovery, no duplicate pools (#D1), no double-count on the breaker, throttle fail-mode honoured, audit drain bounded. Run as a separate, non-blocking-then-required CI lane.

**Acceptance.** A chaos scenario that kills + revives Redis 20× under load leaves every primitive in a correct state and the recovery monitor converges; the suite is green in CI.

---

### #D13 🟡 Load / throughput benchmarks

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 3 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `in-progress` → v0.3.0

**Where:** New `benchmarks/` + a `bench` CI job

**Shipped 2026-12-02 (first slice, with #D28).** `benchmarks/run.py` measures p50/p95/p99 per call for `@resilient`, breaker, throttle and cache on memory and Redis/Valkey, plus a raw `PING`; `make bench`; numbers in `benchmarks/baseline.json`; ADR-0018. It is a stdlib timing script, not `pytest-benchmark`, which has no p95/p99. Still open: the `bench` CI job, the regression gate, and the end-to-end adapter benchmark under concurrency. Loopback numbers on a laptop moved about 2× at p95 between runs, so the gate needs a stable runner first.

**Problem.** No published throughput/latency numbers for the decorators, the throttle Lua round-trip, or the middleware stack. The global CLAUDE.md performance budget (p95 < 200 ms user-facing) is asserted nowhere and can regress silently.

**Fix.** `pytest-benchmark` micro-benchmarks for `@resilient`, breaker `call`, throttle `check` (memory + Redis), and an end-to-end adapter benchmark under concurrency (`locust` or `k6` against a sample FastAPI/Django app). Track results over time (e.g. `github-action-benchmark`) and alert on regression past a threshold.

**Acceptance.** A `bench` job publishes p50/p95/p99 for the core primitives and fails on a >X% regression vs the baseline committed in `benchmarks/baseline.json`.

---

### #D15 🟠 Native Django sync + async adapters

**Severity:** HIGH · **Impact:** 4 · **Effort:** 4 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `src/resilience_kit/adapters/django/`; ADR-0011

**Problem.** Under ASGI Django the kit's middleware is sync-capable only — Django wraps it via `sync_to_async` (the dead `__acall__` methods were removed in #A2, deferring native async to here). Every request pays a thread-pool hop. The DRF throttle now bridges onto the daemon loop (#C6) but the middleware stack and audit path do not have a native async branch.

**Fix.** Implement the documented Django async-middleware recipe (`__call__` returning an awaitable + `sync_and_async_capable` marker / `markcoroutinefunction`) so ASGI deployments run the kit natively async, WSGI stays sync, and neither pays the wrapper tax. Amend ADR-0011 with the resolution and add an ASGI integration test that asserts the async path is exercised (no `sync_to_async` on the hot path).

**Acceptance.** An ASGI Django integration test shows the kit middleware runs on the event loop without a `sync_to_async` hop; the WSGI path is unchanged.

---

### #D16 🟠 Flask + FastAPI adapters: sync/async parity

**Severity:** HIGH · **Impact:** 4 · **Effort:** 4 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0 (depends on #D7)

**Where:** `src/resilience_kit/adapters/fastapi/`; new `src/resilience_kit/adapters/flask/`; `src/resilience_kit/middleware/wsgi/`

**Problem.** FastAPI (ASGI) is async-native but its sync-endpoint story (a FastAPI `def` route) isn't documented or tested against the kit primitives. Flask (WSGI) has no adapter at all (#D7). There is no shared story for "same resilience primitives, both concurrency models."

**Fix.** Land the Flask/WSGI adapter (#D7) *and* give both adapters an explicit, tested sync **and** async surface: FastAPI sync-route bridging + the existing async path; Flask sync path + an async-view path for `flask[async]`. Share one WSGI middleware mirror of the six ASGI classes. Document the matrix (framework × sync/async) with a working example each.

**Acceptance.** A 2×2 matrix test (FastAPI/Flask × sync/async) shows request-id middleware, rate-limit headers, and `/healthz`/`/readyz` working in all four combinations.

---

### #D21 🟠 `create_health_router` for the FastAPI adapter

**Severity:** HIGH · **Impact:** 3 · **Effort:** 2 · **Priority:** 1.50 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `src/resilience_kit/adapters/fastapi/lifespan.py` (`install_health_routes`); new `health_router.py`

**Problem.** The adapter mounts fixed `/healthz` and `/readyz` backed by `health_snapshot`. The FastAPI boilerplate keeps its own 324-line `src/core/lifecycle/healthcheck.py` (`create_health_router`, DB/Redis/cache/throttle/breaker probes, auth for privileged probes) because the kit has no router factory that accepts caller-supplied checks. Search finds no `create_health_router` in the kit.

**Fix.** Add `create_health_router(checks, *, path, ...)` taking async check callables plus the kit's built-in cache, throttle and breaker probes (the boilerplate's probes call `get_cache`, `get_throttle` and the registry the same way).

**Acceptance.** The boilerplate deletes its in-tree router and keeps its tests green.

**Source:** dogfooding F2.

---

### #D22 🟡 Public shared Redis/Valkey client

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 2 · **Priority:** 1.50 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `src/resilience_kit/_redis.py`; `resilience_kit/__init__.py`

**Problem.** ADR-0017 centralised the pool in `resilience_kit._redis.get_redis_client(url)`, but the module is underscore-private. The FastAPI boilerplate keeps its own client in `src/core/utils/redis.py` for app reads (JWT blacklist), which gives two pools per process and two close paths.

**Fix.** Expose a documented public accessor (for example `resilience_kit.redis.get_client`) and have `resilience_lifespan` own its close. Keep the same single-pool guarantee.

**Acceptance.** An app reads through the kit's client; one pool per URL per process; closed once on lifespan exit.

**Source:** `fastapi_boilerplate/src/core/utils/redis.py`.

---

### #D23 🟡 CORS: exclude-list option

**Severity:** MEDIUM · **Impact:** 2 · **Effort:** 2 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `src/resilience_kit/middleware/selective_cors.py`

**Problem.** `SelectiveCorsMiddleware` is an allow-list over path prefixes. The FastAPI boilerplate needs an exclude-list (everything except some paths) on top of Starlette `CORSMiddleware`, so it skips the kit CORS layer and installs its own (`src/app.py`, comment on `install_middleware_stack`).

**Fix.** Add an `exclude_paths` mode, or document the Starlette composition recipe.

**Acceptance.** The boilerplate's exclude-list setup runs on the kit middleware with no local CORS code.

**Source:** `fastapi_boilerplate/src/app.py`.

---

### #D24 🟡 Metrics: strict cardinality mode

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 2 · **Priority:** 1.50 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `src/resilience_kit/metrics/__init__.py` (`BoundedMetricsSink`)

**Problem.** `BoundedMetricsSink` silently drops labels past the budget and emits `metrics.cardinality_exceeded`. The FastAPI boilerplate keeps a 264-line `src/core/metrics.py` whose `_assert_bounded` rejects a bad label at the call site, so CI catches programmer error that the kit would only drop at runtime.

**Fix.** Add a `strict` setting that raises in dev and test and drops in production, plus an allow-list of label names.

**Acceptance.** A test shows a forbidden label raises in strict mode and is dropped, with the counter, otherwise.

**Source:** `fastapi_boilerplate/src/core/metrics.py`.

---

### #D25 🟡 Request-id bridge as a built-in

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 2 · **Priority:** 1.50 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `resilience_kit/context.py`; `adapters/fastapi/middleware.py`

**Problem.** An app with its own request-id ContextVar needs `bind_to(...)` inside a custom 55-line middleware (`src/core/middleware/request_id_bridge.py`) installed before `install_middleware_stack`, relying on Starlette prepend order (comments in `src/app.py`). `bind_to` semantics (reset and token cleanup on exit) are documented only in the migration guide.

**Fix.** Add `install_middleware_stack(..., request_id_ctx=<ContextVar>)` that does the bridge in the right position, and a documented `bind_to` page.

**Acceptance.** The boilerplate deletes its bridge middleware; a test asserts both ContextVars match inside a request.

**Source:** dogfooding pain point 5; `fastapi_boilerplate/src/app.py`.

---

### #D29 🟡 Injectable registry and per-app lifecycle state

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 3 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `registry.py`; `recovery.py` (`monitor`); `_redis.py`; `testing/reset.py`

**Problem.** `registry`, the recovery `monitor` and the shared Redis clients are process-wide singletons. A framework that builds many app instances (tests, `create_app`) must call `reset_all_singletons_async` between them, and two apps in one process cannot hold different service config.

**Fix.** Accept an optional `ResilienceRegistry` and monitor instance per app, with the singletons as defaults. Offer a framework-neutral `start()` / `stop()` pair next to the FastAPI lifespan helper.

**Acceptance.** Two apps in one process register the same service name with different breaker config without interfering.

**Source:** code read; needed by the `fastkernel` resilience module.

---

### #D31 🟡 Cache feature gaps: get-or-set, stampede control, typed values

**Severity:** MEDIUM · **Impact:** 3 · **Effort:** 3 · **Priority:** 1.00 · **GH:** _unfiled_ · **Status:** `open` → v0.3.0

**Where:** `cache/base.py` (`AsyncCache`); `cache/redis_impl.py`

**Problem.** `AsyncCache` offers `get`, `set`, `add`, `incr`, `delete` over bytes; callers serialise (`redis_impl.py:39-41`). No get-or-set with single-flight (stampede control), no tag or prefix invalidation, no typed codec.

**Fix.** Add `get_or_set(key, factory, ttl)` with single-flight, a codec hook, and prefix invalidation. Only after a `db-connect` use case needs them.

**Acceptance.** A test shows N concurrent misses call the factory once.

**Source:** code read.

---

## Snapshot table: open features

| ID | Severity | Title | Impact | Effort | Priority | Lane | GH | Status |
|---|:---:|---|:---:|:---:|:---:|:---:|---|---|
| #D7 | 🔵 | Flask adapter | 4 | 5 | 0.80 | D | _-_ | open |
| #D8 | 🔵 | Celery adapter | 3 | 4 | 0.75 | D | _-_ | open |
| #D9 | 🔵 | doctor CLI | 3 | 5 | 0.60 | D | _-_ | open |
| #D10 | 🔵 | Hosted docs site | 3 | 4 | 0.75 | D | _-_ | open |
| #D12 | 🟡 | Chaos / fault-injection suite | 4 | 4 | 1.00 | v0.3 | _-_ | open |
| #D13 | 🟡 | Load / throughput benchmarks | 3 | 3 | 1.00 | v0.3 | _-_ | in-progress |
| #D15 | 🟠 | Native Django sync+async adapters | 4 | 4 | 1.00 | v0.3 | _-_ | open |
| #D16 | 🟠 | Flask+FastAPI sync/async parity | 4 | 4 | 1.00 | v0.3 | _-_ | open |
| #D21 | 🟠 | `create_health_router` for the FastAPI adapter | 3 | 2 | 1.50 | v0.3 | _-_ | open |
| #D22 | 🟡 | Public shared Redis/Valkey client | 3 | 2 | 1.50 | v0.3 | _-_ | open |
| #D23 | 🟡 | CORS: exclude-list option | 2 | 2 | 1.00 | v0.3 | _-_ | open |
| #D24 | 🟡 | Metrics: strict cardinality mode | 3 | 2 | 1.50 | v0.3 | _-_ | open |
| #D25 | 🟡 | Request-id bridge as a built-in | 3 | 2 | 1.50 | v0.3 | _-_ | open |
| #D29 | 🟡 | Injectable registry and per-app lifecycle state | 3 | 3 | 1.00 | v0.3 | _-_ | open |
| #D31 | 🟡 | Cache feature gaps: get-or-set, stampede control, typed values | 3 | 3 | 1.00 | v0.3 | _-_ | open |

---

## Delivery plan: W4 adoption blockers

Why: each of these is something `db-connect` or `fastapi_boilerplate` currently works around locally.

- **#D29 injectable registry.** Registry, recovery monitor and shared Redis clients are process-wide singletons (*verified*). A framework that builds many app instances needs a per-app registry and a framework-neutral `start()` and `stop()`. Done when: two apps in one process register the same service name with different config without interfering.
- **#D19 public envelope bridge.** Re-export `from_exception` from `resilience_kit.adapters`, and project `code` onto list items.
- **#D21 `create_health_router`.** Accept caller-supplied checks plus the kit's built-in probes. `fastapi_boilerplate` keeps a 324-line `healthcheck.py` because this does not exist.
- **#D22 public Redis client.** Expose the shared pool so applications stop creating a second one.

W1 to W3 and W5 are in [`KNOWN-ISSUES.md`](./KNOWN-ISSUES.md#delivery-plan). W1 (done
2026-12-02) delivered the first slice of #D13 together with #D28.

### Deferred, with revisit triggers

| Item | Why deferred | Revisit when |
|---|---|---|
| #D7 to #D10 (Flask, Celery, doctor CLI, docs site) | New surfaces, no consumer yet. | A service on that framework appears. |
| #D23 to #D25, #D31 | Found by reading, not yet needed by a use. | `db-connect` or a library needs the behaviour. |

Last updated: 2026-12-02.
