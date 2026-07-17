#!/usr/bin/env python3
"""OCR 다중엔진 합의 + 저대비(역극성) 재스캔 — 한자·저대비 오독을 반자동으로 회수한다.

macOS Vision(기존 ocr_bitmap.swift) 과 Tesseract 두 엔진을 각각 돌려 같은 위치의
텍스트를 대조한다. 두 엔진이 일치하면 `✓ 자동확정`, 어긋나면 `⚠️` 로 사람 눈-대조가
필요한 지점만 남긴다. 목표는 "완벽한 2nd 엔진"이 아니라 "불일치 플래그" — 한자(智勇德)·
겹침표기처럼 단일 엔진이 조용히 오독하는 잔여를 드러내는 안전망이다.

추가로, 네이비 배너 위 흰 글씨처럼 배경이 어둡고 글씨가 밝은 "역극성" 밴드는 표준 OCR
(어두운 글씨/밝은 배경 가정)이 놓치기 쉬우므로, 해당 영역을 반전(255-) 후 재-OCR 해
회수한다.

대외비: 전 과정 오프라인. Tesseract 는 로컬 바이너리(외부 업로드 0). Baidu/unlimited-ocr
경로는 사용하지 않는다.

사용법
  python3 ocr_consensus.py IMG.png                 # Vision+Tesseract 합의 + 저대비 재스캔
  python3 ocr_consensus.py IMG.png --lang kor+eng  # tesseract 언어팩 지정
  python3 ocr_consensus.py IMG.png --no-vision     # Tesseract 단독(Vision 미가용 환경)

의존성: pytesseract + tesseract(chi_tra/chi_sim/kor/eng 언어팩), Pillow, numpy.
        Vision 경유는 swift + 같은 폴더 ocr_bitmap.swift(--no-vision 로 우회 가능).

주의: 합의는 "위치가 겹치는(IoU>0.3) 블록"만 대조한다. 한쪽 엔진만 잡은 블록은
      대조 불가(⚠️ 단일엔진)로 표기 — 자동확정하지 않는다.
"""

from __future__ import annotations

import sys
from pathlib import Path

# tesseract 기본 언어: 번체·간체 한자 + 한글 + 영문 (한자 오독 회수가 핵심 목적).
TESS_LANG = "chi_tra+chi_sim+kor+eng"
IOU_MATCH = 0.3
# 저대비(역극성) 판정: 배경 밝기 < DARK_BG 이고 배경보다 BRIGHT_DELTA 이상 밝은 픽셀이
# BRIGHT_FRAC 이상 → 어두운 배경 + 밝은 글씨.
DARK_BG = 100.0
BRIGHT_DELTA = 60.0
BRIGHT_FRAC = 0.01


# ------------------------------------------------------------------ 순수 유틸(무거운 의존성 없음)
def _luminance(arr):
    """RGB int 배열 → 휘도(Rec.601)."""
    import numpy as np

    a = np.asarray(arr, dtype=float)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def _norm(s):
    """비교용 정규화: 공백 제거 + casefold(라틴 대소문자 차이 무시)."""
    return "".join(ch for ch in str(s) if not ch.isspace()).casefold()


def _is_hanja(s):
    """CJK 통합 한자 포함 여부(智/勇/德 등 — 단일 엔진 오독 위험 신호)."""
    return any(0x4E00 <= ord(c) <= 0x9FFF for c in str(s))


def _bool_runs(flags):
    """1D bool 시퀀스에서 True 연속 구간 [(start,end), ...] (end 배타)."""
    runs = []
    start = None
    for i, v in enumerate(flags):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(flags)))
    return runs


def _iou(a, b):
    """두 (fx,fy,fw,fh) bbox 의 IoU(분수 좌표)."""
    ax0, ay0, aw, ah = a[:4]
    bx0, by0, bw, bh = b[:4]
    ax1, ay1, bx1, by1 = ax0 + aw, ay0 + ah, bx0 + bw, by0 + bh
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def consensus(vision_items, tess_items, *, iou_thresh=IOU_MATCH):
    """두 엔진 OCR 결과를 위치(IoU>iou_thresh)로 매칭해 합의 여부를 낸다.

    vision_items / tess_items: [(fx,fy,fw,fh,conf,text), ...] (분수 좌표, conf 0..1).
    반환: 각 Vision 블록별 dict {bbox,vision,tess,agree,is_hanja,iou,matched}.
      - agree: 정규화 텍스트 일치 시 True(단일엔진/미매칭은 False — 자동확정 금지).
      - is_hanja: 어느 한쪽이라도 한자 포함(오독 위험 신호).
      - matched: Tesseract 대응 블록을 찾았는지.
    """
    out = []
    used = set()
    for v in vision_items:
        vtext = v[5] if len(v) > 5 else ""
        best_j, best_iou = None, iou_thresh
        for j, t in enumerate(tess_items):
            if j in used:
                continue
            iou = _iou(v, t)
            if iou > best_iou:
                best_iou, best_j = iou, j
        if best_j is None:
            out.append(
                {
                    "bbox": tuple(v[:4]),
                    "vision": vtext,
                    "tess": None,
                    "agree": False,
                    "is_hanja": bool(_is_hanja(vtext)),
                    "iou": 0.0,
                    "matched": False,
                }
            )
            continue
        used.add(best_j)
        ttext = tess_items[best_j][5] if len(tess_items[best_j]) > 5 else ""
        agree = bool(_norm(vtext) != "" and _norm(vtext) == _norm(ttext))
        out.append(
            {
                "bbox": tuple(v[:4]),
                "vision": vtext,
                "tess": ttext,
                "agree": agree,
                "is_hanja": bool(_is_hanja(vtext) or _is_hanja(ttext)),
                "iou": round(best_iou, 3),
                "matched": True,
            }
        )
    return out


def low_contrast_regions(
    arr, bands, *, dark_bg=DARK_BG, bright_delta=BRIGHT_DELTA, bright_frac=BRIGHT_FRAC
):
    """OCR-적대적(역극성) 영역 검출 — 어두운 배경 + 밝은 글씨.

    표준 OCR 은 '밝은 배경 · 어두운 글씨'를 가정하므로 네이비 배너 위 흰 글씨는 놓치기 쉽다.
    그런 영역을 골라 rescan(반전 재-OCR) 대상으로 넘긴다.

    구현 주의: extract_layout.detect() 는 full-bleed 네이비 헤더가 있으면 모서리색 불일치로
    최빈색(≈흰색) 폴백을 타 밴드가 이미지 전체(y 0–1)로 뭉개질 수 있다. 그래서 밴드 전체의
    중앙값에만 의존하지 않고, 각 밴드/컬럼 안에서 '행 배경이 어둡고 밝은 글씨가 있는' 연속
    행-런(row-run)을 다시 찾아 어두운 하위 스트립(네이비 헤더)만 정확히 집어낸다.

    arr: RGB int 배열. bands: extract_layout.detect() 출력 [((fy0,fy1),[(fx0,fx1),...]),...].
    반환: 재스캔 대상 분수 bbox [(fx0,fy0,fx1,fy1), ...].
    """
    import numpy as np

    H, W = arr.shape[:2]
    lum = _luminance(arr)
    out = []
    for (fy0, fy1), cols in bands:
        y0, y1 = int(fy0 * H), int(fy1 * H)
        if y1 <= y0:
            continue
        col_list = cols if cols else [(0.0, 1.0)]
        for fx0, fx1 in col_list:
            x0, x1 = int(fx0 * W), int(fx1 * W)
            if x1 <= x0:
                continue
            sub = lum[y0:y1, x0:x1]
            if sub.size == 0:
                continue
            # 행별: 배경(중앙값)이 어둡고, 배경보다 확 밝은 픽셀이 있으면 역극성 행.
            row_bg = np.median(sub, axis=1)
            row_bright = (sub > (row_bg[:, None] + bright_delta)).mean(axis=1)
            dark_rows = (row_bg < dark_bg) & (row_bright >= bright_frac)
            min_run = max(1, int((y1 - y0) * 0.02))  # 잡음 행 무시(밴드 높이의 2%)
            for r0, r1 in _bool_runs(list(dark_rows)):
                if r1 - r0 < min_run:
                    continue
                out.append((x0 / W, (y0 + r0) / H, x1 / W, (y0 + r1) / H))
    return out


# ------------------------------------------------------------------ Tesseract 경로(lazy)
def _pytesseract():
    try:
        import pytesseract
    except Exception as e:  # pragma: no cover - 환경 의존
        raise RuntimeError(
            "pytesseract 미설치 — `pip install pytesseract` 후 `brew install tesseract tesseract-lang`"
        ) from e
    return pytesseract


def tess_ocr(img_path, *, lang=TESS_LANG, psm=4):
    """Tesseract OCR → Vision 과 동형 [(fx,fy,fw,fh,conf,text), ...] (분수 좌표, conf 0..1).

    단어 박스를 (block,par,line) 로 묶어 '라인' 단위로 집계한다 — Vision 이 라인 단위
    boundingBox 를 내므로, 라인끼리 맞춰야 IoU 매칭이 성립한다(단어 vs 라인 granularity
    불일치로 전부 '단일엔진' 되는 것 방지). psm 4 = 크기 다양한 단일 컬럼(포스터형 슬라이드에
    라인 집계가 가장 안정적). 한자(智勇德)도 이 모드에서 회수된다.
    """
    from PIL import Image

    pt = _pytesseract()
    im = Image.open(img_path).convert("RGB")
    W, H = im.size
    data = pt.image_to_data(
        im, lang=lang, config=f"--psm {psm}", output_type=pt.Output.DICT
    )
    groups = {}
    for i in range(len(data["text"])):
        text = (data["text"][i] or "").strip()
        if not text:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        if conf < 0:  # -1 = 신뢰도 없음(구분/공백 토큰)
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        groups.setdefault(key, []).append(
            (
                data["left"][i],
                data["top"][i],
                data["width"][i],
                data["height"][i],
                conf,
                text,
            )
        )
    out = []
    for words in groups.values():
        x0 = min(w[0] for w in words)
        y0 = min(w[1] for w in words)
        x1 = max(w[0] + w[2] for w in words)
        y1 = max(w[1] + w[3] for w in words)
        txt = " ".join(w[5] for w in words)
        conf = sum(w[4] for w in words) / len(words) / 100.0
        out.append((x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H, conf, txt))
    return sorted(out, key=lambda o: (o[1], o[0]))


def unmatched_tess(vision_items, tess_items, *, iou_thresh=IOU_MATCH):
    """Vision 이 놓친(어느 Vision 블록과도 IoU<=thresh) Tesseract 블록.

    Vision(ocr_bitmap.swift)은 ko-KR/en-US 전용이라 한자(智勇德)를 아예 못 잡는다 →
    그런 블록은 여기로 떨어진다. CLI 는 이 중 한자 블록을 'Vision 사각지대'로 승격해
    사람 눈-대조를 강제한다.
    """
    out = []
    for t in tess_items:
        if all(_iou(t, v) <= iou_thresh for v in vision_items):
            out.append(t)
    return out


def rescan(im, bbox, *, lang=TESS_LANG, upscale=3, psm=7):
    """저대비/역극성 영역 재-OCR: 배경이 글씨보다 어두우면 반전(255-) 후 Tesseract.

    im: PIL Image. bbox: 분수 (fx0,fy0,fx1,fy1). upscale: 작은 글씨 인식률용 확대 배수.
    psm 7 = 단일 텍스트 라인(배너/헤더 한 줄 가정). 반환: 인식 텍스트(strip).
    """
    import numpy as np
    from PIL import Image

    pt = _pytesseract()
    W, H = im.size
    x0, y0 = int(bbox[0] * W), int(bbox[1] * H)
    x1, y1 = int(bbox[2] * W), int(bbox[3] * H)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(W, max(x0 + 1, x1)), min(H, max(y0 + 1, y1))
    crop = im.crop((x0, y0, x1, y1)).convert("RGB")
    a = np.asarray(crop, dtype=int)
    bg = float(np.median(_luminance(a)))
    if bg < 128:  # 어두운 배경 → 반전해 '밝은 배경·어두운 글씨'로
        crop = Image.fromarray((255 - np.asarray(crop)).astype("uint8"))
    if upscale and upscale > 1:
        crop = crop.resize((crop.width * upscale, crop.height * upscale), Image.LANCZOS)
    # 이진화(Otsu) — 반전만으로는 저채도 배경(틸 등)에서 회수 실패(감사 A3: 틸 배너 회수='').
    # 흑백 대비를 극대화해 Tesseract 인식률을 색에 무관하게 만든다.
    g = np.asarray(crop.convert("L")).astype("uint8")
    hist = np.bincount(g.ravel(), minlength=256).astype(float)
    tot = float(g.size)
    sum_all = float((np.arange(256) * hist).sum())
    wB = sumB = 0.0
    best_t, best_var = 127, -1.0
    for t in range(256):
        wB += hist[t]
        if wB == 0:
            continue
        wF = tot - wB
        if wF == 0:
            break
        sumB += t * hist[t]
        between = wB * wF * ((sumB / wB) - ((sum_all - sumB) / wF)) ** 2
        if between > best_var:
            best_var, best_t = between, t
    crop = Image.fromarray(((g > best_t).astype("uint8")) * 255)
    txt = pt.image_to_string(crop, lang=lang, config=f"--psm {psm}")
    return txt.strip()


# ------------------------------------------------------------------ CLI
def _label(rec):
    """합의 결과 1블록 → 출력 라벨."""
    if not rec["matched"]:
        return "⚠️ 단일엔진(대조불가)"
    if rec["agree"]:
        return "✓"
    tag = " 한자" if rec["is_hanja"] else ""
    return f"⚠️{tag} [Vision|Tess]"


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 1
    img_path = argv[0]
    lang = TESS_LANG
    do_vision = "--no-vision" not in argv
    for i, a in enumerate(argv):
        if a == "--lang" and i + 1 < len(argv):
            lang = argv[i + 1]

    # 무거운/환경 의존 임포트는 여기서(순수 함수 단위테스트와 분리)
    from PIL import Image

    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)

    im = Image.open(img_path).convert("RGB")
    import numpy as np

    arr = np.asarray(im, dtype=int)

    vision_items = []
    if do_vision:
        try:
            from extract_layout import run_ocr

            vision_items = run_ocr(img_path)
        except Exception as e:
            print(f"(Vision OCR 미가용: {str(e)[:120]} — Tesseract 단독으로 진행)")
            do_vision = False

    tess_items = tess_ocr(img_path, lang=lang)

    print(f"# {img_path}")
    print(
        f"엔진: Vision={'on' if do_vision else 'off'}  Tesseract(lang={lang})  "
        f"블록 Vision={len(vision_items)} Tess={len(tess_items)}"
    )

    if do_vision:
        recs = consensus(vision_items, tess_items)
        agree_n = sum(1 for r in recs if r["agree"])
        flag_n = len(recs) - agree_n
        print(f"\n## 합의 (✓ {agree_n} / ⚠️ {flag_n})")
        for r in recs:
            fx, fy, fw, fh = r["bbox"]
            lab = _label(r)
            if r["agree"]:
                print(f"{lab}  [x={fx:.3f} y={fy:.3f}]  {r['vision']}")
            elif r["matched"]:
                print(
                    f"{lab}  [x={fx:.3f} y={fy:.3f}]  Vision='{r['vision']}'  "
                    f"Tess='{r['tess']}'  IoU={r['iou']}"
                )
            else:
                print(f"{lab}  [x={fx:.3f} y={fy:.3f}]  Vision='{r['vision']}'")
    else:
        print("\n## Tesseract 단독 결과 (⚠️ 2nd 엔진 대조 없음 — 전부 사람 확인)")
        for fx, fy, fw, fh, conf, text in tess_items:
            print(f"⚠️  [x={fx:.3f} y={fy:.3f}] conf={conf:.2f}  {text}")

    # Vision 사각지대 — ko-first Vision 이 못 잡은 Tesseract 한자 블록(智勇德 등).
    # 근본 보완(2026-07-12): 그 블록만 Vision "zh" 2차 패스로 재인식 →
    # Vision-zh vs Tesseract 진짜 2엔진 합의. 일치=✓ 자동확정, 불일치=⚠️ 눈-대조.
    if do_vision:
        blind = unmatched_tess(vision_items, tess_items)
        hanja_blind = [t for t in blind if _is_hanja(t[5])]
        if hanja_blind:
            try:
                from extract_layout import run_ocr

                vz = run_ocr(img_path, mode="zh")
            except Exception as e:
                vz = []
                print(f"(Vision zh 패스 미가용: {str(e)[:100]})")
            agree_n = 0
            lines = []
            for t in hanja_blind:
                fx, fy, fw, fh, conf, text = t[:6]
                best_v, best_iou = None, IOU_MATCH
                for v in vz:
                    iou = _iou(t, v)
                    if iou > best_iou:
                        best_iou, best_v = iou, v
                vtext = best_v[5] if best_v and len(best_v) > 5 else ""
                if vtext and _norm(vtext) == _norm(text):
                    agree_n += 1
                    lines.append(
                        f"✓ 한자  [x={fx:.3f} y={fy:.3f}]  {text}"
                        f"  (Vision-zh + Tesseract 일치)"
                    )
                elif vtext:
                    lines.append(
                        f"⚠️ 한자  [x={fx:.3f} y={fy:.3f}]  Vision-zh='{vtext}'"
                        f"  Tess='{text}'  IoU={best_iou:.2f}  (원본 눈-대조)"
                    )
                else:
                    lines.append(
                        f"⚠️ 한자  [x={fx:.3f} y={fy:.3f}] conf={conf:.2f}"
                        f"  Tess='{text}'  (Vision-zh 미검출 — 원본 눈-대조 필수)"
                    )
            print(
                f"\n## 한자 블록 {len(hanja_blind)}개 — Vision-zh 2차 패스 보완"
                f" (✓ 2엔진일치 {agree_n} / ⚠️ 확인필요 {len(hanja_blind) - agree_n})"
            )
            for ln in lines:
                print(ln)

    # 저대비(역극성) 밴드 재스캔
    try:
        from extract_layout import detect

        bands = detect(arr)
        regions = low_contrast_regions(arr, bands)
    except Exception as e:
        print(f"\n(저대비 영역 검출 생략: {str(e)[:120]})")
        regions = []
    if regions:
        print(f"\n## 저대비(역극성) 재스캔 — {len(regions)}개 영역 회수")
        for bbox in regions:
            recovered = rescan(im, bbox, lang=lang)
            fx0, fy0, fx1, fy1 = bbox
            mark = " ⚠️한자" if _is_hanja(recovered) else ""
            print(
                f"↺ [x={fx0:.3f}–{fx1:.3f} y={fy0:.3f}–{fy1:.3f}] "
                f"재스캔='{recovered}'{mark}"
            )
    else:
        print("\n## 저대비(역극성) 재스캔 — 대상 영역 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
