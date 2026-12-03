# 출판용 그림

실제 출판 크기에 맞춰 그림과 인용을 설정하고 결과물을 점검합니다. 기본값을 바꾸지 않는 구성 옵션은 [과학 그림 구성과 QA](SCIENTIFIC_QUALITY.md)를 참고하세요.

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

- figure 폭을 넘는 제목/suptitle을 자동 줄바꿈(matplotlib의 실제 렌더러로
  측정한 네이티브 텍스트 줄바꿈이며, 직접 계산한 추정치가 아님)
- 이름이 붙은 `"outside ..."` 범례 위치를 위한 캔버스 여백을 정확히
  확보해, 플롯 영역과 겹치거나 가장자리에서 잘리지 않게 함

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

인터랙티브 에디터의 드래그 가능한 핸들(마우스 또는 화살표 키, 미리보기 위에서
직접)도 이 기능을 사용합니다 ([대시보드 문서](../dashboard/README.ko.md) 참고).

## Figure lint / 출판 preflight

`validate()`는 그림 모델의 구조를 검사합니다. 출판 전 검사는 다른 질문을 다룹니다. 최종 인쇄 크기에서 표식을 올바른 범례 항목·인용과 짝지을 수 있나요? 저장한 그림을 다시 열고 논문과 같은 참고문헌을 지정하세요.

```python
spec = mp.load_spec("figure.mplot.json", strict_fields=True)
report = mp.lint_figure(spec, visual=True, bib="references.bib")
for issue in report:
    if issue.level != "ok":
        print(issue.code, issue.panel, issue.layer, issue.group, issue.legend_entry,
              issue.message)
```

네 진단을 구분하세요. `color-separation`은 적녹 색각 시뮬레이션을 포함한 색차, `grayscale-separation`은 흑백 명도 차, `background-contrast`는 표식과 배경의 대비, `noncolor-cues`는 마커·선 모양·해칭 같은 색 이외의 단서를 검사합니다. 모양이 달라도 색이 같으면 색 검사를 통과한 것이 아닙니다.

기본 선·산점도·막대 계열은 그림의 표식과 범례에 표시된 표식을 대조합니다. 예를 들어 `+`와 `-|`는 똑같은 격자무늬를 그리므로 두 막대를 구별하는 단서가 아닙니다. 복합 표식을 신뢰성 있게 대조할 수 없으면 미측정으로 보고합니다.

`visual=True`를 생략하면 명시한 스타일과 알려진 순환 규칙으로 판단할 수 있지만 렌더 결과를 본 것은 아닙니다. 시각 검사는 설정한 크기로 렌더한 뒤 지원하는 표식과 범례를 확인합니다. `measured: false`는 **미측정**이지 통과가 아닙니다. 인용 누락처럼 측정 대상이 아닌 진단은 `null`입니다. 경고만으로 `report.ok`가 거짓이 되지는 않지만 오류가 있으면 거짓입니다. 해당하는 경우 학술지 지면·DPI·글자·범례 검사도 계속 적용됩니다.

`Configured`는 결정된 설정값을, `Rendered`는 실제로 그린 그림을 측정한 결과입니다. `measured: true`만으로 출력까지 확인했다는 뜻은 아닙니다.

`panel`·`layer`는 0부터 세는 인덱스, `group`은 인덱스가 아닌 실제 그룹 키, `legend_entry`는 확인된 경우에만 표시하는 0부터 센 범례 위치입니다. 모든 진단에 네 값이 다 있는 것은 아닙니다. 표시 이름으로 찾거나 범례 위치를 레이어 인덱스로 해석하지 마세요. [두 패널 예제](../examples/preflight_sources.py)는 두 항목의 이름을 모두 “Model”로 둔 채 두 번째 출처만 수정합니다.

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

새 범주형 그림은 팔레트를 따로 지정하지 않아도 **Lightstep 6**를 사용합니다.

```python
p = mp.plot(data).line("x", "y", group="g")
```

![각 선 끝에 이름을 붙이고 마커 모양을 달리한 Lightstep 6계열 그래프](images/lightstep-6.png)

[편집용 샘플 열기](images/lightstep-6.mplot.json). 흰 바탕에 불투명하게 그린 이 여섯 색의 최소 명도 차는 **5.13 L\***, 일반·적색맹·녹색맹 시뮬레이션 중 가장 작은 색차는 **13.58 ΔE00**, 흰 배경과의 최소 대비는 **3.17:1**입니다. 이 샘플의 측정값이지 독자 판독 실험 결과나 다른 배경·투명도에서의 보장은 아닙니다.

Lightstep은 여섯 색을 순환하므로 일곱 번째 계열부터 첫 색을 다시 씁니다. 계열이 많으면 마커나 직접 라벨을 함께 쓰거나 `p.palette(colors=None)`으로 계열 수에 맞춰 색을 생성하는 이전 방식을 선택하세요. `publication` 테마를 명시하면 기존처럼 `soft`를 사용합니다. `mp.color_palette(...)`는 그림의 기본 설정과 별개인 팔레트 생성 함수입니다.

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
