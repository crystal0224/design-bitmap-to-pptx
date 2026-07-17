#!/usr/bin/env python3
"""비트맵 디자인 이미지에서 팔레트를 실측한다.

색을 눈대중/추측하지 말 것. 이 스크립트로 픽셀에서 직접 뜬다.

사용법
  # 1) 디스커버리: 크기·비율 + 지배색(quantize) + 대표 스와치
  python3 extract_palette.py IMG.png

  # 2) 타겟 샘플링: 분수 좌표(fx,fy) 를 5x5 평균으로 실측. 라벨 선택.
  python3 extract_palette.py IMG.png 0.075,0.19,navy 0.30,0.44,green_head ...
      → 각 포인트의 #RRGGBB 출력

  # 3) 특수 스캔: 특정 영역의 최다크(딥네이비/바 채움 찾기) · 최채도 틸
  python3 extract_palette.py IMG.png --darkest 0.34,0.55,0.62,0.60
  python3 extract_palette.py IMG.png --teal 0.62,0.52,0.98,0.74

의존성: Pillow (PIL).
"""

from __future__ import annotations

import sys


def _load(path):
    from PIL import Image

    return Image.open(path).convert("RGB")


def _hex(p):
    return f"#{p[0]:02X}{p[1]:02X}{p[2]:02X}"


def sample(im, fx, fy, r=3):
    W, H = im.size
    x, y = int(W * fx), int(H * fy)
    px = [
        im.getpixel((min(W - 1, max(0, x + dx)), min(H - 1, max(0, y + dy))))
        for dx in range(-r, r + 1)
        for dy in range(-r, r + 1)
    ]
    n = len(px)
    return (
        sum(p[0] for p in px) // n,
        sum(p[1] for p in px) // n,
        sum(p[2] for p in px) // n,
    )


def darkest(im, x0, y0, x1, y1):
    W, H = im.size
    best = (999, None)
    for xi in range(int(W * x0), int(W * x1), 2):
        for yi in range(int(H * y0), int(H * y1), 2):
            p = im.getpixel((xi, yi))
            s = sum(p)
            if s < best[0]:
                best = (s, p)
    return best[1]


def teal(im, x0, y0, x1, y1):
    """가장 청록/녹색이 강한 픽셀(라인/라벨용)."""
    W, H = im.size
    best = (-1, None)
    for xi in range(int(W * x0), int(W * x1)):
        for yi in range(int(H * y0), int(H * y1)):
            r, g, b = im.getpixel((xi, yi))
            score = (g + b) - 2 * r
            if g > 90 and b > 90 and r < 140 and score > best[0]:
                best = (score, (r, g, b))
    return best[1]


def dominant(im, n=8):
    small = im.resize((200, int(200 * im.size[1] / im.size[0])))
    q = small.convert("P", palette=1, colors=n)  # 1 = ADAPTIVE
    pal = q.getpalette()
    counts = sorted(q.getcolors(), reverse=True)
    total = sum(c for c, _ in counts)
    out = []
    for cnt, idx in counts:
        r, g, b = pal[idx * 3 : idx * 3 + 3]
        out.append(((r, g, b), 100 * cnt / total))
    return out


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    path = argv[0]
    rest = argv[1:]
    im = _load(path)
    W, H = im.size
    print(f"# {path}")
    print(
        f"size {W}x{H}  ratio {W / H:.3f}  ({'16:9' if abs(W / H - 16 / 9) < 0.03 else 'A4' if abs(W / H - 1.414) < 0.03 else 'custom'})"
    )

    if not rest:
        print("\n## dominant colors (coverage%)")
        for (r, g, b), pct in dominant(im):
            print(f"  {_hex((r, g, b))}  {pct:5.1f}%")
        print("\n(타겟 샘플: `python3 extract_palette.py IMG fx,fy,label ...`)")
        return 0

    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok == "--darkest":
            x0, y0, x1, y1 = map(float, rest[i + 1].split(","))
            print(f"darkest {rest[i+1]:24s} {_hex(darkest(im, x0, y0, x1, y1))}")
            i += 2
        elif tok == "--teal":
            x0, y0, x1, y1 = map(float, rest[i + 1].split(","))
            p = teal(im, x0, y0, x1, y1)
            print(f"teal    {rest[i+1]:24s} {_hex(p) if p else 'none'}")
            i += 2
        else:
            parts = tok.split(",")
            fx, fy = float(parts[0]), float(parts[1])
            label = parts[2] if len(parts) > 2 else ""
            print(f"{label:22s} ({fx:.3f},{fy:.3f}) {_hex(sample(im, fx, fy))}")
            i += 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
