#!/usr/bin/env python3
"""Measure local runtime streaming latency through the OpenAI-compatible API.

This records time-to-first-content and total request duration. It deliberately
does not infer token counts from characters, so tokens/s is left unreported.
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
from urllib.parse import quote


def post_json(url: str, payload: dict, timeout: float):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc


def warmup(base_url: str, model: str, timeout: float) -> dict:
    with post_json(
        f"{base_url}/api/dashboard/models/{quote(model, safe='')}/warmup", {}, timeout
    ) as response:
        return json.loads(response.read().decode("utf-8"))


def measure(base_url: str, model: str, prompt: str, timeout: float) -> dict:
    payload = {
        "model": model,
        "stream": True,
        "messages": [{"role": "user", "content": prompt}],
    }
    started = time.perf_counter()
    first_content = None
    characters = 0
    with post_json(f"{base_url}/v1/chat/completions", payload, timeout) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            try:
                event = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            choices = event.get("choices") or []
            if not choices:
                continue
            content = (choices[0].get("delta") or {}).get("content")
            if isinstance(content, str) and content:
                if first_content is None:
                    first_content = time.perf_counter() - started
                characters += len(content)
    elapsed = time.perf_counter() - started
    return {
        "time_to_first_content_seconds": round(first_content, 6) if first_content is not None else None,
        "total_seconds": round(elapsed, 6),
        "output_characters": characters,
        "tokens_per_second": None,
        "note": "Token throughput omitted because this streaming API response does not provide verified token usage.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", required=True)
    parser.add_argument("--prompt", default="Explain what this model runtime does in one short paragraph.")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--warmup", action="store_true", help="Run the runtime's explicit one-token warmup first.")
    args = parser.parse_args()
    if args.runs < 1 or args.timeout <= 0:
        parser.error("--runs must be >= 1 and --timeout must be > 0")
    base_url = args.url.rstrip("/")
    warmup_result = warmup(base_url, args.model, args.timeout) if args.warmup else None
    results = [
        measure(base_url, args.model, args.prompt, args.timeout)
        for _ in range(args.runs)
    ]
    ttfc = [item["time_to_first_content_seconds"] for item in results
            if item["time_to_first_content_seconds"] is not None]
    totals = [item["total_seconds"] for item in results]
    report = {
        "model": args.model,
        "base_url": base_url,
        "runs": results,
        "summary": {
            "run_count": len(results),
            "median_time_to_first_content_seconds": round(statistics.median(ttfc), 6) if ttfc else None,
            "median_total_seconds": round(statistics.median(totals), 6),
        },
        "warmup": warmup_result,
        "tokens_per_second": None,
        "measurement_note": "Use the same model, prompt, context, device mode and machine when comparing runs. These are end-to-end HTTP timings, not isolated kernel timings.",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
