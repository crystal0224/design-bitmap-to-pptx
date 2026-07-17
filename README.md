# design-bitmap-to-pptx

A Claude Code plugin skill that reconstructs a finished design bitmap (a slide or report mockup PNG) as an editable, native-object PowerPoint file — never by pasting the image in whole. It measures pixels instead of guessing, then builds with a tested `python-pptx` kit, lints automatically, and cross-checks the render against the source before declaring the deck done. **macOS only** (relies on the macOS Vision framework for OCR and `qlmanage` for preview rendering).

## 설치

```
/plugin install crystal0224/design-bitmap-to-pptx
```

## 의존성

- `pip install python-pptx` (필수)
- `scipy` (`extract_layout.py --blobs` 옵션 사용 시)
- Tesseract (`ocr_consensus.py` 옵션 사용 시): `brew install tesseract tesseract-lang`

## 빠른 시작 (SKILL.md 8단계 요약)

1. **소스 보존** — 원본 비트맵을 프로젝트 안에 그대로 저장. 이미지 없으면 요청, 임의 mockup 생성 금지.
2. **실측** — `extract_palette.py` 로 팔레트, `extract_layout.py --ocr` 로 밴드/카드 좌표(cm)·문안·추정 폰트 pt 를 픽셀에서 직접 뜬다.
3. **레이아웃 스펙 확정** — 실측값(hex/좌표/문안/수치)을 빌드 스크립트 상단에 고정. 판형은 비트맵 비율에 맞춘다.
4. **빌드** — `assets/example_onepager_template.py` 를 복사하거나 `scripts/pptx_kit.py` 컴포넌트로 직접 조립.
5. **자동 검수** — `Kit.lint()` 로 폰트 하한/페이지 이탈/정렬 어긋남/텍스트 넘침을 저장 직전에 검출.
6. **시각 대조 루프** — `qlmanage` 렌더 → `compare_preview.py` 로 원본과 밴드별 디프% + 블렌드 이중상 확인, 소거될 때까지 반복.
7. **독립 검증 에이전트 게이트** — `references/verify_agents.md` 프롬프트로 시각(V)·문안/데이터(T) 에이전트를 병렬 스폰해 빌더 자기확증 편향을 차단. 전원 PASS 전 납품 선언 금지.
8. **납품 마감** — `Kit.finalize()` 로 메타데이터 정리, Windows 납품이면 `deck_font="맑은 고딕"` 일괄 교체 후 재검수, 마지막은 실제 PowerPoint 로 확인.

상세 파이프라인은 `skills/design-bitmap-to-pptx/references/workflow.md` 참조.

## 정확도 4원칙

1. **실측** — 색·좌표·문안은 전부 픽셀에서 측정한다. 눈대중·베껴적기 금지.
2. **자동 검수(lint)** — 저장 직전 폰트 하한/페이지 이탈/정렬/텍스트 넘침을 기계적으로 검출.
3. **시각 대조(blend)** — 원본과 렌더를 블렌드 합성해 이중상(ghosting)이 사라질 때까지 반복 수정.
4. **독립 검증 에이전트 게이트** — 빌더 본인이 아니라 별도 에이전트의 PASS 로만 납품을 선언한다.

## ⚠️ macOS 전용 + Vision OCR 함정

- OCR(`scripts/ocr_bitmap.swift`)은 macOS Vision framework 에, 프리뷰는 `qlmanage` 에 의존한다. 다른 OS에서는 Tesseract 단독 모드로 대체할 수 있으나 검증되지 않았다.
- macOS Vision OCR은 한글 본문에는 강하지만 **한자·겹침 숫자(예: `74/100`)·영문 약어를 오독**한다. `ocr_consensus.py` 의 2엔진 합의(Vision + Tesseract)로 상당 부분 보완되지만, 불일치(`⚠️`)로 남는 항목은 반드시 원본 이미지를 눈으로 재확인한 뒤 데이터에 반영해야 한다.
- 자세한 함정 목록은 `skills/design-bitmap-to-pptx/references/gotchas.md` 참조.
