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

`inspect`는 관측값을 출력하지 않고 열 이름·타입·결측 수를 보여줍니다. CSV·TSV, JSON 행 목록이나 열별 배열을 받습니다. 구분자 파일의 빈 셀은 결측이고 `--missing TOKEN`으로 다른 표기를 지정할 수 있습니다. `01` 같은 식별자는 문자열로 보존합니다. 필요하면 `--text COLUMN`으로 열 타입을 고정하세요. `barh`는 실제 가로축 값이 `--x`, 세로축 범주가 `--y`입니다. 히스토그램은 `--x` 하나, 상자그림은 `--x VALUE` 또는 `--x CATEGORY --y VALUE`를 씁니다. 반복값을 임의로 집계하지 않습니다. 더 복잡한 레이어·패널·축은 작업 JSON으로 편집하세요.

그룹 이름이 비어 있으면 `create`는 열 이름과 첫 결측 행 번호(첫 데이터 행이 1)를 알려 주고 파일을 쓰지 않습니다. 그룹 이름을 바로잡거나 미분류 관측값을 어떻게 처리할지 먼저 정하세요. 문자열 `None`은 결측이 아니라 실제 그룹 이름입니다.

새 스펙에는 선택한 열만 원래 행 순서로 저장합니다. 쓰지 않은 메모나 식별자는 표에서 복사하지 않습니다. 이미 저장된 그림을 편집할 때는 다른 열을 제거하지 않습니다.

제목과 팔레트를 함께 바꾸려면 다음 내용을 `edits.json`으로 저장합니다.

```json
[{"type":"SetTitle","text":"Latency by method","panel":0},
 {"type":"SetPalette","profile":"mono-lightstep"}]
```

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

자동화할 때는 `ok`가 참이어도 `issues`를 읽으세요. 경고와 미측정은 오류가 아닙니다. `--strict-fields`에서 모르는 모델 필드를 만나면 종료 코드 1, 진단 코드 `unknown-field`와 입력 경로가 나옵니다. `mp.load_spec(path, strict_fields=True)`로 같은 검사를 선택할 수 있습니다. 파일 검사와 보고서 조회는 읽기 전용이며, 수정은 별도의 `apply` 작업입니다.

대시보드나 Rust 편집기에서는 현재 그림을 열고 **Run preflight**를 누릅니다. 선택 입력란에는 서버 경로가 아닌 BibTeX **본문**을 붙여 넣으세요. 같은 범례 이름이 다른 출처일 수 있으므로 진단이 알려 주는 패널·레이어·그룹 키·표시된 범례 위치를 사용합니다. 해당 출처만 고쳐 저장하고 다시 연 뒤, 직접 재검사하세요. [출판 가이드](PUBLICATION.ko.md#figure-lint--출판-preflight)에 예가 있습니다.

### 터미널에서 저장된 그림 보기

```sh
mudplot view figure.mplot.json                 # 그림을 표시하고 프롬프트로 복귀
mudplot view figure.mplot.json --mode braille  # 이미지 지원 터미널에서도 문자로 표시
mudplot view figure.mplot.json --mode text     # 같은 문자를 색 없이 표시
```

`view`는 `render`와 같은 렌더러를 씁니다. `render` 설치 옵션은 필요하지만 새 창을 열거나 원본을 바꾸거나 이미지 파일을 쓰지 않습니다. Kitty와 Ghostty에 직접 연결하면 기본으로 원본 이미지를 표시합니다. 그 밖의 터미널에서는 한 글자에 점 8개를 담는 유니코드 점자를 쓰고, 점자를 표현할 수 없는 인코딩에서는 기본 영문 문자(ASCII)를 씁니다. 그림·패널 제목, 단위를 포함한 축 이름, 표시된 범례 항목은 별도 텍스트로도 읽을 수 있습니다.

단순 선 그래프는 원래 계열 색을 **글자색**으로 씁니다. 실제 관측점 몇 곳에 `○`·`□` 같은 마커를 붙여 색 없이도 선을 따라갈 수 있습니다. 범례에는 같은 마커를 쓰되 원본에서 숨긴 항목은 표시하지 않습니다. 오른쪽 끝에서 어느 선인지 명확하고 이름이 짧으면 선 옆에도 표시합니다. 이 표식은 미리보기 전용입니다. 여러 패널이나 채워진 영역이 있는 복잡한 그림은 데이터를 추측하지 않고 렌더링된 그림 전체를 점으로 옮깁니다.

글자색은 24비트 색상을 지원하는 터미널에서 표시합니다. `--mode text`, 파일·파이프로 보낸 출력, `NO_COLOR=1`에서는 색 제어 문자를 쓰지 않으며 문자 모드는 배경을 칠하지 않습니다. 원래 계열 색과 터미널 배경이 비슷하면 `--mode text`를 쓰세요. 자동 모드는 tmux 같은 세션 분할기 안에서 이미지 전송을 시도하지 않습니다. 직접 연결한 호환 터미널을 인식하지 못하면 `--mode kitty`로 원본 이미지를 요청할 수 있습니다. 가까운 선은 한 글자에 합쳐질 수 있으므로 출판용 가독성은 내보낸 그림의 실제 크기로 확인하세요. 에이전트는 `mudplot capabilities --section cli --name view_modes`로 지원 여부를 확인할 수 있습니다. 이미 배포된 v2.2.0에는 `view`가 없습니다.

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
