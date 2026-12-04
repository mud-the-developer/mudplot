# mudplot

[English](README.md) · [가이드](docs/GUIDE.ko.md) · [문서 사이트](https://mud-the-developer.github.io/mudplot/ko/)

mudplot은 Matplotlib 기반 논문용 Python 플로팅 라이브러리입니다. 출판용 출력과 함께 편집 가능한 FigureSpec **0.1**을 저장하고, 명시된 색각·흑백 조건에서 팔레트를 점검할 수 있습니다.

## 설치

**Python 3.11 이상**에서 **v2.2.0**과 Matplotlib 렌더러를 설치합니다.

```sh
python -m pip install 'mudplot[render] @ https://github.com/mud-the-developer/mudplot/releases/download/v2.2.0/mudplot-2.2.0-py3-none-any.whl'
```

mudplot은 PyPI가 아닌 [GitHub Releases](https://github.com/mud-the-developer/mudplot/releases/tag/v2.2.0)에서 배포합니다. 같은 버전의 소스에서 설치할 때는 `python -m pip install '.[render]'`를 사용하세요. 표에서 그림을 만드는 방법은 [CLI 가이드](docs/AUTOMATION.ko.md), 저장한 그림의 인용과 가독성을 점검하는 방법은 [출판 전 검사](docs/PUBLICATION.ko.md#figure-lint--출판-preflight)에 있습니다.

## 빠른 시작

```python
import matplotlib.pyplot as plt
import mudplot as mp

data = {"voltage": [1, 2, 3], "current": [2, 4, 3], "order": ["synthetic"] * 3}
fig = (
    mp.plot(data)
    .line(x="voltage", y="current", group="order")
    .labels(x="Voltage (mV)", y="Current (μA)")
    .theme("paper").journal("nature")
    .save("fig.pdf")
)
plt.close(fig)
```

이 소스에서는 `mudplot view docs/images/plots/line.mplot.json`으로 [갤러리 그림을 터미널에서 바로 볼 수 있습니다](docs/AUTOMATION.ko.md#터미널에서-저장된-그림-보기). 배포본 v2.2.0에는 없는 명령입니다.

[설치 가이드](docs/INSTALL.ko.md), [실행 가능한 워크플로](examples/README.ko.md), [플롯 갤러리](docs/PLOT_GALLERY.md), [API 레퍼런스(영어)](docs/REFERENCE.md)에서 계속 살펴보세요. 문서 사이트가 배포되기 전에도 GitHub에서 원본 가이드를 볼 수 있습니다.

[기여](CONTRIBUTING.ko.md) · [보안](SECURITY.ko.md) · [MIT 라이선스](LICENSE)
