# 출판용 그림

실제 출판 크기에 맞춰 그림과 인용을 설정하고 결과물을 점검합니다. 기본값을 바꾸지 않는 구성 옵션은 [과학 그림 구성과 QA](SCIENTIFIC_QUALITY.md)를 참고하세요.

## 논문용 스타일

v4에서 왼쪽과 아래쪽에만 축을 두려면 `.style("classic")`, 사각 테두리를
두려면 `.style("technical")`을 선택하세요. 학술지 규정이 아니라 선택할 수
있는 표현 방식입니다. 두 편집기 모두 **Paper style → Apply style**로 적용하고
**Undo** 한 번으로 원래 그림을 복원합니다. 선택하지 않아도 됩니다.

```python
import mudplot as mp

p = (mp.plot({"load": [10, 30, 50], "delay": [4, 6, 11]})
     .line("load", "delay", marker="o").labels(x="Load (%)", y="Delay (ms)")
     .tex_size("ieee", columns=1).style("classic").palette(profile="contrast"))
```

서체와 축·격자·눈금 모양만 바뀝니다. 글자 크기, 눈금 위치, 단위, 지면 크기,
색, 표식과 기존 문구는 유지됩니다. `.tex_size()`를 먼저 호출하면 지면과 글자
크기를 맞춘 뒤 스타일의 서체를 쓸 수 있습니다. 나중에 호출하면 서체까지 원고에
맞춥니다. `.journal()`이 활성화되어 있으면 출력할 때 학술지의 글꼴과 축 두께가
우선합니다. 일반 텍스트는 다시 그리거나 내보낼 때도 해당 그림에 선택한 학술지
글꼴을 사용합니다. 다른 글꼴을 쓰려면 `.journal(None)`으로 학술지 설정을 해제한 뒤
글꼴을 지정하세요. `.theme("minimal")`은 팔레트까지 초기화하지만 `.style("minimal")`은
그렇지 않습니다. 레이어의 `style=`은 데이터 열에 따라 표식을 구별하는 별도
기능입니다. 파일에는 스타일 이름 대신 기존 0.1 형식의 설정값이 저장됩니다.

**선 굵기는 스타일과 따로 고릅니다.** 여백이 넓을 때는 `.style("technical").stroke("bold")`,
일반적인 그림은 `regular`, 선이 빽빽한 그림은 `fine`부터 비교하세요. 명령줄에서는
`create --stroke bold`, 두 편집기에서는 **Stroke weight**, 편집 명령에서는
`{"type":"SetStroke","name":"bold"}`를 씁니다. 굵은 끝선이 짧은 오차 구간을 가리지
않는지 실제 크기로 확인하세요. [굵기표](REFERENCE.md#stroke-weights)는 데이터 선
(줄기 등 기본 선 굵기를 따르는 요소 포함), 오차막대와 끝선, 막대와 범례의 테두리,
축, 눈금, 빗금, 격자의 굵기를 포인트 단위로 보여 줍니다. 숨겨진 요소는 켜지지 않습니다.
레이어에 직접 지정한 굵기(0 포함)와 데이터에 따라 정한 굵기가 우선합니다.
`.style()`과 `.stroke()` 모두 선택한 축 굵기를 적용하므로 축을 직접 수정할 때는
그 뒤에 하세요. 학술지 설정이 있으면 해당 축 굵기가 우선합니다. 실행 취소로 되돌리거나
`.theme()`으로 테마 전체를 초기화할 수 있습니다. 선택하지 않으면 `regular`가 아닌
기존 굵기를 유지합니다. 선택한 파일에만 `theme.stroke`가 저장되며, 이 필드를 모르는
구버전에서 엄격하게 읽으면 거부됩니다.

### Balanced

`plot.save("plot.pdf", layout_policy="balanced")` 또는
`mudplot render plot.mplot.json plot.pdf --layout-policy balanced`를 사용하세요.
축 이름과 범례를 놓은 뒤 실제로 남은 공간을 인쇄 크기 기준으로 잽니다. 여유가
있으면 선과 표식을 키우고, 점이 가깝거나 막대 간격과 오차 구간이 좁으면 크기를
제한합니다. 지면 크기, 측정값, 색상은 바꾸지 않으며 표식 없는 선에 점을 추가하지 않습니다.

일반적인 2차원 선·산점도·가로 및 세로 막대·오차막대·기준선에 사용하세요.
특수 도형이나 별도의 속성 매핑, 중첩 배치가 있으면 기존 출력을 유지합니다.
자동으로 맞출 크기는 비워 두세요. 직접 지정한 레이어 크기와 굵기 프리셋은
우선합니다. 공간이 충분하면 기본 축·눈금·글자를 키울 수 있습니다.
데이터를 가리는 범례는 축 위로 옮깁니다.

이 옵션은 한 번의 출력에만 적용되고 파일은 바꾸지 않습니다. 그림과 함께
저장하려면 `plot.layout_policy("balanced")`, `create --layout-policy balanced`나
두 편집기의 **Sizing policy**를 쓰세요. 그 뒤로는 출력, 검사, 그림 묶음,
미리보기가 모두 이 방식을 따르며 다른 방식이나 `off`를 지정하면 그것이
우선합니다. 크기 조절 방식을 저장한 파일은 v4.1부터 열립니다.

`mudplot lint plot.mplot.json --layout-policy balanced --json`의
`measurements.repairs`에서 조절 목표나 기존 출력을 유지한 이유를 확인하세요.
최소 크기로 줄여도 매우 가까운 두 점은 겹칠 수 있습니다. 최종 크기에서 확인하고
그럴 때는 점을 옮기지 말고 그림 높이를 늘리거나 비교를 나누세요.

### 스타일 갤러리

통신 논문의 곡선 비교는 `technical`과 `contrast` 팔레트로 시작해 보세요.
열린 축에는 `classic`, 멀리 떨어진 높이 비교에는 `modern`, 작은 패널을
여러 개 나열할 때는 `minimal`, 매거진에는 `editorial`을 권합니다.
학술지 규정이 아니라 비교 목적에 따른 출발점입니다.

**내 그림으로 비교하기.** 설치 패키지에는 예제가 없습니다.
[v4.1.0 소스](https://github.com/mud-the-developer/mudplot/tree/v4.1.0)의 최상위 폴더에서
`python examples/paper_styles.py previews --spec figure.mplot.json`을 실행하세요.
`previews`는 새 폴더여야 합니다. [예제](../examples/paper_styles.py)는 축의 척도·범위,
데이터와 지면 크기를 유지하고, 자동 조절 없이 다섯 가지 편집본과 미리보기를 만듭니다.
편집본만으로는 이전 출력 옵션을 알 수 없습니다. 같은 결과가 필요하면 공저자에게
출력 명령을 받으세요.

**갤러리 재현하기.** 새 출력 폴더를 지정하고 `--spec`을 생략하면 아래 7 × 4인치
예제를 재현합니다. 소스에 포함된 `technical` 예제만 다시 출력하려면:

```sh
mudplot render docs/images/paper-styles/technical.mplot.json technical.png --layout-policy balanced
```

최종 크기에서 가까운 점과 구간 양 끝이 보이는지 확인하세요.
점이 붙으면 좌표가 아니라 마커 크기나 그림 높이를 조정하세요.

다섯 그림 모두 같은 합성 자료를 사용했습니다. 왼쪽은 두 경로
A와 B의 지연시간입니다. 오른쪽은 **별도로 정한** 시계 오차와 상·하한입니다.
두 경로의 차이나 통계적 신뢰구간이 아닙니다. 수평 파선은 0을 나타냅니다.
이 설명은 그림 밖 캡션에 둡니다.

**Classic** · 세리프 서체와 가는 왼쪽·아래쪽 축. [편집본](images/paper-styles/classic.mplot.json)

![Classic: 부하별 지연시간과 시계 오차 범위](images/paper-styles/classic.png)

**Technical** · 사각 테두리와 안쪽 눈금. [편집본](images/paper-styles/technical.mplot.json)

![Technical: 네 방향으로 눈금을 읽을 수 있는 사각 축](images/paper-styles/technical.png)

**Modern** · 산세리프 서체와 옅은 가로 보조선. [편집본](images/paper-styles/modern.mplot.json)

![Modern: 떨어진 점의 높이를 대조할 수 있는 가로선](images/paper-styles/modern.png)

**Minimal** · 아래쪽 축과 숫자만 남기고 눈금선을 생략합니다. [편집본](images/paper-styles/minimal.mplot.json)

![Minimal: 아래쪽 축만 있는 두 패널](images/paper-styles/minimal.png)

**Editorial** · 위아래 테두리와 가로 보조선. [편집본](images/paper-styles/editorial.mplot.json)

![Editorial: 위아래 평행선과 세리프 서체](images/paper-styles/editorial.png)

## TeX WYSIWYG 미리보기

```python
# 논문 컬럼폭·폰트에 맞춘 실제 크기 미리보기 (모의 본문 컬럼 + 캐션)
fig = (mp.plot(data).line("voltage", "current", group="order")
         .labels(x="Voltage (mV)", y="Current")
         .preview(tex="ieee", caption="Figure 1. ..."))
```

## 실제 figure를 1단/2단 컬럼 폭에 맞추기

`.tex_size(...)`는 `.preview()`와 같은 컬럼폭·폰트 크기 계산을, 미리보기가
아니라 실제로 `.render()`/`.save()`하는 figure에 적용합니다. 긴 제목이나
바깥쪽 범례도 이 크기에서 겹치거나 잘리지 않도록 자동으로 배치됩니다
(아래 "레이아웃" 참고).

```python
p.tex_size("ieee", columns=1)    # 한 컬럼 폭
p.tex_size("nature", columns=2)  # 전체 텍스트 폭 (2단 논문의 figure*)
```

## 레이아웃: 지정한 크기 그대로, 텍스트가 잘리거나 겹치지 않게

`render()`/`save()`는 내용에 맞춰 figure를 자르거나 다시 늘리지 않습니다 —
`.size()`나 `.tex_size()`로 지정한 물리적 크기가 그대로 유지되며, 이는 TeX
배치에서 중요합니다. 대신 figure를 반환하기 전에 다음을 수행합니다.

- 그림을 벗어나거나 다른 글자와 부딪히는 제목과 축 이름의 줄을 바꿉니다.
  실제 렌더러로 측정하며, 수식과 괄호 안의 말은 되도록 나누지 않습니다.
- 서로 부딪히는 범주 이름은 줄을 바꾸고, 그래도 모자라면 30도, 45도, 90도로
  돌립니다. 직접 정한 눈금과 각도는 그대로 둡니다.
- 날짜 축에서 글자가 맞닿으면 날짜 수를 줄입니다.
- `"outside ..."` 범례는 축 이름에서 몇 포인트 떨어진 곳에 들어갈 수 있는 만큼
  여러 열로 놓고, 그만큼 여백을 확보합니다.

명시적으로 지정한 `bbox_to_anchor=[x, y]`(아래 참고)는 그대로 신뢰하며
자동 조정하지 않습니다 — 플롯 위에 겹치는 배치를 의도했을 수도 있기
때문입니다. 이 과정은 모두 matplotlib 자체의 레이아웃 엔진과 텍스트 측정
렌더러를 사용하며(직접 만든 레이아웃 시스템 없음), 이미 잘 맞는
figure에는 아무 변화도 주지 않습니다 — 잘릴 우려가 없다면 폰트 크기는
지정한 그대로입니다. matplotlib의 constrained layout이 3D Axes를 잘
지원하지 않아 3D 패널은 당분간 `tight_layout()`으로 대체됩니다.

## 그림 안에 citation과 링크 넣기 (LaTeX 연동)

범례 항목이나 패널 제목에 BibTeX 키와 URL을 붙일 수 있습니다. 이미지에 번호를
굽지 않고 **논문이 컴파일 시점에 해석**하므로, 그림 안의 `[1]`이 References의
`[1]`과 정확히 같은 번호가 됩니다.

```python
(mp.plot(data)
    .line("x", "y", label="RANSAC",
          citation="fischler1981",             # BibTeX 키
          href="https://doi.org/10.1145/358669.358692")
    .labels(title="Robust fitting")
    .title_reference(citation="hartley2003")
    .tex_size("ieee", columns=1)
    .save("fig.pgf"))                          # .pgf -> LaTeX 네이티브 내보내기
```

```latex
\input{preamble.tex}   % 또는 mudplot.PREAMBLE 내용을 한 번 붙여넣기
\begin{figure}\centering
  \input{fig.pgf}
  \caption{Errors of two estimators.}
\end{figure}
```

내보낸 파일은 `\cite{...}`가 아니라 `\figcite{fischler1981}`를 남깁니다.
그림 인용을 무엇으로 처리할지 **문서가 결정**하게 하기 위해서입니다:

```latex
\providecommand{\figcite}[1]{\cite{#1}}   % mudplot.PREAMBLE; \citep, \autocite 등으로 교체 가능
```

같은 spec이라도 백엔드별로 처리가 다릅니다:

| 형식 | citation | href |
| --- | --- | --- |
| `.pgf` | `\figcite{key}` — 논문 bibliography가 번호 부여 | hyperref로 `\href{url}{...}` |
| `.svg` | 생략 (해석할 대상이 없음) | 텍스트가 클릭 가능한 링크 |
| `.png`/`.pdf` | 생략 | 생략 |

이 값들은 LaTeX 소스에 그대로 치환되므로 `validate()`가 중괄호·백슬래시를
거부합니다. 링크는 절대 `http`/`https`/`mailto` URI만 허용하며 active/file/
data/custom scheme, 상대 링크, control 문자, 공백은 SVG/PGF export 전에
거부합니다. `_`/`:`/`-`/`&`/`#`/`%` 같은 일반 URL 문자는 계속 허용합니다.

`group=`으로 묶인 레이어는 `references=`(`{group값: mp.Reference(...)}` 딕셔너리)로
시리즈별로 다른 논문을 인용할 수 있습니다. 딕셔너리에 없는 group 값은 인용/링크가
붙지 않습니다:

```python
(mp.plot(data).line("snr", "bler", group="method", references={
    "RANSAC": mp.Reference(citation="fischler1981", href="https://doi.org/..."),
    "J-Linkage": mp.Reference(citation="toldo2008"),
}))
```

citation key/URL을 직접 입력하는 대신 기존 `.bib` 파일에서 바로 가져올 수도
있습니다. `mp.ReferenceCatalog`는 실제 `.bib` 파일이 쓰는 흔한 BibTeX 문법을
읽는 최소한의(의존성 없는) 리더입니다 — 완전한 참고문헌 관리자는 아닙니다:

```python
refs = mp.ReferenceCatalog.from_bib("references.bib")
ref = refs["fischler1981"]   # -> ReferenceSpec(citation=..., href=...)
# href는 (네트워크 접근 없이) mp.resolve_reference_href로 해결됩니다:
# doi 필드(맨, "doi:" 접두사, 또는 전체 doi.org URL 모두 동일하게 정규화)
# -> https://doi.org/...; 없으면 arXiv id(eprint + archiveprefix/eprinttype
# == "arxiv", arXiv 자체 "export bibtex" 형태) -> https://arxiv.org/abs/...;
# 그런 url 필드; 다 없으면 None
p.line("x", "y", label="RANSAC", citation=ref.citation, href=ref.href)
```

PGF 레이아웃은 기본적으로 간결한 숫자 인용 스타일(`"[12]"`)을 기준으로
측정됩니다. 저자-연도 등 더 긴 스타일을 쓴다면
`.reference_style(measure_text="(Author, Year)")`를 지정해 범례 크기가
실제 컴파일 결과 폭에 더 가깝게 예측되도록 하세요.

## 범례·제목·주석을 정확한 위치에 놓기

```python
p.legend(bbox_to_anchor=[0.8, 0.5])    # figure 비율 [x, y], location을 덮어씀
p.legend(location="upper left")        # bbox_to_anchor=None으로 이름 위치 복원
p.title_position([0.1, 0.85])          # axes 비율 [x, y]; None이면 기본값 복원
p.set_layer_at(layer_index, [3, 0.5])  # text/annotate 레이어 위치 이동(데이터 좌표)
```

곡선 옆 이름, 모든 패널에 하나인 범례, 패널 기호는
[글자를 손으로 놓지 않는 논문 그림](PAPER_FIGURES.ko.md)을 보세요.
`p.edit_legend(...)`는 범례 설정을 하나씩 바꾸고 나머지는 그대로 둡니다.

인터랙티브 에디터의 드래그 가능한 핸들(마우스 또는 화살표 키, 미리보기 위에서
직접)도 이 기능을 사용합니다 ([대시보드 문서](../dashboard/README.ko.md) 참고).

## Figure lint / 출판 preflight

`validate()`는 그림 모델의 구조를 검사합니다. 출판 전 검사는 다른 질문을 다룹니다. 최종 인쇄 크기에서 표식을 올바른 범례 항목·인용과 짝지을 수 있나요? 저장한 그림을 다시 열고 논문과 같은 참고문헌을 지정하세요.

```python
spec = mp.load_spec("figure.mplot.json")
report = mp.lint_figure(spec, visual=True, bib="references.bib")
for issue in report:
    if issue.level != "ok":
        print(issue.code, issue.panel, issue.layer, issue.group, issue.legend_entry,
              issue.message)
```

네 진단을 구분하세요. `color-separation`은 적녹 색각 시뮬레이션을 포함한 색차, `grayscale-separation`은 흑백 명도 차, `background-contrast`는 표식과 배경의 대비(옅은 막대의 진한 테두리도 인정), `noncolor-cues`는 마커·선 모양·해칭 같은 색 이외의 단서를 검사합니다. 모양이 달라도 색이 같으면 색 검사를 통과한 것이 아닙니다. 이름이 있는 계열끼리만 비교하며, 곡선에 딸린 오차 막대나 띠는 다른 계열로 치지 않습니다.

기본 선·산점도·막대 계열은 그림의 표식과 범례에 표시된 표식을 대조합니다. 예를 들어 `+`와 `-|`는 똑같은 격자무늬를 그리므로 두 막대를 구별하는 단서가 아닙니다. 신뢰성 있게 대조할 수 없는 복합 표식은 빼고, 패널마다 `unmeasured` 하나로 몇 개를 뺐는지 알립니다.

일반 선·산점도에서 `marker-overlap`은 마커가 넓이의 절반 이상 서로 덮는 첫 계열 쌍과 그런 마커의 수를 패널별로 알립니다. 선끼리 교차하거나 같은 계열 위에 점을 덧그린 경우는 제외합니다. 측정값을 옮기지 말고 마커를 줄이거나 패널 높이를 늘려 보세요. 아주 큰 그림은 미측정으로 표시될 수 있습니다. `missing-glyph`는 일반 텍스트에 쓰인 글꼴이 지원하지 않는 문자를 코드로 최대 여섯 개까지 알립니다. 논문 스타일을 먼저 적용한 **뒤에** 해당 문자를 지원하는 설치된 글꼴을 선택하세요. 수식과 TeX 출력은 따로 확인하세요.

`interval-marker`는 원·사각·마름모 마커 뒤에서 끝나 버리는 오차 구간의 수를 알립니다. 마커를 줄이거나 끝선을 늘리거나 해당 구간을 확대해 보세요. 다른 모양의 마커, 폭이 0인 구간, 결측값은 원본 표와 대조하세요. 경고가 없다고 모든 값이 보인다는 뜻은 아닙니다.

v4.1에서 더한 진단은 독자가 놓치거나 잘못 읽을 만한 것을 알려 줍니다.

| 코드 | 뜻 |
| --- | --- |
| `invalid-spec` (오류) | 그릴 수 없는 그림이라 다른 검사를 하지 않았습니다 |
| `hidden-bars` (오류) | 일부 막대가 다른 막대에 완전히 가려집니다 |
| `bar-baseline` | 값 축이 0에서 시작하지 않아 막대 길이가 차이를 부풀립니다. 실제 비율과 그려진 비율을 함께 알려 줍니다 |
| `log-loss` | 0이나 음수가 로그 축에서 빠집니다 |
| `separate-bins` | 한 패널의 히스토그램들이 서로 다른 구간으로 셉니다 |
| `changing-series` | 같은 이름의 모양이 패널마다 다릅니다 |
| `text-on-data`, `faint-text` | 글자가 표식 위에 겹치거나 대비가 3:1보다 낮습니다 |
| `type3-font` | PDF에 Type 3 글꼴이 들어갑니다. 받지 않는 출판사가 있습니다 |
| `omitted-groups` | `hue_order`에 없어 패널에서 빠진 행이 있습니다 |
| `missing-colorbar` | `colorbar=True`가 설명할 숫자 열이 없습니다 |
| `repeated-names` | 범례가 축의 이름을 되풀이합니다 |

`visual=True`를 생략하면 명시한 스타일과 알려진 순환 규칙으로 판단할 수 있지만 렌더 결과를 본 것은 아닙니다. 시각 검사는 설정한 크기로 렌더한 뒤 지원하는 표식과 범례를 확인합니다. `measured: false`는 **미측정**이지 통과가 아닙니다. 인용 누락처럼 측정 대상이 아닌 진단은 `null`입니다. 경고만으로 `report.ok`가 거짓이 되지는 않지만 오류가 있으면 거짓입니다. 해당하는 경우 학술지 지면·DPI·글자·범례 검사도 계속 적용됩니다.

`Configured`는 결정된 설정값을, `Rendered`는 실제로 그린 그림을 측정한 결과입니다. `measured: true`만으로 출력까지 확인했다는 뜻은 아닙니다.

`panel`·`layer`는 0부터 세는 인덱스, `group`은 인덱스가 아닌 실제 그룹 키, `legend_entry`는 확인된 경우에만 표시하는 0부터 센 범례 위치입니다. 모든 진단에 네 값이 다 있는 것은 아닙니다. 표시 이름으로 찾거나 범례 위치를 레이어 인덱스로 해석하지 마세요. [두 패널 예제](../examples/preflight_sources.py)는 두 항목의 이름을 모두 “Model”로 둔 채 두 번째 출처만 수정합니다.

검토를 마치면 [공저자용 그림 묶음](AUTOMATION.ko.md#공저자에게-그림-묶음-전달하기)을 만드세요. 참고문헌을 지정하면 묶음을 만들 때도 인용 키를 대조하지만 그림의 시각 검사를 대신하지는 않습니다.

논문을 컴파일하기 전에 인용 키를 점검하려면 논문에서 사용하는 참고문헌을
지정하세요. `bib=`에는 UTF-8 `.bib` 파일 경로나 이미 읽어 둔 카탈로그를 넣습니다.

```python
report = p.lint(bib="references.bib")
report = mp.lint_figure(p.spec, bib=refs)  # 위의 ReferenceCatalog 재사용
```

```sh
mudplot lint figure.mplot.json --visual --bib references.bib --json
```

키는 대소문자를 구분합니다. `citation="smith2020, lee2021"`처럼 여러 키를 쓰면
각각 검사합니다. 키가 없거나(`bib-missing`) 같은 키가 여러 번
정의되면(`bib-duplicate`) 오류입니다. 보고서에는 해당 키를 쓴 패널 제목,
레이어, 그룹 위치가 각각 표시되며, 사용하지 않은 중복 키도 이름으로 표시됩니다.
`catalog[key]`와 `catalog.raw(key)`는 중복된 정의를 임의로 고르지 않고
`KeyError`를 냅니다. 다른 키는 그대로 조회할 수 있으며, 인용 없이 링크만
지정한 항목에는 대응하는 키가 필요하지 않습니다.

`--json`을 생략하면 텍스트 보고서가 출력됩니다. 어느 형식이든 린트 오류가
있으면 종료 코드는 1입니다. `bib=`나 `--bib`를 생략하면 참고문헌을 읽지 않고
인용·링크 문법만 검사합니다. `.bib` 경로는 그림 사양에 저장되지 않습니다.

두 로컬 편집기 모두 현재 그림에서 **Run preflight**를 누르세요. 인용을 검사하려면 서버의 파일 경로가 아닌 BibTeX 본문을 붙여 넣습니다. 검사 자체는 그림을 바꾸지 않습니다. 진단이 지목한 출처에서 표식이나 인용을 고치고 복사본을 저장한 뒤, 다시 열어 명시적으로 재검사하세요. 마지막으로 인쇄 크기에서 출력을 확인하세요. 임계값은 접근성 인증이 아니며, 최종 크기의 독자 판독 실험은 미실시입니다.

## Journal 프로필 (스타일 시트가 아닌 출판 제약 모음)

지원하는 각 저널은 하나의 `JournalProfile`로, **스타일**(폰트, 선 굵기, 관례적
그림 크기) + **TeX 기하학**(컬럼/텍스트 폭, 단 수) + **preflight 제약**(최소 글자
크기, 권장 래스터 DPI, 범례 수 상한, 흑백 정책)을 함께 보유합니다. 따라서
`.journal()`, `.tex_size()`, `.lint()`이 서로 따로 찾는 게 아니라 하나의 정의를
공유합니다:

```python
mp.AVAILABLE_JOURNALS          # ('nature', 'ieee', 'acm', 'revtex')
prof = mp.get_journal_profile("acm")
prof.columnwidth_pt            # 241.0
prof.min_font_pt               # 6.0
prof.recommended_dpi           # 300

# 저널 이름을 넣는 자리엔 프로필 객체도 그대로 들어감
p.journal(prof).tex_size(prof, columns=1).lint(journal=prof)
```

`mp.capabilities()["journal_profiles"]`에서 에이전트용 JSON으로 전부 노출됩니다.

## 팔레트 직접 사용

새 범주형 그림은 **Contrast 6**을 기본으로 씁니다. 색상과 명도를 함께 달리해 적록 색각 이상을 모의한 조건에서도 계열 간 차이를 키웠습니다. 특정 계열이 더 어두워서 두드러지는 것을 피하려면 동일 명도 팔레트를 선택하세요. 저장한 그림을 다시 열면 기존 색이 유지됩니다. 확장자나 프린터에 따라 팔레트가 자동으로 바뀌지 않습니다.

| 용도 | Python | 샘플 (PNG / 편집용 사양) |
| --- | --- | --- |
| 컬러 · Contrast 6 | 기본값 또는 `p.palette(profile="contrast")` | [PNG](images/categorical-palettes/contrast.png) / [사양](images/categorical-palettes/contrast.mplot.json) |
| 컬러 · 동일 명도, 파란색부터 | `p.palette(profile="equal-lightness-blue")` | [PNG](images/categorical-palettes/equal-lightness-blue.png) / [사양](images/categorical-palettes/equal-lightness-blue.mplot.json) |
| 컬러 · 기존 동일 명도, 빨간색부터 | `p.palette(profile="equal-lightness")` | [PNG](images/categorical-palettes/equal-lightness.png) / [사양](images/categorical-palettes/equal-lightness.mplot.json) |
| 흑백 · 무늬로 구분 | `p.palette(profile="mono-pattern")` | [PNG](images/categorical-palettes/mono-pattern.png) / [사양](images/categorical-palettes/mono-pattern.mplot.json) |
| 컬러 · Lightstep 6 + 마커·무늬 | `p.palette(profile="lightstep")` | [PNG](images/categorical-palettes/lightstep.png) / [사양](images/categorical-palettes/lightstep.mplot.json) |
| 흑백 · 회색 여섯 단계 + 같은 마커·무늬 | `p.palette(profile="mono-lightstep")` | [PNG](images/categorical-palettes/mono-lightstep.png) / [사양](images/categorical-palettes/mono-lightstep.mplot.json) |
| 흑백 · 같은 여섯 단계, 자동 무늬 없음 | `p.palette(profile="mono-tones")` | [PNG](images/categorical-palettes/mono-tones.png) / [사양](images/categorical-palettes/mono-tones.mplot.json) |

![회색 Lightstep 여섯 계열 A–F. 왼쪽 선은 마커 모양으로, 오른쪽 막대는 빗금과 점무늬로 구분한다.](images/categorical-palettes/mono-lightstep.png)

**색이 얼마나 다를까요?** 저장된 8비트 sRGB 여섯 색의 15쌍을 일반 시야와 Machado(2009) 적색·녹색 색각 이상 모의 조건에서 비교했습니다. 두 종류 모두 강도를 0.01부터 1.00까지 0.01씩 높였습니다. 가장 가까운 두 색의 지각적 색차(ΔE00, 클수록 차이가 큼)는 Contrast 6이 **20.68**, 파란색부터 시작하는 동일 명도가 **11.22**, 기존 빨간색부터 시작하는 동일 명도가 **9.84**였습니다. 기존 팔레트에서 일반 시야와 최대 강도만 비교하면 **10.02**입니다.

불투명한 Contrast 6의 최소 명도 차이는 **4.10 L\***, 흰 배경과의 최소 대비는 **3.18:1**입니다. 새 막대 샘플 두 개는 어두운 막대에서도 무늬가 보이도록 `edge_color="#FFFFFF", line_width=0.36`을 지정했습니다. 막대 안에 넣는 글자의 대비는 따로 확인하세요. 동일 명도 팔레트 두 가지는 흑백으로 바꾸면 모두 `#848484`가 되므로 인쇄할 때는 마커나 무늬를 유지하세요. `mono-pattern`은 이 회색 한 가지를 씁니다. 두 회색 Lightstep 모드는 원본의 휘도 순서를 유지하며 최소 명도 차이는 **4.83 L\***입니다. 측정값이 모든 독자나 프린터의 판독성을 보장하지는 않습니다.

```python
p = mp.plot(data).line("x", "y", group="method")
p.save("colour.svg")
p.palette(profile="mono-pattern").save("patterns.pdf", layout_policy="smart-print")
p.palette(profile="mono-lightstep").save("lightstep-print.pdf")
```

컬러·흑백 Lightstep 샘플에서 마커 순서는 원, 사각형, 위쪽 삼각형, 마름모, 아래쪽 삼각형, 채운 십자입니다. 막대는 민무늬, 빗금, 교차 빗금, 점, 반대 빗금, 고리 순입니다. 그룹 선·산점도·스웜 플롯은 계열별 마커를 쓰고, 그룹 막대(`bar`, `barh`, `barplot`, `countplot`)는 실제 막대와 범례에 같은 무늬를 씁니다. 범주형 `hue`도 이 구분을 지원합니다. 직접 지정한 마커, 독립적인 `style` 매핑, 막대별 무늬가 우선합니다. 2차원 선·산점도·막대를 별도 레이어로 추가해도 각 계열에 라벨이 있으면 구분하고, 단일 계열에는 무늬를 강제하지 않습니다. 주기가 반복되면 계열 이름을 그림에 직접 표시하세요.

여섯 마커를 크게 비교하려면 [선만 그린 그림](images/lightstep-6.png)이나 [편집용 사양](images/lightstep-6.mplot.json)을 여세요.

Lightstep이 아니어도 무늬 구분을 켜면 그룹 `bar`·`barh`에 설정한 무늬를 적용합니다. `geometry.styles`로 같은 계열 안에서 막대마다 무늬를 달리하면 범례는 처음 그린 막대의 모양을 보여줍니다. 예외인 막대는 직접 라벨로 표시하세요.

같은 회색 하나를 쓰는 `mono-pattern`에서는 의미 매핑 산점도에 `hue="method", style="method"`를, 스웜 플롯에 `semantics={"hue": "method", "style": "method"}`를 지정하세요. 원형 차트는 자동 빗금 대신 서로 다른 명도나 직접 라벨을 쓰세요. 연속형 컬러맵은 바뀌지 않습니다. `redundant_encoding: false`로 저장한 예전 회색 Lightstep 그림은 `mono-tones`로 열리며 파일을 다시 쓰지 않습니다.

두 편집기의 **Categorical palette**에서도 선택할 수 있습니다. 원본을 남기고 흑백 사본을 만들려면 `palette.json`에 `{"type":"SetPalette","profile":"mono-pattern"}`을 저장하고 `mudplot apply figure.mplot.json palette.json -o print.mplot.json`을 실행하세요. 기존 FigureSpec `0.1` 필드만 사용합니다. `profile="legacy"`는 예전 팔레트 생성기와 **기본 설정까지** 복원합니다. 직접 조정한 명도·채도 설정을 유지한 채 생성기로 돌아가려면 `.palette(colors=None)`을 쓰세요. `publication` 테마는 기존처럼 `soft`를 선택하므로 테마부터 적용하세요.

```python
pal = mp.color_palette(5, "qualitative")   # 명도 jitter·색상 대조
print(pal.hex, pal.min_delta_e())
print(pal.report())      # 최종 HEX 지표와 명시한 evaluation 조건을 포함
cmap = mp.color_palette(256, "sequential").to_cmap()

# 이름 붙은 검증된 팔레트(명시된 카테고리 수까지 적색맹·녹색맹·진짜 흑백에서
# 안전함을 측정함; mp.capabilities()["palette_presets"] 참고):
pal = mp.color_palette(6, "qualitative", preset="paper")   # 또는 "vivid" / "soft"
p = mp.plot(data).line("x", "y", group="g").palette(preset="paper")

# bar/box/violin 도 기본적으로 그룹마다 해칭 패턴을 함께 사용해(ThemeSpec.hatches),
# 유한한 패턴은 반복되므로 실제 인쇄 크기의 가독성을 따로 확인해야 합니다.
p2 = mp.plot(data).bar("category", "value", group="g")  # 색상 + 해칭
p3 = p2.encoding(redundant_encoding=False)               # 색상만
```

`Palette.report()`는양자화를포함한최종 **8-bit HEX sRGB**를측정합니다. `evaluation`에는
정상시각·선택CVD유형·Machado2009 fullseverity와기존ΔE00≥8/L*gap≥3기준이들어갑니다.
Float `srgb` metric과작은차이가날수있으며측정flag이지접근성/인쇄인증이아닙니다.
Preset사전검증범주수를넘으면새report를확인하세요. 결정적sampling의시작점은
`hue_start`이며별도randomseed옵션은없습니다.
