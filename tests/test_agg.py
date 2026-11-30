"""집계 테스트: 게이트 경계, 0나눗셈, within-ouid."""


import pytest

from gksave import agg
from gksave.codec import encode_payload
from gksave.db import connect_memory


def _insert(con, detail):
    con.execute(
        "INSERT INTO raw_match (match_id, payload) VALUES (?, ?)",
        [detail["matchId"], encode_payload(detail)],
    )


def _match(match_id, u_ouid, u_sp_id, u_grade, saves, goals,
           o_ouid="O", o_sp_id=600, o_grade=10):
    """U(GK u_sp_id/u_grade)가 상대 O의 유효슛 saves선방+goals실점을 마주하는 2팀 매치."""
    return {
        "matchId": match_id,
        "matchType": 50,
        "matchInfo": [
            {"ouid": u_ouid, "player": [{"spId": u_sp_id, "spPosition": 0, "spGrade": u_grade}],
             "shootDetail": []},
            {"ouid": o_ouid, "player": [{"spId": o_sp_id, "spPosition": 0, "spGrade": o_grade}],
             "shootDetail": [{"result": 1, "type": 1} for _ in range(saves)]
                            + [{"result": 3, "type": 1} for _ in range(goals)]},
        ],
    }


@pytest.fixture
def con():
    c = connect_memory()
    yield c
    c.close()


def test_incremental_build(con):
    detail = {
        "matchId": "inc1", "matchType": 50, "matchDate": "2026-06-10T00:00:00",
        "matchInfo": [
            {"ouid": "U1", "player": [{"spId": 100, "spPosition": 0, "spGrade": 10}], "shootDetail": []},
            {"ouid": "U2", "player": [{"spId": 200, "spPosition": 0, "spGrade": 10}],
             "shootDetail": [{"result": 1, "type": 1, "inPenalty": False, "assist": False, "x": 0.8, "y": 0.5}]},
        ],
    }
    _insert(con, detail)
    stats = agg.rebuild(con)           # 증분: inc1 파싱
    assert stats.matches == 1

    stats2 = agg.rebuild(con)          # 이미 파싱됨 → 0건
    assert stats2.matches == 0

    detail2 = {**detail, "matchId": "inc2"}
    _insert(con, detail2)
    stats3 = agg.rebuild(con)          # inc2만 증분 파싱
    assert stats3.matches == 1

    stats4 = agg.rebuild(con, full=True)  # --full 이면 전체 재파싱
    assert stats4.matches == 2


def test_leaderboard_ranks_by_save_pct(con, sample_detail):
    _insert(con, sample_detail)
    agg.rebuild(con)
    lb = agg.card_leaderboard(con, gate=1)
    ids = [r["gk_sp_id"] for r in lb]
    assert ids == [280000002, 300000001]      # 0.75 > 0.667
    assert all(r["rank"] is None and not r["rank_eligible"] for r in lb)
    assert lb[0]["save_pct"] == pytest.approx(0.75)
    assert lb[1]["save_pct"] == pytest.approx(2 / 3)
    assert lb[0]["matches"] == 1


def test_grade_leaderboard_splits_by_grade(con):
    # 같은 카드(sp 500)를 10강·11강으로 → 퉁치지 않고 2행
    _insert(con, _match("a", "U", 500, 10, saves=3, goals=1))
    _insert(con, _match("b", "W", 500, 11, saves=4, goals=0))
    agg.rebuild(con)
    lb = agg.grade_leaderboard(con, gate=1)
    by_grade = {(r["gk_sp_id"], r["grade"]): r for r in lb}
    assert (500, 10) in by_grade and (500, 11) in by_grade   # 강화별 분리
    assert by_grade[(500, 11)]["save_pct"] == pytest.approx(1.0)
    assert by_grade[(500, 10)]["save_pct"] == pytest.approx(0.75)


def test_gate_excludes_thin_samples(con, sample_detail):
    _insert(con, sample_detail)
    agg.rebuild(con)
    assert agg.card_leaderboard(con, gate=2) == []      # 1경기짜리는 게이트 미달
    assert len(agg.card_leaderboard(con, gate=1)) == 2


def test_zero_division_guarded(con):
    # card 700 이 offtarget만 마주 → 유효슛 0. 크래시 없이 save_pct None, 표본은 잡힘.
    detail = {
        "matchId": "Z1", "matchType": 50,
        "matchInfo": [
            {"ouid": "U", "player": [{"spId": 700, "spPosition": 0, "spGrade": 9}],
             "shootDetail": []},
            {"ouid": "O", "player": [{"spId": 600, "spPosition": 0, "spGrade": 10}],
             "shootDetail": [{"result": 2, "type": 1}, {"result": 2, "type": 1}]},
        ],
    }
    _insert(con, detail)
    agg.rebuild(con)
    lb = agg.card_leaderboard(con, gate=1)
    card = next(r for r in lb if r["gk_sp_id"] == 700)
    assert card["save_pct"] is None
    assert card["matches"] == 1
    # None(유효슛 0)은 실수치 뒤로: None 카드 앞에 실수치 카드가 오면 안 됨
    first_none = next(i for i, r in enumerate(lb) if r["save_pct"] is None)
    assert all(r["save_pct"] is None for r in lb[first_none:])


def _match_faced(mid, ouid, sp_id, grade, faced):
    """우리 카드(GK sp_id/grade)가 상대의 슛 faced=[(result,type,x,y)]를 마주하는 매치."""
    return {
        "matchId": mid, "matchType": 50, "matchDate": "2026-06-20T00:00:00",
        "matchInfo": [
            {"ouid": ouid, "player": [{"spId": sp_id, "spPosition": 0, "spGrade": grade}],
             "shootDetail": []},
            {"ouid": "O" + ouid, "player": [{"spId": 600, "spPosition": 0, "spGrade": 10}],
             "shootDetail": [{"result": r, "type": t, "x": x, "y": y} for (r, t, x, y) in faced]},
        ],
    }


def test_gsax_league_sum_is_zero(con):
    # 서로 다른 난이도(타입·거리)의 슛을 두 카드가 마주 → GSAx 리그 합은 0
    _insert(con, _match_faced("g1", "A", 500, 10, [
        (1, 2, 0.9, 0.5), (3, 2, 0.95, 0.5), (1, 6, 0.85, 0.4), (1, 1, 0.6, 0.5)]))
    _insert(con, _match_faced("g2", "B", 700, 9, [
        (3, 2, 0.92, 0.5), (1, 6, 0.88, 0.55), (3, 1, 0.7, 0.5), (1, 1, 0.65, 0.6)]))
    agg.rebuild(con)
    lb = agg.gsax_leaderboard(con, gate=1, dist_bins=3)
    assert len(lb) == 2
    assert abs(sum(r["gsax"] for r in lb)) < 1e-6          # 리그 Σ GSAx = 0
    assert all(r["gsax_per_shot"] is not None for r in lb)
    assert all(r["rank"] is None for r in lb)  # 한 유저 표본도 통계는 보존
    assert lb[0]["gsax_per_shot"] >= lb[1]["gsax_per_shot"]


def test_gsax_distance_ties_do_not_depend_on_insertion_order(con):
    rows = [(f"synthetic-{sp}-{i}", f"synthetic-user-{sp}", sp, 10, result)
            for sp, result in ((500, 1), (700, 3)) for i in range(3)]
    con.executemany("INSERT INTO gk_match (match_id,gk_ouid,gk_sp_id,gk_sp_grade) VALUES (?,?,?,?)",
                    [row[:4] for row in rows])

    def scores(order):
        con.execute("DELETE FROM shot")
        con.executemany("INSERT INTO shot (match_id,gk_ouid,gk_sp_id,gk_sp_grade,result,"
                        "shot_type,is_pk,x,y) VALUES (?,?,?,?,?,1,false,0.8,0.5)", order)
        return {r["gk_sp_id"]: r["gsax"] for r in agg.gsax_leaderboard(con, gate=1, dist_bins=2)}

    grouped = scores(rows)
    interleaved = scores([rows[i] for i in (0, 3, 1, 4, 2, 5)])
    assert grouped == interleaved


@pytest.mark.parametrize("bins", [1, 3, 15])
@pytest.mark.parametrize("sort_limit", [100, 1])
def test_gsax_distance_cutoffs_match_full_sort(con, monkeypatch, bins, sort_limit):
    monkeypatch.setattr(agg, "_DISTANCE_SORT_LIMIT", sort_limit)
    con.execute("""
        INSERT INTO shot (match_id, gk_ouid, gk_sp_id, gk_sp_grade,
                          shot_type, result, is_pk, x, y) VALUES
            ('a', 'u1', 500, 10, 1, 1, false, 0.9, 0.5),
            ('b', 'u2', 500, 10, 1, 1, false, 0.8, 0.5),
            ('b', 'u2', 500, 10, 1, 3, false, 0.8, 0.5),
            ('b', 'u2', 500, 10, 1, 3, false, 0.8, 0.5),
            ('c', 'u3', 700, 10, 1, 1, false, 0.8, 0.5),
            ('c', 'u3', 700, 10, 2, 3, false, 0.8, 0.5),
            ('d', NULL, 700, 10, 2, 1, false, 0.8, 0.5),
            ('e', 'u4', 500, 10, NULL, 1, false, 0.8, 0.5),
            (NULL, 'u5', 500, 10, 2, 3, false, 0.8, 0.5),
            ('nearby', 'u6', 500, 10, 1, 1, false, 0.80001, 0.5),
            ('f', 'u6', 500, 10, 1, 3, false, 0.7, 0.5),
            ('far', 'u7', 500, 10, 1, 1, false, -2.0, 0.5),
            ('infinite', 'u8', 500, 10, 2, 3, false, 'inf'::DOUBLE, 0.5),
            ('nan', 'u9', 700, 10, 2, 1, false, 'nan'::DOUBLE, 0.5),
            ('pk', 'u1', 500, 10, 9, 3, true, 0.8, 0.5),
            ('missing', 'u1', 500, 10, 1, 3, false, NULL, 0.5)
    """)
    expected = con.execute(f"""
        WITH ranked AS (
            SELECT match_id, gk_ouid, gk_sp_id, gk_sp_grade, shot_type, result,
                   ntile({bins}) OVER (
                       ORDER BY sqrt((1-x)*(1-x)+(0.5-y)*(0.5-y)),
                                match_id, gk_ouid, gk_sp_id, gk_sp_grade, shot_type, result
                   ) AS dbin
            FROM shot WHERE NOT is_pk AND x IS NOT NULL AND y IS NOT NULL
        ), rates AS (
            SELECT shot_type, dbin, avg(CASE WHEN result = 1 THEN 1.0 ELSE 0 END) AS p_save
            FROM ranked GROUP BY shot_type, dbin
        )
        SELECT match_id, gk_ouid, gk_sp_id, gk_sp_grade, shot_type, result, dbin, p_save
        FROM ranked JOIN rates USING (shot_type, dbin) ORDER BY ALL
    """).fetchall()
    sql, params = agg._expected_shots_cte(None, dist_bins=bins)
    actual = con.execute(sql + " SELECT * FROM ps ORDER BY ALL", params).fetchall()
    assert actual == expected


def test_card_extras(con):
    # GK 본인 스탯 + 상황별(박스 안/밖·1대1·연계) 검증
    gk_status = {"spRating": 7.5, "passTry": 20, "passSuccess": 18,
                 "aerialTry": 4, "aerialSuccess": 3}
    detail = {
        "matchId": "e1", "matchType": 50, "matchDate": "2026-06-20T00:00:00",
        "matchInfo": [
            {"ouid": "U", "player": [{"spId": 500, "spPosition": 0, "spGrade": 10,
                                      "status": gk_status}], "shootDetail": []},
            {"ouid": "O", "player": [{"spId": 600, "spPosition": 0, "spGrade": 10}],
             "shootDetail": [
                 {"result": 1, "type": 1, "inPenalty": True, "assist": False, "x": 0.9, "y": 0.5},
                 {"result": 3, "type": 1, "inPenalty": True, "assist": False, "x": 0.95, "y": 0.5},
                 {"result": 1, "type": 1, "inPenalty": True, "assist": True, "x": 0.88, "y": 0.5},
                 {"result": 1, "type": 1, "inPenalty": False, "assist": False, "x": 0.7, "y": 0.5},
             ]},
        ],
    }
    _insert(con, detail)
    agg.rebuild(con)
    e = agg.card_extras_all(con)[(500, 10)]
    assert e["shots"] == 4 and e["matches"] == 1 and e["exposure"] == pytest.approx(4.0)
    assert e["in_pen_save"] == pytest.approx(2 / 3)      # 박스 안 3중 2막
    assert e["out_pen_save"] == pytest.approx(1.0)
    assert e["unassisted_save"] == pytest.approx(0.5)    # 1대1: 2중 1
    assert e["assisted_save"] == pytest.approx(1.0)      # 연계: 1중 1
    assert e["gk_rating"] == pytest.approx(7.5)
    assert e["pass_pct"] == pytest.approx(0.9)           # 18/20
    assert e["aerial_pct"] == pytest.approx(0.75)        # 3/4


def test_zone_and_type_breakdown(con):
    # 거리·타입 다른 슛들: (result,type,x,y)
    _insert(con, _match_faced("z1", "A", 500, 10, [
        (1, 1, 0.97, 0.5),   # 초근(2.75m) 노멀 선방
        (3, 1, 0.90, 0.5),   # 근(9.2m)   노멀 실점
        (1, 1, 0.83, 0.5),   # 중(15.6m)  노멀 선방
        (1, 2, 0.70, 0.5),   # 원(27.5m)  감아차기 선방
        (1, 3, 0.90, 0.4),   # 중(13m)    헤더 선방
    ]))
    agg.rebuild(con)

    zones = {z["zone"]: z for z in agg.zone_breakdown(con, 500)}
    assert zones["초근거리(0-5m)"]["shots"] == 1
    assert zones["근거리(5-11m)"]["shots"] == 1 and zones["근거리(5-11m)"]["saves"] == 0
    assert zones["중거리(11-16.5m)"]["shots"] == 2   # 노멀 + 헤더
    assert zones["원거리(16.5m+)"]["shots"] == 1

    tb = agg.type_breakdown(con, 500)
    by = {t["name"]: t for t in tb["by_type"]}
    assert by["노멀"]["shots"] == 3 and by["노멀"]["saves"] == 2
    assert by["감아차기"]["shots"] == 1
    assert tb["header"] == {"shots": 1, "saves": 1, "save_pct": 1.0}
    assert tb["foot"]["shots"] == 4 and tb["foot"]["saves"] == 3


def test_gsax_exclude_shortest(con):
    # 초근(<5m: x≈0.98) + 원거리 섞기 → min_dist_m=5 면 초근 제외로 슛 수 감소, Σ=0 유지
    _insert(con, _match_faced("s1", "A", 500, 10, [
        (1, 1, 0.98, 0.5), (3, 1, 0.985, 0.5),   # 초근(~1.5m)
        (1, 2, 0.80, 0.5), (1, 6, 0.75, 0.55)]))  # 원거리
    _insert(con, _match_faced("s2", "B", 700, 9, [
        (3, 1, 0.98, 0.5),                          # 초근
        (1, 2, 0.82, 0.5), (3, 1, 0.70, 0.5), (1, 6, 0.78, 0.6)]))
    agg.rebuild(con)
    full = agg.gsax_leaderboard(con, gate=1, dist_bins=2)
    ex = agg.gsax_leaderboard(con, gate=1, dist_bins=2, min_dist_m=5.0)
    assert sum(r["shots"] for r in ex) < sum(r["shots"] for r in full)  # 초근 빠짐
    assert abs(sum(r["gsax"] for r in ex)) < 1e-6                        # 필터셋에서도 Σ=0


def test_within_ouid_grade_effect(con):
    # 같은 유저 U · 같은 카드 500: 10강 선방률 0.75, 11강 1.0 → 단계당 Δ +0.25
    _insert(con, _match("g10a", "U", 500, 10, saves=3, goals=1))
    _insert(con, _match("g10b", "U", 500, 10, saves=3, goals=1))
    _insert(con, _match("g11a", "U", 500, 11, saves=4, goals=0))
    _insert(con, _match("g11b", "U", 500, 11, saves=4, goals=0))
    agg.rebuild(con)
    eff = agg.within_ouid_grade_effect(con, min_matches_per_cell=1)
    assert eff["paired_users"] == 1
    assert eff["pairs"] == 1
    assert eff["mean_save_pct_delta_per_grade"] == pytest.approx(0.25)


def test_grade_breakdown(con):
    _insert(con, _match("m1", "U", 500, 10, saves=3, goals=1))
    _insert(con, _match("m2", "U", 500, 11, saves=4, goals=0))
    agg.rebuild(con)
    br = agg.grade_breakdown(con, 500)
    grades = {r["grade"]: r for r in br}
    assert grades[10]["save_pct"] == pytest.approx(0.75)
    assert grades[11]["save_pct"] == pytest.approx(1.0)


# ── 닫힌 창(until) · 순위 추이 시계열 ──────────────────────────

def _dated(match_id, day, sp_id, grade, saves, goals, ouid="U"):
    """matchDate 를 지정한 매치. 시계열은 창 경계가 전부라 날짜가 핵심이다."""
    m = _match(match_id, ouid, sp_id, grade, saves, goals)
    m["matchDate"] = f"2026-06-{day:02d}T12:00:00"
    return m


def test_until_excludes_upper_bound(con):
    from datetime import datetime
    _insert(con, _dated("d10", 10, 500, 10, saves=4, goals=0))
    _insert(con, _dated("d20", 20, 500, 10, saves=0, goals=4))
    agg.rebuild(con)
    # [6/10, 6/20) — 상한은 미포함이라 6/20 경기는 빠진다.
    # _match 는 2팀 매치라 상대 GK(600)도 같이 잡히므로 카드 500만 골라 본다.
    by = {r["gk_sp_id"]: r for r in
          agg.grade_leaderboard(con, gate=1, since=datetime(2026, 6, 10),
                                until=datetime(2026, 6, 20))}
    assert by[500]["matches"] == 1 and by[500]["save_pct"] == pytest.approx(1.0)
    # 상한을 하루 늦추면 두 경기가 다 들어와 0.5
    by2 = {r["gk_sp_id"]: r for r in
           agg.grade_leaderboard(con, gate=1, since=datetime(2026, 6, 10),
                                 until=datetime(2026, 6, 21))}
    assert by2[500]["matches"] == 2 and by2[500]["save_pct"] == pytest.approx(0.5)


def test_rank_timeseries_shape_and_window(con):
    from datetime import datetime
    for d in (10, 12, 14, 16, 18, 20):
        for u in ("U", "V", "W"):
            _insert(con, _dated(f"t{d}{u}", d, 500, 10, saves=3, goals=1, ouid=u))
    agg.rebuild(con)
    ts = agg.rank_timeseries(con, gate=1, window_days=4, step_days=2,
                             end=datetime(2026, 6, 20))
    # 창 하한이 데이터 시작(6/10)보다 앞서는 시점은 버린다. 시작은 날짜 경계로
    # 내리므로 12:00 에 시작해도 [6/10, 6/14) 시점은 살아남는다.
    assert ts["points"] == ["2026-06-14", "2026-06-16", "2026-06-18", "2026-06-20"]
    assert ts["window_days"] == 4 and ts["step_days"] == 2 and ts["gate"] == 1
    # 키는 export._card_key 와 같은 "{sp_id}_{grade}" 여야 클라이언트가 카드를 찾는다
    assert "500_10" in ts["cards"]
    slot = ts["cards"]["500_10"]
    assert len(slot) == len(ts["points"])
    assert all(v is not None and v[0] >= 1 for v in slot)   # [matches, saves, goals]


def test_rank_timeseries_marks_gate_misses_as_none(con):
    """게이트 미달 시점은 None 이어야 차트에서 선이 끊긴다."""
    from datetime import datetime
    for mid, day in (("a", 10), ("b", 19), ("c", 20)):
        for u in ("U", "V", "W"):
            _insert(con, _dated(mid + u, day, 500, 10, saves=3, goals=1, ouid=u))
    agg.rebuild(con)
    ts = agg.rank_timeseries(con, gate=4, window_days=4, step_days=2,
                             end=datetime(2026, 6, 21))
    slot = ts["cards"]["500_10"]
    assert slot[-1] is not None and slot[-1][0] == 6   # 19·20일 각 3유저
    assert any(v is None for v in slot)                # 게이트 못 채운 시점이 있다


def test_rank_timeseries_empty_when_no_data(con):
    from datetime import datetime
    ts = agg.rank_timeseries(con, gate=1, end=datetime(2026, 6, 20))
    assert ts["points"] == [] and ts["cards"] == {}


@pytest.mark.parametrize("counts,eligible", [([34, 33, 33], True), ([35, 33, 32], False),
                                             ([36, 32, 32], False)])
def test_user_concentration_boundary_and_contiguous_ranks(con, counts, eligible):
    for sp_id, distribution in ((500, counts), (700, [1, 1, 1])):
        for user, n in enumerate(distribution):
            for i in range(n):
                result = 1 if sp_id == 500 else 3
                _insert(con, _match_faced(f"{sp_id}-{user}-{i}", f"U{user}", sp_id, 10,
                                          [(result, 1, 0.8, 0.5)]))
    agg.rebuild(con)
    for leaderboard in (agg.card_leaderboard, agg.grade_leaderboard, agg.gsax_leaderboard):
        by = {r["gk_sp_id"]: r for r in leaderboard(con, gate=1)}
        assert by[500]["rank_eligible"] is eligible
        assert by[500]["rank"] == (1 if eligible else None)
        assert by[500]["max_user_share"] == pytest.approx(counts[0] / 100)
        assert by[500]["users"] == 3 and by[500]["saves"] == 100
        assert by[700]["rank"] == (2 if eligible else 1)


def test_concentration_uses_same_grade_and_date_window(con):
    from datetime import datetime
    for day, grade, users in ((10, 10, ["U"] * 9), (20, 10, ["U", "V", "W"]),
                               (20, 11, ["U"] * 9)):
        for i, user in enumerate(users):
            _insert(con, _dated(f"{day}-{grade}-{i}", day, 500, grade, 1, 0, user))
    agg.rebuild(con)
    rows = agg.grade_leaderboard(con, gate=1, since=datetime(2026, 6, 20),
                                 until=datetime(2026, 6, 21))
    by = {r["grade"]: r for r in rows if r["gk_sp_id"] == 500}
    assert by[10]["rank_eligible"] and by[10]["matches"] == 3
    assert not by[11]["rank_eligible"]
    old = agg.grade_leaderboard(con, gate=1, until=datetime(2026, 6, 20))
    assert not next(r for r in old if r["gk_sp_id"] == 500)["rank_eligible"]
    ts = agg.rank_timeseries(con, gate=1, window_days=4, step_days=6,
                             end=datetime(2026, 6, 21))
    assert ts["cards"]["500_10"] == [None, [3, 3, 0]]


def test_concentration_preserves_distinct_match_counts_for_same_card_opponents(con):
    for i, (a, b) in enumerate((("U", "V"), ("V", "W"), ("W", "U"))):
        _insert(con, _match(str(i), a, 500, 10, 1, 0, b, 500, 10))
    agg.rebuild(con)
    r = agg.grade_leaderboard(con, gate=1)[0]
    assert r["matches"] == 3 and r["users"] == 3
    assert r["max_user_share"] == pytest.approx(2 / 3)
    assert r["rank"] is None
