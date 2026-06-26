#!/usr/bin/env python3
"""Claude Code 로컬 사용 기록(JSONL)을 읽어 월별 토큰 사용량 추이를 집계한다.

Claude Code CLI 는 세션별 대화를 `~/.claude/projects/<encoded-cwd>/<session>.jsonl`
형태로 저장하며, 각 assistant 메시지 라인에 `message.usage` 토큰 정보가 들어있다.
이 스크립트는 그 파일들을 모아 월(YYYY-MM)별로 토큰을 합산하고 표/막대그래프로 보여준다.

사용 예:
    python3 scripts/claude-token-usage.py                # 올해 월별 추이
    python3 scripts/claude-token-usage.py --year 2025    # 특정 연도
    python3 scripts/claude-token-usage.py --all          # 전체 기간(모든 연도)
    python3 scripts/claude-token-usage.py --by-model     # 모델별로 분리
    python3 scripts/claude-token-usage.py --json         # JSON 출력
    python3 scripts/claude-token-usage.py --dir <경로>   # JSONL 디렉토리 직접 지정

이 환경(Claude Code on the web)은 컨테이너가 매번 새로 생성되므로 과거 기록이 없다.
실제 추이를 보려면 본인 PC 에서 이 스크립트를 실행하라.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

# usage 안에서 합산할 토큰 필드
TOKEN_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)


def default_dir() -> Path:
    return Path(os.path.expanduser("~/.claude/projects"))


def iter_usage_records(root: Path):
    """(month: 'YYYY-MM', model: str, usage: dict, uuid: str) 를 순회한다."""
    files = sorted(root.rglob("*.jsonl"))
    for fp in files:
        try:
            fh = fp.open("r", encoding="utf-8")
        except OSError:
            continue
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                msg = obj.get("message")
                if not isinstance(msg, dict):
                    continue
                usage = msg.get("usage")
                if not isinstance(usage, dict):
                    continue
                ts = obj.get("timestamp")
                if not ts:
                    continue
                # ISO8601 (…Z) → month 키
                month = str(ts)[:7]  # 'YYYY-MM'
                if len(month) != 7 or month[4] != "-":
                    continue
                model = msg.get("model") or "unknown"
                uuid = obj.get("uuid") or obj.get("requestId") or ""
                yield month, model, usage, uuid


def aggregate(root: Path, year: int | None, by_model: bool):
    # key = (month) 또는 (month, model)
    totals: dict = defaultdict(lambda: defaultdict(int))
    seen: set = set()
    file_count = len(list(root.rglob("*.jsonl")))

    for month, model, usage, uuid in iter_usage_records(root):
        if year is not None and not month.startswith(f"{year}-"):
            continue
        # 동일 메시지 중복 집계 방지 (resume 시 같은 uuid 가 여러 파일에 존재 가능)
        dedup_key = (uuid, month) if uuid else None
        if dedup_key is not None:
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

        key = (month, model) if by_model else month
        bucket = totals[key]
        for f in TOKEN_FIELDS:
            v = usage.get(f) or 0
            if isinstance(v, int):
                bucket[f] += v
        bucket["messages"] += 1

    return totals, file_count


def fmt(n: int) -> str:
    return f"{n:,}"


def grand_total(bucket: dict) -> int:
    return sum(bucket.get(f, 0) for f in TOKEN_FIELDS)


def render_table(totals: dict, by_model: bool):
    if not totals:
        return ["(해당 기간에 집계할 사용 기록이 없습니다.)"]

    lines = []
    if by_model:
        keys = sorted(totals.keys())  # (month, model)
        header = f"{'월':<9} {'모델':<22} {'input':>14} {'output':>14} {'cache_w':>14} {'cache_r':>14} {'합계':>16} {'msgs':>7}"
        lines.append(header)
        lines.append("-" * len(header))
        for month, model in keys:
            b = totals[(month, model)]
            lines.append(
                f"{month:<9} {model:<22} {fmt(b.get('input_tokens',0)):>14} "
                f"{fmt(b.get('output_tokens',0)):>14} {fmt(b.get('cache_creation_input_tokens',0)):>14} "
                f"{fmt(b.get('cache_read_input_tokens',0)):>14} {fmt(grand_total(b)):>16} {b.get('messages',0):>7}"
            )
    else:
        keys = sorted(totals.keys())  # month
        header = f"{'월':<9} {'input':>14} {'output':>14} {'cache_w':>14} {'cache_r':>14} {'합계':>16} {'msgs':>7}"
        lines.append(header)
        lines.append("-" * len(header))
        for month in keys:
            b = totals[month]
            lines.append(
                f"{month:<9} {fmt(b.get('input_tokens',0)):>14} {fmt(b.get('output_tokens',0)):>14} "
                f"{fmt(b.get('cache_creation_input_tokens',0)):>14} {fmt(b.get('cache_read_input_tokens',0)):>14} "
                f"{fmt(grand_total(b)):>16} {b.get('messages',0):>7}"
            )
    return lines


def render_chart(totals: dict):
    """월별 총 토큰 막대그래프 (by_model 아닐 때만)."""
    months = sorted(totals.keys())
    if not months:
        return []
    vals = {m: grand_total(totals[m]) for m in months}
    peak = max(vals.values()) or 1
    width = 40
    lines = ["", "월별 총 토큰 추이 (input+output+cache):", ""]
    for m in months:
        bar = "█" * max(1, round(vals[m] / peak * width)) if vals[m] else ""
        lines.append(f"  {m}  {bar:<{width}} {fmt(vals[m])}")
    return lines


def main(argv=None):
    p = argparse.ArgumentParser(description="Claude Code 월별 토큰 사용량 집계")
    p.add_argument("--dir", type=str, default=None, help="JSONL 디렉토리 (기본: ~/.claude/projects)")
    p.add_argument("--year", type=int, default=None, help="집계 연도 (기본: 올해)")
    p.add_argument("--all", action="store_true", help="모든 연도 집계")
    p.add_argument("--by-model", action="store_true", help="모델별로 분리 집계")
    p.add_argument("--json", action="store_true", help="JSON 으로 출력")
    args = p.parse_args(argv)

    root = Path(os.path.expanduser(args.dir)) if args.dir else default_dir()
    year = None if args.all else (args.year if args.year is not None else dt.date.today().year)

    if not root.exists():
        print(f"[경고] 디렉토리가 없습니다: {root}", file=sys.stderr)
        print("Claude Code CLI 를 한 번이라도 실행한 PC 에서 돌려야 기록이 존재합니다.", file=sys.stderr)
        return 1

    totals, file_count = aggregate(root, year, args.by_model)

    if args.json:
        out = {}
        for k, b in totals.items():
            kk = "|".join(k) if isinstance(k, tuple) else k
            out[kk] = {**{f: b.get(f, 0) for f in TOKEN_FIELDS},
                       "total": grand_total(b), "messages": b.get("messages", 0)}
        print(json.dumps({"scope": ("all" if args.all else year), "files": file_count,
                          "data": out}, ensure_ascii=False, indent=2))
        return 0

    scope = "전체 기간" if args.all else f"{year}년"
    print(f"■ Claude Code 토큰 사용량 — {scope}")
    print(f"  소스: {root}  (JSONL {file_count}개)")
    print()
    for line in render_table(totals, args.by_model):
        print(line)
    if not args.by_model:
        for line in render_chart(totals):
            print(line)

    # 전체 합계
    agg = defaultdict(int)
    for b in totals.values():
        for f in TOKEN_FIELDS:
            agg[f] += b.get(f, 0)
    if totals:
        print()
        print(f"총합  input={fmt(agg['input_tokens'])}  output={fmt(agg['output_tokens'])}  "
              f"cache_w={fmt(agg['cache_creation_input_tokens'])}  cache_r={fmt(agg['cache_read_input_tokens'])}  "
              f"= {fmt(sum(agg.values()))} tokens")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
