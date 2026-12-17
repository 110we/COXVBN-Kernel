#!/usr/bin/env python3
"""Run a bounded HTTP load test against a COXVBN AI Runtime instance."""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import statistics
import time
import urllib.error
import urllib.request


def get_json(url: str, timeout: float) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(url: str, payload: dict, timeout: float) -> dict:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return round(ordered[index], 6)


def one_request(base_url: str, model: str, prompt: str, timeout: float) -> dict:
    started = time.perf_counter()
    try:
        result = post_json(
            f"{base_url}/api/generate",
            {"model": model, "prompt": prompt, "stream": False},
            timeout,
        )
        return {
            "ok": isinstance(result.get("response"), str),
            "latency_seconds": time.perf_counter() - started,
            "error": None,
        }
    except (OSError, ValueError, RuntimeError, urllib.error.URLError) as exc:
        return {
            "ok": False,
            "latency_seconds": time.perf_counter() - started,
            "error": str(exc),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", required=True)
    parser.add_argument("--prompt", default="Reply with a short status message.")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=600)
    args = parser.parse_args()
    if args.requests < 1 or args.concurrency < 1 or args.timeout <= 0:
        parser.error("--requests and --concurrency must be >= 1; --timeout must be > 0")

    base_url = args.url.rstrip("/")
    before = get_json(f"{base_url}/api/dashboard/status", min(args.timeout, 10))
    runtime_before = get_json(f"{base_url}/api/runtime", min(args.timeout, 10))
    started = time.perf_counter()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [
            pool.submit(one_request, base_url, args.model, args.prompt, args.timeout)
            for _ in range(args.requests)
        ]
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())
    elapsed = time.perf_counter() - started
    after = get_json(f"{base_url}/api/dashboard/status", min(args.timeout, 10))
    latencies = [item["latency_seconds"] for item in results]
    successes = sum(item["ok"] for item in results)
    report = {
        "model": args.model,
        "base_url": base_url,
        "requested_requests": args.requests,
        "concurrency": args.concurrency,
        "elapsed_seconds": round(elapsed, 4),
        "successful_requests": successes,
        "failed_requests": len(results) - successes,
        "error_rate": round((len(results) - successes) / len(results), 6),
        "requests_per_second": round(successes / elapsed, 4) if elapsed else None,
        "latency_seconds": {
            "min": round(min(latencies), 6) if latencies else None,
            "median": round(statistics.median(latencies), 6) if latencies else None,
            "p95": percentile(latencies, 0.95),
            "p99": percentile(latencies, 0.99),
            "max": round(max(latencies), 6) if latencies else None,
        },
        "process_rss_bytes": {
            "before": before.get("process", {}).get("memory_rss_bytes"),
            "after": after.get("process", {}).get("memory_rss_bytes"),
        },
        "runtime_device_before": runtime_before.get("device"),
        "runtime_device_after": get_json(f"{base_url}/api/runtime", min(args.timeout, 10)).get("device"),
        "service_metrics_after": after.get("metrics"),
        "errors_sample": [item["error"] for item in results if item["error"]][:10],
        "note": "RSS is process-wide, not per-model allocation. Run CPU and GPU tests separately with the same model, prompt, context, request count and concurrency; compare the reported actual device placement.",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if successes == len(results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
