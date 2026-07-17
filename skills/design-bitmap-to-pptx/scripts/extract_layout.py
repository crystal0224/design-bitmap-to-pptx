#!/usr/bin/env python3
"""비트맵 디자인의 레이아웃 지오메트리를 실측한다 — 좌표 눈대중 금지.

배경색 대비 projection profile 로 가로 밴드 → 밴드 내 세로 블록을 검출하고,
각 영역의 분수 좌표와 목표 판형(cm) 환산값을 출력한다.
--ocr 을 주면 macOS Vision OCR(ocr_bitmap.swift)을 함께 돌려 텍스트 블록별
위치·추정 폰트 pt 까지 병합한 "레이아웃 스펙"을 낸다.

사용법
  python3 extract_layout.py IMG.png                 # 지오메트리만
  python3 extract_layout.py IMG.png --ocr           # 지오메트리 + OCR 텍스트/폰트 추정
  python3 extract_layout.py IMG.png --page 29.7x21  # A4 가로 등 판형 지정(기본 16:9 WIDE)
  python3 extract_layout.py IMG.png --rot           # 회전 감지(텍스트 quad + 도형 PCA)

의존성: Pillow, numpy. (--ocr 은 swift + 같은 폴더의 ocr_bitmap.swift)

주의: OCR 은 한글 본문에는 강하지만 한자(智勇德)·꾸밈 글리프·겹친 표기(74/100)는
오독한다 — 한자/숫자 조합은 반드시 원본 이미지를 눈으로 재확인할 것.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PT_PER_CM = 28.3465
# OCR bbox 는 ascender~descender 포함 → 폰트 pt 는 bbox 높이보다 작다. 실측 보정계수.
FONT_BBOX_RATIO = 0.72


def load(path):
    import numpy as np
    from PIL import Image

    im = Image.open(path).convert("RGB")
    return im, np.asarray(im, dtype=int)


def content_mask(arr, tol=26, bg=None):
    """배경 대비 tol 이상 벗어난 픽셀 = 콘텐츠. bg=None이면 4모서리에서 추정하되,
    모서리 색이 서로 불일치하면(full-bleed 배경·모서리까지 닿는 사이드바 의심)
    전체 최빈색으로 폴백해 마스크 반전을 막는다."""
    import numpy as np

    if bg is None:
        patches = [arr[:12, :12], arr[:12, -12:], arr[-12:, :12], arr[-12:, -12:]]
        meds = np.array([np.median(pt.reshape(-1, 3), axis=0) for pt in patches])
        spread = np.abs(meds - meds.mean(axis=0)).sum(axis=1).max()
        if spread > 3 * tol:  # 모서리 색 불일치 → full-bleed 의심 → 최빈색
            q = (arr // 16 * 16).reshape(-1, 3)
            vals, counts = np.unique(q, axis=0, return_counts=True)
            bg = vals[counts.argmax()]
        else:
            bg = np.median(meds, axis=0)
    return np.abs(arr - np.asarray(bg)).sum(axis=2) > tol


def runs(profile, thresh, min_gap_frac, min_size_frac, n):
    """1D 프로파일에서 thresh 초과 구간을 찾고 작은 틈은 병합."""
    on = profile > thresh
    segs = []
    start = None
    for i, v in enumerate(on):
        if v and start is None:
            start = i
        elif not v and start is not None:
            segs.append([start, i])
            start = None
    if start is not None:
        segs.append([start, len(on)])
    # 작은 틈 병합
    merged = []
    min_gap = max(2, int(n * min_gap_frac))
    for s in segs:
        if merged and s[0] - merged[-1][1] < min_gap:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    min_size = max(2, int(n * min_size_frac))
    return [s for s in merged if s[1] - s[0] >= min_size]


def detect(arr, tol=26, bg=None, col_gap=0.005, col_size=0.012):
    """가로 밴드 → 밴드 내 세로 블록. [(band(y0,y1), [col(x0,x1), ...]), ...] 분수 좌표.
    col_gap/col_size 를 낮추면 작은 아이콘·구분선·페이지번호가 덜 버려진다(감사: min_size 손실)."""
    H, W = arr.shape[:2]
    mask = content_mask(arr, tol, bg)
    rows = runs(mask.mean(axis=1), 0.010, min_gap_frac=0.012, min_size_frac=0.015, n=H)
    out = []
    for y0, y1 in rows:
        band = mask[y0:y1]
        cols = runs(
            band.mean(axis=0), 0.010, min_gap_frac=col_gap, min_size_frac=col_size, n=W
        )
        out.append(((y0 / H, y1 / H), [(x0 / W, x1 / W) for x0, x1 in cols]))
    return out


def run_ocr(img_path, mode="ko"):
    """Vision OCR. mode="ko"(기본) = 한국어 우선(기존 동작 그대로) /
    "zh" = 한자 우선 패스(ocr_consensus 가 한자 사각지대 블록 재인식용으로 호출).
    ⚠️ Vision 단일 패스는 한국어와 한자를 동시에 못 함 → 두 모드는 상호배타. zh 패스의
    한글 결과는 신뢰 불가(호출측이 한자 블록만 취해야 함)."""
    swift_src = Path(__file__).with_name("ocr_bitmap.swift")
    cmd = ["swift", str(swift_src), str(img_path)]
    if mode != "ko":
        cmd.append(mode)  # "ko" 는 인자 없이(swift 기본) → 기존 호출과 byte-identical
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if res.returncode != 0:
        print(f"(OCR 실패: {res.stderr.strip()[:200]})", file=sys.stderr)
        return []
    items = []
    for line in res.stdout.splitlines():
        parts = line.split("\t")
        # 신버전: fx fy fw fh conf text ... tlx tly trx try (뒤 4컬럼 = quad).
        # 앞 5개 숫자 + 뒤 4개 숫자로 parse 하고 나머지 가운데가 text → 텍스트에 탭이 있어도 안전.
        if len(parts) >= 10:
            try:
                quad = tuple(map(float, parts[-4:]))
                fx, fy, fw, fh, conf = map(float, parts[:5])
                text = "\t".join(parts[5:-4])
                items.append((fx, fy, fw, fh, conf, text, quad))
                continue
            except ValueError:
                pass  # 마지막 4컬럼이 숫자가 아니면 구버전 규칙으로 폴백
        if len(parts) == 6:  # fx fy fw fh conf text
            fx, fy, fw, fh, conf = map(float, parts[:5])
            items.append((fx, fy, fw, fh, conf, parts[5]))
        elif len(parts) == 5:  # 구버전 호환
            fx, fy, fw, fh = map(float, parts[:4])
            items.append((fx, fy, fw, fh, 1.0, parts[4]))
    return items


def verify_flag(conf, text):
    """눈으로 재확인해야 하는 라인 표시: 저신뢰도 / 한자 / 숫자 포함(겹침표기 오독 위험)."""
    reasons = []
    if conf < 0.85:
        reasons.append(f"신뢰도 {conf:.2f}")
    if any(0x4E00 <= ord(c) <= 0x9FFF for c in text):
        reasons.append("한자")
    if any(c.isdigit() for c in text):
        reasons.append("숫자")
    return f"  ⚠️ 재확인({','.join(reasons)})" if reasons else ""


def pt_estimate(fh, page_h, text):
    """텍스트 유형별 bbox→pt 보정(단일 0.72 상수의 계통오차 완화).
    디센더 없는 대문자/숫자/한자 ~0.90, 한글 ~0.74, 소문자 혼합 라틴 ~0.70."""
    base = fh * page_h * PT_PER_CM
    t = text.strip()
    if t and not any("a" <= c <= "z" for c in t):
        has_hangul = any(0xAC00 <= ord(c) <= 0xD7A3 for c in t)
        ratio = 0.74 if has_hangul else 0.90
    else:
        ratio = 0.70
    return base * ratio, ratio


def assign_text(ocr_items, bands):
    """각 OCR bbox 중심을 밴드/컬럼에 point-in-rect 귀속 → 텍스트-컨테이너 관계 복원.
    다단에서 텍스트가 엉뚱한 카드로 섞이는 것 방지."""
    out = []
    for it in ocr_items:
        fx, fy, fw, fh = it[:4]
        cx, cy = fx + fw / 2, fy + fh / 2
        loc = None
        for bi, ((by0, by1), cols) in enumerate(bands):
            if by0 <= cy <= by1:
                cj = next(
                    (j for j, (x0, x1) in enumerate(cols) if x0 <= cx <= x1), None
                )
                loc = (bi, cj)
                break
        out.append((it, loc))
    return out


def crop_blocks(im, bands, outdir):
    """검출 밴드/블록을 잘라 저장 — 삽입 사진·지도·QR·복잡 요소를 picture() 로 배치할 소스."""
    import os

    os.makedirs(outdir, exist_ok=True)
    W, H = im.size
    paths = []
    for bi, ((fy0, fy1), cols) in enumerate(bands):
        for cj, (fx0, fx1) in enumerate(cols):
            box = (int(fx0 * W), int(fy0 * H), int(fx1 * W), int(fy1 * H))
            if box[2] - box[0] < 4 or box[3] - box[1] < 4:
                continue
            fp = os.path.join(outdir, f"band{bi}_col{cj}.png")
            im.crop(box).save(fp)
            paths.append((bi, cj, fp, box))
    return paths


def blobs(arr, tol=26):
    """connected-component 로 개별 blob bbox — projection 이 못 잡는 겹침·비직사각 요소.
    scipy 없으면 None(감사: 겹침 z-order 복원 한계)."""
    try:
        from scipy import ndimage
    except Exception:
        return None
    import numpy as np

    m = content_mask(arr, tol)
    lab, n = ndimage.label(m)
    H, W = arr.shape[:2]
    out = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(xs) < 0.0002 * H * W:
            continue
        out.append((xs.min() / W, ys.min() / H, xs.max() / W, ys.max() / H, len(xs)))
    return sorted(out, key=lambda b: -b[4])


def rot_from_quad(tl, tr):
    """Vision quad 위 모서리 기울기 → 회전 도수(이미지 y-down, 시계방향=양).

    tl, tr = (x, y) 정규화 좌표(좌상단/우상단 코너). 위 모서리가 아래로
    기울면(우측 y 증가) 양의 각. 축정렬(수평)이면 ~0."""
    import math

    return math.degrees(math.atan2(tr[1] - tl[1], tr[0] - tl[0]))


def blob_rotation(arr, blob_bbox):
    """blob 픽셀좌표 PCA 주축 각도(도). 축정렬이면 ~0/90.

    blob_bbox = (fx0, fy0, fx1, fy1) 분수 좌표. 반환은 이미지 y-down 좌표계의
    주축 각(atan2(dy, dx)). 대각 막대는 ~±45, 축정렬 가로 막대는 ~0."""
    import math

    import numpy as np

    H, W = arr.shape[:2]
    x0, y0 = int(blob_bbox[0] * W), int(blob_bbox[1] * H)
    x1, y1 = int(blob_bbox[2] * W), int(blob_bbox[3] * H)
    m = content_mask(arr)[y0:y1, x0:x1]
    ys, xs = np.where(m)
    if len(xs) < 10:
        return 0.0
    pts = np.stack([xs, ys]).astype(float)
    pts -= pts.mean(axis=1, keepdims=True)
    cov = np.cov(pts)
    w, v = np.linalg.eigh(cov)
    major = v[:, int(np.argmax(w))]
    ang = math.degrees(math.atan2(major[1], major[0]))
    # 주축 방향(고유벡터 부호)은 eigh 규약상 임의 → 선 방향은 mod 180.
    # 정준 범위 (-90, 90] 로 접어 ±45 와 ±135 가 같은 기울기로 보고되게 한다.
    while ang > 90:
        ang -= 180
    while ang <= -90:
        ang += 180
    return ang


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    img_path = argv[0]
    page_w, page_h = 33.867, 19.05  # WIDE 기본
    do_ocr = "--ocr" in argv
    do_crop = "--crop" in argv
    do_assign = "--assign" in argv
    do_blobs = "--blobs" in argv
    do_rot = "--rot" in argv
    tol = 26
    bg = None
    col_gap, col_size = 0.005, 0.012
    for i, a in enumerate(argv):
        if a == "--page" and i + 1 < len(argv):
            page_w, page_h = map(float, argv[i + 1].lower().split("x"))
        elif a == "--tol" and i + 1 < len(argv):
            tol = float(argv[i + 1])
        elif a == "--bg" and i + 1 < len(argv):
            h = argv[i + 1].lstrip("#")
            bg = [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
        elif a == "--min-gap" and i + 1 < len(argv):
            col_gap = float(argv[i + 1])
        elif a == "--min-size" and i + 1 < len(argv):
            col_size = float(argv[i + 1])

    im, arr = load(img_path)
    W, H = im.size
    print(f"# {img_path}")
    print(
        f"image {W}x{H}  ratio {W/H:.3f}   page {page_w}x{page_h}cm (ratio {page_w/page_h:.3f})"
    )
    if abs(W / H - page_w / page_h) > 0.04:
        print("⚠️  이미지 비율과 판형 비율이 다름 — 판형을 비트맵 비율에 맞출 것 (--page)")

    def cm(fx, fy, fw, fh):
        return f"x={fx*page_w:5.2f} y={fy*page_h:5.2f} w={fw*page_w:5.2f} h={fh*page_h:5.2f}"

    bands = detect(arr, tol, bg, col_gap, col_size)
    print("\n## 밴드/블록 (분수 → cm)")
    for bi, ((fy0, fy1), cols) in enumerate(bands):
        print(
            f"band{bi}  fy {fy0:.3f}–{fy1:.3f}   y {fy0*page_h:.2f}–{fy1*page_h:.2f}cm  (h {(fy1-fy0)*page_h:.2f}cm)"
        )
        for ci, (fx0, fx1) in enumerate(cols):
            print(
                f"   col{ci}  fx {fx0:.3f}–{fx1:.3f}   x {fx0*page_w:.2f}–{fx1*page_w:.2f}cm  (w {(fx1-fx0)*page_w:.2f}cm)"
            )

    # OCR 은 --ocr 또는 --rot(텍스트 quad 회전) 에서 필요 → 한 번만 실행해 공유.
    ocr_items = run_ocr(img_path) if (do_ocr or do_rot) else None

    if do_ocr:
        print("\n## OCR 텍스트 (위치 cm · 유형별 추정 pt · 밴드귀속 · ⚠️=눈 재확인)")
        items = ocr_items
        assigned = (
            assign_text(items, bands) if do_assign else [(it, None) for it in items]
        )
        for it, loc in assigned:
            fx, fy, fw, fh, conf, text = it[:6]
            est_pt, ratio = pt_estimate(fh, page_h, text)
            locs = f" band{loc[0]}/col{loc[1]}" if (do_assign and loc) else ""
            print(
                f"[{cm(fx, fy, fw, fh)}] ~{est_pt:4.1f}pt(r{ratio}){locs}  {text}{verify_flag(conf, text)}"
            )

    if do_blobs:
        bl = blobs(arr, tol)
        if bl is None:
            print("\n## blobs: scipy 미설치 — connected-component 생략(겹침 z-order 복원 불가)")
        else:
            print(
                f"\n## blobs (connected-component, 상위 {min(20,len(bl))}개 · 겹침/비직사각 요소)"
            )
            for fx0, fy0, fx1, fy1, area in bl[:20]:
                print(f"   [{cm(fx0, fy0, fx1-fx0, fy1-fy0)}]  area~{area}")

    if do_rot:
        print("\n## 회전 감지 (텍스트 quad + 도형 PCA · ⚠️=사람 확인 · 축정렬 ≤2° 제외)")
        any_rot = False
        for it in ocr_items or []:
            if len(it) >= 7 and it[6] is not None:
                q = it[6]  # (tlx, tly, trx, try)
                deg = rot_from_quad((q[0], q[1]), (q[2], q[3]))
                if abs(deg) > 2:
                    any_rot = True
                    fx, fy, fw, fh, conf, text = it[:6]
                    print(f"[{cm(fx, fy, fw, fh)}] ⚠️ 회전 ~{deg:.0f}°  {text}")
        bl = blobs(arr, tol)
        if bl is None:
            print("   (blob PCA: scipy 미설치 — 도형 회전 생략)")
        else:
            for fx0, fy0, fx1, fy1, area in bl[:20]:
                deg = blob_rotation(arr, (fx0, fy0, fx1, fy1))
                # 가장 가까운 축(0/90)으로부터의 편차만 회전으로 본다(세로 블록 90° 오탐 방지).
                dev = deg - 90 if deg > 45 else (deg + 90 if deg <= -45 else deg)
                if abs(dev) > 2:
                    any_rot = True
                    print(
                        f"[{cm(fx0, fy0, fx1-fx0, fy1-fy0)}] ⚠️ 회전 ~{dev:.0f}° (blob PCA)  area~{area}"
                    )
        if not any_rot:
            print("✓ 회전 요소 없음 (|각도| ≤ 2°)")

    if do_crop:
        outdir = str(Path(img_path).with_suffix("")) + "_crops"
        paths = crop_blocks(im, bands, outdir)
        print(f"\n## crop {len(paths)}개 → {outdir}/ (picture() 배치 소스)")
        for bi, cj, fp, box in paths:
            print(f"   band{bi}/col{cj}  {Path(fp).name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
