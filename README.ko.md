# mudplot

[English](README.md) · [가이드](docs/GUIDE.ko.md) · [문서 사이트](https://mud-the-developer.github.io/mudplot/ko/)

Matplotlib 기반의 Python 라이브러리로 논문 그림을 만듭니다.
데이터와 모양을 `.mplot.json`에 함께 저장하고 실제 인쇄 크기로 내보낼 수 있습니다.

## 설치

**v4.1.0** · Python 3.11 이상 · [GitHub 릴리스](https://github.com/mud-the-developer/mudplot/releases)

```sh
python -m pip install 'mudplot[render] @ https://github.com/mud-the-developer/mudplot/releases/download/v4.1.0/mudplot-4.1.0-py3-none-any.whl'
```

## 논문 그림 만들기

```python
import matplotlib.pyplot as plt
import mudplot as mp

data = {
    "channel": ["Walking", "Driving", "Train"] * 2,
    "method": ["Proposed"] * 3 + ["Classic"] * 3,
    "rate": [92, 78, 61, 71, 48, 30],
}
plot = (mp.plot(data).bar("channel", "rate", group="method", value_labels=".0f")
        .labels(y="Throughput (Mbit/s)").size(3.5, 2.5).style("technical")
        .highlight("Proposed").layout_policy("balanced"))
mp.save_spec(plot.spec, "fig.mplot.json")
plt.close(plot.save("fig.pdf"))
```

저장한 그림은 언제든 인쇄 크기로 점검하고 다시 내보낼 수 있습니다.

```sh
mudplot lint fig.mplot.json --visual
mudplot render fig.mplot.json fig.svg
```

![범례 하나를 함께 쓰고 패널마다 아래에 설명이 붙은 세 채널의 오류율 곡선](docs/images/paper-figures/error-panels.png)

막대 위 숫자, 곡선 옆 이름, 패널 기호, 모든 패널에 하나인 범례는 고정된 좌표가
아니라 [데이터를 따라 움직입니다](docs/PAPER_FIGURES.ko.md).
[다섯 가지 논문 스타일](docs/PUBLICATION.ko.md#논문용-스타일)로 틀을 고르고,
`balanced`로 선과 표식을 인쇄 크기에 맞추세요.

[설치](docs/INSTALL.ko.md) · [논문 그림](docs/PAPER_FIGURES.ko.md) · [표 입력과 터미널 미리보기](docs/AUTOMATION.ko.md) · [갤러리](docs/PLOT_GALLERY.md) · [Python 레퍼런스](docs/REFERENCE.md) · [그림 묶음 전달](docs/AUTOMATION.ko.md#공저자에게-그림-묶음-전달하기)

[기여](CONTRIBUTING.ko.md) · [보안](SECURITY.ko.md) · [MIT 라이선스](LICENSE)
