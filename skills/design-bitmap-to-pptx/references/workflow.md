# Workflow — 비트맵 → 편집 가능한 PPTX 정밀 재현 (원샷 납품 품질)

목표: 완성된 디자인 비트맵을 **네이티브 PPT 객체**로 1:1 재현. 비트맵 통짜 붙여넣기 금지.
정확도의 4원칙: **실측(추측 금지) → 자동 검수(lint) → 시각 대조(blend) → 독립 에이전트 게이트**.

## 8단계 (순서 준수)

### 1. 소스 보존
사용자가 준 비트맵을 프로젝트 안에 원본 그대로 저장(예: `.../assets/vN/source/pageK.png`).
이미지가 없으면 **먼저 요청**. 임의로 mockup 을 생성하지 않는다.

### 2. 실측 — 팔레트 + 레이아웃 + 텍스트를 전부 픽셀에서 뜬다
```bash
S=<스킬 Base directory>/scripts   # Base directory는 스킬 로드 시 첫 줄에 표시됨
python3 $S/extract_palette.py IMG.png                  # 크기·비율·지배색
python3 $S/extract_palette.py IMG.png 0.22,0.34,navy --darkest 0.3,0.5,0.6,0.6 --teal 0.6,0.5,0.9,0.7
python3 $S/extract_layout.py IMG.png --ocr             # 밴드/카드 cm 좌표 + OCR 텍스트/추정 pt
```
- `extract_layout.py` 가 가로 밴드(제목/총평/카드/하단)와 카드 컬럼 경계를 cm 로 준다.
  **좌표를 눈대중으로 잡지 말고 이 값을 그대로 쓴다** — 카드 폭이 균등하지 않은 디자인도 잡아낸다.
- OCR 은 한글 문안·위치·폰트 pt 추정까지 준다. **단, 한자(智勇德)·겹침 표기(74/100)·로고는
  오독하므로 반드시 원본 이미지를 Read 로 열어 눈으로 재확인** 후 데이터에 옮긴다.

### 3. 레이아웃 스펙 확정
실측값을 빌드 스크립트 상단에 데이터로 고정한다: 팔레트 hex, 밴드 y/h, 카드 x/w, 문안, 수치.
- 판형 = 비트맵 비율 (16:9 → `Kit(size=WIDE)`; extract_layout 이 비율 불일치를 경고함).
- `Mapper(img_w, img_h, page=WIDE)` 로 분수 좌표 → cm 변환을 코드에서 직접.

### 4. 빌드 — pptx_kit 컴포넌트로 조립
`assets/example_onepager_template.py` 를 복사해 시작하거나 킷으로 직접 조립.
컴포넌트 어휘: `band`(라벨 밴드) · `header_card` · `score_head` · `hbars` · `line_chart` ·
`legend` · `num_point` · `chip` · `table` · `bullets` · `picture`(비트맵 에셋 전용).
primitives 재발명 금지 — 렌더 함정 우회가 킷에 내장돼 있다.

### 5. 자동 검수 — save 직전 lint()
```python
issues = k.lint(min_pt=8.0)   # 폰트 하한/페이지 이탈/정렬 어긋남/텍스트 넘침
```
경고 0 이 될 때까지, 또는 각 경고가 의도된 것임을 확인할 때까지 수정. 그다음 `k.save(...)`.

### 6. 시각 대조 루프 (필수 · 정확도의 핵심)
```bash
python3 -m py_compile build.py && python3 build.py
qlmanage -t -s 2000 -o previews OUT.pptx
python3 $S/compare_preview.py SOURCE.png previews/OUT.pptx.png -o compare.png
```
compare 가 **콘텐츠 bbox 자동 크롭 후 밴드별 디프%** 를 출력하고 최악 밴드를 지목한다 —
그 밴드부터 고친다. `compare.png` 를 Read 로 열어 2x2 합성(원본|렌더 / 블렌드|디프) 확인:
- **블렌드에서 이중상(ghosting) = 그 요소가 어긋남.** 위치를 고치고 재렌더.
- 경험칙: 밴드 디프 <5% 거의 일치 · 5–15% 부분 어긋남 · >15% 구조적 어긋남.
  0% 는 목표 아님(폰트 렌더 차이는 남음) — 목표는 이중상 소거 + 전 밴드 균등한 낮은 디프.
- 차이가 없어질 때까지 반복. 1회 렌더로 끝내지 말 것.
(`/pptx-preview` 슬래시 커맨드가 이 루프의 빌드+프리뷰 부분을 단축한다.)

### 7. 독립 검증 에이전트 게이트 (납품 선언 전 필수)
셀프 패스(lint 0 + 이중상 소거)를 통과했다고 빌더가 "완료"를 선언하지 않는다 —
빌더는 자기 의도를 알아서 편향된다. **`references/verify_agents.md` 의 프롬프트로
Agent V(시각·적대적) + Agent T(문안·데이터) 를 병렬 스폰**하고, 리포트 맥락이면
Agent G(가드레일)까지. **세 에이전트 모두 PASS 해야 납품 가능.**
FAIL → 수정 → 재렌더 → 해당 에이전트만 재실행.

### 8. 납품 마감
1. `k.finalize(title=..., author=...)` — 문서 메타데이터 정리(작성자/제목; 기본값 노출 방지).
2. **고객 환경 폰트 전략** 결정 (gotchas.md "납품 폰트 전략" 참조):
   - 고객이 Mac → Apple SD Gothic Neo 유지 OK.
   - 고객이 Windows → `k.finalize(deck_font="맑은 고딕")` 로 일괄 교체.
     **폰트 교체 후 글자 폭이 달라지므로 lint + 렌더 + compare 를 반드시 재실행.**
   - Pretendard 유지 시 PowerPoint 의 "파일>옵션>저장>파일의 글꼴 포함" 임베드를 안내.
3. **실제 PowerPoint 확인** — `open OUT.pptx` (이 Mac 에 PowerPoint 설치돼 있음).
   Quick Look 과 폰트 렌더·자간·줄바꿈이 다르므로 여기서 최종 판정.
   텍스트 잘림/줄바꿈 이상이 보이면 lint 넘침 경고와 대조해 박스 폭/문안 조정.
4. 민감 리포트 맥락(인사평가류)이면 gotchas.md 의 도메인 가드레일 점검
   (n/source/hash/문항번호 노출 금지, Derailment 분리, Phase 0).

## 데이터 무결성 규칙 (납품 사고 방지)
- **원본에 숫자가 인쇄되지 않은 값(차트 점 위치 등)은 절대 추정해서 넣지 않는다.**
  픽셀에서 읽은 근사치는 프로토타입에만 허용, 납품이면 사용자에게 원 데이터를 요청.
- OCR `⚠️ 재확인` 플래그 라인(저신뢰도/한자/숫자)은 원본 이미지를 눈으로 대조한 뒤에만 데이터에 반영.

## 첫 렌더에서 흔한 실패
네이비 헤더 안 보임(→ `round_top` 확인) · 큰 숫자 잘림(→ `anchor='m'`) ·
카드 하단 여백 과다(→ 실측 밴드 높이 사용) · 코칭/하단 밴드 y 어긋남(→ extract_layout 값 사용).
