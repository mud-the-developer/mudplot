# mudplot

[English](README.md) · [가이드](docs/GUIDE.ko.md) · [문서 사이트](https://mud-the-developer.github.io/mudplot/ko/)

Matplotlib 기반의 Python 라이브러리로 논문 그림을 만듭니다.
데이터와 모양을 `.mplot.json`에 함께 저장하고 실제 인쇄 크기로 내보낼 수 있습니다.

## 설치

**v4.0.0** · Python 3.11 이상 · [GitHub 릴리스](https://github.com/mud-the-developer/mudplot/releases)

```sh
python -m pip install 'mudplot[render] @ https://github.com/mud-the-developer/mudplot/releases/download/v4.0.0/mudplot-4.0.0-py3-none-any.whl'
```

## 논문 그림 만들기

```python
import matplotlib.pyplot as plt
import mudplot as mp

data = {"load": [10, 30, 50, 70, 90], "delay": [4, 6, 11, 16, 24]}
plot = (mp.plot(data).line("load", "delay", marker="o")
        .labels(x="Load (%)", y="Delay (ms)").size(3.5, 2.5).style("technical"))
mp.save_spec(plot.spec, "fig.mplot.json")
plt.close(plot.save("fig.pdf", layout_policy="balanced"))
```

[다섯 가지 논문 스타일](docs/PUBLICATION.ko.md#논문용-스타일)을 비교해 보세요.
`balanced`는 편집본을 바꾸지 않고 지면에 맞춰 선과 마커를 조절합니다.
다시 출력할 때도 같은 옵션을 지정하세요.

```sh
mudplot lint fig.mplot.json --visual --layout-policy balanced
mudplot render fig.mplot.json fig.svg --layout-policy balanced
```

[설치](docs/INSTALL.ko.md) · [표 입력과 터미널 미리보기](docs/AUTOMATION.ko.md) · [갤러리](docs/PLOT_GALLERY.md) · [Python 레퍼런스](docs/REFERENCE.md) · [그림 묶음 전달](docs/AUTOMATION.ko.md#공저자에게-그림-묶음-전달하기)

[기여](CONTRIBUTING.ko.md) · [보안](SECURITY.ko.md) · [MIT 라이선스](LICENSE)
