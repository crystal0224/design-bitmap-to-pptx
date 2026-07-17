# Gotchas — 현장 검증된 함정 (2026-07 CEO 원페이지 재현에서 도출)

## 실측 (extract_layout / OCR)
- **macOS Vision OCR(단독 `--ocr`, ko-first)은 한글 본문에 강하지만 한자·겹침 표기를 오독한다.**
  실측 사례: `智·勇·德` → "찜•명 • 13", `74/100`(겹친 큰 숫자+작은 분모) → "7400", `KPI` → "PI".
  → 빠른 `--ocr` 경로는 여전히 눈-대조 필요. **한자는 `ocr_consensus.py` 를 쓰면 근본 보완됨**
    (ko 주 패스 + 한자만 zh 2차 패스 → Vision-zh+Tesseract 2엔진 합의, 아래 "충실도 잔여" 참조).
    겹침 숫자·영문 약어는 여전히 눈-대조.
- OCR bbox 높이→폰트 pt 추정은 보정계수 0.72 적용값(ascender/descender 포함분 제거). ±1pt 오차 감안.
- extract_layout 의 컬럼 분리는 카드 사이 갭이 이미지 폭의 0.5% 이상일 때 동작.
  붙어 있는 카드(공유 테두리)는 한 블록으로 나옴 — 그 내부는 눈으로 분해.
- **실측이 눈대중을 이긴 실사례**: V3 수작업 좌표는 코칭 밴드를 y 13.98cm 에 놓았지만
  실측은 15.16cm, 카드 3개 폭도 균등(10.32)이 아니라 10.19/10.03/10.90 이었다.

## PPTX 렌더
- **ROUND_2_SAME_RECTANGLE(상단만 둥근 사각형)은 qlmanage 에서 채움이 사라진다.**
  네이비 헤더가 통째로 안 보이고 흰 제목이 흰 배경에 묻힌다.
  → `pptx_kit.Kit.round_top()` 사용(전체 둥근 + 하단을 사각형으로 덮어 평평화).
- **기본 그림자 제거**: 도형마다 `shadow.inherit = False`. 안 하면 카드마다 그림자가 껴 "조잡".
  (`pptx_kit` 은 모든 도형에 자동 적용)
- **타이포페이스는 latin/ea/cs 3개 모두 지정**해야 한글·영문·한자 혼용에서 폰트가 안 깨진다.
  `run.font.name` 만으론 부족. (`pptx_kit._font` 가 처리)
- **폰트 폴백**: 디자인 원본이 Pretendard 여도 미설치 환경에서 serif 로 폴백된다.
  프리뷰/납품 안정성 위해 PPT 는 `Apple SD Gothic Neo` 기본. Pretendard 설치 환경이면 바꿔도 됨.
- **큰 숫자/중앙정렬 텍스트는 anchor='m'** 아니면 상단 클립되거나 위치가 뜬다.
- 좌표 단위는 **cm**. python-pptx 는 EMU 지만 `Cm()`/`Pt()` 로만 다룬다.

## 판형 / 좌표
- **판형 비율 = 비트맵 비율**. 16:9 mockup → `WIDE (33.867×19.05cm)`. A4 가로 mockup → `A4L`.
  비율을 안 맞추면 세로 여백이 늘어/줄어 "헐빈" 또는 "오밀조밀".
- **px→pt ≈ px / 1.333** (웹 96dpi 기준). 웹 mockup 의 폰트 px 를 PPT pt 로 옮길 때.
- 비트맵의 요소 위치는 분수 좌표(fx,fy)로 읽어 판형 cm 로 선형 매핑하면 빠르다.

## 검증
- **이 Mac 에는 PowerPoint·Keynote 있음, LibreOffice 없음 (2026-07 `open -Ra` 로 확인).**
  최종 확인은 `open OUT.pptx` 로 실제 PowerPoint 에서 한다.
  ⚠️ 앱 설치 확인 함정: Claude Code 샌드박스에서 `ls /Applications` 가 **빈 출력**을 반환해
  "없음"으로 오판하기 쉽다 — 반드시 `open -Ra "Microsoft PowerPoint"` (exit 0 = 있음) 로 확인.
- **qlmanage PNG 는 빠른 진리이지만 최종 아님.** 폰트 렌더·자간·줄바꿈이 실제 PowerPoint 와 다름.
- 1회 렌더로 "됐다" 하지 말 것. **`compare_preview.py` 의 블렌드 패널에서 이중상(ghosting)이
  안 보일 때까지 반복**이 정확도의 핵심. 디프 % 는 참고치(프리뷰 여백 차이도 잡힘) — 목표는 이중상 소거.
- `k.lint()` 를 save 직전 항상 호출: 폰트 하한·페이지 이탈·정렬 어긋남(0.12cm 이내 근접 좌변)·
  텍스트 넘침 추정을 자동 검출. 넘침 추정은 휴리스틱(전각 1em/반각 0.55em) — 경고가 나오면
  프리뷰에서 실제 잘림 여부를 눈으로 확정.

## 납품 폰트 전략 (고객 환경별)
- 이 Mac 에는 Pretendard 미설치 → 킷 기본은 `Apple SD Gothic Neo`(macOS 프리뷰 안정).
- **Windows 고객사 납품**: Apple SD Gothic Neo 는 Windows 에 없어 임의 폴백된다.
  → `k.finalize(deck_font="맑은 고딕")` 로 일괄 교체(Windows 표준 고딕, 안전) 하거나,
  Pretendard 를 유지하려면 PowerPoint 에서 "파일 > 옵션 > 저장 > 파일의 글꼴 포함" 임베드를 안내
  (python-pptx 는 폰트 임베드 불가).
- `finalize(title=, author=)` 로 문서 속성 정리 — 기본 author 가 그대로 나가면 비전문적.

## HTML 병행 시 (선택)
- CSS 를 문자열 치환으로 인라인할 때 **`re.sub()` 금지 → `str.replace()`**
  (CSS 백슬래시 escape 와 정규식 충돌).
- 한글 줄바꿈: `word-break:keep-all; overflow-wrap:break-word;`.
- 폰트는 Pretendard CDN(`cdn.jsdelivr.net/gh/orioncactus/pretendard`) link.

## 도메인 가드레일 예시 (민감 인사 리포트 맥락 — 설치자 커스터마이즈 지점)
이 맥락에서 작업하면 반드시 지킨다:
- **의장/개인 대면 페이지에 공급자용 메타데이터 노출 금지**: `n`, `source`, `hash`,
  문항번호, 원문 free text, 저수준 공급자 노트.
- **Derailment 는 항상 분리** — 다른 프레임과 평균·합산·랭킹·시각 병합 금지. 중립적으로.
- **저빈도 마스킹**: 응답자 그룹 `n <= 3` 이면 `[소수응답]`, 개별 응답/좌표 노출 금지.
- **Phase 0 = 프로토타입/합성값**. 실제 개인 리포트 산출·자동 배포 아님. 사람 리뷰 게이트 준수.
- 자기-타인 격차는 "관찰된 차이"로만. 과대/과소평가·결핍으로 라벨 금지.
- 제네릭 메타 문구("별도 확인 필요") 금지 — 무엇이 높고/낮고/강하고/약한지 관찰 패턴으로 서술.

## 충실도 한계 매트릭스 (2026-07-11 적대적 감사 — 실측 3종이 못 가져오는 것)

extract_palette(색)·extract_layout(밴드/카드)·OCR(텍스트) 3종은 아래를 **원리적으로 못 뽑거나** 킷 primitives가 재현 못 한다. "픽셀 실측으로 그대로"는 이 목록에서 거짓 — 정직하게 처리:

| 원본 요소 | 현재 결과 | 충실도 처방 |
|---|---|---|
| 그라디언트 채움 | 단색으로 납작 | 양끝 ΔE로 감지 → `grad_rect`(kit 확장) 또는 verify에 '그라디언트 소실' 명시 |
| 투명/틴트/글래스 | 불투명 단색 | `a:alpha` OXML 필요 — 없으면 층위 소실 기록 |
| 드롭섀도(엘리베이션) | 무조건 제거 | 감지 시 opt-in shadow, 아니면 '깊이 소실' 명시 |
| 회전 요소 | 축-정렬로 뭉갬 | primitives에 `rot` 없음 — 감지 시 verify '회전 소실'+수동 |
| 아이콘/픽토그램/로고 | 소실 또는 OCR 오독 | MSO_SHAPE 매핑 또는 고해상 crop `picture()`(벡터 아님 명시) |
| 화살표/커넥터 | 화살촉 없는 선 | `line()` head/tail 필요 — 방향·연결 소실 경고 |
| 차트 | 죽은 벡터(line/oval) | 네이티브 `add_chart` 아니면 '값 편집 불가' 명시 |
| 표 | 낱개 사각형 더미 | 네이티브 `add_table` 아니면 '표 구조·병합 소실' 명시 |
| 그룹/레이어 | 고아 도형 흩어짐 | 컴포넌트 도형을 `a:grpSp`로 묶기 |
| 인라인 색/볼드 강조 | 문단 균일 서식 | `text()` 멀티런 필요 |

**폰트·누락 실측 보강**: OCR은 굵기(bold)·폰트 패밀리·정렬·색을 못 준다(킷 default에 의존) → 원본 Read로 눈 확인 후 인자 override. `FONT_BBOX_RATIO=0.72` 단일 상수는 한글/대문자/숫자에 계통오차 → 텍스트 유형별 분기(디센더 없으면 ~0.9). 저대비 텍스트(네이비 위 흰 글씨)·초소형 라벨은 OCR 미검출로 **조용히 누락** → '원본 텍스트 블록 수 vs OCR 블록 수' 대조를 workflow 2·7단계 mandatory.

**대원칙 충돌 정직화**: "편집 가능한 네이티브 객체"라 하지만 차트·표·그룹은 현재 죽은 벡터/고아 도형이다. 숨기지 말고 **Agent V/T 리포트에 '어느 요소가 네이티브 편집 불가로 재현됐는지' 인벤토리**를 필수화한다.


### 충실도 잔여 — 반자동 도구로 강등 (2026-07-12 orchestrate-audit 검증 통과)
위 매트릭스의 "근본 한계"였던 것 중 아래는 이제 반자동으로 밀어냈다(사람은 경계만 확인):
- **회전** → `extract_layout.py --rot` 자동 감지(오차 ±0.04°, 독립검증). `pptx_kit.rotate()`로 재현.
- **한자 OCR (근본 보완 2026-07-12)** → ko-first Vision 이 놓친 한자(智勇德) 블록만 `ocr_bitmap.swift <img> zh`(zh-first 프리셋) 2차 패스로 재인식 → **Vision-zh + Tesseract 진짜 2엔진 합의**(일치 `✓` 자동확정, 불일치만 `⚠️`). 실측 검증: `智勇德 德業一致` → ✓ 2엔진일치. `ocr_consensus.py` 가 자동 수행.
  - ⚠️ **함정(실측)**: `recognitionLanguages` 에 zh 를 **뒤에 append 하면 무효** — ko-first 는 첫 언어가 주 스크립트를 강제해 한자 미인식(`智勇德`→`''`/오독). 반대로 zh-first 는 한글을 못 잡음(`리더십`→`''`). 단일 패스로 ko·zh 동시 불가 → 반드시 **주 패스 ko + 한자만 zh 별도 패스**. (append 로 "고쳤다" 착각 금지.)
  - **정직한 경계(실측)**: 순수 한자 라인(`智勇德 德業一致`)은 `✓` 2엔진 자동확정. **한 줄에 한자+한글 혼합**(`信賞必罰 원칙`)은 zh 패스가 한자는 맞혀도 그 줄의 한글을 못 읽어(`원칙`→`是浏`) Tesseract 와 불일치 → `⚠️` 로 눈-대조 넘김(자동확정 안 함). 결함 아님 — 부분오독을 거짓 확정하지 않는 안전 설계. 사람은 "한자=Vision-zh, 한글=ko 패스" 를 합치면 됨.
- **저대비 OCR** → `ocr_consensus.py` 저대비 역극성 밴드 Otsu 이진화 재스캔(틸·네이비 회수 검증). ⚠️ Tesseract 한자는 psm 민감 — "불일치 플래그"용.
- **래스터 차트 축값** → `chart_digitize.py`(막대). 사람이 y축 2점 확인 → 막대값 반자동 회수(±5%, 다른값 독립검증). ⚠️ 축 최대의 <10% 소값 막대는 상대오차 5% 초과 가능. 선=best-effort, 파이=비목표.
- **저대비 오탐 주의**: 텍스트 없는 넓은 다크 카드/바가 흰배경 위면 `↺` 헛검출 가능(회수='' 노이즈, 잘못된 데이터 아님).

## 렌더(qlmanage) 함정 — 출력 경로 (2026-07-11 근본 원인 규명)

qlmanage 가 `produced one thumbnail / Done` 을 찍는데 PNG 가 안 보이면 **거의 항상 출력 경로 문제**다(생성기 정상). 근본 원인: **샌드박스에서 `/tmp` 는 프로세스별로 리다이렉트**된다 — qlmanage(시스템 프로세스)는 실제 `/private/tmp` 에 PNG 를 쓰는데, 에이전트의 `ls /tmp/...` 는 다른 오버레이 뷰를 봐서 파일을 못 찾는다. macOS Office.qlgenerator 는 `presentationml.presentation` 를 정상 지원한다(생성기 부재 아님).

**규칙**: qlmanage `-o` 출력은 **반드시 실경로**(스크래치패드 `/private/tmp/claude-.../scratchpad/…` 또는 프로젝트 폴더)로. **bare `/tmp` 금지.**
```bash
OUT="$SCRATCH/render"; mkdir -p "$OUT"            # 실경로
qlmanage -t -s 2000 -o "$OUT" "$OUT/deck.pptx"    # PNG 는 "$OUT/deck.pptx.png"
```
`/pptx-preview` 커맨드는 `$(dirname "$OUT")/previews` 를 쓰므로, 빌드 산출(pptx)을 실경로에 두면 프리뷰도 실경로에 떨어져 자동으로 안전하다.

**대안 렌더(생성기가 진짜 없는 macOS/CI)**: LibreOffice 헤드리스.
`"/Applications/LibreOffice.app/Contents/MacOS/soffice" --headless --convert-to png --outdir "$OUT" deck.pptx`
(첫 실행은 프로파일 초기화로 느릴 수 있음 — 한 번 워밍업 후 사용. qlmanage 가 실경로에서 되면 그걸 우선.)
