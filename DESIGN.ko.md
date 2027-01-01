# mudplot — 설계 문서

*[English docs: DESIGN.md](DESIGN.md)*

논문용 그래프를 위한 파이썬 플롯 라이브러리. Matplotlib 위에 얹혀서
**지각적으로 균일하고(perceptually uniform), 색각 이상을 고려한(colorblind-aware)**
색상 팔레트와 논문용 스타일을 제공한다.

## 0. 목표 / 차별점

- seaborn / SciencePlots 처럼 "예쁜 논문 그림"을 쉽게 그린다.
- 차별점 = **LCH(CIELAB 극좌표) 기반 색상 생성 엔진**
  - 새 범주형 그림에는 색상과 명도가 다른 Contrast 6의 여섯 색을 저장한다.
    명도를 맞춘 팔레트도 선택할 수 있다.
  - 실제 저장 색을 일반 시야와 적색·녹색 색각 이상 모의 조건에서 비교한다.
    마커 모양과 무늬를 보조 단서로 쓴다.
- 정적 mplstyle 파일과 요청한 N개 색을 만드는 생성기는 고정 팔레트와 별개다.

## 1. 의존성 정책

- 색 변환/색맹 시뮬레이션은 **numpy로 직접 구현** (검증 가능성 + 최소 의존성).
- 런타임 의존성은 선택적 색상 계산/렌더링 계층의 `numpy`, `matplotlib`뿐이며,
  선언적 상태 core에는 서드파티 의존성이 없습니다.

## 2. 색상 이론 (구현 파이프라인)

```
sRGB (0..1)
  ⇄ gamma decode/encode        (convert.py)
linear sRGB
  ⇄ 3x3 matrix (D65)
CIE XYZ
  ⇄ f(t) / f^-1(t)             (D65 white point)
CIELAB (L*, a*, b*)
  ⇄ 극좌표                      C = sqrt(a^2+b^2), H = atan2(b,a)
CIELCh (L, C, H)
```

- 참조 백색점: **D65** (2° observer).
- 거리 척도: 초기엔 **CIEDE2000**(ΔE00)으로 지각 색차 계산 (distance.py).
- 색맹 시뮬레이션: **Machado, Oliveira & Fernandes (2009)** 3x3 행렬
  (severity 0~1 보간). protan/deutan/tritan 지원 (cvd.py).

## 3. 팔레트 종류

1. **Qualitative (범주형)**: 고정 팔레트는 정해진 순서로 반복한다. Contrast 6은
   파란색부터 시작한다. 동일 명도 팔레트 두 종류는 흑백에서 한 가지 회색이 된다.
   - 동적 생성기는 일반 시야와 색각 이상 모의 조건에서 최소 색차(ΔE00)를
     키우도록 색상각을 고른다. 명도를 달리할 수 있고, sRGB 범위를 벗어나면 채도를 낮춘다.
2. **Sequential (순차형)**: 하나의 H 근처에서 L을 단조 변화(+C 조정).
   - 지각적 균일(밝기 등간격) 보장.
3. **Diverging (발산형)**: 두 H를 양끝, 가운데 중립(저채도) 명도 피크.
4. **Cyclic (주기형)**: 위상 등 순환 데이터용(옵션, 후순위).

## 4. 핵심 아키텍처: Spec 중심 (선언적·직렬화 가능)

두 요구사항 — (a) 직관적 API, (b) Rust(Askama+tokio+htmx)
인터랙티브 편집/저장 — 은 하나의 결정으로 수렴한다:

> **그림의 모든 상태를 JSON으로 직렬화 가능한 선언적 `FigureSpec`으로
> 표현하고, 이를 유일한 단일 소스(single source of truth)로 삼는다.**

```text
   [ Python 빌더 API ]                    [ Rust 웹 에디터 ]
   mp.plot(df).line(...)                  askama 폼 + htmx
         │  (생성/수정)                          │ (편집)
         ▼                                        ▼
   ┌─────────────────────────────────────────────────────┐
   │   FigureSpec  (dataclass ⇆ JSON, 언어 중립)           │  ← 저장 파일 = .mplot.json
   └─────────────────────────────────────────────────────┘
         │  (렌더)                                 │ (렌더 요청)
         ▼                                        ▼
   matplotlib 백엔드                        Python 렌더러 재사용
   → PNG/PDF/SVG                            → htmx로 이미지 스왑
```

- Spec은 **plain data**만 담는다(로직 X). enum은 문자열, 색은 hex/파라미터.
- 렌더러(`_render.py`)는 effect 경계에서 같은 Spec을 같은 Figure로 렌더.
- 빌더 API(`api.py`)는 Spec을 **직관적으로 조립**하는 fluent 레이어일 뿐,
  내부적으로는 항상 Spec을 갱신한다 → GUI에서 편집하든 코드로 짜든 동일.
- 저장 포맷 `.mplot.json` (+선택적 데이터 인라인/참조). Rust는 이 스키마만
  알면 되고, 1단계 reduction/rendering은 Python CLI subprocess에 위임.

N13은 하나의 선택적 flat typed 배치 graph로 grid cell/span·중첩 grid·부모 axes
inset을 안정적 패널/grid ID에 연결합니다. Mosaic/nest는 같은 공개 action의
편의 API이지 두 번째 recipe/renderer가 아닙니다. 순수 `_layout`이 유한 geometry와
공통 sharing component를 소유하고 검증/native linking/N12 눈금 상속이 함께
사용합니다. `_layout_render`는 native GridSpec/subgridspec/inset으로 확장하고
실제 child axes를 순회합니다. Editor는 fig.axes 순서로 패널을 추정하지 않습니다.
완전 교체는 최종 ID를 쓰고 기존 패널을 모두 유지하며 명시적 새 패널은 ID 사전식
순서로 추가합니다. [배치·ID·공유·업그레이드 계약](docs/PANEL_LAYOUTS.ko.md) 참고.

v4.1부터 그림은 세 단계로 그립니다. `_series_style`이 이름 있는 계열마다 모양을 한 번
정하고 모든 레이어가 그것을 씁니다. 이어서 `_render`가 패널을 그립니다. `_finish`는
그려진 그림을 재서 축 글자·값 표시·범례를 고치고, 더 움직일 것이 없을 때까지 정해진
횟수 안에서 되풀이합니다. 축 안에 놓이는 글자(곡선 옆 이름, 막대 안 숫자)는 다른 것을
움직이지 않으므로 마지막에 놓습니다. `render`, `save`, lint, 편집기 미리보기가 모두 이
경로를 쓰고, `_balance`의 크기 조절 방식은 표식만 바꿔 다시 실행합니다.

## 4b. 상태 관리: 순수 reducer + effect 분리 (functional core / imperative shell)

Spec을 단순히 변이(mutate)하지 않고, **reducer가 각 상태 전이를 순수
함수로** 모델링한다(Elm/Redux 스타일). 현재 Rust 에디터도 이 구조를 그대로
쓴다. Python CLI로 action을 보내고, 동일한 reducer가 새 상태를 만들며
effect가 그린다.

```
   Action (순수 데이터)                State (FigureSpec)
        │                                    │
        ▼                                    ▼
   reduce(state, action) -> state'   ...  순수 함수 (입력 불변, 부수효과 없음)
        │
        ▼  (새 상태)
   ── reducer 계약: 입력 불변, I/O 없음 ────────────────────────
   ── rendering/file/preview effect는 이 경계 아래에 둠 ───────
        │
        ▼
   Effects:  render (matplotlib) · io (파일) · preview (화면/PNG)
```

- `actions.py` — action 정의 (frozen dataclass 태그드 유니온). 예:
  `AddLayer`, `SetAxisLabel`, `SetTheme`, `SetPalette`, `SetLimits` …
- `reducer.py` — `reduce(spec, action) -> FigureSpec`. **입력 spec 불변**,
  새 spec 반환. matplotlib/파일 접근 없음.
- `store.py` — imperative shell 드라이버. 상태 보관 + `dispatch(action)` +
  구독(subscribe). 대시보드/에디터가 재사용.
- effect(`render`, `io`, `preview`)는 가장자리에만 존재.
- `api.py`의 fluent 빌더는 **action을 dispatch하는 설탕**일 뿐 —
  코드로 짜든 GUI로 편집하든 같은 reducer를 거친다.

여기서 “순수”는 관찰 가능한 reducer 동작을 뜻하며 immutable/zero-copy
표현을 뜻하지 않습니다. `FigureSpec`은 mutable dataclass/list 그래프입니다.
Python reducer는 action마다 현재 spec 전체를 deep copy하고, `Store`는 방어적
snapshot을 반환합니다. 기본 pure reducer는 직전 transition의 내부 상태 하나를
유지해 즉시 undo에 사용하며, redo는 다음 action 하나를 계산한 뒤 history를
갱신합니다. 더 깊은 undo는 앞선 64-action checkpoint 하나에서 재생합니다.
Custom reducer는 전체 재생과 호출 순서를 유지합니다. 내부 참조를 보관하므로
dispatch 복사는 추가하지 않으며 공개 state·action·listener snapshot은 계속
격리됩니다. Action 비용은 여전히 inline data 크기에 비례합니다. 내부
fluent/batch 경로는 쓰이지 않는 반환 snapshot 복사를 생략합니다. 추가 sharing
변경은 가정한 지연 목표가 아닌 측정한 workload에 따라 결정합니다.

### 대시보드 ↔ 엔진 분리 (기계 친화 vs 사람 친화)

- `mudplot/` = **의존성 없는 상태 core를 포함한 선언적 엔진, 기계(AI
  에이전트) 친화**. reducer는 부수효과가 없고 JSON I/O/render는 명시적
  effect이며, 다른 UI에 의존하지 않습니다.
- `dashboard/` = **별도 source-tree 패키지, 사람 친화 UI**. 엔진의
  store/reducer/action을 그대로 임포트.
- `mudplot-editor/` = 함께 versioning하는 Rust(askama+tokio+htmx) UI.
  reducer/render 의미론을 재구현하지 않고 Python CLI를 호출.
- 의존 방향: dashboard → mudplot, Rust editor → Python CLI.

### 에이전트 친화 인터페이스 (기계가 쉽게 쓰도록)

AI 에이전트는 텍스트/JSON이 자연스러운 매체이므로, 엔진은 다음 4가지를
제공한다 (모두 third-party 의존성 없이 사용 가능하며 reducer/validation은
부수효과가 없고 `Store`/history는 의도적으로 stateful):

1. **능력 탐색**: `mp.capabilities()` → 레이어 종류+필드, 테마/저널/
   TeX 프리셋/팔레트 종류, 액션 어휘 전체를 기계 가독 dict로 반환.
2. **스키마**: `mp.json_schema()` → `FigureSpec` 전체의 JSON Schema
   (검증/폼 생성/에이전트 플래닝용).
3. **JSON 액션으로 빌드**: `mp.apply([{"type":"AddLayer", ...}, ...])`
   → 수수한 reduce로 `FigureSpec` 생성. `action_from_dict/to_dict` 왕복.
4. **액션 이력**: `Store.history` / `Plot.action_log` → 어떻게 만들었는지
   재현·재생(replay) 가능, undo 지원.

```python
caps = mp.capabilities()          # "뭐를 할 수 있나?"
schema = mp.json_schema()         # "구조가 어떻게 생겼나?"
spec = mp.apply([                 # JSON만으로 전체 구성
    {"type": "SetData", "columns": {"x": [1,2,3], "y": [1,4,9]}},
    {"type": "AddLayer", "layer": {"type": "line", "x": "x", "y": "y"}},
    {"type": "SetTheme", "name": "paper"},
])
mp.save(spec, "fig.pdf")          # effect

## 4c. TeX-aware 미리보기

논문은 TeX로 쓰고 그에 맞춰 그림을 배치하므로, 미리보기는
**최종 문서에서 보이는 실제 크기·폰트**로 보여야 한다 (WYSIWYG).

- `TexContext`: 문서클래스의 `\textwidth`, `\columnwidth`(pt), 본문
  폰트크기, 단 수. 프리셋: `article`, `ieee`, `revtex`, `nature`.
- 그림을 컬럼폭×fraction의 정확한 inch 크기로 렌더하고, 그림 내
  폰트를 본문 폰트크기에 맞춘다 (pt → inch = 1/72.27).
- 미리보기는 그림을 **모의 본문 컬럼 안**에 배치하고 캡션을 붙여
  문서 맥락에서의 상대 크기감을 보여준다.

## 4c2. 안정성 감사 (2025-09 하드닝 패스)

기능 추가보다 **버그·의도 이탈 발견/수정**에 집중한 감사 패스에서 발견한
실제 버그 9건 (전부 회귀 테스트로 잠금, `tests/test_bugfixes.py`):

1. **`.journal("ieee")`가 그림 크기를 바꾸지 않음** — `render()`가 항상
   `figsize=`를 명시적으로 넘겨서 저널 프리셋의 rcParams `figure.figsize`가
   죽은 코드였음. 저널 사이즈를 `theme.JOURNAL_SIZES`로 spec에 직접 반영.
2. **패널 자동 레이블(a/b/c) 폰트가 저널 오버라이드를 무시** — 렌더 중
   활성 rcParams(`plt.rcParams["axes.titlesize"]`)를 읽도록 수정.
3. **TeX `full_width=True` 미리보기가 실제 크기의 2배 이상으로 부풀려짐**
   — `fig_w`를 잘못 재계산하던 걸 실제 렌더 크기(`sized.size[0]`)로 교체.
4. **`SetData`가 이전에 등록한 `matrices`를 조용히 삭제** — `DataSpec`을
   통째로 교체하는 대신 `columns`만 갱신하도록 수정.
5. **문자열 리스트가 글자 단위로 조각남** — `to_columns(["apple","banana"])`
   가 각 문자를 별도 "행"으로 오인(문자열도 `__len__`을 가짐). str/bytes를
   행 감지에서 명시적으로 제외.
6. **`qualitative()` 팔레트의 `min_delta_e` 계산이 순수 Python 이중 루프라
   n=1000에서 사실상 멈춤** — 완전 벡터화. 동시에 `n > n_candidates`일 때
   중복 색이 조용히 생기던 것도 명확한 에러로 변경.
7. **`Store(spec)`가 전달받은 spec을 방어적으로 복사하지 않아 외부 변이가
   내부 상태로 누수** — "순수 상태" 설계 원칙 위반. 생성 시 deepcopy.
8. **CLI가 파일없음/JSON 파싱 오류에서 원시 traceback을 그대로 출력** —
   에이전트/셸 스크립트가 파싱하기 좋은 한 줄 stderr 에러로 정리.
9. **`hline`/`vline`/`text`/`annotate`가 `axis="y2"`를 무시하고 항상 주축에
   그려짐** (다른 레이어는 이미 보조축 라우팅을 지원) — 일관되게 라우팅.
   반대로 `heatmap`/`hist`/`box`처럼 실제로 라우팅을 지원하지 않는 타입에
   `axis="y2"`를 주면 `validate()`가 명확히 거부하도록 함.
10. **grouped bar 차트가 같은 x 위치에 겹쳐 그려짐** (짧은 막대가 완전히
    가려짐 — 데이터 왜곡 위험) — 그룹 수에 따라 자동으로 나란히 배치(dodge).

### 후속 감사 ("지금 어떤 plot을 지원하는지" 질문에 답하면서 발견)

11. **`capabilities()`가 실제 기능을 과소 보고**: `bar`/`errorbar`/`band`/
    `hline`/`vline`/`text`/`annotate` 모두 `axis="y2"` 라우팅을 실제로
    지원하는데, `LAYER_TYPES`에는 `line`/`scatter`만 `axis` 필드가 있다고
    나와있었음. 자세한 내용은 영어 DESIGN.md §4c2 참고.
12. **카테고리형 x축 값이 모든 시리즈 레이어에서 크래시함**: `_col()`이
    무조건 `dtype=float`로 강제 변환해서, bar 차트에 `["control",
    "treatment"]` 같은 문자열 카테고리를 쓰면 (매우 흔한 사용 사례) 깨졌음.
    문자열 x 컬럼을 0..n-1 위치로 매핑하고 원래 문자열을 눈금 라벨로 쓰도록
    수정.
13. **`mp.render`/`mp.save` lazy 속성이 프로세스에서 첫 호출 후 깨짐**:
    PEP 562 `__getattr__`가 서브모듈을 import하는 부수효과로 자기 자신의
    슬롯을 서브모듈 객체로 덮어써서, 두 번째 호출부터 "'module' object is
    not callable" 에러가 났음. 202개 테스트가 통과했음에도 못 잡힌 이유는
    거의 모든 테스트가 내부 함수를 직접 import해서 썼기 때문. 관련된 모든
    lazy 항목을 한 번에 고정하도록 수정.

추가로 방어적 검증 강화: `validate()`에 데이터 컬럼 길이 불일치, 행렬
비정방형(jagged), 빈 패널, 잘못된 spine 문자, alpha 범위, `at`/`to` 길이
체크 추가. `SetColorbar`/`SetEncoding`/`SetFont`/`SetAxesStyle`/`SetGridStyle`/
`SetTicksStyle`/`SetPalette` 액션에 범위 밖 인덱스·미지 필드에 대한 명확한
`ValueError`를 추가(이전엔 원시 `IndexError`/`TypeError` 또는 조용한 무시).

## 4d. 자가 검증 (validate) — 렌더 전에 에이전트에게 명확한 피드백

`mudplot/validate.py`는 순수 함수 `validate(spec) -> list[str]`로, 존재하지
않는 컬럼 참조·잘못된 레이어 타입·layout 불일치 등을 미리 잡아 사람이 읽을
수 있는 문장으로 반환한다. `render()`는 그리기 전에 이를 호출해
`KeyError` 같은 불친절한 예외 대신 `ValueError`로 전체 문제 목록을 준다.
에이전트는 `mp.validate(spec)`으로 렌더 전에 스스로 점검할 수 있다.

## 4e. CLI — 셸/에이전트 자동화 진입점

`python -m mudplot {capabilities,schema,validate,render}`. `capabilities`/
`schema`/`validate`는 의존성 없는 core만 필요, `render`만 `[render]` extra 필요.
`schemas/figure_spec.schema.json`, `schemas/capabilities.json`은 CLI로 생성한
정적 파일이며, CI에서 항상 최신 생성 결과와 diff해 드리프트를 막는다
(Rust 쪽이 신뢰할 수 있는 단일 스키마 소스).

## 4f. 확장된 플롯 지원 (3D/polar, 분포, 2D 필드, 파이)

matplotlib/seaborn급 범위에 가까워지도록 3D(`scatter3d`/`line3d`/`surface`/
`wireframe`), 분포(`violin`/`kde`), 2D 필드(`contour`/`contourf`), `pie`를
추가했다. 패널은 `projection="2d" | "polar" | "3d"`이며 Cartesian,
polar, 3D를 한 그림에 섞을 수 있고 shared axis는 Cartesian끼리만 연결한다. `kde`는 scipy 없이 numpy로 직접 구현한 가우시안
커널 밀도 추정이다. 자세한 아키텍처 설명은 영어 DESIGN.md §4f 참고.

## 5. 직관적 API 원칙

seaborn(`style="whitegrid"` 문자열)·matplotlib(`rcParams['axes.linewidth']`
점표기 문자열)의 비직관성을 제거한다.

- **구조화·타입화된 테마**: 문자열 키 대신 그룹화된 속성.
  ```python
  theme = mp.Theme.paper()
  theme.font.size = 10          # not rcParams['font.size']
  theme.axes.spines = "LB"      # 왼/아래만 (left, bottom)
  theme.grid.show = True
  theme.ticks.direction = "in"
  theme.palette.kind = "qualitative"   # 팔레트도 테마 일부
  ```

- **fluent 빌더**: 메서드 이름이 곧 의미. 각 호출은 Spec을 수정할 뿐.

  ```python
  (mp.plot(df)
      .line(x="voltage", y="current", group="order")
      .labels(x="Voltage (mV)", y="Current (μA)")
      .theme("paper").journal("nature")
      .save("fig.pdf"))
  ```

- **발견 가능성**: 모든 옵션은 dataclass 필드 → IDE 자동완성/문서/JSON 스키마로
  그대로 노출. Rust 폼도 같은 스키마에서 자동 생성 가능.
- **합리적 기본값**: 논문 프리셋(paper/nature/ieee)만 골라도 바로 쓸 만하게.

## 6. 모듈 구조

```
mudplot/                 # 선언적 엔진; 상태 core는 의존성 없음
  __init__.py            # 공개 API 노출
  color/                 # 색상 엔진
    convert.py distance.py cvd.py palette.py preview.py
  spec.py                # FigureSpec 등 직렬화 가능한 dataclass 모델 (state)
  actions.py             # Action 정의 (frozen dataclass 유니온)
  reducer.py             # reduce(state, action) -> state (순수)
  store.py               # imperative shell 드라이버 (dispatch/subscribe)
  theme.py               # ThemeSpec 프리셋 & rcParams 매핑
  _series_style.py       # 이름 있는 계열마다 모양 하나 (의존성 없음)
  _render.py             # effect: Spec -> matplotlib Figure
  _finish.py             # effect: 글자·값 표시·범례를 지면에 맞춤
  tex.py                 # TeX-aware 크기/미리보기 (effect)
  io.py                  # effect: spec <-> json (.mplot.json)
  api.py                 # fluent 빌더 (action dispatch 설탕)
dashboard/               # Python 문서 + 로컬 editor
mudplot-editor/          # 함께 versioning하는 Rust/htmx 로컬 editor
tests/
  test_convert.py test_distance_cvd.py test_palette.py
  test_spec_roundtrip.py test_render.py test_reducer.py test_tex.py
```

## 7. Rust 인터랙티브 에디터

M13은 함께 versioning하는 `mudplot-editor/` crate에 있다. serde는 versioned
`FigureSpec`/action envelope의 flattened field와 arbitrary-precision 정수를
보존한다. 이는 JSON 구조 보존 계약이며, 실제 plot 좌표/style로 쓰는 값은
renderer의 부동소수점 범위 안이어야 하고 범위를 넘으면 명확히 실패한다.
serde 내부 object key `$serde_json::private::Number`는 Python/Rust 모두
예약하며, Python dependency-free core `mudplot apply`가 유일한
reducer/validator로 남아 28개 layer의 의미를 Rust에 다시 구현하지 않는다.
기존 `mudplot render` CLI가 editor의 PNG/PDF/SVG export를 만든다. axum은 atomic 로컬 session을 관리하고 capability가 layer/theme/
projection control을 생성하며 Askama가 open/action/history용 htmx fragment를
렌더한다.

경계는 의도적이다. Python과 Rust는 내부 object가 아닌 JSON으로 합의한다.
Rust가 reduction/rendering을 맡을 때만 전체 generated struct가 가치 있다.
native backend(plotters 등), 특수 axis/drag control, 인증된 multi-user
session은 선택적 후속 단계이며 현재 무인증 서버는 non-loopback bind/
HTTP Host와 cross-origin browser mutation을 거부한다.

## 8. 개발 순서 (마일스톤)

- [x] M0: 환경/스캐폴드
- [x] M1: 색 변환 + 테스트
- [x] M2: 색차 + 색맹 시뮬레이션
- [x] M3: qualitative 팔레트
- [x] M4: sequential / diverging + cmap
- [x] M5: Spec 모델 + JSON 왕복 + 렌더러 + fluent 빌더
- [x] M6: 순수 reducer + action + store (functional core / imperative shell)
- [x] M6b: Theme 프리셋 + TeX-aware WYSIWYG 미리보기
- [x] M7: 레이어 확장(line/scatter/bar/errorbar/band/hline/vline/text/
      annotate) + 멀티패널 레이아웃
- [x] M7b: 선언적 core 의존성 0 분리 + ruff lint
- [x] M8: JSON 스키마/능력 export (`schemas/`) + CI 동기화 검증 (Rust 대비)
- [x] M8b: 순수 spec 검증(`validate`/`assert_valid`), 렌더 전 자동 호출
- [x] M8c: CLI (`python -m mudplot capabilities|schema|validate|render`)
- [x] M8d: 레이어 확장(hist/box), suptitle, 패널 자동 레이블, width/height ratios
- [x] M8e: `Store.undo()`/`redo()`
- [x] M9: 렌더 커버리지 확대 — heatmap, 연속값 컬러매핑 scatter+colorbar,
      보조 y축(twin), 공유축(sharex/sharey), despine(spine offset), 외부 범례
- [x] M9b: 디자인 품질 — 색상+마커+선스타일 이중 인코딩(`theme.redundant_encoding`),
      팔레트 `lightness_jitter`로 그레이스케일 안전성 확보, `Palette.report()`
- [x] M10: 문서 자동 생성 — `mudplot.docs` (capabilities/schema 재사용,
      `docs/REFERENCE.md`, CI 동기화 검증) + `python -m mudplot docs`
- [x] M11: 사람용 dashboard (별도 패키지) — 엔진 자기소개 기반 문서+디자인
      갤러리 정적 사이트 생성기 (`python -m dashboard`)
- [x] M11b: 안정성 하드닝 #1 — 실제 버그 10건 발견/수정, 크로스모듈
      일관성 테스트 추가
- [x] M11c: 로컬 인터랙티브 에디터 프로토타입 (`python -m dashboard
      serve`), fluent API와 동일한 Store/action/reducer 사용
- [x] M11d: 안정성 하드닝 #2 — 버그 3건 추가 발견/수정
- [x] M12: 매트플롯립/seaborn 수준 레이어 확장 — 3D
      (`scatter3d`/`line3d`/`surface`/`wireframe`), `violin`, `kde`,
      `contour`/`contourf`, `pie` (총 21개 레이어 타입); 버그 2건 추가
      발견/수정
- [x] M12b: 안정성 하드닝 #3 — 범주형 좌표가 레이어·보조축·공유패널
      간에 서로 달랐던 문제, 그룹화된 연속값 scatter가 독립적인 색상
      정규화를 사용하던 문제, 3D 패널이 축 스케일·범위·범례·레이블을
      무시하던 문제, `Store`가 반환값/이력/리스너를 통해 가변 상태를
      유출하던 문제, `save()`가 지정 크기를 무시하고 자동 크롭하던 등
      실제 버그 7건 발견/수정; 축/기하 검증 강화;
      `tests/test_stabilization.py`에 회귀 테스트 추가
- [x] M12c: 이름 붙은 검증된 qualitative 팔레트 프리셋 3종
      (`paper`/`vivid`/`soft`) — 각각 명시된 카테고리 수까지 CVD·진짜 흑백
      안전을 직접 측정; bar/box/violin도 기본적으로 그룹마다 해칭 패턴을
      함께 사용해 흑백 인쇄에서도 구별됨. `docs/DEMO.md` §4/§5에 실제
      픽셀 변환 기반 흑백 인쇄 증거 이미지 수록
- [x] **v0.1.0 릴리스** (첫 태그 릴리스)
- [x] M12d: TeX 1단/2단 컬럼 크기 지정(`Plot.tex_size()`); matplotlib
      자체 constrained-layout 엔진과 텍스트 측정 렌더러를 이용한 겹침
      방지 레이아웃 패스(`_autofit`) -- 넘치는 제목/suptitle 자동
      줄바꿈, 이름 붙은 "outside ..." 범례를 위한 캔버스 여백 확보,
      직접 만든 레이아웃 시스템 없음, 잘릴 우려가 없으면 아무 변화도
      없음. 범례/제목/주석을 정확한 위치에 고정하는
      `LegendSpec.bbox_to_anchor`/`PanelSpec.title_position`/
      `SetLayerAt`. 대시보드 에디터에는 htmx 부분 갱신(vendoring,
      0BSD, 새 Python 의존성 없음), 미리보기 위에서 마우스/화살표 키로
      범례·제목·주석을 직접 드래그하는 핸들, 시각적 리디자인, 한
      서버 안의 Editor/Docs 탭을 추가. `tests/test_layout.py`,
      `tests/test_dashboard_editor.py` 참고.
- [x] **v0.2.0 릴리스.**
- [x] M12e: LaTeX 네이티브 참조 메타데이터(LayerSpec.citation/href,
      PanelSpec.title_citation/title_href), 백엔드별 렌더링과 .pgf
      내보내기. 에디터를 캔버스 중심 멀티패널 도구로 재구성(열기/내보내기),
      첫 실제 브라우저(Playwright) 테스트 도입 — HTML 검사로는 보이지 않던
      버그 3건 발견.
- [x] **v0.3.0 릴리스.**
- [x] M12f: 레퍼런스 시스템 안정화 -- group별 citation/link
      (`LayerSpec.references`/`ReferenceSpec`), citation/href 문자·scheme 안전성
      validator 개선, `FigureSpec` 버전/마이그레이션 정책(`MIGRATIONS`
      레지스트리, `mudplot migrate` CLI), PGF 레이아웃용 citation 측정
      정책(`reference_style`), 실제 JSON Schema validator 기반 호환성
      테스트, reducer 순수성 검증 Hypothesis property 테스트, theme/TeX
      preset 레지스트리를 통합한 `journal_profiles` 뷰. `tests/
      test_references.py`, `tests/test_property_based.py`, `tests/
      test_journal_profiles.py` 참고.
- [x] **v0.4.0 릴리스.**
- [x] M12g: 논문 작업 흐름 -- `mp.ReferenceCatalog.from_bib()`가 `.bib` 파일에서
      citation/href 메타데이터를 직접 읽음(의존성 없는 최소 BibTeX 서브셋
      파서); `mp.resolve_reference_href()`가 DOI(맨/"doi:" 접두사/전체
      URL)·arXiv id·일반 URL을 정규 링크로 해결 -- ML/CS 논문에 흔한
      arXiv-only 항목이 이전엔 링크 없이 처리되던 실제 결함을 고침;
      `p.lint(journal=...)`/`mp.lint_figure()` -- 페이지폭 적합성, 최소
      글자 크기, 팔레트 CVD/흑백 안전성, 이중 인코딩, 마커/선스타일 사이클
      소진, 범례 크기, 참고문헌 유효성을 ok/warning/error로 보고하는
      출판 전 점검(구조적 정확성만 보는 `validate()`와는 다름); 스타일/TeX
      기하학/preflight 제약이 따로 등록되어 있던 세 가지를 하나로 묶는
      `JournalProfile`(nature/ieee → +acm/+revtex로 지원 저널 2배 확대);
      실제 다중 엔진/다중 참고문헌 도구 TeX 컴파일 매트릭스
      (`tests/test_references.py`, `.github/workflows/tex-matrix.yml`) --
      실제로 처음 돌려보고서야 발견한, 기존 테스트가 전부 놓치고 있던
      pdflatex/OT1 인코딩 버그(citation 마커 sentinel을 유니코드 길러멧
      대신 순수 ASCII 백틱/따옴표로 교체해 수정). `tests/test_bib.py`,
      `tests/test_lint.py`, `tests/test_journal_profiles.py` 참고.
- [x] **v0.5.0 릴리스.**
- [x] M12h: v0.5 이후 완성도 보강 — 색 변환/거리 Hypothesis 속성 테스트,
      engine/dashboard/scripts Pyright 0-error CI, 재현 가능한 dev 환경과
      영문·한글 기여 가이드. 대시보드는 capability registry의 모든 레이어를
      노출하고 action 결과를 commit 전에 검증·렌더하며, 멀티패널 projection과
      x/y/z/보조축 설정을 완성. 현재 app-fragment htmx swap은 의도적으로
      단순하게 유지하며 실제 latency가 측정될 때만 더 세분화.
- [x] M12i: native Matplotlib 기능으로 플롯 폭 확장 — 기존 line의
      `drawstyle` 계단선과 x축 `rug` 레이어(총 22종). 그룹 KDE/rug에는
      흑백 구별용 중복 선 스타일을 적용하고 새 런타임 의존성은 추가하지 않음.
- [x] M12j: `regplot`(총 23종) — 관측값 + 스케일링한 다항 최소제곱 fit +
      선택적 평균 fit 정규근사 신뢰구간. 순수 validator가 fit 전제조건을
      검사하며 NumPy는 effect 전용으로 유지하고 SciPy는 추가하지 않음.
- [x] M12k: 재현 가능한 카테고리/원자료 `stripplot`(총 24종). 기존 series
      renderer의 팔레트·grouping·reference·y2 routing·중복 marker를 재사용.
      swarm 충돌 packing은 overlap 필요가 측정될 때까지 보류.
- [x] M12l: long-form native `stackplot`(총 25종). 그룹별 ordered x 일치,
      유한 stack 값 검증, y2/reference, 흑백 구별용 stack별 hatch 지원.
- [x] M12m: native `hist2d`/`hexbin` 2변량 카운트 맵(총 27종). LCH
      colormap·colorbar·y2·정확한 layout을 재사용하고 유한 데이터와
      bin/grid/count 제약을 순수 validator에서 검사. 전체 Hypothesis 실행이
      `0.04045`의 반올림 sRGB transfer 경계 불연속도 발견·수정.
- [x] M12n: 2-D native `quiver` 벡터장(총 28종). numeric x/y/u/v 검증,
      optional 연속색/colorbar, y2/reference와 명시적 scale/width 보정 knob 지원.
- [x] M12o: native polar panel(`projection="polar"`). line/scatter/bar를
      재사용하고 unsupported 레이어·y2를 거부. capability/dashboard/실제
      브라우저가 projection 3종을 노출하며 shared axis는 Cartesian끼리만 연결.
      radial label은 출판 글꼴에서 겹치지 않는 90° ray에 배치.
- [x] M12p: capability 기반 column 계약으로 unsupported 필드와 잘못된
      optional column 이름을 렌더 전에 거부. grouped-bar metadata 누락도
      수정하고 정확한 계약 테스트로 고정.
- [x] M13a: 함께 versioning하는 Rust axum+Askama+tokio+htmx editor 1단계 —
      serde spec/action envelope, atomic 로컬 history, agent/htmx route,
      Python `apply`/`render` subprocess bridge.
- [x] M13b: release-candidate Rust 필수 기능 — capability 기반 전체 layer/
      theme/projection control, atomic spec open, 정확한 PDF/SVG/JSON export,
      request body 상한, 확장된 언어 간 smoke test. 특수 axis/drag control,
      multi-user/native rendering은 보류.

## 9. 검증 기준

- 변환: 왕복 오차 < 1e-6, 문헌값 일치.
- 팔레트: 정상시 + protan/deutan ΔE00 최소값 리포트.
- **Spec: build → to_json → from_json → 동일 Spec (왕복 무손실)**.
- **Spec → render 결정성: 같은 환경에서 같은 Spec은 byte-identical
  PNG/PDF/SVG를 생성.**
- 시각 회귀: 갤러리 이미지.
