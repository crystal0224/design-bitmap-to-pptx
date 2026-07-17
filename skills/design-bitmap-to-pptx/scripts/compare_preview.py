#!/usr/bin/env python3
"""원본 비트맵 vs 렌더 프리뷰 비교 — 어긋난 위치를 밴드 단위로 지목.

동작
 1. 두 이미지를 각각 콘텐츠 bbox 로 자동 크롭(프리뷰 여백/판형 테두리 노이즈 제거) 후 정렬.
 2. 가로 밴드별 디프% 를 계산해 최악 밴드를 지목 → "어디를 고칠지"가 텍스트로 나옴.
 3. 2x2 합성 저장: [원본 | 렌더] 위, [50% 블렌드 | 차이 히트맵] 아래.
    블렌드의 이중상(ghosting) = 그 요소가 어긋남. 히트맵 빨강 = 차이 큰 곳.

사용법
  python3 compare_preview.py SOURCE.png RENDER.png [-o compare.png]
출력 경로를 print 하므로 바로 Read 로 열어 검수한다.

판정 가이드(경험칙): 밴드 디프 <5% 거의 일치 · 5–15% 부분 어긋남 · >15% 구조적 어긋남.
디프 0% 는 목표가 아님(폰트 렌더 차이는 남는다) — 목표는 이중상 소거와 밴드 간 균등한 낮은 디프.

의존성: Pillow, numpy. (밴드 검출은 같은 폴더 extract_layout.py 재사용)
"""

from __future__ import annotations

import sys

PANEL_W = 1200  # 패널당 최대 폭(px)


def crop_content(im):
    """콘텐츠 bbox 로 크롭 (배경=모서리 중앙값 기준)."""
    import numpy as np
    from extract_layout import content_mask

    arr = np.asarray(im.convert("RGB"), dtype=int)
    mask = content_mask(arr)
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return im
    pad = 4
    x0, x1 = max(0, xs.min() - pad), min(im.width, xs.max() + pad)
    y0, y1 = max(0, ys.min() - pad), min(im.height, ys.max() + pad)
    return im.crop((x0, y0, x1, y1))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src_path, ren_path = argv[0], argv[1]
    out_path = argv[argv.index("-o") + 1] if "-o" in argv else "compare.png"

    import numpy as np
    from PIL import Image, ImageDraw
    from extract_layout import detect

    src = crop_content(Image.open(src_path).convert("RGB"))
    ren = crop_content(Image.open(ren_path).convert("RGB"))
    if abs(src.width / src.height - ren.width / ren.height) > 0.02:
        print(
            f"⚠️  비율 불일치(크롭 후): source {src.width/src.height:.3f} vs render {ren.width/ren.height:.3f} — 판형/여백 확인"
        )
    ren = ren.resize(src.size)

    scale = min(1.0, PANEL_W / src.width)
    size = (int(src.width * scale), int(src.height * scale))
    s, r = src.resize(size), ren.resize(size)

    a = np.asarray(s, dtype=int)
    b = np.asarray(r, dtype=int)
    d = np.abs(a - b).sum(axis=2)  # 0..765
    overall = 100.0 * (d > 60).mean()

    # 밴드별 디프: 원본 크롭에서 밴드 검출 → 각 밴드 구간의 디프%
    print(f"전체 디프(>60): {overall:.1f}%   — 밴드별:")
    bands = detect(np.asarray(s, dtype=int))
    H = size[1]
    rows = []
    for bi, ((fy0, fy1), _cols) in enumerate(bands):
        seg = d[int(fy0 * H) : int(fy1 * H)]
        pct = 100.0 * (seg > 60).mean() if seg.size else 0.0
        rows.append((pct, bi, fy0, fy1))
        print(f"  band{bi} (fy {fy0:.2f}–{fy1:.2f}): {pct:5.1f}%")
    if rows:
        worst = max(rows)
        print(f"  → 최악: band{worst[1]} ({worst[0]:.1f}%) — 이 구간부터 수정")

    blend = Image.blend(s, r, 0.5)
    heat = np.full((*d.shape, 3), 255, dtype=np.uint8)
    heat[d > 60] = [255, 200, 200]
    heat[d > 180] = [220, 40, 40]
    heat_im = Image.fromarray(heat)

    pad, label_h = 10, 26
    W2 = size[0] * 2 + pad * 3
    H2 = (size[1] + label_h) * 2 + pad * 3
    canvas = Image.new("RGB", (W2, H2), (240, 242, 245))
    draw = ImageDraw.Draw(canvas)
    panels = [
        (s, "SOURCE"),
        (r, "RENDER"),
        (blend, "BLEND 50% (이중상=어긋남)"),
        (heat_im, "DIFF (빨강=차이)"),
    ]
    for i, (im, label) in enumerate(panels):
        col, row = i % 2, i // 2
        x = pad + col * (size[0] + pad)
        y = pad + row * (size[1] + label_h + pad)
        draw.text((x + 4, y + 4), label, fill=(20, 20, 20))
        canvas.paste(im, (x, y + label_h))
    canvas.save(out_path)
    print(out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
