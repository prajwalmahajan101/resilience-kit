#!/usr/bin/env python3
"""Per-call overhead of the kit's primitives against a bare coroutine call.

Each scenario awaits one operation ``--iterations`` times on a single event
loop, timing every call with ``time.perf_counter_ns``. The report gives
p50 / p95 / p99 per scenario and the overhead over the ``bare`` baseline at
the same percentile. Subtracting percentiles is an approximation; it is
close enough to size the cost and compare backends.

Redis scenarios run only with ``--redis-url`` (or ``RESILIENCE_BENCH_REDIS_URL``).
``redis_ping`` is one raw round trip, the unit the Redis breaker's cost is
measured in (``is_available`` + ``record_*`` = two Lua round trips).

Usage::

    uv run python benchmarks/run.py --redis-url redis://localhost:6379/0
    uv run python benchmarks/run.py --redis-url ... --write benchmarks/baseline.json

pytest-benchmark is not used: it reports quartiles, not p95 / p99.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import statistics
import sys
import time
from collections.abc import Awaitable, Callable
from typing import Any

import redis
import redis.asyncio as aioredis

from resilience_kit.cache.memory_impl import InMemoryAsyncCache
from resilience_kit.cache.redis_impl import RedisAsyncCache
from resilience_kit.circuit_breaker.memory_impl import InMemoryAsyncBreaker
from resilience_kit.circuit_breaker.redis_impl import RedisAsyncBreaker
from resilience_kit.decorators import resilient
from resilience_kit.testing import reset_all_singletons_async
from resilience_kit.throttle.base import Rate
from resilience_kit.throttle.memory_impl import InMemoryAsyncThrottle
from resilience_kit.throttle.redis_impl import RedisAsyncThrottle

_Op = Callable[[], Awaitable[Any]]
_Factory = Callable[[], Awaitable[_Op]]
_QUANTILES = (50, 95, 99)
# Large enough that the bench never hits the limit and measures the allow path.
_RATE = Rate(count=10**9, per_seconds=1.0)


async def _noop() -> int:
    return 1


async def _measure(op: _Op, iterations: int, warmup: int) -> list[int]:
    for _ in range(warmup):
        await op()
    samples = [0] * iterations
    for i in range(iterations):
        start = time.perf_counter_ns()
        await op()
        samples[i] = time.perf_counter_ns() - start
    return samples


def _percentiles(samples: list[int]) -> dict[str, float]:
    cuts = statistics.quantiles(samples, n=100, method="inclusive")
    return {f"p{q}": round(cuts[q - 1] / 1000, 2) for q in _QUANTILES}


def _resilient_factory(service: str, redis_url: str | None) -> _Factory:
    """Build ``@resilient(service)`` around ``_noop`` on the chosen backend.

    The decorator resolves its breaker on the first call from the current
    settings, so the factory runs immediately before its own measurement.
    """

    async def make() -> _Op:
        await reset_all_singletons_async()
        if redis_url is None:
            os.environ.pop("RESILIENCE_REDIS_URL", None)
            os.environ["RESILIENCE_BACKEND"] = "memory"
        else:
            os.environ["RESILIENCE_REDIS_URL"] = redis_url
            os.environ["RESILIENCE_BACKEND"] = "redis"
        return resilient(service)(_noop)

    return make


def _ready(op: _Op) -> _Factory:
    async def make() -> _Op:
        return op

    return make


async def _scenarios(redis_url: str | None) -> list[tuple[str, _Factory]]:
    breaker = InMemoryAsyncBreaker(name="bench-mem")
    throttle = InMemoryAsyncThrottle()
    cache = InMemoryAsyncCache()
    await cache.set("k", b"v")
    ops: list[tuple[str, _Factory]] = [
        ("bare", _ready(_noop)),
        ("breaker_memory", _ready(lambda: breaker.call(_noop))),
        ("resilient_memory", _resilient_factory("bench-res-mem", None)),
        ("throttle_memory", _ready(lambda: throttle.check("k", _RATE))),
        ("cache_get_memory", _ready(lambda: cache.get("k"))),
        ("cache_set_memory", _ready(lambda: cache.set("k", b"v"))),
    ]
    if redis_url is None:
        return ops
    client = aioredis.Redis.from_url(redis_url)
    await client.flushdb()
    r_breaker = RedisAsyncBreaker(name="bench-redis", redis_client=client)
    r_throttle = RedisAsyncThrottle(redis_client=client)
    r_cache = RedisAsyncCache(redis_client=client)
    await r_cache.set("k", b"v")
    ops += [
        ("redis_ping", _ready(client.ping)),
        ("breaker_redis", _ready(lambda: r_breaker.call(_noop))),
        ("throttle_redis", _ready(lambda: r_throttle.check("k", _RATE))),
        ("cache_get_redis", _ready(lambda: r_cache.get("k"))),
        ("cache_set_redis", _ready(lambda: r_cache.set("k", b"v"))),
        ("resilient_redis", _resilient_factory("bench-res-redis", redis_url)),
    ]
    return ops


def _redis_version(redis_url: str) -> str:
    info: dict[str, Any] = redis.Redis.from_url(redis_url).info("server")
    server = "valkey" if "valkey_version" in info else "redis"
    return f"{server} {info.get('valkey_version', info['redis_version'])}"


async def _run(args: argparse.Namespace) -> dict[str, Any]:
    results: dict[str, dict[str, float]] = {}
    for name, factory in await _scenarios(args.redis_url):
        op = await factory()
        results[name] = _percentiles(await _measure(op, args.iterations, args.warmup))
    bare = results["bare"]
    for row in results.values():
        for q in _QUANTILES:
            row[f"overhead_p{q}"] = round(row[f"p{q}"] - bare[f"p{q}"], 2)
    return {
        "unit": "microseconds",
        "iterations": args.iterations,
        "warmup": args.warmup,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "backend_server": _redis_version(args.redis_url) if args.redis_url else None,
        "results": results,
    }


def _print(report: dict[str, Any]) -> None:
    head = ["scenario", *(f"p{q}" for q in _QUANTILES), *(f"+p{q}" for q in _QUANTILES)]
    print(f"{report['backend_server'] or 'memory only'}, {report['iterations']} calls, µs")
    print("".join(f"{h:>18}" for h in head))
    for name, row in report["results"].items():
        cells = [row[f"p{q}"] for q in _QUANTILES] + [row[f"overhead_p{q}"] for q in _QUANTILES]
        print(f"{name:>18}" + "".join(f"{c:>18.2f}" for c in cells))


def main() -> int:
    """Run every scenario, print the table and optionally write JSON.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--redis-url", default=os.environ.get("RESILIENCE_BENCH_REDIS_URL"))
    parser.add_argument("--iterations", type=int, default=20_000)
    parser.add_argument("--warmup", type=int, default=2_000)
    parser.add_argument("--write", help="Write the JSON report to this path.")
    args = parser.parse_args()
    report = asyncio.run(_run(args))
    _print(report)
    if args.write:
        with open(args.write, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
