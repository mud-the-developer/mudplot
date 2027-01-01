# FigureSpec, CLI와 로컬 편집기

`FigureSpec` **0.1**은 공통 저장 포맷입니다. 오래된 파일을 편집하기 전에 원본을 보관하세요. [호환성 정책](COMPATIBILITY.ko.md), [JSON 스키마](../schemas/figure_spec.schema.json), [엔진 레퍼런스(영어)](REFERENCE.md)를 참고하세요.

## Spec 저장/불러오기 (Rust editor와 동일한 포맷)

```python
p = mp.plot(data).line("x", "y")
json_text = p.to_json()               # .mplot.json
p2 = mp.Plot.from_json(json_text)     # 무손실 왕복
fig = p2.render()
```

## JSON 기능 조회와 action

엔진은 기계 친화적으로 설계돼 있어, 에이전트가 탐색→생성→렌더를 전부
텍스트/JSON으로 할 수 있다 (사람이 보는 쪽은 `dashboard/`):

```python
import mudplot as mp

caps = mp.capabilities()   # 레이어/테마/저널/TeX프리셋/액션 어휘 (기계 가독)
schema = mp.json_schema()  # FigureSpec 전체 JSON Schema

spec = mp.apply([          # render/I/O effect 없이 JSON action으로 구성
    {"type": "SetData", "columns": {"x": [1, 2, 3], "y": [1, 4, 9]}},
    {"type": "AddLayer", "layer": {"type": "line", "x": "x", "y": "y"}},
    {"type": "SetAxisLabel", "axis": "x", "text": "X"},
    {"type": "SetTheme", "name": "paper"},
])
issues = mp.validate(spec)  # 부수효과 없는 렌더 전 에이전트 피드백
mp.save(spec, "fig.pdf")   # effect (내부에서 assert_valid 자동 호출)

# 빌드 이력(replay/undo)
p = mp.plot(data).line("x", "y").theme("paper")
log = p.action_log         # [{"type": "SetData", ...}, ...]
assert mp.apply(log).to_dict() == p.spec.to_dict()   # 재현 가능
```

이력에는 시작한 뒤의 작업만 남습니다. 파일에서 연 그림이라면 그 파일을 시작점으로
주세요. `mp.apply(log, spec=mp.load_spec("fig.mplot.json"))`처럼 씁니다.

## CLI (에이전트/셸 자동화용)

v2.2 CLI에서는 Python 스크립트 없이 표에서 그림을 만들 수 있습니다. `runs.csv`에 `step,method,latency_ms` 열이 있다면:

```sh
mudplot capabilities --section cli
mudplot inspect runs.csv --json
mudplot create runs.csv --kind line --x step --y latency_ms --group method \
  --xlabel Step --ylabel 'Latency (ms)' -o figure.mplot.json --json
mudplot validate figure.mplot.json --strict-fields --json
mudplot render figure.mplot.json figure.png --json
```

v4에서 `create`에 `--style classic`을 추가하면 세리프 서체와 얇은 축을 적용합니다.
기존 그림이라면 `frame.json`에 `{"type":"SetStyle","name":"technical"}`을 저장한 뒤
`mudplot apply figure.mplot.json frame.json -o framed.mplot.json --json`으로 사본을 만드세요.
`mudplot capabilities --section styles`로 지원 목록을, `--name technical`을 덧붙여 한 가지 설정을 확인할 수 있습니다.
이전 엔진은 저장된 스타일 필드를 읽을 수 있지만 `SetStyle` 작업을 재생할 수는 없습니다.
[스타일 비교](PUBLICATION.ko.md#논문용-스타일)

인쇄 크기에 맞추려면 `create --layout-policy balanced`나
`{"type":"SetLayoutPolicy","name":"balanced"}` 작업으로 크기 조절 방식을 그림에
저장하세요. `render`, `view`, `lint --visual`, 그림 묶음과 두 편집기가 그 방식을
따릅니다. 명령에 `--layout-policy`를 붙이면 저장된 방식보다 우선하고, `off`는
쓰지 않겠다는 뜻입니다. 이름은 `cli.layout_policies`에서 볼 수 있습니다.
고정 굵기는 `create --stroke fine`, `regular`, `bold` 중에서 고릅니다.

```sh
mudplot lint figure.mplot.json --visual --json
mudplot render figure.mplot.json paper.pdf --json
```

`inspect`는 관측값을 출력하지 않고 열 이름·타입·결측 수를 보여줍니다. CSV·TSV, JSON 행 목록이나 열별 배열을 받습니다. 구분자 파일의 빈 셀은 결측이고 `--missing TOKEN`으로 다른 표기를 지정할 수 있습니다. `01` 같은 식별자는 문자열로 보존합니다. 필요하면 `--text COLUMN`으로 열 타입을 고정하세요. `barh`는 실제 가로축 값이 `--x`, 세로축 범주가 `--y`입니다. 히스토그램은 `--x` 하나, 상자그림은 `--x VALUE` 또는 `--x CATEGORY --y VALUE`를 씁니다. 반복값을 임의로 집계하지 않습니다. 더 복잡한 레이어·패널·축은 작업 JSON으로 편집하세요.

그룹 이름이 비어 있으면 `create`는 열 이름과 첫 결측 행 번호(첫 데이터 행이 1)를 알려 주고 파일을 쓰지 않습니다. 그룹 이름을 바로잡거나 미분류 관측값을 어떻게 처리할지 먼저 정하세요. 문자열 `None`은 결측이 아니라 실제 그룹 이름입니다.

새 스펙에는 선택한 열만 원래 행 순서로 저장합니다. 쓰지 않은 메모나 식별자는 표에서 복사하지 않습니다. 이미 저장된 그림을 편집할 때는 다른 열을 제거하지 않습니다.

### create 옵션

아래 옵션은 v4.1부터 쓸 수 있습니다. 모두 평범한 설정으로 저장되므로
[나중에 고칠 수](PAPER_FIGURES.ko.md) 있습니다.

| 옵션 | 결과 |
| --- | --- |
| `--kind interval` | 추정값과 범위. `--x`에 숫자, `--y`에 이름을 주면 이름을 위에서 아래로 늘어놓습니다 |
| `--lower COLUMN --upper COLUMN` | 실제 값으로 준 하한과 상한. `bar`, `barh`, `interval`과 이름 범주 위의 `line`에는 오차 막대로, 그 밖의 `line`에는 띠로 그립니다 |
| `--value-labels [FORMAT]` | 각 표식에 값 적기. 예: `.1f%` |
| `--facet COLUMN` | 값마다 패널 하나, 공통 축과 범례 하나. `barh`에는 쓸 수 없습니다 |
| `--date [ZONE]` | `--x`를 ISO 날짜로 읽습니다. 시간대가 없는 날짜는 `ZONE`으로 보며 기본은 UTC입니다 |
| `--highlight NAME` | 이 계열은 색으로, 나머지는 회색으로 |
| `--series-styles FILE` | `{"Proposed": {"color": "#1975FB", "marker": "o"}}` 같은 JSON에서 모양 읽기 |
| `--legend PLACE` | `"upper left"`, `"outside top"`, `direct`(곡선 옆 이름), `none` |
| `--size WIDTH HEIGHT` | 인치 단위 크기 |
| `--layout-policy NAME` | 그림에 저장할 크기 조절 방식 |

그룹으로 나눈 히스토그램은 구간을 함께 쓰고 윤곽선으로 그려서 서로 가리지
않습니다. `barh`는 첫 행을 맨 위에 놓습니다. `--x`가 ISO 날짜인데 `--date`가
없으면 날짜마다 이름을 하나씩 적는 축이 되며, JSON 결과의 `notices`에
`iso-dates`로 알려 줍니다.

제목과 팔레트를 함께 바꾸려면 다음 내용을 `edits.json`으로 저장합니다.

```json
[{"type":"SetTitle","text":"Latency by method","panel":0},
 {"type":"SetPalette","profile":"mono-lightstep"}]
```

`SetLegend`와 `ReplaceLayer`는 범례나 레이어의 모든 설정을 바꿉니다. `UpdateLegend`와 `UpdateLayer`는 `params`에 적은 것만 바꿉니다.

```json
{"type":"UpdateLayer","layer_index":0,"params":{"marker":"s","value_labels":true}}
```

`mudplot capabilities --section models --name LayerSpec`은 모든 필드의 타입과 기본값, 선택지를 보여 줍니다.

`mudplot apply figure.mplot.json edits.json -o print.mplot.json --json`으로 흑백 사본을 만듭니다. 기존 단일 작업 객체도 허용합니다. 각 작업 결과가 유효해야 하고, 모두 성공해야 파일 하나를 저장합니다. 실패한 작업의 `action_index`는 0부터 셉니다. 출력은 두 입력과 다른 경로를 지정하세요. `capabilities --section actions --name SetTitle`로 작업 필드를, `--section custom_categorical_palette --name mono-lightstep`으로 특정 팔레트를 조회합니다.

**자동화 계약:** `inspect`·`create`·`apply`·`validate`·`render`·`migrate`의 `--json`은 stdout에 `schema: "mudplot.cli-result/1"`인 객체 하나를 출력합니다. `status: "ok"`는 종료 0, `invalid`와 `findings`는 1, `error`와 `error.code`·`error.message`는 2입니다. `--help`는 텍스트입니다. `lint --json`은 종료 0/1에서 기존 `{ok, issues, measurements}`를 유지하고, 보고서를 만들지 못한 경우에는 종료 2로 구분합니다. 서지 파일 자체가 없는 것은 실행 실패, 서지 파일에 인용 키가 없는 것은 `bib-missing` 검사 결과입니다. ‘미측정’은 구분 가능하다는 증거가 아닙니다. 제출용 PNG·PDF·SVG는 같은 저장 스펙을 다시 검사한 뒤 각각 내보냅니다.

v2.1.0도 아래의 기존 파일 명령을 지원합니다(`--strict-fields` 제외). `inspect`·`create`·작업 배열과 새 JSON 응답은 v2.2.0부터 지원합니다. 여러 버전을 다루는 자동화에서는 `mudplot capabilities --section cli`로 설치본의 기능을 확인하세요.

```bash
python -m mudplot capabilities                    # 엔진 능력 JSON 출력
python -m mudplot schema --out s.json              # FigureSpec JSON Schema 저장
python -m mudplot validate fig.mplot.json          # 저장된 spec 검증
python -m mudplot validate fig.mplot.json --strict-fields  # 디코딩 전 모델 필드 검사
python -m mudplot lint fig.mplot.json --strict-fields --visual --bib refs.bib --json
python -m mudplot render fig.mplot.json out.pdf    # suffix에 따라 PNG/PDF/SVG/PGF 렌더
python -m mudplot apply fig.mplot.json action.json -o next.mplot.json
```

자동화할 때는 `ok`가 참이어도 `issues`를 읽으세요. 경고와 미측정은 오류가 아닙니다. 모르는 모델 필드를 만나면 종료 코드 1과 `unknown-field` 진단에 입력 경로가 나옵니다. `mp.load_spec(path)`도 기본으로 검사합니다. 2.x 스크립트에서 쓰던 `--strict-fields`는 계속 받습니다. 검사와 보고서 조회는 읽기 전용이며 수정은 별도의 `apply` 작업입니다.

대시보드나 Rust 편집기에서는 현재 그림을 열고 **Run preflight**를 누릅니다. 선택 입력란에는 서버 경로가 아닌 BibTeX **본문**을 붙여 넣으세요. 같은 범례 이름이 다른 출처일 수 있으므로 진단이 알려 주는 패널·레이어·그룹 키·표시된 범례 위치를 사용합니다. 해당 출처만 고쳐 저장하고 다시 연 뒤, 직접 재검사하세요. [출판 가이드](PUBLICATION.ko.md#figure-lint--출판-preflight)에 예가 있습니다.

### 공저자에게 그림 묶음 전달하기

```sh
mudplot bundle build examples/paper_handoff/paper.json -o paper.zip
mudplot bundle verify paper.zip --json
```

이 예제는 PGF 파일도 만들기 때문에 `xelatex`가 들어 있는 TeX 배포판이 필요합니다. [예제 계획 파일](../examples/paper_handoff/paper.json)에는 그림별 식별자·입력 파일·출력 형식을 씁니다. 입력 경로는 계획 파일을 기준으로 합니다. 식별자는 압축 파일 안의 그림 이름이지 인용 키가 아닙니다. 기본 묶음은 그려진 파일과 검증 목록만 담습니다. `--include-specs`는 **데이터가 들어 있는 원본**, `--include-bib`는 **쓰지 않은 항목을 포함한 참고문헌 전체**를 각각 추가합니다. 참고문헌을 지정하면 공유 여부와 관계없이 인용 키를 검사합니다. 실패해도 이전 묶음은 보존합니다.

받는 사람은 렌더러 없이 `verify`로 누락·변경된 파일을 확인할 수 있습니다. 발신자의 신원까지 증명하지는 않습니다. 편집본을 받았다면 압축을 푼 뒤 `mudplot validate figures/curves/curves.mplot.json`으로 다시 여세요. LaTeX 출력은 `figures/field/` 아래 그림과 부속 이미지를 함께 두고 `\usepackage{import}`와 `\import{figures/field/}{field.pgf}`로 불러옵니다. [컴파일 가능한 논문 예제](../examples/paper_handoff/paper.tex)도 있습니다.

예제 논문은 두 그림 모두 PGF로 불러옵니다. 이름이 같은 두 `Model` 범례에는 각각 `methodA`와 `methodB`의 인용 번호가, 열지도 제목에는 `field2026`의 인용 번호가 붙습니다. 정적 PDF를 삽입하는 것만으로는 이 출처들이 논문 참고문헌에 들어가지 않습니다.

용량 제한은 **압축하기 전** 기준입니다. 편집 원본 한 개는 32 MiB, 그 밖의 내용 파일은 각각 256 MiB, 묶음 전체는 2 GiB까지입니다. 파일 검증 목록을 포함해 최대 4,096개 항목을 담을 수 있고, 검증 목록과 압축 파일의 중앙 디렉터리는 각각 2 MiB까지입니다. 이를 넘으면 계획을 나누거나 편집 원본을 빼세요. 나중에 재현하려면 검증 목록에 기록된 mudplot 버전도 보관하세요.

### 터미널에서 저장된 그림 보기

```sh
mudplot view figure.mplot.json                 # 그림을 표시하고 프롬프트로 복귀
mudplot view figure.mplot.json --mode braille  # 이미지 지원 터미널에서도 문자로 표시
mudplot view figure.mplot.json --mode text     # 같은 문자를 색 없이 표시
mudplot view figure.mplot.json --width 64 --height 18 > preview.txt
mudplot view --browse docs/images/plots/line.mplot.json docs/images/terminal-scatter.mplot.json
```

`view`는 `render`와 같은 렌더러를 씁니다. `render` 설치 옵션은 필요하지만 새 창을 열거나 원본을 바꾸거나 이미지 파일을 쓰지 않습니다. Kitty와 Ghostty에 직접 연결하면 기본으로 원본 이미지를 표시합니다. 그 밖의 터미널에서는 한 글자에 점 8개를 담는 유니코드 점자를 쓰고, 점자를 표현할 수 없는 인코딩에서는 기본 영문 문자(ASCII)를 씁니다. 그림·패널 제목, 단위를 포함한 축 이름, 표시된 범례 항목은 별도 텍스트로도 읽을 수 있습니다.

단순 선 그래프와 산점도는 원래 계열 색을 **글자색**으로 씁니다. 범례의 `○`·`□` 같은 기호를 관측점과 대조하면 흑백에서도 계열을 따라갈 수 있습니다. 선은 원래 경로를 따르고 오른쪽 끝이 명확하면 짧은 이름도 옆에 표시합니다. 산점도는 점 사이를 잇지 않습니다. 여러 점이 한 글자 칸에 들어올 수 있고, 서로 다른 계열이 겹친 칸에는 계열 색을 붙이지 않습니다. 기호 개수를 표본 수로 해석하지 마세요. 숨긴 범례는 표시하지 않습니다. 값에 따라 색·크기가 달라지는 그림, 채워진 영역, 여러 패널 등 이 방식으로 충실히 표시할 수 없는 경우에는 렌더링된 그림 **전체**를 점으로 옮깁니다.

[합성 산점도 예제](images/terminal-scatter.mplot.json)에서는 3단계에서 두 방법 모두 6밀리초입니다. 이 칸은 중립색이고 나머지 점에는 각 방법의 기호가 남습니다. 편집 가능한 원본에서는 겹친 두 관측값도 각각 보존됩니다.

`--width`(20~240칸)는 긴 설명도 줄바꿈합니다. `--height`(5~100줄)는 설명을 제외한 그래프의 최대 높이입니다. 둘 중 하나만 지정해도 터미널 창 크기와 무관하게 원래 비율을 유지하며 그 범위 안에 맞춥니다. 로그에 남기려면 `--mode text`를 쓰거나 출력을 파일·파이프로 보내세요. 문자 모드는 배경을 칠하지 않고, `NO_COLOR=1`은 글자색을 끕니다. 자동 모드는 tmux 같은 세션 분할기에서는 이미지 전송을 시도하지 않습니다. 직접 연결한 호환 터미널을 인식하지 못할 때는 `--mode kitty`를 쓸 수 있습니다.

Linux나 macOS에서 입력·출력이 모두 터미널이면 `--browse`로 여러 파일을 넘겨 볼 수 있습니다. Kitty에서도 문자로 표시합니다. **n / →**는 다음 파일, **p / ←**는 이전 파일, **j / ↓**·**k / ↑**는 스크롤, **q**는 셸로 복귀입니다. 고정 크기 옵션 대신 창 크기를 바꾸세요. `--mode kitty`는 한 번 보기 전용입니다. Windows나 파이프에서는 한 파일씩 보세요.

페이지로 이동할 때 해당 일반 파일을 읽습니다. 읽거나 그리는 데 실패하면 터미널을 복구한 뒤 페이지 번호와 파일 이름을 알려 줍니다. **Ctrl-C**는 전경에서 파일을 여는 도중에도 작동합니다. **Ctrl-Z**는 mudplot 자체를 일시정지하지 않고 종료합니다. 다른 프로그램을 거쳐 실행했다면 그 프로그램이 이 키를 별도로 처리할 수 있습니다. 어떤 보기 동작도 원본을 고치지 않습니다. 출판용 가독성은 내보낸 그림의 실제 크기로 확인하세요.

에이전트는 `mudplot capabilities --section cli --name view_options`로 크기 범위와 탐색 조건을, `--name view_modes`로 표시 방식을 조회할 수 있습니다. `view`는 사람이 읽는 미리보기이며 JSON 보고서가 아닙니다.

## Reducer / store 직접 사용

```python
from mudplot import Store, actions as A

store = Store()
store.subscribe(lambda spec, action: print("changed:", type(action).__name__))
store.dispatch(A.SetTheme("paper"))
store.dispatch(A.SetPalette(kind="qualitative", params={"hue_start": 30}))
spec = store.state          # 방어적 snapshot; 변경은 action으로
```

## 지원하는 입력 데이터 형식

`mp.plot(data)`는 다음을 모두 자동 인식 (의존성 없는 core는 numpy/pandas를
직접 import하지 않고 덕 타이핑으로 처리):

```python
mp.plot({"x": [1, 2], "y": [3, 4]})          # 열 딕셔너리
mp.plot([{"x": 1, "y": 3}, {"x": 2, "y": 4}]) # 레코드(list[dict])
mp.plot([[1, 3], [2, 4]])                     # 2차원 행 -> c0, c1 자동 명명
mp.plot(df)                                   # pandas / polars DataFrame
mp.plot(np_structured_array)                  # numpy 구조화 배열
mp.plot(np_2d_array)                          # numpy 2차원 -> c0, c1 ...
mp.plot(arrow_table)                          # pyarrow Table
mp.plot(cursor)                               # 실행된 DB-API 커서
mp.plot(conn, query="SELECT x, y FROM t WHERE run = ?", params=(run_id,))
                                              # 매개변수화 DB-API 쿼리(sqlite)
```

입력 adapter는 일반적인 결측 sentinel(`NaN`, `pd.NA`, `NaT`)을 JSON
`null`로, date/time 값을 ISO 8601 문자열로, NumPy scalar를 일반 Python
값으로 정규화합니다. 무한대와 지원하지 않는 객체는 조용히 바꾸지 않고
엄격한 JSON 검증에서 계속 거부합니다. 열 이름은 문자열 변환 후에도
고유해야 하며, 충돌은 덮어쓰지 않고 거부합니다.

## 대시보드 (사람이 보는 문서 + 디자인 갤러리)

엔진과는 별도인 `dashboard/` 패키지다 (`dashboard → engine` 단방향 의존).
대시보드는 엔진의 `capabilities()`/`reference_markdown()`과 렌더러를 그대로
재사용해 **문서와 실제 그림이 항상 엔진과 일치하는** 정적 사이트를 만든다.

```bash
python -m dashboard --out dashboard/site_build
# dashboard/site_build/index.html 열기 → 엔진 능력 마크다운 문서 + 디자인 갤러리
```

## Rust editor

```bash
MUDPLOT_PYTHON="$PWD/.venv/bin/python" \
  cargo run --locked --manifest-path mudplot-editor/Cargo.toml
```

Python action/reducer 의미를 복제하지 않고 같은 계약을 호출한다. 인증 없는
서버는 non-loopback bind/HTTP Host와 cross-origin browser mutation을
거부한다.
범위와 route는
[`mudplot-editor/README.ko.md`](../mudplot-editor/README.ko.md) 참고.


대시보드는 같은 버전의 checkout에서 실행하세요. `python -m dashboard serve`로 루프백 편집기를 시작한 뒤 **Editor → Start from a sample → Complete figure drafts**를 선택하면 자동 적용 없이 Open 양식만 채웁니다. 열기·내보내기, 키보드 핸들, 보안 범위는 [대시보드 안내](../dashboard/README.ko.md)를 참고하세요.
