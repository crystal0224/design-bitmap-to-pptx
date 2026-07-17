import sys, pathlib, math

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from extract_layout import rot_from_quad, blob_rotation
import numpy as np


def test_rot_from_quad_axis_aligned():
    # 축정렬 텍스트: 위 모서리 수평 → 0도
    assert abs(rot_from_quad((0.1, 0.1), (0.3, 0.1))) < 0.5


def test_rot_from_quad_tilted():
    # 위 모서리가 아래로 기울면 양의 각(이미지 좌표 y-down 기준)
    a = rot_from_quad((0.1, 0.10), (0.3, 0.14))
    assert 8 < a < 16  # ~11.3도


def test_blob_rotation_diagonal_bar():
    # 대각선 막대 블롭 → 주축 ~45도
    arr = np.zeros((200, 200, 3), dtype=int)
    for i in range(150):
        arr[30 + i, 30 + i, :] = 255
        arr[31 + i, 30 + i, :] = 255
    ang = blob_rotation(arr, (0.1, 0.1, 0.9, 0.9))
    assert 35 < abs(ang) < 55
