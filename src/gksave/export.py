"""익스포트 (T7, T7b) — 집계 결과를 정적 JSON/CSV로.

리더보드에는 교란 주의 라벨과 표본 경기수를 반드시 함께 노출한다(T7b).
보정하지 않은 종합선방률은 카드 성능이 아니라 그 카드를 쓰는 유저 실력이 섞인 값이므로
카드 순위가 아니라 참고용 지표임을 산출물에서 명시한다.
"""

from __future__ import annotations

import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import duckdb

from . import agg, legal, meta, playerinfo, render
from .config import MAX_USER_MATCH_PERCENT, MIN_MATCHES_GATE, SITE_URL

# 드릴다운 전용(행 클릭 시에만 쓰는) 카드 상세 필드. index.html 초기 임베드에서 빼고
# details.json 으로 분리해 첫 화면 전송량을 줄인다(render 가 클릭 때 fetch).
_DETAIL_FIELDS = ("zones", "types", "extras")


def _card_key(c: dict[str, Any]) -> str:
    """카드 유일 키 — (spid, grade). 같은 spid 다른 강화가 공존하므로 spid 만으론 부족."""
    return f"{c['gk_sp_id']}_{c['grade']}"


def _sit_summary(c: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """상황별 정렬용 요약 — 근/중거리(박스 안/밖) + 1대1·연계의 {pct, shots}.

    게임 관례대로 근거리=페널티박스 안, 중거리=박스 밖으로 가른다. 넥슨 inPenalty
    원본값을 쓰므로 좌표 거리 환산(91.7 근사)의 오차가 없다. 전부 extras 의
    *_save/*_shots 에서 뽑는다. 상세 전체는 details.json 에 있으므로 여기선
    정렬에 필요한 값만 컴팩트하게.
    """
    e = c.get("extras") or {}

    def s(pct_key: str, shots_key: str) -> dict[str, Any]:
        return {"pct": e.get(pct_key), "shots": e.get(shots_key) or 0}

    return {
        "near": s("in_pen_save", "in_pen_shots"),    # 근거리 = 박스 안
        "mid": s("out_pen_save", "out_pen_shots"),   # 중거리 = 박스 밖
        "oneone": s("unassisted_save", "unassisted_shots"),
        "assisted": s("assisted_save", "assisted_shots"),
    }


def _round(o: Any) -> Any:
    """부동소수를 4자리로 반올림(표시엔 무영향, 전송량만 절감). 중첩 dict/list 재귀."""
    if isinstance(o, float):
        return round(o, 4)
    if isinstance(o, dict):
        return {k: _round(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_round(x) for x in o]
    return o

WARNING = (
    "이 순위는 보정하지 않은 종합선방률이다. matchtype=50은 사람이 키핑하므로 이 값에는 "
    "카드 성능뿐 아니라 그 카드를 쓴 유저의 실력·수비 라인·상대 슛 난이도가 섞여 있다. "
    "따라서 카드 순위가 아니라 참고용 지표로 볼 것. 강화 자체의 효과는 grade_effect(유저 내 비교)를 볼 것. "
    "각 순위에는 표본 경기수(matches)를 함께 표기한다."
    f" 같은 집계 기간·선수·시즌·강화에서 한 유저의 경기 비중이 {MAX_USER_MATCH_PERCENT}% 이상이면 순위에서 제외한다."
)


def build_payload(
    con: duckdb.DuckDBPyConnection,
    *,
    gate: int = MIN_MATCHES_GATE,
    since: datetime | None = None,
    log: Callable[[str], None] | None = None,
) -> dict:
    log = log or (lambda _: None)
    log(f"export: 선방률·사용자 비중 집계 중 (한 유저 {MAX_USER_MATCH_PERCENT}% 이상 제외)")
    # (선수×시즌×강화단계) 단위 — 강화를 퉁치지 않는다
    leaderboard = [c for c in agg.grade_leaderboard(con, gate=gate, since=since)
                   if c["rank_eligible"]]
    eligible_keys = {(c["gk_sp_id"], c["grade"]) for c in leaderboard}
    log(f"export: 순위 대상 {len(leaderboard):,}장 · 집계 기간·유저 내 강화효과 계산 중")

    # 집계에 실제로 쓰인 창을 그대로 보여준다. since 를 빼먹으면 페이지가
    # '데이터 기간 6/1~7/10' 이라 써놓고 6/10 부터만 집계하게 된다.
    dr = con.execute(
        "SELECT min(match_date), max(match_date) FROM gk_match "
        "WHERE match_date IS NOT NULL" + (" AND match_date >= ?" if since else ""),
        [since] if since else [],
    ).fetchone()
    date_range = {
        "min": dr[0].date().isoformat() if dr and dr[0] else None,
        "max": dr[1].date().isoformat() if dr and dr[1] else None,
    }

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "gate_min_matches": gate,
        "since": since.isoformat() if since else None,
        "date_range": date_range,
        "total_collected_matches": con.execute("SELECT count(*) FROM raw_match").fetchone()[0],
        "warning": WARNING,
        "leaderboard_count": len(leaderboard),
        "leaderboard": leaderboard,
        "grade_effect": agg.within_ouid_grade_effect(con, since=since),
    }
    # 순위 추이 — 롤링 창을 3일 간격으로 소급 샘플링한 카드별 원자료.
    # 창 길이를 export 창(since~지금)과 같게 맞춰야 마지막 점이 위 leaderboard 와
    # 같은 창이 되어, 목록의 현재 순위와 추이의 끝점이 어긋나지 않는다.
    #
    # since 가 없으면(창 없이 전체 기간 집계) 추이를 만들지 않는다. 그 경우
    # "최근 창 순위 − 전체 기간 순위" 를 빼는 꼴이 되어 델타가 거짓말을 한다.
    # 빈 trend 는 화면에서 뱃지·차트가 조용히 빠지는 것으로 처리된다.
    if since is None:
        payload["trend"] = {}
    else:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        payload["trend"] = agg.rank_timeseries(
            con, gate=gate, window_days=(now - since).days, end=now, log=log,
        )
        eligible_trend_keys = {f"{sp_id}_{grade}" for sp_id, grade in eligible_keys}
        payload["trend"]["cards"] = {
            k: v for k, v in payload["trend"]["cards"].items()
            if k in eligible_trend_keys
        }
    gsax, combinations = agg.export_rankings(
        con, eligible_keys=eligible_keys, gate=gate, since=since, log=log,
    )
    payload["gsax"] = gsax
    payload["defense"] = {
        "generated_at": payload["generated_at"],
        "date_range": date_range,
        "gate_min_matches": gate,
        "min_users": 5,
        "combinations": combinations,
    }

    # 리더보드 카드에 GSAx 붙이기 (같은 (sp_id, 강화) 키로) → 동일선수·페이지에서도 반영
    gsax_by = {(g["gk_sp_id"], g["grade"]): g for g in gsax}
    for c in leaderboard:
        gk = gsax_by.get((c["gk_sp_id"], c["grade"]))
        c["gsax"] = gk["gsax"] if gk else None
        c["gsax_per_shot"] = gk["gsax_per_shot"] if gk else None

    # 카드별 거리 존별·타입별 (대량 집계 2쿼리) → 각 카드에 첨부(페이지 드릴다운용)
    log("export: 거리 구간별 선방률 집계 중")
    zones_all = agg.zone_breakdown_all(con, since=since)
    log("export: 슛 타입별 선방률 집계 중")
    types_all = agg.type_breakdown_all(con, since=since)
    log("export: 상황별 선방률·추가 통계 집계 중")
    extras_all = agg.card_extras_all(con, since=since)
    for c in leaderboard:
        key = (c["gk_sp_id"], c["grade"])
        c["zones"] = zones_all.get(key, [])
        c["types"] = types_all.get(key, [])
        c["extras"] = extras_all.get(key, {})

    # 선수 부가정보(급여·기본OVR·키·몸무게·체형)와 시즌 엠블럼 붙이기 — 있는 카드만
    log("export: 선수·시즌·수비수 정보 연결 중")
    playerinfo.attach_info(con, leaderboard)
    playerinfo.attach_season_img(con, leaderboard)
    playerinfo.attach_bio(con, leaderboard)   # 국가·클럽 (pid 매칭)
    playerinfo.attach_trait(con, leaderboard)   # 특성 (spid 매칭)

    # 메타 캐시가 있으면 선수명·시즌 붙이고 동일선수 시즌 비교표 추가
    if meta.has_meta(con):
        meta.enrich(con, leaderboard)
        meta.enrich(con, gsax)
        payload["same_player"] = meta.same_player_view(leaderboard)
        # 동일선수 비교 표에도 급여·시즌 엠블럼을 붙인다. 모든 그룹 카드를 한 번에 모아
        # attach 를 1회만 호출한다(그룹마다 부르면 player_info 전체 스캔이 그룹수만큼 반복).
        sp_cards = [c for g in payload["same_player"] for c in g.get("cards", [])]
        playerinfo.attach_info(con, sp_cards)
        playerinfo.attach_season_img(con, sp_cards)
        playerinfo.attach_bio(con, sp_cards)
        playerinfo.attach_trait(con, sp_cards)
    defense_ids = {r[k] for r in payload["defense"]["combinations"]
                   for k in ("cb1_sp_id", "cb2_sp_id")}
    defenders = [{"gk_sp_id": sp_id} for sp_id in sorted(defense_ids)]
    meta.enrich(con, defenders)
    playerinfo.attach_info(con, defenders)
    playerinfo.attach_season_img(con, defenders)
    playerinfo.attach_bio(con, defenders)
    payload["defense"]["defenders"] = {
        str(c["gk_sp_id"]): {k: c[k] for k in ("player_name", "season_id", "season_name", "season_img", "info", "bio")}
        for c in defenders
    }
    return payload


def export(
    con: duckdb.DuckDBPyConnection,
    out_dir: Path,
    *,
    gate: int = MIN_MATCHES_GATE,
    since: datetime | None = None,
    log: Callable[[str], None] | None = None,
) -> dict:
    log = log or (lambda _: None)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = build_payload(con, gate=gate, since=since, log=log)
    log("export: JSON·CSV 파일 저장 중")

    # 데이터 export(전체, 다운로드용) — 페이지가 로드하는 파일은 아니다.
    (out_dir / "leaderboard.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 페이지 경량화: 드릴다운 상세를 details.json 으로 분리하고 index.html 엔 slim 만 임베드.
    details = {
        _card_key(c): _round({f: c.get(f) for f in _DETAIL_FIELDS})
        for c in payload["leaderboard"]
    }
    (out_dir / "details.json").write_text(
        json.dumps(details, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    slim = dict(payload)
    (out_dir / "defense.json").write_text(
        json.dumps(_round(payload["defense"]), ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    slim.pop("defense")
    slim["leaderboard"] = _round([
        {**{k: v for k, v in c.items() if k not in _DETAIL_FIELDS}, "sit": _sit_summary(c)}
        for c in payload["leaderboard"]
    ])
    slim["same_player"] = _round(payload.get("same_player", []))

    # CSV (평면). 빈 리더보드도 헤더는 남긴다.
    with (out_dir / "leaderboard.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank", "gk_sp_id", "player_name", "season_id", "season_name",
                    "grade", "matches", "saves", "goals", "save_pct"])
        for c in payload["leaderboard"]:
            pct = "" if c["save_pct"] is None else f"{c['save_pct']:.4f}"
            w.writerow([
                c["rank"], c["gk_sp_id"], c.get("player_name", ""),
                c.get("season_id", ""), c.get("season_name", ""),
                c.get("grade", ""), c["matches"], c["saves"], c["goals"], pct,
            ])

    # 공개용 정적 HTML — slim(상세 제외) 임베드. 드릴다운 상세는 details.json 을 클릭 시 fetch.
    # (file:// 직접 열기는 fetch 차단 → 로컬 확인은 `python3 -m http.server` 로.)
    log("export: HTML 생성·저장 중")
    shutil.copytree(render.MAKER_DIR, out_dir / "player-maker", dirs_exist_ok=True)
    (out_dir / "index.html").write_text(render.build_html(slim), encoding="utf-8")
    legal_pages = legal.pages()
    for slug, html in legal_pages.items():
        (out_dir / f"{slug}.html").write_text(html, encoding="utf-8")
    (out_dir / "ads.txt").write_text(
        f"google.com, {render.ADSENSE_PUBLISHER_ID}, DIRECT, f08c47fec0942fa0\n",
        encoding="utf-8",
    )

    # 홈의 lastmod만 경기 통계 export 시각을 따른다.
    lastmod = str(payload.get("generated_at", ""))[:10]
    legal_urls = "".join(f"  <url><loc>{SITE_URL}{slug}</loc></url>\n" for slug in legal_pages)
    (out_dir / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url>\n    <loc>{SITE_URL}</loc>\n"
        f"    <lastmod>{lastmod}</lastmod>\n"
        "    <changefreq>daily</changefreq>\n    <priority>1.0</priority>\n"
        f"  </url>\n{legal_urls}</urlset>\n",
        encoding="utf-8",
    )

    log(f"export: 산출물 저장 완료 · 순위 대상 {payload['leaderboard_count']:,}장")
    return payload
