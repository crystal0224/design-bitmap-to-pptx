"""OCR 다중엔진 합의 + 저대비 재스캔 단위 테스트 (Task 3).

consensus / low_contrast_regions 는 pytesseract·swift 없이도 순수하게 검증한다
(무거운 의존성은 tess_ocr/rescan 안에서만 lazy import)."""

import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from ocr_consensus import consensus, low_contrast_regions  # noqa: E402


def test_consensus_agree():
    v = [(0.1, 0.1, 0.2, 0.05, 0.9, "매출")]
    t = [(0.1, 0.1, 0.2, 0.05, 0.9, "매출")]
    c = consensus(v, t)
    assert c[0]["agree"] is True


def test_consensus_disagree_hanja():
    v = [(0.1, 0.1, 0.1, 0.1, 0.9, "知")]
    t = [(0.1, 0.1, 0.1, 0.1, 0.9, "智")]
    c = consensus(v, t)
    assert c[0]["agree"] is False and c[0]["is_hanja"] is True


def test_low_contrast_detects_dark_band():
    # 역극성(어두운 네이비 + 얇은 흰 글씨 획) — 실제 배너처럼 행 배경은 어둡게 유지.
    # (감사 A3: 이전 픽스처는 밝은 블록이 폭의 63%라 행 중앙값이 밝아져 검출 0 → 가짜 통과였음)
    arr = np.full((100, 300, 3), 20, dtype=int)  # 어두운 네이비 배경 전체
    for r in range(20, 50):  # 20~50행에 얇은 흰 획 3개(각 행의 ~5%만 밝음 → 행 중앙값은 어둠 유지)
        arr[r, 30:35, :] = 240
        arr[r, 60:66, :] = 240
        arr[r, 100:104, :] = 240
    regs = low_contrast_regions(arr, [((0.0, 1.0), [(0.0, 1.0)])])
    assert len(regs) >= 1  # 역극성 스트립을 실제로 검출해야 함(동어반복 금지)
    # 검출 bbox가 흰 글씨 행(fy 0.20~0.50)과 겹쳐야 함
    assert any(fy0 <= 0.50 and fy1 >= 0.20 for _, fy0, _, fy1 in regs)


def test_low_contrast_ignores_normal_contrast():
    # 흰 배경 + 어두운 얇은 글씨(정상 극성) → 역극성 검출 0 (오탐 방지)
    arr = np.full((100, 300, 3), 245, dtype=int)
    for r in range(20, 50):
        arr[r, 30:35, :] = 20
    regs = low_contrast_regions(arr, [((0.0, 1.0), [(0.0, 1.0)])])
    assert regs == []
