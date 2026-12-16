# -*- coding: utf-8 -*-
"""build.py의 config 검증 규칙 단위 테스트 (Playwright 불필요 — py test_build.py).

확인 항목:
  validate() — 타입·enum·모드별 필수/금지 필드
  find_duplicates() — slug·title 유일성
  config.schema.json — build.py 상수와의 드리프트 감지 (스키마 문서가 곧 검증 규칙)
"""
import json
import sys
from pathlib import Path

import build

ROOT = Path(__file__).parent


def base(**over):
    """검증을 통과하는 최소 고정 x config. over로 필드를 덮거나 None으로 제거."""
    cfg = {
        "slug": "spring_test", "title": "테스트 실험", "grade": "중1",
        "xLabel": "늘어난 길이", "xUnit": "cm", "yLabel": "힘", "yUnit": "N",
        "xValues": [5, 10, 15], "trendline": "proportional", "yMaxHint": 10,
        "unit": "3단원_열", "summary": "테스트용 한 줄 설명",
    }
    for k, v in over.items():
        if v is None:
            cfg.pop(k, None)
        else:
            cfg[k] = v
    return cfg


def errs(cfg):
    return "\n".join(build.validate(cfg["slug"], cfg))


def test_valid_fixed_passes():
    assert errs(base()) == ""


def test_valid_free_passes():
    cfg = base(entryMode="free", xMaxHint=20, maxPoints=5, xValues=None)
    assert errs(cfg) == ""


def test_entryMode_enum():
    for bad in ("fre", "fixed", "", None, False, 0, [], {}):
        # base()는 None을 필드 삭제로 취급하므로 명시적 null은 직접 주입한다.
        cfg = {**base(), "entryMode": bad}
        assert "entryMode" in errs(cfg), f"entryMode={bad!r} 통과하면 안 됨"
    cfg = base(entryMode="fre", xValues=None)
    assert "entryMode" in errs(cfg), "필수 필드가 없어도 모드 오타를 보고해야 함"


def test_trendline_enum():
    for good in ("proportional", "linear", "inverse", "smooth", False):
        assert errs(base(trendline=good)) == ""
    for bad in (0, 0.0, True, 1, "false", "", None, [], {}):
        cfg = {**base(), "trendline": bad}
        assert "trendline" in errs(cfg), f"trendline={bad!r} 통과하면 안 됨"
    for good in (False, "smooth"):
        assert errs(base(ySeries=["물", "식용유"], trendline=good)) == ""
    assert "trendline" in errs(base(ySeries=["물", "식용유"], trendline=0))


def test_trendPower_enum():
    # 스키마의 enum은 필드가 있으면 모드와 무관하게 적용된다.
    for trend in ("inverse", "proportional", False):
        assert errs(base(trendline=trend)) == ""  # 생략하면 기존 기본값 유지
        for good in (1, 2, 1.0, 2.0):
            assert errs(base(trendline=trend, trendPower=good)) == ""
        for bad in (True, False, 0, 3, 1.5, "1", None, [], {}, float("inf"), float("nan")):
            cfg = {**base(trendline=trend), "trendPower": bad}
            assert "trendPower" in errs(cfg), f"trendPower={bad!r} 통과하면 안 됨"


def test_grade_enum():
    assert "grade" in errs(base(grade="고1"))
    assert "grade" in errs(base(grade=1))


def test_yMaxHint_number():
    assert "yMaxHint" in errs(base(yMaxHint="10"))


def test_xMaxHint_number():
    cfg = base(entryMode="free", xValues=None, xMaxHint="20")
    assert "xMaxHint" in errs(cfg)


def test_xValues_rejects_bool():
    """bool은 int의 하위형 — true/false가 xValues 숫자 검사를 통과하면 안 됨."""
    assert "xValues" in errs(base(xValues=[True, 10, 15]))


def test_numbers_reject_nonfinite():
    """json.loads는 NaN/Infinity를 기본 허용 — 앱에 주입되면 차트 좌표가 깨진다."""
    assert "xValues" in errs(base(xValues=[5, float("nan"), 15]))
    assert "yMaxHint" in errs(base(yMaxHint=float("inf")))


def test_maxPoints_positive_int():
    cfg = base(entryMode="free", xValues=None, xMaxHint=20)
    assert "maxPoints" in errs({**cfg, "maxPoints": 0})
    assert "maxPoints" in errs({**cfg, "maxPoints": "5"})


def test_groupNames_string_list():
    assert "groupNames" in errs(base(groupNames="1조"))
    assert "groupNames" in errs(base(groupNames=[1, 2]))
    assert errs(base(groupNames=["A반", "B반"])) == ""


def test_unknown_field_rejected():
    assert "trendine" in errs(base(trendine="linear"))   # 오타 필드 감지


def test_unit_format():
    """unit은 'N단원_이름' 형식만 허용 — 단원순 정렬의 전제."""
    assert errs(base(unit="3단원_열")) == ""
    for bad in ("열", "단원_열", "3단원 열", 3):
        assert "unit" in errs(base(unit=bad)), f"unit={bad!r} 통과하면 안 됨"


def test_summary_nonempty():
    assert "summary" in errs(base(summary="  "))
    assert "summary" in errs(base(summary=None))         # 필수 누락


def test_card_layout():
    """카드가 제목/단원/설명 순, title·summary의 \\n은 <br>, note는 미표시."""
    out = build.card_html(base(title="앞줄\n뒷줄", summary="설명1\n설명2",
                               note="카드에 없어야 함"))
    assert "앞줄<br>뒷줄" in out and "설명1<br>설명2" in out
    assert out.index("<h3>") < out.index('class="unit"') < out.index('class="summary"')
    assert "3단원_열" in out
    assert "카드에 없어야 함" not in out


def test_unit_sort_key():
    assert build.unit_no(base(unit="12단원_예시")) == 12


def test_duplicate_slug():
    probs = "\n".join(build.find_duplicates([base(), base(title="다른 제목")]))
    assert "slug" in probs


def test_duplicate_title():
    probs = "\n".join(build.find_duplicates(
        [base(), base(slug="spring_test2")]))
    assert "title" in probs


def test_no_duplicates():
    assert build.find_duplicates(
        [base(), base(slug="other", title="다른 제목")]) == []


def test_esc():
    assert build.esc('a<b>&"c') == "a&lt;b&gt;&amp;&quot;c"


def test_card_escapes_html():
    """index 카드에서 config 문자열이 마크업으로 해석되면 안 됨."""
    out = build.card_html(base(title="제목<b>주입</b>", unit="3단원_열<x>",
                               summary="설명 & <s>취소</s>"))
    assert "<b>주입" not in out and "&lt;b&gt;주입" in out
    assert "열&lt;x&gt;" in out
    assert "설명 &amp; &lt;s&gt;취소" in out


def test_config_block_script_safe():
    """title 등에 </script>가 있어도 <script> 블록이 깨지면 안 됨."""
    out = build.render_config_block(base(title="제목</script><script>x"))
    assert "</" not in out


def test_build_app_backslash_safe():
    """config 값의 백슬래시가 re 치환 이스케이프로 해석돼 소실되면 안 됨."""
    template = "머리 // __CONFIG_START__ x // __CONFIG_END__ 꼬리"
    out = build.build_app_html(template, base(title="경로 C:\\temp 포함"))
    assert "C:\\\\temp" in out           # JSON 이스케이프(\\temp)가 그대로 보존


def test_schema_matches_build():
    """config.schema.json이 build.py 검증 규칙과 어긋나면 실패 (드리프트 감지)."""
    schema = json.loads((ROOT / "config.schema.json").read_text(encoding="utf-8"))
    assert set(schema["required"]) == set(build.REQUIRED) - {"xValues"}
    props = schema["properties"]
    assert set(props) == set(build.KNOWN_FIELDS)
    assert set(props["trendline"]["enum"]) == set(build.TRENDLINES)
    assert props["entryMode"]["enum"] == ["free"]
    assert props["trendPower"]["enum"] == [1, 2]
    assert set(props["grade"]["enum"]) == set(build.GRADE_ORDER)
    # 조건부 필수: free면 xMaxHint, 아니면 xValues
    conds = schema.get("allOf", [])
    assert any(c.get("then", {}).get("required") == ["xMaxHint"] for c in conds)
    assert any(c.get("else", {}).get("required") == ["xValues"] for c in conds)


def test_real_configs_all_pass():
    """실제 configs 18건이 강화된 검증을 전부 통과해야 함."""
    for p in sorted((ROOT / "configs").glob("*.json")):
        cfg = json.loads(p.read_text(encoding="utf-8"))
        assert build.validate(p.stem, cfg) == [], f"{p.name}: {build.validate(p.stem, cfg)}"


def test_artifacts_match_sources():
    """커밋된 template.html·dist/가 src/·configs/ 재조립 결과와 일치해야 함
    (재빌드 누락 드리프트 감지 — 산출물을 커밋하는 구조의 안전장치.
    read_text가 줄바꿈을 \\n으로 정규화하므로 OS 무관)."""
    rebuild = "py build.py 재빌드 후 함께 커밋할 것"
    template = build.compose_template()
    assert (ROOT / "template.html").read_text(encoding="utf-8") == template, \
        f"template.html이 src/ 조립 결과와 다름 — {rebuild}"
    cfgs = [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((ROOT / "configs").glob("*.json"))]
    for c in cfgs:
        got = (ROOT / "dist" / f"{c['slug']}.html").read_text(encoding="utf-8")
        assert got == build.build_app_html(template, c), \
            f"dist/{c['slug']}.html이 config 재조립 결과와 다름 — {rebuild}"
    assert (ROOT / "dist" / "index.html").read_text(encoding="utf-8") == build.index_html(cfgs), \
        f"dist/index.html이 재조립 결과와 다름 — {rebuild}"
    assert (ROOT / "dist" / "total.html").read_text(encoding="utf-8") == build.total_html(template, cfgs), \
        f"dist/total.html이 재조립 결과와 다름 — {rebuild}"
    assert (ROOT / "dist" / "hub-manifest.json").read_text(encoding="utf-8") == build.hub_manifest(cfgs), \
        f"dist/hub-manifest.json이 재조립 결과와 다름 — {rebuild}"


def test_hub_manifest():
    """허브 목록 파일: 실험 전부·순서 유지, 주소가 실제 dist 파일, 줄바꿈 없는 제목."""
    cfgs = [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((ROOT / "configs").glob("*.json"))]
    m = json.loads(build.hub_manifest(cfgs))
    assert m["schema"] == "hub-manifest/v1" and m["project"] == "graph_apps"
    assert m["base_url"].startswith("https://") and m["base_url"].endswith("/")
    assert m["item_count"] == len(m["items"]) == len(cfgs)
    assert [i["id"] for i in m["items"]] == [c["slug"] for c in cfgs]
    for item in m["items"]:
        assert (ROOT / item["path"]).is_file(), item["path"]
        assert "\n" not in item["title"] and "\n" not in item["summary"]
        assert "standards" not in item   # 성취기준 연결은 허브 대응표 몫
    multi = next(c for c in cfgs if "\n" in c["title"])
    assert next(i for i in m["items"] if i["id"] == multi["slug"])["title"] == " ".join(multi["title"].split())


def main():
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  통과: {name}")
        except Exception as e:
            failed += 1
            print(f"  실패: {name} — {type(e).__name__}: {e}")
    if failed:
        sys.exit(f"단위 테스트 {failed}/{len(tests)}개 실패")
    print(f"단위 테스트 전부 통과 ({len(tests)}개)")


if __name__ == "__main__":
    main()
