---
name: design-bitmap-to-pptx
description: >-
  Reconstruct a design bitmap (slide/report mockup PNG) as an editable, native-object PowerPoint
  (.pptx) with one-shot client-deliverable fidelity — never by pasting the image. Pipeline: pixel
  palette + layout-geometry extraction (bands/cards → cm) + macOS Vision OCR (Korean text, position,
  font size); tested python-pptx kit (cards, bars, line charts, tables; ROUND_2 render-bug
  workaround); automatic lint; source-vs-render blend comparator; independent verify-agent gate;
  delivery finalization (metadata, Windows font swap). Use whenever the user asks to turn ANY
  image/mockup/design into a PPT/PPTX/슬라이드, however casually phrased. Triggers:
  "이미지를 ppt로 변환해줘", "이 이미지 ppt로 만들어줘", "이미지 피피티로", "그림을 슬라이드로",
  "이 비트맵으로 재설계", "PNG를 PPTX로 정확히 재현", "이 페이지 이미지 그대로 슬라이드로",
  "디자인 이미지를 편집 가능한 파워포인트로", "image to ppt", "convert this image to PowerPoint",
  "design image to editable pptx".
---

# design-bitmap-to-pptx

완성된 디자인 비트맵을 **편집 가능한 네이티브 PPT 객체**로 원샷 납품 품질로 재현한다.
이미지 통짜 붙여넣기 금지. 정확도 4원칙: **실측(추측 금지) → 자동 검수(lint) →
시각 대조(blend·밴드별 디프) → 독립 검증 에이전트 게이트**.

⚠️ **macOS 전용**: OCR(macOS Vision framework)·프리뷰(qlmanage)가 Mac 의존. 타 OS는 OCR을
Tesseract 단독 모드로 대체 가능하나 미검증.

**의존성**: `pip install python-pptx` (필수) / `scipy`(`--blobs` 옵션) /
`Tesseract`(`ocr_consensus` 옵션, `brew install tesseract tesseract-lang`)

**작업 시작 시 `references/workflow.md` 를 먼저 읽는다** (8단계 파이프라인).

## 자산

**실측 (2단계):**
- `scripts/extract_palette.py` — 픽셀 팔레트 실측 (지배색/타겟 샘플/최다크/틸 스캔).
- `scripts/extract_layout.py` — 레이아웃 지오메트리 실측: 밴드/카드 경계 → cm 좌표.
  `--ocr` 로 Vision OCR 병합(텍스트+위치+**유형별 추정 pt**: 대문자/숫자/한자 0.90·한글 0.74·라틴소문자 0.70). ⚠️ 한자·겹침표기는 오독 — 눈으로 재확인.
  충실도 플래그(2026-07-11): `--assign`(OCR을 밴드/컬럼에 귀속 — 텍스트 엉뚱한 카드 방지) · `--crop`(삽입 사진/지도/QR 잘라 `<img>_crops/` 저장 → `picture()` 소스) · `--blobs`(connected-component로 겹침·비직사각 요소 bbox, scipy) · `--tol/--bg`(full-bleed 배경 오버라이드) · `--min-gap/--min-size`(작은 아이콘·구분선 버림 완화).
- `scripts/ocr_bitmap.swift` — macOS Vision OCR 단독 실행. quad 코너 4컬럼 출력(회전 감지용). 언어 프리셋 arg2: 기본 `ko`(한국어 우선) / `zh`(한자 우선 — ocr_consensus 가 한자 재패스에 사용). ⚠️ 단일 패스는 ko·zh 동시 불가.
- **회전 감지(2026-07-12)**: `extract_layout.py IMG.png --rot` — 텍스트 quad 기울기 + 도형 blob-PCA 주축으로 회전>2°에 `⚠️ 회전 ~{deg}°`. 빌더가 `pptx_kit.rotate(sp, deg)` 로 재현.
- **`scripts/ocr_consensus.py`(2026-07-12)** — OCR 다중엔진 합의: Vision + Tesseract(chi_tra/sim/kor) 교차, 일치=`✓` 자동확정 / 불일치=`⚠️` 사람확인 / 저대비 역극성=`↺` 이진화 재스캔 회수. **한자 근본 보완(2026-07-12)**: ko-first Vision 이 놓친 한자(智勇德) 블록만 Vision `zh` 2차 패스로 재인식 → Vision-zh + Tesseract 진짜 2엔진 합의(일치=`✓` 자동확정). "한자는 항상 눈검수"를 "2엔진 불일치만 검수"로. (⚠️ Vision 단일 패스는 한국어·한자 동시 인식 불가 — 주 패스 ko 유지, 한자만 zh 재패스. Tesseract 설치 필요.)
- **`scripts/chart_digitize.py`(2026-07-12)** — 래스터 세로막대 차트 값 회수: 사람이 확인한 y축 2점 보정 → 막대 top 픽셀 실측 → 값 → `native_bars()`. "차트값 회수 불가"를 "막대는 반자동 회수(사람=축 2점)"로. ⚠️ 축 최대의 <10% 소값 막대는 픽셀오차가 상대적으로 큼.

**빌드 (4단계):**
- `scripts/pptx_kit.py` — 검증된 python-pptx 킷. **primitives 재발명 금지** (렌더 함정 내장 우회).
  - primitives: `rect / round / round_top / oval / line(dash) / text / bullets / picture`
  - **충실도 primitives (2026-07-11 — 죽은 벡터·단색·고아 도형 복원)**:
    `grad_rect`(그라디언트) · `set_alpha(sp,opacity)`(투명/틴트) · `shadow(sp,...)`(드롭섀도) · `rotate(sp,deg)`(회전) ·
    `arrow(...,head,tail)`(화살촉 — 플로우 방향) · `rich_text(runs=[(t,{bold,color,size}),...])`(인라인 색·볼드 강조) ·
    **`native_table`**(add_table — 진짜 편집 표·셀병합 merges=) · **`native_bars`/`native_line`**(add_chart — 데이터 편집 가능 차트) ·
    `group_last(n)`(직전 n도형을 편집 단위로 그룹). ⚠️ 차트·표·카드는 이제 근사 벡터 말고 네이티브 객체로.
  - components: `header_card / score_head / hbars / line_chart / band / legend / num_point / chip / table` (line_chart/table 은 벡터 근사 — 편집성 필요하면 native_* 사용)
  - `Mapper(img_w, img_h, page)` — 비트맵 분수 좌표 → cm, OCR bbox → pt 추정.
- `assets/example_onepager_template.py` — 평가/리포트 원페이지 예시(16:9) 스켈레톤. 복사 → PALETTE/DATA 교체.

**검수·마감 (5~8단계):**
- `Kit.lint()` — save 직전 자동 검수: 폰트 하한 / 페이지 이탈 / 정렬 어긋남 / 텍스트 넘침 추정.
- `scripts/compare_preview.py SOURCE RENDER -o compare.png` — 콘텐츠 bbox 자동 크롭 후
  **밴드별 디프% + 최악 밴드 지목** + 2x2 합성(원본|렌더/블렌드|디프).
  **블렌드의 이중상 = 어긋남. 이중상 소거까지 반복.**
- **독립 검증 에이전트 게이트** — 셀프 패스 후 `references/verify_agents.md` 프롬프트로
  Agent V(시각·적대적) + Agent T(문안·데이터) 병렬 스폰, 민감 리포트 맥락(인사평가류)이면 Agent G(가드레일).
  **전원 PASS 전에 납품 선언 금지** (빌더 자기확증 편향 차단).
- `Kit.finalize(title=, author=, deck_font=)` — 문서 메타데이터 정리 + (Windows 납품 시) `"맑은 고딕"`
  일괄 교체. **교체 후 lint+compare 재실행** (글자 폭 변화).

**레퍼런스:**
- `references/workflow.md` — 8단계 파이프라인 (반드시 이 순서).
- `references/gotchas.md` — 실측/렌더/검증/납품 폰트 전략 함정 + 도메인 가드레일 예시(민감 인사 리포트 맥락).
- `references/verify_agents.md` — 검증 에이전트 3종 프롬프트 템플릿 (V 시각 / T 문안·데이터 / G 가드레일).

## 빠른 시작

```bash
S=<스킬 Base directory>/scripts   # Base directory는 스킬 로드 시 첫 줄에 표시됨
python3 $S/extract_palette.py IMG.png                 # ① 팔레트
python3 $S/extract_layout.py IMG.png --ocr            # ② 좌표(cm) + 문안 + pt
```
```python
import sys, pathlib
SKILL_DIR = pathlib.Path("<스킬 Base directory>")
sys.path.insert(0, str(SKILL_DIR / "scripts"))
from pptx_kit import Kit, Mapper, rgb, WIDE
k = Kit(size=WIDE)                                    # ③ 판형 = 비트맵 비율
...                                                   # ④ 실측값으로 조립
k.lint()                                              # ⑤ 자동 검수 → 경고 0
k.finalize(title="...", author="...")                 # ⑦ 납품 마감
k.save("out.pptx")
```
```bash
qlmanage -t -s 2000 -o previews out.pptx              # ⑥ 렌더
python3 $S/compare_preview.py IMG.png previews/out.pptx.png -o compare.png   # 블렌드 대조
open out.pptx                                         # 최종: 실제 PowerPoint 확인
```
(⑥은 qlmanage 직접 실행 — 작성자 로컬 단축 커맨드였던 `/pptx-preview` 는 이 플러그인에 미포함.)

## 정확도 원칙

- 색·좌표·문안 전부 **픽셀 실측** — 눈대중/베껴적기 금지 (실사례: 눈대중 좌표가 1.2cm 어긋났음).
- OCR 은 한글 본문용. **한자(智勇德)·겹침 숫자(74/100)·영문 약어는 원본을 눈으로 재확인.**
- 상단만 둥근 헤더는 반드시 `round_top()` (ROUND_2 는 프리뷰에서 채움 소실).
- 검증 종료 조건 = compare_preview 블렌드에서 **이중상 없음** + lint 경고 0 + 실제 PowerPoint 확인.
- 소스 비트맵이 없으면 요청하고, 임의 mockup 생성 금지.
