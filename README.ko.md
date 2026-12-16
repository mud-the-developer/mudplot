# mudplot

[English](README.md) · [가이드](docs/GUIDE.ko.md) · [문서 사이트](https://mud-the-developer.github.io/mudplot/ko/)

mudplot은 Matplotlib 기반 논문용 Python 플로팅 라이브러리입니다. 출판용 출력과 함께 편집 가능한 FigureSpec **0.1**을 저장하고, 명시된 색각·흑백 조건에서 팔레트를 점검할 수 있습니다.

**v4.0.0**은 개발 중입니다. 이 소스에서 [다섯 가지 논문 스타일](docs/PUBLICATION.ko.md#논문용-스타일)을 비교할 수 있습니다.
배포 후 패키지 경로는 `releases/download/v4.0.0/mudplot-4.0.0-py3-none-any.whl`입니다.
현재 공개된 버전은 아래에서 설치하세요.

## 설치

**Python 3.11 이상**에서 [GitHub 릴리스](https://github.com/mud-the-developer/mudplot/releases/tag/v3.0.0)의 **v3.0.0** 패키지를 설치하세요.

```sh
python -m pip install 'mudplot[render] @ https://github.com/mud-the-developer/mudplot/releases/download/v3.0.0/mudplot-3.0.0-py3-none-any.whl'
```

mudplot은 PyPI가 아닌 GitHub에서 배포합니다. 표에서 그림을 만드는 방법은 [명령줄 가이드](docs/AUTOMATION.ko.md), 저장한 그림의 인용과 가독성을 점검하는 방법은 [출판 전 검사](docs/PUBLICATION.ko.md#figure-lint--출판-preflight)에 있습니다.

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

`mudplot view docs/images/plots/line.mplot.json`으로 저장한 그림을 읽기 전용으로 볼 수 있습니다. Linux나 macOS에서는 `mudplot view --browse docs/images/plots/line.mplot.json docs/images/terminal-scatter.mplot.json`으로 [선 그래프와 그룹별 산점도를 키보드로 넘겨 보세요](docs/AUTOMATION.ko.md#터미널에서-저장된-그림-보기).

투고할 때는 [그림 묶음을 만들어 검증](docs/AUTOMATION.ko.md#공저자에게-그림-묶음-전달하기)할 수 있습니다. 유효한 `0.1` 그림은 변환할 필요가 없습니다. v3은 [모르는 필드를 버리지 않고 위치를 알려줍니다](docs/COMPATIBILITY.ko.md).

[설치 가이드](docs/INSTALL.ko.md), [실행 가능한 워크플로](examples/README.ko.md), [플롯 갤러리](docs/PLOT_GALLERY.md), [API 레퍼런스(영어)](docs/REFERENCE.md)에서 계속 살펴보세요. 문서 사이트가 배포되기 전에도 GitHub에서 원본 가이드를 볼 수 있습니다.

[기여](CONTRIBUTING.ko.md) · [보안](SECURITY.ko.md) · [MIT 라이선스](LICENSE)
