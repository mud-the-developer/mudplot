# 글자를 손으로 놓지 않는 논문 그림

[English](PAPER_FIGURES.md) · [실행 코드](../examples/paper_figure.py) · [논문 그림 준비](PUBLICATION.ko.md)

v4.1부터 그림 속 숫자와 이름, 패널 기호는 고정된 좌표에 적는 글자가 아니라
설정입니다. 데이터나 그림 크기가 바뀌면 위치도 함께 바뀝니다. 아래 그림 네
장은 가상 수치로 [스크립트 하나](../examples/paper_figure.py)에서 만들었습니다.
소스 폴더에서 `python -m examples.paper_figure OUT`을 실행하면 다시 그릴 수
있습니다.

## 막대 위의 숫자와 오차 막대

![세 채널에서 비교한 세 방법의 처리량, 오차 막대와 숫자](images/paper-figures/throughput.png)

[편집용 그림](images/paper-figures/throughput.mplot.json)

```python
plot = mp.plot(data).bar(
    "channel", "rate", group="method", y_lower="low", y_upper="high", value_labels=".0f"
)
```

`value_labels`에는 숫자 형식을 적습니다. `".1f"`, `"+.2f"`, `",.0f"`, `".1%"`를
쓸 수 있고 `".1f%"`나 `".0f ms"`처럼 짧은 단위를 붙여도 됩니다. `bar`, `barh`,
`errorbar`, `interval`, `line`, `scatter`에서 작동합니다.

- 숫자는 막대와 오차 막대 바깥에 놓입니다. 누적 막대에서는 각 조각의 가운데에
  놓이며, `geometry={"bottom": ...}`으로 직접 쌓은 막대도 같습니다.
- 축은 숫자가 들어갈 만큼만 늘어납니다. 축 범위를 직접 정했으면 숫자가 막대
  안으로 들어갑니다.
- 숫자끼리 부딪히면 세로로 세웁니다. 자리가 없는 숫자는 빼고 몇 개인지
  경고합니다.

## 추정값과 오차 범위

![위에서 아래로 늘어놓은 네 가지 변화와 범위, 0을 나타내는 선](images/paper-figures/effects.png)

[편집용 그림](images/paper-figures/effects.mplot.json)

```python
plot = mp.plot(data).interval("part", "change", lower="low", upper="high", orient="h")
plot.vline(0).labels(x="Change in throughput without it (%)")
```

`interval`은 직접 준 추정값과 범위를 그릴 뿐 아무것도 계산하지 않습니다.
`lower`와 `upper`에는 실제 값을, `yerr`에는 거리를 넣으세요. `x`는 범주, `y`는
값입니다. `orient="h"`에서도 마찬가지이며, 표의 첫 행이 맨 위에 옵니다.
`order=[...]`로 순서를 바꿀 수 있습니다.

`group`을 주면 한 범주의 추정값들이 나란히 섭니다. 간격은 `dodge`로 정하고,
`connect=True`는 같은 그룹의 추정값을 잇습니다. 같은 그룹의 `bar`가 있으면 각
범위가 자기 막대 위에 섭니다.

## 곡선 옆의 이름

![오른쪽 끝에 이름이 적힌 오류율 곡선 세 개와 이름이 붙은 목표선](images/paper-figures/error-curve.png)

[편집용 그림](images/paper-figures/error-curve.mplot.json)

```python
plot.line("snr", "bler", group="method").legend(location="direct")
plot.hline(0.1, label="10% target", label_at="left")
```

`location="direct"`를 쓰면 이름이 범례 대신 자기 곡선 옆 빈자리에 놓입니다.
그림 안에 자리가 없으면 테두리 오른쪽에 곡선 끝과 같은 높이로 적습니다.
곡선들이 한곳에서 끝나면 데이터를 가리지 않는 자리에 일반 범례를 그리고
경고합니다. `line`, `lineplot`과 점을 이은 `errorbar`(`line_style="-"`),
`interval`(`connect=True`)에서 작동합니다. 이름에 붙은 PGF 인용과 SVG 링크는
그대로 남습니다.

`label_at`은 기준선의 이름을 선 위에 적습니다. `hline`에는 `"left"`, `"center"`,
`"right"`를, `vline`에는 `"bottom"`, `"center"`, `"top"`을 쓰세요. 지정하지
않으면 전처럼 범례에 들어갑니다.

## 여러 패널

![위쪽 범례 하나와 (a)부터 (c)까지의 설명이 아래에 붙은 세 채널의 오류율 곡선](images/paper-figures/error-panels.png)

[편집용 그림](images/paper-figures/error-panels.mplot.json)

```python
plot.line("snr", "bler", group="method").facet(col="channel")
plot.shared_legend("outside top").panel_tags("(a)", position="below")
```

- `shared_legend`는 그림의 위나 아래, 오른쪽에 범례 하나를 그립니다.
  어디서나 모양이 같은 이름은 한 번만 나옵니다.
- `panel_tags`는 `a)`, `(a)`, `a`, `(A)`, `A` 가운데 하나로 패널 기호를 적습니다.
  `position="below"`는 기호와 패널 제목을 축 이름 아래에 소제목처럼 놓고,
  `"xlabel"`은 축 이름 앞에, `"above"`는 왼쪽 위에 놓습니다.

## 방법마다 한 가지 모양

```python
LOOKS = {
    "Proposed": {"color": "#1975FB", "marker": "o", "line_style": "-"},
    "Neural": {"color": "#A65300", "marker": "s", "line_style": "--"},
}
plot.series_styles(LOOKS)      # 모든 그림에 같은 사전을 씁니다
plot.highlight("Proposed")     # 또는 한 방법만 색으로, 나머지는 회색으로
```

키는 독자가 보는 이름입니다. `group` 열의 값이나, 그룹이 없는 레이어의
`label`을 적으세요. 모양은 모든 패널에서 같고, 일부 방법이 빠진 패널에서도
바뀌지 않습니다. 막대 무늬는 `hatch`로 정합니다. 레이어에 직접 정한 값이 더
우선합니다. 오차 막대와 띠는 자기 곡선의 색을 따르므로 이름을 따로 붙이지
않아도 됩니다.

## 크기 조절 방식을 그림에 저장하기

```python
plot.layout_policy("balanced")
```

이제 `render`, `save`, `lint`, 그림 묶음과 두 편집기가 따로 말하지 않아도 이
[크기 조절 방식](PUBLICATION.ko.md#balanced)을 씁니다.
`layout_policy=`나 `--layout-policy`를 직접 지정하면 그것이 우선하고, `off`는
저장된 모양 그대로 그립니다.

## 설정 하나만 바꾸기

```python
plot.edit_layer(0, marker="s")              # 나머지는 그대로 둡니다
plot.edit_legend(location="lower left")
```

JSON 작업 목록에서는 `UpdateLayer`와 `UpdateLegend`를 쓰세요.

```json
[{"type": "UpdateLayer", "layer_index": 0, "params": {"marker": "s"}},
 {"type": "UpdateLegend", "params": {"location": "lower left"}}]
```

두 편집기에는 범례, 공용 범례, 방법별 모양, 숫자, 오차 열, 패널 기호, 크기 조절
방식을 고치는 입력칸이 있습니다.

## 표에서 명령 한 번으로 만들기

```sh
mudplot create runs.csv --kind bar --x channel --y rate --group method \
  --lower low --upper high --value-labels .0f --highlight Proposed \
  --size 3.5 2.3 --legend "outside top" --ylabel "Throughput (Mbit/s)" \
  -o throughput.mplot.json
mudplot create errors.csv --kind line --x snr --y bler --group method \
  --facet channel --xlabel "SNR (dB)" --ylabel "Block error rate" \
  -o errors.mplot.json
```

[`create`의 모든 옵션](AUTOMATION.ko.md#create-옵션)을 참고하세요.

## v4.1이 있어야 열리는 그림

이 문서의 설정을 쓴 그림은 그 설정을 파일에 저장합니다. mudplot 4.0은 그런
파일을 열지 않고 모르는 필드의 이름을 알려 줍니다. 쓰지 않은 그림은 4.0에서도
열립니다. [호환성](COMPATIBILITY.ko.md#41-새-설정과-다시-그리는-그림)을
참고하세요.
