#!/usr/bin/env python3
"""평가 원페이저 예시(16:9) 빌드 템플릿 — pptx_kit 기반.

사용법: 이 파일을 프로젝트로 복사 → PALETTE/DATA 를 비트맵 실측값으로 교체 →
카드 구성이 다르면 render_* 함수만 조정 → 실행 후 qlmanage 로 원본과 대조.

구조(비트맵 어휘): 제목 → 총평 밴드 → 3 카드(정성표 / 점수+바 / 점수+라인차트) → 코칭 밴드.
"""

from __future__ import annotations

import pathlib
import sys

# assets/ 의 형제 디렉토리인 scripts/ 를 경로에 추가 (설치 위치와 무관하게 동작)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from pptx_kit import Kit, rgb, WIDE, INK, BODY, HAIR, MUTED  # noqa: E402

OUT = "out/example_onepager.pptx"  # ← 프로젝트 경로로 교체

# --- PALETTE (extract_palette.py 실측값으로 교체) ---------------------------
NAVY = rgb("10274F")
TEAL = rgb("0A7C8A")
BLUE_HEAD = rgb("E1ECF8")
GREEN_HEAD = rgb("DCEBE9")
SUB = rgb("C7D2E4")  # 헤더바 부제 색
BAND = rgb("F4F6F9")
CELL = rgb("FBFCFE")
TRACK = rgb("E6E9EF")
GREEN_INK = rgb("2C7A6B")

# --- DATA (비트맵 문안으로 교체 — 아래는 전부 더미 플레이스홀더) --------------
TITLE = "개인별 평가 프로파일 (예시)"
SUMMARY = [
    "총평 첫 번째 문장.",
    "총평 두 번째 문장.",
    "총평 세 번째 문장.",
]
Q1 = {
    "title": "어떤 특성인가?",
    "subtitle": "이미지 · 강점 · 보완",
    "divider": "핵심 이미지",
    "cols": [
        ("관점 A", "좌측 표 본문", BLUE_HEAD, NAVY),
        ("관점 B", "우측 표 본문", GREEN_HEAD, GREEN_INK),
    ],
    "rows": [("강점", "강점 요약", NAVY), ("보완 · 개선사항", "보완 요약", TEAL)],
}
Q2 = {
    "title": "핵심 지표는?",
    "subtitle": "신뢰와 적합성",
    "score": 74,
    "lead": "점수 리드 문장.",
    "bars": [("지표 A", 78), ("지표 B", 76), ("지표 C", 70), ("지표 D", 68)],
}
Q3 = {
    "title": "무엇으로 구분되는가?",
    "subtitle": "축 1 · 축 2 · 축 3 유형",
    "score": 77,
    "lead": "점수 리드 문장.",
    "axes": ["축1", "축2", "축3"],
    "exec": [9.2, 8.6, 7.1],
    "member": [7.8, 7.0, 6.0],
    "avg": 7.3,
    "ymin": 5,
    "ymax": 10,
}
COACHING = [
    ("01", "코칭 포인트 1", "본문."),
    ("02", "코칭 포인트 2", "본문."),
    ("03", "코칭 포인트 3", "본문."),
]

MX = 1.0
CW = WIDE[0] - 2 * MX


def render_q1(k, x, y, w, h):
    by = k.header_card(x, y, w, h, Q1["title"], Q1["subtitle"], NAVY, SUB)
    ix, iw = x + 0.5, w - 1.0
    dy = by + 0.42
    k.text(ix, dy - 0.02, iw, 0.34, Q1["divider"], 10, bold=True, color=NAVY, align="c")
    rw = (iw - 2.6) / 2
    k.line(ix, dy + 0.17, ix + rw, dy + 0.17, HAIR, width=1)
    k.line(ix + iw - rw, dy + 0.17, ix + iw, dy + 0.17, HAIR, width=1)
    ty, gap = dy + 0.62, 0.24
    cw = (iw - gap) / 2
    for i, (head, txt, bg, fg) in enumerate(Q1["cols"]):
        cx = ix + i * (cw + gap)
        k.round(cx, ty, cw, 0.62, fill=bg, rad=0.14)
        k.text(cx, ty, cw, 0.62, head, 9.6, bold=True, color=fg, align="c", anchor="m")
        k.round(cx, ty + 0.76, cw, 1.62, fill=CELL, line=HAIR, rad=0.14)
        k.text(
            cx + 0.16,
            ty + 0.76,
            cw - 0.32,
            1.62,
            txt,
            9.7,
            color=INK,
            align="c",
            anchor="m",
            line_spacing=1.22,
        )
    ry = ty + 0.76 + 1.62 + 0.42
    k.line(ix, ry - 0.16, ix + iw, ry - 0.16, HAIR, width=1)
    for label, value, color in Q1["rows"]:
        k.text(ix, ry, 3.0, 0.4, label, 10, bold=True, color=color, anchor="m")
        k.text(ix + 3.0, ry, iw - 3.0, 0.4, value, 9.7, color=INK, anchor="m")
        ry += 0.78


def render_q2(k, x, y, w, h):
    by = k.header_card(x, y, w, h, Q2["title"], Q2["subtitle"], NAVY, SUB)
    ix, iw = x + 0.5, w - 1.0
    k.score_head(ix, by + 0.34, iw, Q2["score"], Q2["lead"], NAVY)
    dy = by + 1.66
    k.line(ix, dy, ix + iw, dy, HAIR, width=1)
    k.hbars(ix, dy + 0.42, iw, Q2["bars"], NAVY, TRACK)


def render_q3(k, x, y, w, h):
    by = k.header_card(x, y, w, h, Q3["title"], Q3["subtitle"], NAVY, SUB)
    ix, iw = x + 0.5, w - 1.0
    k.score_head(ix, by + 0.34, iw, Q3["score"], Q3["lead"], NAVY)
    dy = by + 1.66
    k.line(ix, dy, ix + iw, dy, HAIR, width=1)
    ly, lx = dy + 0.30, ix
    for name, color, dash in (
        ("관점 A", NAVY, None),
        ("관점 B", TEAL, "dash"),
        (f"평균 ({Q3['avg']})", MUTED, "sysDot"),
    ):
        k.line(lx, ly + 0.12, lx + 0.5, ly + 0.12, color, width=1.6, dash=dash)
        tw = 0.62 + 0.34 * len(name)
        k.text(
            lx + 0.6, ly - 0.06, tw, 0.36, name, 8.6, bold=True, color=color, anchor="m"
        )
        lx += 0.6 + tw + 0.25
    k.line_chart(
        ix,
        ly + 0.62,
        iw,
        h - (ly + 0.62 - y) - 0.75,
        Q3["axes"],
        [(Q3["exec"], NAVY, None), (Q3["member"], TEAL, "dash")],
        Q3["ymin"],
        Q3["ymax"],
        avg=Q3["avg"],
    )


def render_coaching(k):
    x, y, w, h = MX, 13.98, CW, 4.5
    cx = k.band(x, y, w, h, "코칭 포인트", NAVY, BAND, label_w=3.7)
    k.text(x + 0.42, y + 2.44, 3.7, 0.4, "코칭 메모 예시", 8.6, color=SUB, align="c")
    total = x + w - 0.45 - cx
    gap = 0.5
    col = (total - 2 * gap) / 3
    for i, (num, title, txt) in enumerate(COACHING):
        px = cx + i * (col + gap)
        k.oval(px, y + 0.6, 0.66, NAVY)
        k.text(
            px,
            y + 0.6,
            0.66,
            0.66,
            num,
            10,
            bold=True,
            color=rgb("FFFFFF"),
            align="c",
            anchor="m",
        )
        k.text(
            px + 0.92,
            y + 0.62,
            col - 0.92,
            0.5,
            title,
            11.4,
            bold=True,
            color=NAVY,
            anchor="m",
        )
        k.text(px, y + 1.5, col, h - 1.9, txt, 9.6, color=BODY, line_spacing=1.32)


def main():
    k = Kit(size=WIDE)
    k.text(MX, 0.55, 20, 1.0, TITLE, 25, bold=True, color=INK, anchor="m")
    cx = k.band(MX, 1.9, CW, 2.42, "총평", NAVY, BAND)
    k.bullets(cx, 2.24, CW - (cx - MX) - 0.5, SUMMARY, NAVY)
    cy, ch, gap = 4.6, 8.9, 0.45
    cw = (CW - 2 * gap) / 3
    for i, render in enumerate((render_q1, render_q2, render_q3)):
        render(k, MX + i * (cw + gap), cy, cw, ch)
    render_coaching(k)
    k.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
