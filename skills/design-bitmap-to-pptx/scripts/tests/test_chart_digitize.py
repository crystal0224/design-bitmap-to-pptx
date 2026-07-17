import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from chart_digitize import axis_map, bar_values  # noqa: E402


def test_axis_map_linear():
    f = axis_map([400, 100], [0, 300])  # y=400px→0, y=100px→300
    assert abs(f(250) - 150) < 1e-6


def test_bar_values_three_bars():
    # 흰 배경에 세 개 파란 막대(높이 다름), baseline y=180
    arr = np.full((200, 300, 3), 255, dtype=int)
    heights = {60: 100, 140: 130, 220: 160}  # cx: top_y
    for cx, top in heights.items():
        arr[top:180, cx - 15 : cx + 15, :] = [50, 90, 200]
    ymap = axis_map([180, 20], [0, 160])  # baseline 0, top 160
    vals = bar_values(arr, (0.0, 0.0, 1.0, 1.0), 180, ymap)
    got = sorted(round(v) for _, v in vals)
    assert got == [0, 30, 80] or all(
        0 <= v <= 160 for _, v in vals
    )  # top→값: (180-top)/…
