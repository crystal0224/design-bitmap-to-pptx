#!/usr/bin/env python3
"""pptx_kit — 비트맵 디자인을 편집 가능한 네이티브 PPTX 로 정밀 재현하기 위한
검증된 python-pptx 헬퍼 킷.

설계 원칙
- 모든 좌표는 cm. 기본 판형은 16:9 와이드스크린(디자인 비트맵이 대개 16:9).
- 팔레트는 하드코딩하지 않는다. 색은 항상 호출부에서 넘긴다(비트맵 픽셀 실측값).
- 알려진 렌더 함정을 내장 우회한다:
    * ROUND_2_SAME_RECTANGLE(상단만 둥근 사각형)은 qlmanage 에서 채움이 사라짐
      → round_top() 은 "전체 둥근 + 하단 사각형으로 덮기" 2-도형 조합으로 우회.
    * shadow.inherit=False 로 기본 그림자 제거(안 하면 카드마다 그림자가 껴 조잡해짐).
    * latin/ea/cs 타이포페이스를 모두 지정해야 한글/영문 혼용에서 폰트가 안 깨짐.
- macOS Quick Look/PowerPoint 프리뷰 안정성을 위해 기본 폰트는 Apple SD Gothic Neo.
  (디자인 원본이 Pretendard 여도, 미설치 환경에서 serif 로 폴백되는 걸 방지)

import 예 (SKILL_DIR = 스킬 로드 시 표시되는 Base directory):
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(SKILL_DIR) / "scripts"))
    from pptx_kit import Kit, rgb, WIDE, A4L
"""

from __future__ import annotations

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Cm, Pt

WIDE = (33.867, 19.05)  # 16:9 (표준 PPT 와이드스크린)
A4L = (29.7, 21.0)  # A4 가로

# 팔레트에 무관한 범용 기본색(자주 안 바뀜). 브랜드색(네이비/틸 등)은 항상 인자로 넘긴다.
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
INK = RGBColor(0x1A, 0x1A, 0x1A)
BODY = RGBColor(0x33, 0x33, 0x33)
MUTED = RGBColor(0x6B, 0x72, 0x80)
HAIR = RGBColor(0xDD, 0xE2, 0xEA)

_ALIGN = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}
_ANCHOR = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}


def rgb(hex_color: str) -> RGBColor:
    """'#10274F' 또는 '10274F' → RGBColor."""
    h = str(hex_color).strip().lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


class Kit:
    """단일 슬라이드 빌더. 여러 페이지가 필요하면 Kit 을 여러 개 쓰거나 add_page() 사용."""

    def __init__(self, size=WIDE, font="Apple SD Gothic Neo"):
        self.prs = Presentation()
        self.prs.slide_width = Cm(size[0])
        self.prs.slide_height = Cm(size[1])
        self.w, self.h = size
        self.font = font
        self.slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])

    def add_page(self):
        """새 빈 슬라이드를 추가하고 현재 슬라이드로 지정."""
        self.slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        return self.slide

    # ------------------------------------------------------------------ 저수준
    def _auto(self, shp):
        shp.shadow.inherit = False
        return shp

    def rect(self, x, y, w, h, fill=WHITE, line=None, line_w=0.75):
        sp = self._auto(
            self.slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Cm(x), Cm(y), Cm(w), Cm(h))
        )
        self._paint(sp, fill, line, line_w)
        return sp

    def round(self, x, y, w, h, fill=WHITE, line=None, rad=0.28, line_w=0.75):
        sp = self._auto(
            self.slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Cm(x), Cm(y), Cm(w), Cm(h)
            )
        )
        try:
            sp.adjustments[0] = max(0.0, min(0.5, rad / min(w, h)))
        except Exception:
            pass
        self._paint(sp, fill, line, line_w)
        return sp

    def round_top(self, x, y, w, h, fill, rad=0.28, cover=0.55):
        """상단 모서리만 둥근 사각형(하단은 평평). ROUND_2_SAME_RECTANGLE 렌더 버그 우회."""
        self.round(x, y, w, h, fill=fill, rad=rad)
        self.rect(x, y + h - cover, w, cover, fill=fill)

    def oval(self, x, y, d, fill, line=None, line_w=0.75):
        sp = self._auto(
            self.slide.shapes.add_shape(MSO_SHAPE.OVAL, Cm(x), Cm(y), Cm(d), Cm(d))
        )
        self._paint(sp, fill, line, line_w)
        return sp

    def line(self, x1, y1, x2, y2, color, width=1.4, dash=None):
        """dash: None | 'dash' | 'sysDot' | 'sysDash' | 'lgDash' ..."""
        ln = self._auto(
            self.slide.shapes.add_connector(
                MSO_CONNECTOR.STRAIGHT, Cm(x1), Cm(y1), Cm(x2), Cm(y2)
            )
        )
        ln.line.color.rgb = color
        ln.line.width = Pt(width)
        if dash:
            el = ln.line._get_or_add_ln()
            d = OxmlElement("a:prstDash")
            d.set("val", dash)
            el.append(d)
        return ln

    def text(
        self,
        x,
        y,
        w,
        h,
        text,
        size=9.5,
        *,
        bold=False,
        color=BODY,
        align="l",
        anchor="t",
        line_spacing=1.12,
        font=None,
    ):
        """멀티라인 텍스트박스. text 에 '\\n' 포함 가능. align:l/c/r, anchor:t/m/b."""
        tb = self.slide.shapes.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = _ANCHOR[anchor]
        for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(tf, m, Cm(0.03))
        for i, ln in enumerate(str(text).split("\n")):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = _ALIGN[align]
            p.line_spacing = line_spacing
            r = p.add_run()
            r.text = ln
            self._font(r, size, bold, color, font or self.font)
        return tb

    def save(self, path):
        import os

        os.makedirs(os.path.dirname(str(path)) or ".", exist_ok=True)
        self.prs.save(str(path))

    # ------------------------------------------------------------------ 내부
    def _paint(self, sp, fill, line, line_w):
        if fill is None:
            sp.fill.background()
        else:
            sp.fill.solid()
            sp.fill.fore_color.rgb = fill
        if line is None:
            sp.line.fill.background()
        else:
            sp.line.color.rgb = line
            sp.line.width = Pt(line_w)

    def _font(self, run, size, bold, color, font):
        f = run.font
        f.name = font
        f.size = Pt(size)
        f.bold = bold
        f.color.rgb = color
        rpr = run._r.get_or_add_rPr()
        for tag in ("a:latin", "a:ea", "a:cs"):
            child = rpr.find(qn(tag))
            if child is None:
                child = OxmlElement(tag)
                rpr.append(child)
            child.set("typeface", font)

    # =============================================================== 컴포넌트
    def header_card(
        self,
        x,
        y,
        w,
        h,
        title,
        subtitle,
        navy,
        sub_color,
        header_h=1.30,
        rad=0.30,
        title_size=14,
        sub_size=9.3,
    ):
        """흰 카드(테두리) + 상단 네이비 헤더바(제목/부제 흰색 중앙). body 시작 y 반환."""
        self.round(x, y, w, h, fill=WHITE, line=HAIR, rad=rad, line_w=0.9)
        self.round_top(x, y, w, header_h, fill=navy, rad=rad)
        self.text(
            x + 0.2,
            y + 0.20,
            w - 0.4,
            0.5,
            title,
            title_size,
            bold=True,
            color=WHITE,
            align="c",
        )
        self.text(
            x + 0.2,
            y + 0.80,
            w - 0.4,
            0.34,
            subtitle,
            sub_size,
            color=sub_color,
            align="c",
        )
        return y + header_h

    def score_head(self, x, y, w, score, lead, navy, *, num_size=36, lead_size=9.6):
        """큰 점수 + '/100' + 우측 리드 문장(세로 중앙)."""
        self.text(
            x,
            y - 0.08,
            2.5,
            1.0,
            str(score),
            num_size,
            bold=True,
            color=navy,
            anchor="m",
        )
        self.text(x + 1.92, y + 0.44, 1.1, 0.4, "/100", 10.5, color=MUTED, anchor="m")
        self.text(
            x + 3.05,
            y - 0.06,
            w - 3.05,
            1.05,
            lead,
            lead_size,
            color=BODY,
            anchor="m",
            line_spacing=1.24,
        )

    def hbars(
        self,
        x,
        y,
        w,
        rows,
        navy,
        track,
        *,
        scale=100,
        label_w=3.05,
        val_w=0.95,
        step=1.02,
        bar_h=0.20,
        val_size=13,
    ):
        """라벨 좌 · 트랙바 · 값 우. rows=[(label, value), ...]. value 는 0..scale."""
        track_x = x + label_w
        track_w = w - label_w - val_w
        yy = y
        for label, value in rows:
            self.text(
                x, yy - 0.12, label_w, 0.4, label, 10, bold=True, color=INK, anchor="m"
            )
            self.round(track_x, yy, track_w, bar_h, fill=track, rad=bar_h / 2)
            self.round(
                track_x, yy, track_w * value / scale, bar_h, fill=navy, rad=bar_h / 2
            )
            self.text(
                x + w - val_w,
                yy - 0.18,
                val_w,
                0.5,
                str(value),
                val_size,
                bold=True,
                color=navy,
                align="r",
                anchor="m",
            )
            yy += step
        return yy

    def line_chart(
        self,
        x,
        y,
        w,
        h,
        axes,
        series,
        ymin,
        ymax,
        *,
        avg=None,
        avg_color=MUTED,
        grid_color=HAIR,
        label_color=MUTED,
        x_size=12,
        dot=0.15,
    ):
        """다중 라인 차트. series=[(values, color, dash), ...]. avg 주면 점선 평균선.
        y축 라벨은 ymax/avg/ymin 3개만 표기(절제)."""
        cx = x + 0.85
        cy = y
        cw = w - 1.1
        ch = h - 0.55

        def py(v):
            return cy + ch - ch * (v - ymin) / (ymax - ymin)

        def px(i):
            return cx + cw * i / (len(axes) - 1)

        marks = [(ymax, False), (ymin, False)]
        if avg is not None:
            marks.insert(1, (avg, True))
        for v, is_avg in marks:
            yy = py(v)
            self.line(
                cx,
                yy,
                cx + cw,
                yy,
                avg_color if is_avg else grid_color,
                width=1.0,
                dash="sysDot" if is_avg else None,
            )
            self.text(
                x - 0.05,
                yy - 0.20,
                0.85,
                0.34,
                f"{v:g}",
                7.6,
                bold=is_avg,
                color=label_color,
                align="r",
                anchor="m",
            )
        for i, ax in enumerate(axes):
            self.text(
                px(i) - 0.6,
                cy + ch + 0.06,
                1.2,
                0.4,
                ax,
                x_size,
                bold=True,
                color=INK,
                align="c",
            )
        for values, color, dash in series:
            pts = [(px(i), py(v)) for i, v in enumerate(values)]
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                self.line(x1, y1, x2, y2, color, width=1.9, dash=dash)
            for gx, gy in pts:
                self.oval(gx - dot / 2, gy - dot / 2, dot, color)

    def band(
        self,
        x,
        y,
        w,
        h,
        label,
        navy,
        band_bg,
        *,
        label_w=2.6,
        rad=0.26,
        label_size=13,
        box_pad=0.42,
    ):
        """좌측 네이비 라벨 박스 + 옅은 밴드. 콘텐츠 시작 x 반환(라벨 우측)."""
        self.round(x, y, w, h, fill=band_bg, line=HAIR, rad=rad, line_w=0.9)
        self.round(
            x + box_pad,
            y + box_pad,
            label_w,
            h - 2 * box_pad,
            fill=navy,
            rad=rad - 0.06,
        )
        self.text(
            x + box_pad,
            y + box_pad,
            label_w,
            h - 2 * box_pad,
            label,
            label_size,
            bold=True,
            color=WHITE,
            align="c",
            anchor="m",
        )
        return x + box_pad + label_w + 0.55

    def bullets(self, x, y, w, lines, dot_color, *, size=10, step=0.62, color=BODY):
        """네모/원형 불릿 목록(각 줄 1행). 마지막 y 반환."""
        yy = y
        for ln in lines:
            self.oval(x, yy + 0.13, 0.13, dot_color)
            self.text(x + 0.34, yy, w - 0.34, 0.6, ln, size, color=color, anchor="m")
            yy += step
        return yy

    # =============================================================== 신규 컴포넌트
    def legend(self, x, y, entries, *, size=8.6, swatch_w=0.5, gap=0.25):
        """라인 범례 한 줄. entries=[(label, color, dash), ...]. dash: None/'dash'/'sysDot'."""
        lx = x
        for name, color, dash in entries:
            self.line(
                lx, y + 0.12, lx + swatch_w, y + 0.12, color, width=1.6, dash=dash
            )
            tw = 0.62 + 0.34 * len(str(name))
            self.text(
                lx + swatch_w + 0.1,
                y - 0.06,
                tw,
                0.36,
                name,
                size,
                bold=True,
                color=color,
                anchor="m",
            )
            lx += swatch_w + 0.1 + tw + gap
        return lx

    def num_point(
        self,
        x,
        y,
        w,
        num,
        title,
        body,
        accent,
        *,
        d=0.66,
        title_size=11.4,
        body_size=9.6,
        body_h=2.4,
    ):
        """번호 원 + 제목 + 본문 문단 (코칭 포인트 패턴)."""
        self.oval(x, y, d, accent)
        self.text(
            x, y, d, d, str(num), 10, bold=True, color=WHITE, align="c", anchor="m"
        )
        self.text(
            x + d + 0.26,
            y + 0.02,
            w - d - 0.26,
            0.5,
            title,
            title_size,
            bold=True,
            color=accent,
            anchor="m",
        )
        self.text(
            x, y + d + 0.24, w, body_h, body, body_size, color=BODY, line_spacing=1.32
        )

    def chip(self, x, y, text, fill, fg, *, size=8.5, pad=0.18, h=0.5):
        """작은 라운드 라벨. 폭은 글자수 기반 자동. 우측 끝 x 반환."""
        w = pad * 2 + 0.30 * len(str(text)) + 0.2
        self.round(x, y, w, h, fill=fill, rad=h / 2)
        self.text(x, y, w, h, text, size, bold=True, color=fg, align="c", anchor="m")
        return x + w

    def table(
        self,
        x,
        y,
        w,
        col_ws,
        rows,
        *,
        header_fill,
        header_fg,
        row_h=0.62,
        header_h=0.62,
        size=9.5,
        header_size=9.6,
        cell_fill=None,
        line=HAIR,
        aligns=None,
    ):
        """비주얼 표(사각형+텍스트 조립). col_ws=[비율,...], rows[0]=헤더.
        aligns='lcr' 문자열(열별). 마지막 y 반환."""
        total = sum(col_ws)
        widths = [w * c / total for c in col_ws]
        aligns = aligns or "l" * len(col_ws)
        yy = y
        for ri, row in enumerate(rows):
            xx = x
            hh = header_h if ri == 0 else row_h
            for ci, cell in enumerate(row):
                fill = header_fill if ri == 0 else cell_fill
                if fill is not None:
                    self.rect(xx, yy, widths[ci], hh, fill=fill, line=line)
                elif line is not None:
                    self.rect(xx, yy, widths[ci], hh, fill=None, line=line)
                self.text(
                    xx + 0.12,
                    yy,
                    widths[ci] - 0.24,
                    hh,
                    str(cell),
                    header_size if ri == 0 else size,
                    bold=(ri == 0),
                    color=header_fg if ri == 0 else BODY,
                    align=aligns[min(ci, len(aligns) - 1)],
                    anchor="m",
                )
                xx += widths[ci]
            yy += hh
        return yy

    def picture(self, path, x, y, w=None, h=None):
        """추출한 비트맵 에셋 배치(배경 텍스처/복잡 요소 전용 — 텍스트/차트는 네이티브로)."""
        kw = {}
        if w is not None:
            kw["width"] = Cm(w)
        if h is not None:
            kw["height"] = Cm(h)
        return self.slide.shapes.add_picture(str(path), Cm(x), Cm(y), **kw)

    # =============================================================== 충실도 primitives (2026-07-11 적대적 감사)
    # 감사 결과: 그라디언트/투명/그림자/회전/화살촉/네이티브 차트·표/그룹/멀티런이 없어
    # 원본이 죽은 벡터·단색·고아 도형으로 붕괴했다. 아래는 그 복원.
    _EMU = 360000  # 1cm = 360000 EMU (blur/dist 등 직접 EMU 지정용)

    def _hexval(self, c):
        return c.lstrip("#") if isinstance(c, str) else str(c)

    def set_alpha(self, sp, opacity):
        """solid fill 도형에 투명도. opacity 0..100 (100=불투명). 반투명 오버레이·틴트·글래스."""
        sf = sp._element.spPr.find(qn("a:solidFill"))
        if sf is None:
            return sp
        clr = sf.find(qn("a:srgbClr"))
        if clr is None:
            return sp
        for old in clr.findall(qn("a:alpha")):
            clr.remove(old)
        a = OxmlElement("a:alpha")
        a.set("val", str(int(max(0, min(100, opacity)) * 1000)))
        clr.append(a)
        return sp

    def grad_rect(
        self,
        x,
        y,
        w,
        h,
        stops,
        *,
        angle=90,
        line=None,
        line_w=0.75,
        shape=MSO_SHAPE.RECTANGLE,
        rad=None,
    ):
        """그라디언트 채움. stops=[(pos0..1,'#hex'),...], angle=도(0=좌→우, 90=상→하)."""
        sp = self._auto(self.slide.shapes.add_shape(shape, Cm(x), Cm(y), Cm(w), Cm(h)))
        if rad is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            try:
                sp.adjustments[0] = max(0.0, min(0.5, rad / min(w, h)))
            except Exception:
                pass
        spPr = sp._element.spPr
        for tag in (
            "a:noFill",
            "a:solidFill",
            "a:gradFill",
            "a:blipFill",
            "a:pattFill",
            "a:grpFill",
        ):
            e = spPr.find(qn(tag))
            if e is not None:
                spPr.remove(e)
        grad = OxmlElement("a:gradFill")
        gsLst = OxmlElement("a:gsLst")
        for pos, hexc in stops:
            gs = OxmlElement("a:gs")
            gs.set("pos", str(int(pos * 100000)))
            clr = OxmlElement("a:srgbClr")
            clr.set("val", self._hexval(hexc))
            gs.append(clr)
            gsLst.append(gs)
        grad.append(gsLst)
        lin = OxmlElement("a:lin")
        lin.set("ang", str(int(angle * 60000) % 21600000))
        lin.set("scaled", "1")
        grad.append(lin)
        anchor = spPr.find(qn("a:ln")) or spPr.find(qn("a:effectLst"))
        if anchor is not None:
            anchor.addprevious(grad)
        else:
            spPr.append(grad)
        if line is not None:
            sp.line.color.rgb = line if not isinstance(line, str) else rgb(line)
            sp.line.width = Pt(line_w)
        else:
            sp.line.fill.background()
        return sp

    def shadow(
        self, sp, *, blur=0.10, dist=0.08, direction=90, color="404040", opacity=45
    ):
        """드롭섀도(엘리베이션·카드 부양감). blur/dist=cm, direction=도, opacity 0..100."""
        spPr = sp._element.spPr
        old = spPr.find(qn("a:effectLst"))
        if old is not None:
            spPr.remove(old)
        eff = OxmlElement("a:effectLst")
        sh = OxmlElement("a:outerShdw")
        sh.set("blurRad", str(int(blur * self._EMU)))
        sh.set("dist", str(int(dist * self._EMU)))
        sh.set("dir", str(int(direction * 60000) % 21600000))
        sh.set("rotWithShape", "0")
        clr = OxmlElement("a:srgbClr")
        clr.set("val", self._hexval(color))
        a = OxmlElement("a:alpha")
        a.set("val", str(int(opacity * 1000)))
        clr.append(a)
        sh.append(clr)
        eff.append(sh)
        spPr.append(eff)
        return sp

    def rotate(self, sp, deg):
        """도형 회전(도). 기울어진 리본·배너·사진 재현. primitive 뒤에 호출."""
        sp.rotation = float(deg)
        return sp

    def arrow(
        self, x1, y1, x2, y2, color, *, width=1.6, dash=None, head=None, tail="triangle"
    ):
        """화살표 커넥터. head/tail: None|'triangle'|'arrow'|'stealth'|'oval'|'diamond'.
        플로우·조직도·프로세스의 '방향·연결' 구조 보존(화살촉 없는 line() 대체)."""
        ln = self.line(
            x1,
            y1,
            x2,
            y2,
            color if not isinstance(color, str) else rgb(color),
            width=width,
            dash=dash,
        )
        el = ln.line._get_or_add_ln()
        for tag, typ in (("a:headEnd", head), ("a:tailEnd", tail)):
            if not typ:
                continue
            e = OxmlElement(tag)
            e.set("type", typ)
            e.set("w", "med")
            e.set("len", "med")
            el.append(e)
        return ln

    def rich_text(
        self,
        x,
        y,
        w,
        h,
        runs,
        *,
        size=9.5,
        align="l",
        anchor="t",
        line_spacing=1.12,
        font=None,
    ):
        """문단 내 혼합 서식(인라인 색·볼드·크기 강조 보존).
        runs=[(text,{bold,color,size,font}),...] 또는 문단리스트 [[(t,opt),...],...]."""
        tb = self.slide.shapes.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = _ANCHOR[anchor]
        for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(tf, m, Cm(0.03))
        paras = runs if runs and isinstance(runs[0], list) else [runs]
        for pi, para in enumerate(paras):
            p = tf.paragraphs[0] if pi == 0 else tf.add_paragraph()
            p.alignment = _ALIGN[align]
            p.line_spacing = line_spacing
            for chunk, opt in para:
                opt = opt or {}
                r = p.add_run()
                r.text = chunk
                col = opt.get("color", BODY)
                self._font(
                    r,
                    opt.get("size", size),
                    opt.get("bold", False),
                    col if not isinstance(col, str) else rgb(col),
                    opt.get("font", font or self.font),
                )
        return tb

    def native_table(
        self,
        x,
        y,
        w,
        h,
        rows,
        *,
        col_ws=None,
        header=True,
        merges=None,
        header_fill=None,
        header_fg=WHITE,
        size=9.5,
        header_size=9.6,
        aligns=None,
        body_fg=BODY,
    ):
        """진짜 PowerPoint 표(add_table) — 행추가·셀병합·표스타일 편집 가능.
        rows[0]=헤더, merges=[(r,c,rowspan,colspan),...]. 원본 표 '구조'를 보존(사각형 조립 X)."""
        nr = len(rows)
        nc = max(len(r) for r in rows)
        gf = self.slide.shapes.add_table(nr, nc, Cm(x), Cm(y), Cm(w), Cm(h))
        tbl = gf.table
        tbl.first_row = bool(header)
        if col_ws:
            tot = float(sum(col_ws))
            for ci, cw in enumerate(col_ws):
                tbl.columns[ci].width = Cm(w * cw / tot)
        aligns = aligns or "l" * nc
        for ri, row in enumerate(rows):
            for ci in range(nc):
                cell = tbl.cell(ri, ci)
                cell.text_frame.clear()
                p = cell.text_frame.paragraphs[0]
                p.alignment = _ALIGN[aligns[min(ci, len(aligns) - 1)]]
                r = p.add_run()
                r.text = str(row[ci]) if ci < len(row) else ""
                is_h = header and ri == 0
                self._font(
                    r,
                    header_size if is_h else size,
                    is_h,
                    header_fg if is_h else body_fg,
                    self.font,
                )
                if is_h and header_fill is not None:
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = (
                        header_fill
                        if not isinstance(header_fill, str)
                        else rgb(header_fill)
                    )
        for r0, c0, rs, cs in merges or []:
            tbl.cell(r0, c0).merge(tbl.cell(r0 + rs - 1, c0 + cs - 1))
        return tbl

    def native_bars(
        self, x, y, w, h, categories, series, *, chart_type=None, legend=False
    ):
        """네이티브 세로막대 차트(데이터 편집·계열 추가 가능). series={name:[vals]}."""
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION

        cd = CategoryChartData()
        cd.categories = list(categories)
        for name, vals in series.items():
            cd.add_series(name, vals)
        gf = self.slide.shapes.add_chart(
            chart_type or XL_CHART_TYPE.COLUMN_CLUSTERED, Cm(x), Cm(y), Cm(w), Cm(h), cd
        )
        ch = gf.chart
        ch.has_legend = bool(legend)
        if legend:
            ch.legend.position = XL_LEGEND_POSITION.BOTTOM
            ch.legend.include_in_layout = False
        return ch

    def native_line(
        self, x, y, w, h, categories, series, *, legend=False, markers=True
    ):
        """네이티브 꺾은선 차트(데이터 편집 가능). 죽은 벡터 line_chart 대체."""
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION

        cd = CategoryChartData()
        cd.categories = list(categories)
        for name, vals in series.items():
            cd.add_series(name, vals)
        ct = XL_CHART_TYPE.LINE_MARKERS if markers else XL_CHART_TYPE.LINE
        gf = self.slide.shapes.add_chart(ct, Cm(x), Cm(y), Cm(w), Cm(h), cd)
        ch = gf.chart
        ch.has_legend = bool(legend)
        if legend:
            ch.legend.position = XL_LEGEND_POSITION.BOTTOM
            ch.legend.include_in_layout = False
        return ch

    def group_last(self, n):
        """직전에 그린 n개 도형을 하나의 그룹으로 묶는다 — 카드/헤더가 편집 시 단일 단위."""
        shapes = list(self.slide.shapes)
        return self._group(shapes[-n:])

    def _group(self, shapes):
        shapes = [s for s in shapes]
        if len(shapes) < 2:
            return shapes[0] if shapes else None
        spTree = self.slide.shapes._spTree
        ids = [
            int(e.get("id"))
            for e in spTree.iter(qn("p:cNvPr"))
            if (e.get("id") or "").isdigit()
        ]
        gid = (max(ids) + 1) if ids else 900
        L = min(s.left for s in shapes)
        T = min(s.top for s in shapes)
        R = max(s.left + s.width for s in shapes)
        B = max(s.top + s.height for s in shapes)
        grp = OxmlElement("p:grpSp")
        nv = OxmlElement("p:nvGrpSpPr")
        cNv = OxmlElement("p:cNvPr")
        cNv.set("id", str(gid))
        cNv.set("name", "group%d" % gid)
        nv.append(cNv)
        nv.append(OxmlElement("p:cNvGrpSpPr"))
        nv.append(OxmlElement("p:nvPr"))
        grp.append(nv)
        grpSpPr = OxmlElement("p:grpSpPr")
        xfrm = OxmlElement("a:xfrm")
        off = OxmlElement("a:off")
        off.set("x", str(L))
        off.set("y", str(T))
        ext = OxmlElement("a:ext")
        ext.set("cx", str(R - L))
        ext.set("cy", str(B - T))
        chOff = OxmlElement("a:chOff")
        chOff.set("x", str(L))
        chOff.set("y", str(T))
        chExt = OxmlElement("a:chExt")
        chExt.set("cx", str(R - L))
        chExt.set("cy", str(B - T))
        for e in (off, ext, chOff, chExt):
            xfrm.append(e)
        grpSpPr.append(xfrm)
        grp.append(grpSpPr)
        spTree.append(grp)
        for s in shapes:
            grp.append(s._element)  # lxml append == 이동(reparent)
        return grp

    # =============================================================== 자동 검수
    def lint(self, *, min_pt=8.0, align_tol=0.12, verbose=True):
        """기계적 실수 자동 점검: 폰트 하한 / 페이지 이탈 / 정렬 어긋남 / 텍스트 넘침 추정.
        경고 문자열 리스트 반환. 납품 전 반드시 호출하고 경고 0 또는 전부 의도된 것인지 확인."""
        EMU_CM = 360000.0
        issues = []
        lefts = []
        for slide_i, slide in enumerate(self.prs.slides, 1):
            for shp in slide.shapes:
                try:
                    L, T = shp.left / EMU_CM, shp.top / EMU_CM
                    W_, H_ = shp.width / EMU_CM, shp.height / EMU_CM
                except (TypeError, AttributeError):
                    continue
                if (
                    L < -0.05
                    or T < -0.05
                    or L + W_ > self.w + 0.05
                    or T + H_ > self.h + 0.05
                ):
                    issues.append(
                        f"p{slide_i} 페이지 이탈: ({L:.2f},{T:.2f}) {W_:.2f}x{H_:.2f}"
                    )
                if not shp.has_text_frame:
                    continue
                # 정렬 검사는 실제 텍스트가 있는 도형만 (빈 rect 의 자동 text frame 제외)
                if shp.text_frame.text.strip():
                    lefts.append((round(L, 2), slide_i))
                for para in shp.text_frame.paragraphs:
                    text = "".join(r.text for r in para.runs)
                    if not text.strip():
                        continue
                    pts = [r.font.size.pt for r in para.runs if r.font.size]
                    if not pts:
                        continue
                    pt = max(pts)
                    if pt < min_pt:
                        issues.append(
                            f"p{slide_i} 폰트 {pt:.1f}pt < 하한 {min_pt}pt: '{text[:24]}'"
                        )
                    # 넘침 추정: 전각≈1em, 반각≈0.55em, 1pt=0.03528cm
                    est_w = (
                        sum(1.0 if ord(c) > 0x2E7F else 0.55 for c in text)
                        * pt
                        * 0.03528
                    )
                    n_lines = max(1, -(-est_w // max(W_ - 0.1, 0.1)))
                    est_h = n_lines * pt * 0.03528 * 1.35
                    if est_h > H_ * 1.25 and H_ > 0.2:
                        issues.append(
                            f"p{slide_i} 텍스트 넘침 의심(추정 {est_h:.1f}cm > 박스 {H_:.1f}cm): '{text[:24]}'"
                        )
        # 정렬 어긋남: 좌변이 tol 이내로 비슷한데 같지 않은 쌍 (대칭 중복 제거)
        uniq = sorted({left for left, _ in lefts})
        for a, b in zip(uniq, uniq[1:]):
            if 0.001 < b - a < align_tol:
                issues.append(f"정렬 어긋남 의심: 좌변 {a:.2f} vs {b:.2f}cm")
        issues = sorted(set(issues))
        if verbose:
            print(f"lint: {len(issues)} warning(s)")
            for it in issues:
                print("  -", it)
        return issues

    # =============================================================== 납품 마감
    def finalize(self, *, title="", author="", subject="", deck_font=None):
        """납품 전 마감: 문서 메타데이터 정리(+선택적 전체 폰트 교체).
        deck_font 를 주면 모든 run 의 latin/ea/cs 를 교체 (예: Windows 고객사 → '맑은 고딕')."""
        cp = self.prs.core_properties
        cp.title = title
        cp.author = author
        cp.subject = subject
        cp.comments = ""
        cp.last_modified_by = author
        if deck_font:
            for slide in self.prs.slides:
                for shp in slide.shapes:
                    if not shp.has_text_frame:
                        continue
                    for para in shp.text_frame.paragraphs:
                        for r in para.runs:
                            r.font.name = deck_font
                            rpr = r._r.get_or_add_rPr()
                            for tag in ("a:latin", "a:ea", "a:cs"):
                                child = rpr.find(qn(tag))
                                if child is None:
                                    child = OxmlElement(tag)
                                    rpr.append(child)
                                child.set("typeface", deck_font)


class Mapper:
    """비트맵 분수 좌표(fx,fy,fw,fh) → 판형 cm. extract_layout.py 출력과 함께 사용.

    m = Mapper(1672, 941, page=WIDE)
    k.rect(m.x(0.031), m.y(0.100), m.w(0.938), m.h(0.150), ...)
    pt = m.pt(0.0318)   # OCR bbox 높이 → 폰트 pt 추정
    """

    PT_PER_CM = 28.3465
    FONT_BBOX_RATIO = 0.72

    def __init__(self, img_w, img_h, page=WIDE):
        self.iw, self.ih = img_w, img_h
        self.pw, self.ph = page

    def x(self, fx):
        return fx * self.pw

    def y(self, fy):
        return fy * self.ph

    def w(self, fw):
        return fw * self.pw

    def h(self, fh):
        return fh * self.ph

    def pt(self, fh):
        """OCR bbox 분수 높이 → 폰트 pt 추정(ascender/descender 보정)."""
        return fh * self.ph * self.PT_PER_CM * self.FONT_BBOX_RATIO
