#!/usr/bin/env python3
"""Build and verify a compact candidate without modifying the input DB."""

from __future__ import annotations

import argparse
import os
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb

from .config import RAW_PAYLOAD_RETENTION_DAYS
from .db import RAW_PAYLOAD_EXPIRED, SCHEMA

GIB = 2**30
FREE_FLOOR = 8 * GIB
KEYED_MATCH_TABLES = {"raw_match", "defense_match"}
DATED_TABLES = KEYED_MATCH_TABLES | {"gk_match", "shot"}
EXPIRED = RAW_PAYLOAD_EXPIRED


def _attach(con, path: Path, alias: str, *, read_only: bool = False) -> None:
    literal = "'" + str(path).replace("'", "''") + "'"
    mode = " (READ_ONLY)" if read_only else ""
    con.execute(f"ATTACH {literal} AS {alias}{mode}")


def _columns(con, catalog: str) -> dict[str, dict[str, str]]:
    tables: dict[str, dict[str, str]] = {}
    for table, column, kind in con.execute("""
        SELECT table_name, column_name, data_type FROM duckdb_columns()
        WHERE database_name = ? AND schema_name = 'main' AND NOT internal
          AND table_oid IN (SELECT table_oid FROM duckdb_tables() WHERE database_name = ?)
        ORDER BY table_name, column_index
    """, [catalog, catalog]).fetchall():
        tables.setdefault(table, {})[column] = kind
    return tables


def _ranges(con, table: str):
    if table in KEYED_MATCH_TABLES:
        # Keep each transaction in a contiguous region of the match ID index.
        prefixes = [row[0] for row in con.execute(f"""
            SELECT DISTINCT left(match_id, 4) FROM source.main.{table} ORDER BY 1
        """).fetchall()]
        for low, high in zip(prefixes, prefixes[1:]):
            yield "match_id >= ? AND match_id < ?", [low, high]
        if prefixes:
            yield "match_id >= ?", [prefixes[-1]]
        return

    (last,) = con.execute(f"SELECT max(rowid) FROM source.main.{table}").fetchone()
    step = 16_000_000 if table in DATED_TABLES else 1_000_000
    for start in range(0, 0 if last is None else last + 1, step):
        yield "rowid >= ? AND rowid < ?", [start, start + step]


def _fingerprint(con, table: str, fields: str, *, monthly: bool = False, where="TRUE", params=()):
    month = "date_trunc('month', match_date) AS month, " if monthly else ""
    grouping = "GROUP BY 1 ORDER BY 1 NULLS FIRST" if monthly else ""
    return con.execute(f"""
        SELECT {month} count(*), sum(h), bit_xor(h)
        FROM (SELECT {'match_date, ' if monthly else ''} hash(row({fields})) AS h
              FROM {table} WHERE {where}) hashed
        {grouping}
    """, params).fetchall()


def _verify(con, tables, cutoff, log) -> None:
    for table, columns in tables.items():
        fields = ", ".join(column for column in columns if (table, column) != ("raw_match", "payload"))
        monthly = table in DATED_TABLES
        expected = _fingerprint(con, f"source.main.{table}", fields, monthly=monthly)
        actual = _fingerprint(con, f"target.main.{table}", fields, monthly=monthly)
        if actual != expected:
            raise RuntimeError(f"행 수 또는 전체 컬럼 해시 불일치: {table}")
        log(f"[검증] {table} · {sum(row[int(monthly)] for row in actual):,}행 일치")

    expected = _fingerprint(con, "source.main.raw_match", "match_id, payload",
                            where=f"({EXPIRED}) IS NOT TRUE AND payload IS NOT NULL", params=[cutoff])
    actual = _fingerprint(con, "target.main.raw_match", "match_id, payload",
                          where="payload IS NOT NULL")
    (invalid,) = con.execute(f"""
        SELECT count(*) FROM target.main.raw_match
        WHERE (({EXPIRED}) AND payload IS NOT NULL)
           OR (parsed_at IS NULL AND payload IS NULL)
    """, [cutoff]).fetchone()
    if actual != expected or invalid:
        raise RuntimeError("원본 보존 범위 또는 BLOB 해시 불일치")
    log(f"[검증] 보존한 경기 원본 {actual[0][0]:,}건의 BLOB 해시 일치")


def compact(source: Path, target: Path, cutoff: datetime, *, min_free: int = FREE_FLOOR, log=print) -> None:
    source, target = source.resolve(strict=True), target.absolute()
    if not source.is_file() or cutoff.tzinfo is not None:
        raise ValueError("원본 DB 파일과 timezone 없는 UTC 기준 시각이 필요합니다.")
    if source.with_name(source.name + ".wal").exists():
        raise RuntimeError("원본 DB의 WAL이 남아 있습니다. 수집·빌드를 종료하고 상태를 확인하세요.")

    def check_space(directory: Path) -> None:
        if shutil.disk_usage(directory).free < min_free:
            raise RuntimeError(f"남은 디스크 공간이 {min_free / GIB:.1f} GiB 미만입니다.")

    check_space(target.parent.parent)
    # A fresh private directory keeps any interrupted output isolated from the live path.
    target.parent.mkdir(mode=0o700)
    spill = target.parent / "spill"
    config = {"threads": 2, "memory_limit": "5GB", "max_temp_directory_size": "2GB",
              "temp_directory": str(spill), "preserve_insertion_order": True}
    with duckdb.connect(config=config) as con:
        _attach(con, source, "source", read_only=True)
        _attach(con, target, "target")
        con.execute("USE target")
        con.execute(SCHEMA)
        con.execute("USE memory")
        tables = _columns(con, "target")
        if _columns(con, "source") != tables:
            raise RuntimeError("원본과 대상의 테이블 또는 컬럼 구성이 다릅니다.")
        log(f"[시작] UTC {cutoff.isoformat()} 이전 파싱 완료 원본 만료")

        for table, columns in tables.items():
            names = ", ".join(columns)
            fields = ", ".join("NULL::BLOB" if name == "payload" else name for name in columns)
            insert = f"INSERT INTO target.main.{table} ({names}) SELECT"
            base = f"FROM source.main.{table} WHERE"
            started = time.monotonic()
            for batch, (where, params) in enumerate(_ranges(con, table), 1):
                check_space(target.parent)
                con.execute("BEGIN")
                try:
                    if table == "raw_match":
                        con.execute(f"{insert} {fields} {base} ({where}) AND ({EXPIRED})", [*params, cutoff])
                        con.execute(f"{insert} {names} {base} ({where}) AND ({EXPIRED}) IS NOT TRUE", [*params, cutoff])
                    else:
                        con.execute(f"{insert} {names} {base} {where}", params)
                    con.execute("COMMIT")
                except BaseException:
                    con.rollback()
                    raise
                con.execute("CHECKPOINT target")
                if batch % 4 == 0 and table in KEYED_MATCH_TABLES:
                    con.execute("DETACH target")
                    _attach(con, target, "target")
                if batch % 8 == 0:
                    log(f"[복사 중] {table} · {batch} 배치 · 후보 {target.stat().st_size / GIB:.1f} GiB")
            log(f"[복사] {table} · {time.monotonic() - started:.1f}초")
        con.execute("CHECKPOINT target")
        con.execute("DETACH target")
        _attach(con, target, "target", read_only=True)
        _verify(con, tables, cutoff, log)
        check_space(target.parent)
    log(f"[완료] 후보 DB {target.stat().st_size / GIB:.2f} GiB · 구조 검증 통과")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path, help="새 디렉터리 아래에 둘 후보 DB 경로")
    args = parser.parse_args()
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=RAW_PAYLOAD_RETENTION_DAYS)
    os.umask(0o077)
    try:
        compact(args.source, args.target, cutoff, log=lambda msg: print(msg, flush=True))
    except duckdb.Error as exc:
        # DuckDB's error text can contain identifiers from constraint violations.
        raise SystemExit(f"DuckDB 이관 실패 ({type(exc).__name__}). 원본은 읽기 전용입니다.") from None
    except (OSError, RuntimeError, ValueError) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
