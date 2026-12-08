# -*- coding: utf-8 -*-
"""轻量 HTTP 压测：只打只读接口，不创建面试、不调用模型。

    python tools/load_test.py
    python tools/load_test.py --url http://127.0.0.1:8000/readyz --concurrency 20 --seconds 15
"""
import argparse
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def _worker(url: str, deadline: float, timeout: float) -> tuple[list[float], list[str]]:
    latencies: list[float] = []
    errors: list[str] = []
    while time.monotonic() < deadline:
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                response.read()
        except urllib.error.HTTPError as error:
            errors.append(f"HTTP {error.code}")
        except Exception as error:                     # noqa: BLE001 - 压测只记录失败
            errors.append(type(error).__name__)
        else:
            latencies.append((time.perf_counter() - started) * 1000)
    return latencies, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="轻量 HTTP 压测")
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/health")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--timeout", type=float, default=5)
    args = parser.parse_args()

    concurrency = max(1, args.concurrency)
    seconds = max(0.5, args.seconds)
    deadline = time.monotonic() + seconds
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(
            lambda _: _worker(args.url, deadline, args.timeout), range(concurrency)))

    latencies = [value for batch, _ in results for value in batch]
    errors = [value for _, batch in results for value in batch]
    elapsed = max(time.perf_counter() - started, 0.001)
    total = len(latencies) + len(errors)

    print(f"URL: {args.url}")
    print(f"并发 {concurrency}，{seconds:.1f}s，总请求 {total}，"
          f"成功 {len(latencies)}，失败 {len(errors)}")
    print(f"吞吐 {total / elapsed:.1f} req/s")
    if latencies:
        ordered = sorted(latencies)
        def pct(p: float) -> float:
            index = min(len(ordered) - 1, int(len(ordered) * p))
            return ordered[index]
        print(f"延迟 ms: p50 {statistics.median(ordered):.1f}  "
              f"p95 {pct(0.95):.1f}  p99 {pct(0.99):.1f}  max {ordered[-1]:.1f}")
    if errors:
        counts: dict[str, int] = {}
        for error in errors:
            counts[error] = counts.get(error, 0) + 1
        print("失败分布:", ", ".join(f"{key}×{value}" for key, value in sorted(counts.items())))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
