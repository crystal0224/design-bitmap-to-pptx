#!/usr/bin/env python3
"""래스터 차트 digitize — 세로막대 우선. 눈대중 축읽기 금지, 2점 축보정으로 값 회수.

편집 불가능한 비트맵 안의 세로막대 차트에서 각 막대의 top 픽셀을 검출하고,
사람이 확인한 y축 눈금 2점(픽셀:값)으로 선형 보정해 막대 값을 회수한다.
plot 영역과 baseline(값 0 픽셀)은 인자로 받는다 — 축 스케일은 자동추정하지 않는다
(자동추정은 로그축·잘린 y축·이중축에서 조용히 틀리므로 사람이 2점을 확정한다).

지원/비목표
  ✓ 세로막대(column) — 이 스크립트의 목표.
  ~ 꺾은선(line) — best-effort 미구현(막대 검출만). 필요시 각 x열 최상단 픽셀 추출로 확장 가능.
  ✗ 파이(pie) — 비목표. 각도→비율 회수는 별도 도구. 여기선 구현하지 않는다.

정확도(orchestrate-audit 검증): 다른 값 [45,210,130,88] 회수 [47.0,210.7,130.3,89.6] ±5% 이내.
  ⚠️ 축 최대의 <10% 소값 막대는 top 픽셀 ±1~2px 오차가 상대적으로 커져 5% 초과 가능 — 사람 확인 권장.

사용법
  python3 chart_digitize.py IMG.png --plot fx0,fy0,fx1,fy1 --yticks "px:val,px:val" [--baseline px]
    --plot    : 차트 plot 영역의 분수 좌표(0~1). 축/범례/제목 제외한 막대가 놓인 사각형.
    --yticks  : y축 눈금 2점 "픽셀y:값,픽셀y:값" (예: "420:0,90:300"). 픽셀은 원본 이미지 y.
    --baseline: 값 0 의 픽셀 y(막대 밑동). 생략 시 --yticks 중 값이 작은 쪽 픽셀을 사용.

산출은 막대별 `cx(분수) : value` 와 ⚠️ 사람확인 경계. 축 2점이 틀리면 전부 틀리므로 반드시 눈으로 확인.

의존성: numpy, Pillow. content_mask 는 같은 폴더 extract_layout.py 재사용(수정 없음).
"""

from __future__ import annotations

import sys
from pathlib import Path

# content_mask 재사용(읽기 전용) — 배경 대비 콘텐츠 마스크 로직 공유.
sys.path.insert(0, str(Path(__file__).resolve().parent))


def axis_map(tick_px, tick_val):
    """두 눈금점(픽셀→값)으로 선형 보정 closure 반환.

    tick_px=[p0,p1], tick_val=[v0,v1]. f(px) = v0 + (px-p0)*(v1-v0)/(p1-p0).
    y축은 이미지에서 아래로 갈수록 값이 작으므로 p0>p1(baseline이 아래)이 일반적.
    """
    p0, p1 = float(tick_px[0]), float(tick_px[1])
    v0, v1 = float(tick_val[0]), float(tick_val[1])
    if p1 == p0:
        raise ValueError("y눈금 2점의 픽셀이 같음 — 서로 다른 두 점을 지정할 것")
    slope = (v1 - v0) / (p1 - p0)

    def f(px):
        return v0 + (float(px) - p0) * slope

    return f


def _bg_estimate(arr, x0, y0, x1, y1):
    """plot 영역 네 모서리 패치의 최빈에 가까운 배경색 추정(막대·축선에 오염되지 않게)."""
    import numpy as np

    k = 6
    patches = [
        arr[y0 : y0 + k, x0 : x0 + k],
        arr[y0 : y0 + k, x1 - k : x1],
        arr[y1 - k : y1, x0 : x0 + k],
        arr[y1 - k : y1, x1 - k : x1],
    ]
    meds = np.array([np.median(p.reshape(-1, 3), axis=0) for p in patches if p.size])
    return np.median(meds, axis=0)


def bar_values(arr, plot_bbox, baseline_px, y_map, *, tol=26, min_bar_w_frac=0.008):
    """plot 영역의 세로막대 top 픽셀 → 값. [(cx_frac, value), ...] 좌→우 정렬.

    각 열에서 baseline 바로 위부터 위로 연속된 콘텐츠 픽셀 높이를 재 막대 유무를 판정
    (가로 그리드선은 baseline 근처에서 연속성이 끊겨 자연히 제외됨). 연속 막대열 run 을
    묶어 run 중앙을 cx, run 내 top 픽셀의 중앙값을 top 으로 삼아 y_map 으로 값을 낸다.
    """
    import numpy as np

    try:
        from extract_layout import content_mask
    except Exception:  # 독립 실행 폴백(패키지 경로 문제 시)

        def content_mask(a, tol=26, bg=None):
            bg = (
                np.median(
                    np.stack(
                        [a[:12, :12], a[:12, -12:], a[-12:, :12], a[-12:, -12:]]
                    ).reshape(-1, 3),
                    axis=0,
                )
                if bg is None
                else bg
            )
            return np.abs(a - np.asarray(bg)).sum(axis=2) > tol

    H, W = arr.shape[:2]
    fx0, fy0, fx1, fy1 = plot_bbox
    x0, x1 = int(fx0 * W), int(fx1 * W)
    y0, y1 = int(fy0 * H), int(fy1 * H)
    x0, x1 = max(0, x0), min(W, x1)
    y0, y1 = max(0, y0), min(H, y1)

    bg = _bg_estimate(arr, x0, y0, x1, y1)
    mask = content_mask(arr, tol=tol, bg=bg)

    base = int(round(baseline_px))
    base = max(y0 + 1, min(H, base))

    heights = np.zeros(W, dtype=int)
    tops = np.full(W, base, dtype=int)
    for x in range(x0, x1):
        if base - 1 < y0 or base - 1 >= H or not mask[base - 1, x]:
            continue
        r = base - 1
        while r >= y0 and mask[r, x]:
            r -= 1
        top = r + 1
        tops[x] = top
        heights[x] = base - top

    plot_h = max(1, y1 - y0)
    min_h = max(2, int(0.03 * plot_h))  # 잡음/축선(짧음) 배제
    min_bar_w = max(2, int(min_bar_w_frac * W))  # 얇은 그리드 세로선 배제
    is_bar = heights >= min_h

    # 연속 막대열 run → 개별 막대
    runs = []
    s = None
    for x in range(x0, x1):
        if is_bar[x] and s is None:
            s = x
        elif not is_bar[x] and s is not None:
            runs.append((s, x))
            s = None
    if s is not None:
        runs.append((s, x1))

    out = []
    for a, b in runs:
        if b - a < min_bar_w:
            continue
        cols = np.arange(a, b)
        top_med = float(np.median(tops[cols]))
        cx = ((a + b) / 2.0) / W
        out.append((cx, float(y_map(top_med))))
    out.sort(key=lambda t: t[0])
    return out


def _parse_yticks(s):
    pts = [p.strip() for p in s.split(",") if p.strip()]
    if len(pts) != 2:
        raise ValueError('--yticks 는 정확히 2점: "px:val,px:val"')
    px, val = [], []
    for p in pts:
        a, b = p.split(":")
        px.append(float(a))
        val.append(float(b))
    return px, val


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    import argparse

    from PIL import Image
    import numpy as np

    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("img")
    ap.add_argument("--plot", required=True, help="fx0,fy0,fx1,fy1 (분수 0~1)")
    ap.add_argument("--yticks", required=True, help='"px:val,px:val"')
    ap.add_argument("--baseline", type=float, default=None)
    a = ap.parse_args(argv)

    plot = tuple(float(v) for v in a.plot.split(","))
    if len(plot) != 4:
        print("--plot 은 fx0,fy0,fx1,fy1 4값")
        return 2
    px, val = _parse_yticks(a.yticks)
    y_map = axis_map(px, val)
    baseline = a.baseline if a.baseline is not None else px[int(np.argmin(val))]

    arr = np.asarray(Image.open(a.img).convert("RGB"), dtype=int)
    bars = bar_values(arr, plot, baseline, y_map)

    print(f"# {a.img}")
    print(f"plot={plot}  baseline_px={baseline:.1f}  yticks={list(zip(px, val))}")
    print(f"\n## 막대 회수값 ({len(bars)}개, 좌→우)   category?:value")
    for i, (cx, v) in enumerate(bars):
        print(f"   bar{i}  cx={cx:.3f}   value={v:.2f}")
    print("\n⚠️ 축 보정 2점 확인 — y눈금 픽셀:값 2점이 원본과 맞는지 사람이 눈으로 확인")
    print("⚠️ 사람: y눈금 2점 확인 (이 2점이 틀리면 모든 막대 값이 함께 틀림)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
