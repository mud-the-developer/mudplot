# 호환성 정책

*[English docs: COMPATIBILITY.md](COMPATIBILITY.md)*

## 4.1: 새 설정과 다시 그리는 그림

4.0에서 만든 유효한 그림은 모두 변환 없이 4.1에서 열리고 파일도 바뀌지 않습니다.
달라진 점은 두 가지입니다.

**새 설정은 4.1이 있어야 합니다.** mudplot 4.0은 아래 설정을 쓴 파일을 열지 않고
모르는 필드의 이름을 알려 줍니다. 쓰지 않은 파일은 두 버전에서 모두 열립니다.

| 설정 | 파일에 적히는 이름 |
| --- | --- |
| [방법별 모양](PAPER_FIGURES.ko.md#방법마다-한-가지-모양) | `theme.series_styles` |
| [오차 범위](PAPER_FIGURES.ko.md#추정값과-오차-범위) | `errorbar` 레이어의 `interval` |
| [표식에 적는 숫자](PAPER_FIGURES.ko.md#막대-위의-숫자와-오차-막대) | `bar`, `barh`, `errorbar`, `line`, `scatter`의 `value_labels` |
| [곡선 옆의 이름](PAPER_FIGURES.ko.md#곡선-옆의-이름) | `legend.location`이 `"direct"` |
| 기준선 위의 이름 | `label_at` |
| [공용 범례와 패널 기호](PAPER_FIGURES.ko.md#여러-패널) | `shared_legend`, `panel_tags` |
| [저장된 크기 조절 방식](PAPER_FIGURES.ko.md#크기-조절-방식을-그림에-저장하기) | `layout_policy` |

`SetSeriesStyles`, `SetSharedLegend`, `SetPanelTags`, `SetLayoutPolicy`,
`UpdateLayer`, `UpdateLegend` 작업도 4.1부터 씁니다. 예전 작업은 전처럼 정하는
것을 모두 바꾸므로 저장해 둔 작업 목록은 같은 그림을 만듭니다.

**일부 그림은 모양이 달라집니다.** 결함을 고친 것이어서 저장된 그림에도
적용됩니다. 예전 모습이 필요하면 출력 파일을 보관하세요.

- 축 이름, 범주 이름, 날짜가 그림을 벗어나거나 서로 부딪히면 줄을 바꾸거나
  돌리거나 수를 줄입니다.
- `"outside ..."` 범례는 축 이름에서 몇 포인트 떨어져 들어갈 수 있는 만큼 여러
  열로 놓입니다. y축이 둘인 그림에서 `"best"`는 두 축의 곡선을 모두 피합니다.
- 색을 정하지 않은 기준선과 설명 글은 짙은 회색이며, 더는 다음 계열의 색을
  가져가지 않습니다.
- 색을 정하지 않은 오차 막대와 띠는 자기 곡선의 색을 따르고 범례 항목도 함께
  씁니다.
- 범주 열 자체로 그룹을 나눈 막대는 범주 폭을 모두 쓰고, 기본 설정의 범례는
  막대 아래 이름을 되풀이하지 않습니다.
- 숫자 축의 막대 폭은 데이터 간격에 맞춥니다. 값이 없는 막대도 자리를 지키고,
  눈금과 격자는 막대 아래에 놓입니다.
- 짙은 막대 위의 오차 막대에는 밝은 테두리가 붙습니다. `errorbar`의
  `line_style`은 점들을 잇고, 마커 없는 선에 관측값이 하나뿐이면 점으로
  그립니다.
- 수식은 본문 글꼴을 씁니다. PDF에는 Type 3 대신 TrueType 글꼴이 들어갑니다.

`validate()`는 나중에 실패하거나 아무것도 그리지 않던 것도 거부합니다. 모르는 색,
마커, 선 모양, 학술지 이름과 숫자 열에 든 글자, 있는 그룹을 하나도 가리키지 않는
순서가 그렇습니다. `lint`는 이런 그림을 `invalid-spec`으로 알립니다.

## 3.0: 모르는 모델 필드가 있으면 열지 않습니다

유효한 FigureSpec **0.1**은 변환 없이 열립니다. `version`을 생략한 파일도 마찬가지입니다. Python, 명령줄 도구, 두 편집기는 모르는 **모델 필드**를 발견하면 그림을 사용하기 전에 거부합니다. 사용자가 지은 열·행렬 이름과 참조의 그룹 이름은 자유롭게 쓸 수 있습니다. 버전을 명시적으로 null로 쓰거나 지원하지 않는 값을 넣은 것은 생략과 다릅니다.

예를 들어 v2.3.0의 `migrate`는 `panels[0].layers[0].lable`이 있어도 성공하고 결과에서 이 필드를 뺐습니다. v3의 `mudplot validate SPEC`은 그 위치를 알려주고 `mudplot lint SPEC --json`은 `unknown-field` 오류를 냅니다. **복사본에서** `lable`을 `label`로 고치세요. 다른 도구 전용 메타데이터는 별도 파일로 옮기세요. `mudplot migrate SPEC -o NEW`는 지원하는 입력만 정규화하며, 모르는 필드를 삭제하거나 입력 파일을 덮어쓰지 않습니다. 편집기는 잘못된 초안을 거절해도 열려 있던 그림을 유지합니다.

레이어를 추가하거나 바꿀 때 입력한 JSON이 거부되면 같은 입력란에서 고쳐 다시 제출하세요. 다른 탭에서 그림을 먼저 변경했다면 거부된 텍스트가 복사용으로 따로 표시됩니다. 현재 패널과 레이어를 확인한 뒤 옮기세요. 편집기가 그 초안을 새 그림에 다시 적용하지는 않습니다.

2.x와 같은 스크립트를 쓰도록 `validate`와 `lint`의 `--strict-fields`도 계속 받습니다. **조사할 때만** Python의 `mp.from_json`, `mp.Plot.from_json`, `mp.load_spec`, `FigureSpec.from_dict`에 `strict_fields=False`를 지정해 예전 디코더를 사용할 수 있습니다. 이 경로는 모르는 기존 필드를 생략하므로 원본 위에 저장하면 안 됩니다. 원래부터 엄격했던 하위 모델은 여전히 모르는 옵션을 거부합니다.

## v1.1 보안 지원 예외 (Unreleased)

보안 수정된 Pillow 13.0.0이 Python 3.11을 요구하므로 사용자가 최소 실행 환경을
**Python >=3.11**로 올리는 예외를 승인했습니다. 렌더는 Pillow >=13.0.0,
색상·렌더는 NumPy >=1.23.5를 요구합니다. Python 3.10 지원은 종료하지만,
Python API·FigureSpec/JSON·원본 측정값·Matplotlib 기본 동작은 유지합니다.
아래 보안 수정 예외에 해당하는 명시적 변경이며 3.10 호환을 몰래 약속하지 않습니다.
새 `lint` 명령·과학 그림 품질 옵션은 추가 기능입니다. 과거 1.0·최소 환경 검증은
이력으로 보존하고 새 lock 통과 기록으로 취급하지 않습니다.

## 안정된 공개 표면

1.x 호환성 보장은 다음의 유효한 사용에 적용됩니다.

- `mudplot.__all__`의 공개 이름: `Plot`, `FigureSpec`, `Store`, action,
  JSON I/O, validation, palette, reference, render 및 TeX helper.
- 공개 `Plot` builder method·property와 문서화된 인자.
- `mudplot` / `python -m mudplot`의 `capabilities`, `schema`, `docs`,
  `validate`, `apply`, `render`, `migrate` 명령과 기존 옵션.
- Python·Rust·agent가 공유하는 지원 FigureSpec JSON 필드와 action envelope.
  `schemas/`, 생성 [reference](REFERENCE.md), 실제 실행하는
  [전체 plot gallery](PLOT_GALLERY.md)가 이 계약을 설명합니다.

새 선택 인자·공개 이름·layer·capability는 minor release에서 추가할 수 있습니다.
소비자는 고정된 개수나 JSON key 순서에 의존하지 말고 capability를 조회하며
추가 key를 허용해야 합니다. 제거나 breaking change는 문서·release note에서
미리 deprecation을 알린 뒤 새 **major** 버전에서 수행합니다. 가능한 경우
runtime warning도 제공합니다. 보안 수정 및 잘못된 입력을 거부하는 오류 수정은
예외이며 영향을 changelog에 기록합니다.

underscore-prefixed private 구현, editor HTML/CSS, 문서화되지 않은 attribute,
upstream Matplotlib 내부 구조는 보장 범위가 아닙니다. Python/Rust editor는
함께 versioning하는 loopback-only source-tree 도구이며 engine wheel에 포함되지
않습니다. 같은 release tag에서 실행하세요. multi-user와 원격 배포는 지원 범위
밖입니다.

## Renderer와 소유권

1.x의 기본·canonical renderer는 Matplotlib입니다. `mp.render()`와
`Plot.render()`는 열린 `matplotlib.figure.Figure`를 반환하며, `mp.save()`와
`Plot.save()`도 성공 시 열린 Figure를 반환합니다. 소유권은 호출자에게 있습니다.

```python
import matplotlib.pyplot as plt
import mudplot as mp

plot = mp.plot({"x": [0, 1, 2], "y": [1, 3, 2]}).line("x", "y").size(4, 3)
figure = plot.save("figure.pdf")
try:
    assert tuple(figure.get_size_inches()) == (4, 3)
finally:
    plt.close(figure)
```

기본 저장은 설정한 물리 크기를 보존하며 크롭은 `tight=True`로만 선택합니다.
동일한 spec과 **동일한 mudplot·Matplotlib·NumPy·font·runtime 환경**에서
PNG/PDF/SVG는 byte-identical입니다. 서로 다른 버전·운영체제·font 설치 간의
동일한 bytes까지 보장하지는 않습니다. 단일 JSON/PNG/PDF/SVG 파일은 atomic
write를 사용합니다. PGF는 raster sidecar가 생길 수 있으므로 전체 bundle을
transaction으로 쓰지는 않습니다. floating-point 범위를 넘는 좌표는 명확한
렌더 오류로 처리합니다.

향후 선택적 Plotly/Cairo adapter가 기존 기본 renderer나 reducer/JSON 계약을
조용히 바꿔서는 안 됩니다. 현재 `FigureSpec → renderer` 경계를 유지하기 위해
실제 필요가 없는 backend interface를 미리 만들지는 않습니다.

Windows읽기전용/deny-delete잠금은격리된실패대조입니다. JSON/PNG/PDF/SVG교체오류는
이전bytes를보존하고소유staging을정리합니다. ENOSPC주입은실제storage를소진하지않습니다.
성공Figure는callerclose전까지열려있고boundedclose/GC·handle/RSS관찰은모든nativebackend/
장시간누수부재인증이아닙니다.

## 공유축과log영역

Figureall/row/col공유는nativeCartesian축연결이며마지막으로그린panel의명시bounds가
해당공유group을갱신합니다(역방향포함). 독립y/y2설정과labels를공유하지않습니다.
Namedshare_id는떨어진축도연결하지만limits/scale충돌과figure공유mode혼합은거절합니다.
Polar/3D·grid의density축은문서화한별도범위를유지합니다.

Legacyline/scatterlog축은원값을유지하고Matplotlibnative비양수clip에위임합니다.
Typed통계/native범주는선택영역/파생interval이잘못되면양수로바꾸지않고거절합니다.
Legacyc는측정log축과독립된linear정규화이고typedheatmapnorm=log는양수unmasked셀/
bounds를지원합니다. 명시mask는비양수셀을제외하되원값을바꾸지않으며cell축은linear입니다.
미지원colour norm은거절합니다.

관찰한Matplotlib3.8의linear상수1e308image리샘플링은floor회귀에서overflowguard경고2개를
냅니다. 표본pixel은norm/RGBA와맞고원값은그대로이며warnings-as-errors는export를중단해
이전bytes와소유자원정리를유지합니다. Backend경계기록이지경고일괄무시/색자료변조/
모든극단범위렌더보장은아닙니다.

## 겹침과annotation투명도

Rawband는중복/뒤섞인x도원래경계행순서를유지하며자동정렬/집계를하지않습니다.
Groupedbar는원래부호있는값과오차를각dodge중심에두고stackplot은native0baseline의
부호있는누적정의를씁니다. 길이/오차영역의기존validation은유지합니다.

Annotation의nondefaultalpha는선택축의text/arrow모두에적용합니다. 기본alpha1은기존
RGBAcolouropacity를유지합니다. Nativezorder/clip정책(line2/point·band1/text·annotation3)은
그대로이지새layer순서우선override가아닙니다. 화면밖/완전투명artist가있어도pixel을추가하지
않을수있습니다. 새publiczorder/clip옵션이나axes/figureannotation좌표mode를추가하지않습니다.

## Editor좌표frame

Text/annotationanchor는선택한primary/y2축의data좌표입니다. Pythoneditorhandle은모든layer에
primaryy범위를쓰지않고실제렌더축limits/scale(log/역방향포함)을사용합니다. 명시title위치는
axesfraction,명시legendanchor는figurefraction입니다. Size/DPI/panel변경이좌표공간의뜻을
바꾸지않으며drag/nudge는기존action/undo/redo/JSON을유지합니다. Non-Cartesianlayer제약과
previewgeometry한계는별개이며axes/figureannotationmode나nativeUI동등기능을추가한것은아닙니다.

## Pythoneditor응답전달순서

렌더/commit은기존로컬sessionlock으로직렬화합니다. HTMXHTML응답의추가header
X-Mudplot-View-Generation은UI전달순서이며page는이미표시한최신generation보다오래된
fragment를무시합니다. 요청/action을버리거나새reducer/spec revisionAPI를만들지않습니다.
Undo/reset/open/오류뒤에도historycursor가아닌reply순서는증가합니다.
이미지 주소와 편집 양식의 번호는 마지막으로 성공한 그림 변경이나 패널 선택을 가리킵니다.
오류 응답에는 새 순번을 붙이되 미리보기와 양식 번호는 유지하므로, 새로고침 없이 초안을 고칠 수 있습니다.

이는일시적인로컬viewstate이지권한·영속성·실시간cross-tab협업토큰이아닙니다. Server재시작
뒤에는page를새로고침하세요. Header없는응답은기존처리이고JSON/spec/content-type계약은
유지합니다. 실패/지연렌더는기존후보state/preview transaction경계를유지합니다.

## 공유로컬editorsession

두page와raw-actionformclient는한로컬Store/activepanel/cachepreview를공유합니다.
Sessionlock은후보render/commit을직렬화하며동시도착의FIFO공정성을가정하지않습니다.
독립fieldaction은이전commit을잃지않고합성하며같은field는commit순서를따릅니다.
후보가성공할때까지state/PNG는이전commit상태입니다.

실시간broadcast협업은아니므로다른tab/client의변경은새로고침/후속요청으로읽습니다.
Tab별독립panel선택·원격다중사용자충돌해결·새revision거절API가아닙니다. Python
/action/rawform의JSONaction도기존HTML/redirectUI응답이지새JSONRPCroute가아닙니다.

## 소유effect pixelbudget

Ownedrender/save는40millionpixelcanvas작업상한을nativeFigure할당전과실제backend/outputDPI/
padding포함tightbbox에서검사합니다. 현재layout/imagepipeline이설정DPI로할당할수있어vector
목적지에도적용합니다. 초과는ValueError로명시size/DPI감소를안내하며출력을몰래downscale/재작성하지않습니다.

SpecDPI한도가아니므로큰DPI문서도load/validate되며editor의2000px/축previewcopy와원DPI/state를
유지합니다. Export실패는이전single-filebytes/staging소유권/cache를유지하고명시낮은DPI/size로회복할수
있습니다. 작업area상한이지encoded파일크기/전체RSS/CPU/호출자의직접MatPlot효과보장은아니며다른
layer/text/JSON복잡도는별도검토입니다.

## Bivariate해상도와자원범위

Hist2d의정수/정수pair해상도는축당1..512또는3..513개의증가하는finiteedge를지원하고
hexbin gridsize는1..512입니다. 초과는공통validation에서명시실패하며default/정상count/
edge값/density의미를조용히clamp/재작성하지않습니다. 1Dhistogram은기존10000bins상한입니다.

이는nativebivariategrid증폭의완화이지모든계산량제한은아닙니다. Bytes/previewpixel한도가
구조확장/정확한export rasterization을제한하지는않으며일부probe는privateprocessbudget에
걸려SEC-04는진행중입니다. 완전한안전/용량인증으로보지말고큰/untrusted작업은호출자가
관리하는격리process를사용하세요.

## 자동 layout 한계

Adaptive layout에서자동paneltitle/suptitle·namedoutsidelegend는draw뒤bbox를검사합니다.
Canvas초과/상호겹침이남으면요청canvas/spec/font크기를바꾸지않고행동가능한UserWarning을
냅니다. 공백없는긴token은명시줄바꿈이필요할수있고내용이안들어가면figure를키우거나
text/font를줄여야합니다. 음수workingrect는layoutsolver에넘기지 않습니다.

Manual/draggedtext·명시legendanchor는caller소유로강제이동하지않습니다. 경고는측정bbox
진단이지보편가독성/모든artist충돌검사가아닙니다. Caller가warning을error로승격하면
single-fileexport실패시이전출력과소유Figure정리도유지합니다.

## Style소유권과preview해상도

소유render/save는성공/실패뒤callerrcParams를복구합니다. 반복style/journal출력은같은
ambientrc를설정한독립process와비교하며다른caller환경의byteidentity를약속하지않습니다.

자동layoutpadding은모든DPI에서0.02inch(이전300DPI의6pixel)입니다. Cappedpreviewpixel과
원래spec/DPI/선폭은독립이며150/300DPI densegeometry와600→200DPI simplepreview는이환경에서
0.02inch내였습니다. 75DPI densegeometry에는더큰backend/layout잔차가남아모든DPI의정확한
WYSIWYG로확대하지않으며충분한preview해상도를사용해야합니다.

## 복합 guide

Secondaryy축옆namedoutside-rightlegend는고정axes폭배율이아닌실제tick/label/offsettext
bbox의물리간격을사용합니다. Manualanchor는caller소유이며constrainedlayout이fixedcanvas를
배정합니다. Dense조합은더넓은figure가필요할수있고불가능fit은경고합니다.

같은axis/x/y/z/label/citation/href를가진명시ungroupedpoint/line(2D/3D)은첫legendhandle을
공유합니다. Grouped/semanticguide는기존identity처리를유지해raw1과string1·다른열/축/
reference/marker를보이는문자가같다는이유로합치지않습니다. Spec/source/stylefield는
이guide정책으로재작성하지않습니다.

## Editor checkout과공유static

Editor는matchingPython환경의sourcecheckout을사용하세요. Rust는dashboard/static의단일
htmx와0BSDlicense를재사용하고embeddeddefaultspec/generatedcapabilities참조를씁니다.
Enginewheel만으로dashboard/editor가독립설치되는것은아닙니다.

Releasepreflight는Python/project/Rust/Cargo.lockmetadata차이를검출하지만startup은Python
packagelabelhandshake를강제하지않습니다. Label만다른호환controlledruntime은시작될수있고
spec/default나필수capability불일치는실제bridge parsing/rendering에서거절됩니다. 모든과거
배포판조합의보장이아닙니다. Focusednativebrowserasset/hash검사와표준전체browsersmoke의
시간한도미확인실행은별개이며후자를통과로세지않습니다.

## 키보드와상태피드백

Pythoneditor의native label/disclosure/button은keyboardform/panel선택/페이지이동을지원하고
previewhandle은화살표/Shift큰step과보이는focusoutline을사용합니다. Inline오류는escapedtext와
role=alert,현재Editor/Docslink는aria-current=page를노출합니다. State/action이나강제focus이동을
새로정의하지않습니다.

기록한forward-onlyTab경로는77~86step으로길수있습니다. DOM/CSS검토와실제Chromium
keyboard자동화이지독립적인사람의screen-reader/OSfilepicker시험·완전한접근성인증은아닙니다.
Shortcut/rovingfocusframework나nativeeditor동등control을추가하지않았습니다.

## 오류context와machineinterface

Dataclassdecode오류는공개Class.fieldcontext를붙이고TypeError/ValueError종류·원인·기존
coercion/union허용을유지합니다. Nestedchain은새fullJSONpointer/indexAPI나보편value-redactor가
아닙니다. 예상type/field/JSONline-column은허용진단이며검사한numeric오류는제출string을echo하지않습니다.

실제envelope는구분합니다.

- CLIapply는JSON결과file/stdout빈값/exit0·1이며progress/error는stderr입니다. Capabilities는stdoutJSON입니다.
- Pythoneditorform은HTML오류/HTMX200또는일반303redirect이지JSONRPC가아닙니다.
  /spec.json은JSON이고PNG/PDF/SVG는원래media-type입니다.
- RustPOST/action은200JSONspec또는action/transport실패400/415/422JSONerror입니다.
  Vector성공은binary,bridgeexport실패는500text/plain이지성공JSON/부분vector가아닙니다.

Status/Content-Type을먼저확인하고decode하세요. CLI사용자가준path는정상로컬progress에
나올수있으며기존모든union/value/backend오류가임의기밀text를redact한다는보장은아닙니다.

## 상태와 action 의미

`FigureSpec`은 계속 mutable dataclass/list graph입니다. `reduce()`는 입력을
변경하거나 I/O를 하지 않지만 persistent immutable 자료구조는 아닙니다.
`Plot.spec`, `Store.state`, history, dispatch 결과와 listener 인자는 지원
spec/action 데이터의 defensive snapshot입니다. 반환 snapshot을 직접 수정하지
말고 action으로 상태를 변경하세요.

Panel/layer index는 음수가 아닌 plain 정수이며 bool/float 별칭은 받지 않습니다.
Panel생성action은최대256panels/layoutcells내index0..255의자동확장을유지합니다.
초과index/AddPanel/layout확장/rawpanelarray는대량생성/nativegeometry전에명시거절하고
직접만든Pythonspec도validation이검사합니다. 조용한truncation대신figure를나누세요.
Figure는panel전체합계1024layers까지지원하며panel당1024라는뜻은아닙니다.
초과rawarray/AddLayer/facet·joint확장은개별decode/newcopy/bulk복제전거절하고정상경계의
모든layer/입력snapshot은유지합니다. Layer편집은기존layer만대상이며palette후보수는이자원상한이아닙니다.
Reduce는 없는 column/matrix 참조를 일시적으로 만들 수 있지만 부수효과 없이 유지하며
명시 validation·render validation이 그리기 전에 거부합니다.

N13 명시 배치는 schema0.1의 opt-in입니다. 뒤에 추가한 panel_id/placement/
panel_layout은 None이면 생략하므로 regular-grid RGBA·기존 파일 load를 유지합니다.
Grid node256·전체 cell1024·깊이16은 별도 한도이며 실제 panel/layer/render pixel
상한은 그대로입니다. 명시 모드의 범위 밖 index 확장은 거부합니다. 완전한
SetPanelLayout은 기존 최종 ID 전부를 유지하고 명시적 새 빈 패널을 ID 사전식
순서로 추가하며 모든 incoming 참조는 최종 ID입니다. SetLayout은 명시적으로
regular geometry로 복귀합니다. [배치 업그레이드/공유 규칙](PANEL_LAYOUTS.ko.md) 참고.

각action은전체spec을복사하고undo/redo는보존한history를replay합니다. Defaultpure reducer만
이전64-action경계의내부state한개를보관해near-tail재생을줄이고이전cursor는initial로fallback합니다.
새branch가cacheprefix아래면폐기하며customreducer는기존fullreplay/호출의미를유지합니다.
History절단/no-op·listener·snapshot의미변경은없고추가spec한개의메모리tradeoff이지hardmemory
한도가아닙니다. 큰inline data/긴history의성능상한은여전히남습니다.
[실측workload안내](PERFORMANCE.ko.md)는시작/JSON/render/HTTP와명시집계를구분하며streaming/
자동history절단으로대형지원주장을하지않습니다.
`mp.apply()`는 실패한 중간 결과를 노출하지 않고 새 결과를 반환합니다.
`Plot.apply()`와 `Store.dispatch_all()`은 순서대로 개별 dispatch하는 것이며
**batch transaction이 아닙니다**. listener는 commit 이후 실행되고, listener
exception은 전파되지만 commit을 되돌리지 않습니다. editor는 반대로 후보 상태를
검증·렌더링한 뒤 state와 preview를 commit합니다. `validate()` / `assert_valid()`는
명시적 계약 검사이며 render는 자동으로 검증합니다. Python editor는 open/reset 때
새 이력을 시작하고, Rust editor는 기존처럼 open/reset도 undo 가능한 snapshot 전이로
보존합니다. 새 정상 편집은 둘 다 redo를 지웁니다. 서로 다른 기존 UI 이력 정책을
동일한 동작으로 보장하거나 이번에 변경한 것은 아닙니다. Rust reset은 마지막 import가
아닌 시작 기본 문서로 돌아갑니다. 두 editor 모두 import 파일명을 자동 덮어쓰기 대상으로
묶거나 별도 persistent dirty-bit/save-target 기능을 추적하지 않으며 다운로드는 현재 상태를
내보냅니다. 값이 같은 action도 event/snapshot을 기록하고 redo를 지웁니다. No-op 최적화로
listener/undo 의미를 조용히 제거하면 안 됩니다.

Legacy raw group mask는 NumPy 문자열 dtype 추론 없이 원래 Python 값을 사용합니다.
문자열/숫자는 분리하고 기본 numeric equality의 `1`·`1.0`·`True` 통합은 유지합니다.
명시적 ordered raw 모드는 typed bool/numeric key를 유지합니다. Raw null은 legacy group이며
통계 layer의 결측 행 제외와 다릅니다. 빈 label은 범례가 없을 수 있고 caption은 `str(key)`라
서로 다른 타입이 같은 표시명을 가질 수 있으므로 모호한 ID는 plotting 전에 정규화하세요.
Raw line은 행 순서/중복 x를 유지하고 lineplot은 x별 집계와 명시 sort 정책을 적용합니다.
빈 raw line/scatter는 유효할 수 있으나 통계 layer는 usable 관측 부재를 거부하고 singleton의
정의되지 않는 interval은 만들지 않습니다.

## C05 가중치/rank 구성 요소와 기존 layer 편집

버전1.1.0/schema0.1·의존성 최소 버전은 그대로입니다. 뒤에 추가한
LayerSpec.boxen과 strict BoxenSpec/BoxenBandComponentsSpec/
BoxenHueComponentsSpec 필드는 None이면 생략합니다. 기존 positional 생성자와
일반 components는 유지하며 새 layer당 양수 선택행10000/cell256 한도로
기존 no-C05 admission을 바꾸지 않습니다. BoxenSpec/weights/semantics/y2 또는
이전 미지원 glyph의 명시 요청이 opt-in입니다. 비가중 보간은 특정 입력 예외
없이 한 번만 올바르게 반올림하도록 고치며 subnormal 중앙값 같은 수학적
교정의 이전 픽셀까지 같다고 주장하지 않습니다.
Canonical 정수/binary-float endpoint를 미리 반올림하지 않습니다. 비가중 꼬리는
최종 numeric 경계, 가중 LEFT는 정확한 관측 canonical 경계를 사용합니다.
정확한 span 정보는 native 정밀도 검사이며 새 꼬리/area 추정기가 아닙니다.
요청 순서가 변환에서 사라지면 거부하지만 숨긴 꼬리로 비상수성을 만들지 않고
표현 가능한 큰 정수와 진짜 원자 band도 지원합니다.
공유 RAW 정규화는 기존 C04 mixed-mark 규칙을 유지하며 Boxen-only 금지를
추가하지 않습니다. BODY 윤곽/점 지름/곡선 stroke guide는 계열별로 유지합니다.
Scalar/component flier의 기존+/x/. 및 추가 등록 glyph는 같은 계약을 사용하고
filled semantic cycle은 별도로 유지합니다.



상대 가중치는 LEFT 역 ECDF이며 type7/행 복제/경계 중간값이 아닙니다.
이름 깊이는 물리 행 Kish를 비-CI heuristic으로 사용하고 가중 경험
half-open/마지막 closed 띠 질량+엄격한 꼬리는 정확히1입니다. 깊이32·원본
ID/순서/명시 clock은 유지합니다. Figure EFFECT 상한은 실제 띠32768/요청
flier1000000이며 반복 사용을 세고 native 생성 전에 검사합니다. 순수 source
검증은 전체 summary를 fit하지 않으므로 유효 파일도 effect 예산을 넘을 수
있습니다. 투명/none 스타일로 작업을 할인하지 않고 미요청 hidden flier
artist만 생략할 수 있습니다. 표본 추출/총 source행 한도/SLA/RAM 약속은 없습니다.

추가 ReplaceLayer는 기존 nonbool 정수 panel/layer 인덱스의 전체 typed
LayerSpec 교체입니다. 생성/수/순서/data/recipe detach를 암시하지 않습니다.
기존 reducer 입력 격리와 editor apply→validate/preview→commit/history를 따르고
양쪽 inspector가 접힌 전체 actionJSON을 채웁니다. 실패한 preview는 이전
source/PNG/history를 유지하며 명시 전체 live-template 교체가 local 편집을
덮어씁니다. 기존 AddLayer/RemoveLayer도 유지합니다.
[전체 source/effect/색 소유권](REFERENCE.md#letter-value-distributions)을 참고하세요.

## 선택적출력provenance

[별도manifest예시](OUTPUT_PROVENANCE.md)는canonicalspec/data·선택환경/font/outputhash를
기록하고imagebytes에timestamp/history를넣지않습니다. Opt-inrecipe이지새saveoption/mandatory
sidecar/envlock이아니며기존directory는overwrite대신거절합니다. Hash는anonymization이아니고
primaryfont가모든fallback은아니므로공유전에내용을검토하세요.

## Journal과TeX 크기 우선순위

5개 `TEX_PRESETS`는보통TeXgeometry에관한repo가정이며모든publisherguide의최신인증은
아닙니다. `columns=1`은column폭,2는text폭에TeX72.27pt/in을적용해inch로변환합니다.
기본save는이canvas를유지하고SVG/PDF는72graphicspt/in,PNG는요청DPI에서1pixel내
양자화오차입니다. Sizing은preview전용이아니며render/file도같은spec크기를씁니다.

물리크기는 `.journal()` 관례크기/`.tex_size()`/`.size()` 중마지막action을따릅니다.
Activejournal의등록rcfont/linewidthkey는action순서와무관하게theme위에적용됩니다.
`.journal(None)`은크기를바꾸지않고styleoverride를지워명시fontfield를적용합니다.
TeXsize는body/label/title/tick을각각설정하므로body `size`만바꾸면명시 `label_size`는
남습니다. 새override메타데이터나render우선순위는추가하지 않았습니다.

## 소유 render의 동시성 경계

mudplot 소유 Matplotlib effect는 같은 process에서 하나의 재진입 lock으로 직렬화합니다.
API render/save·TeX preview·Python editor preview/placeholder/export·site/gallery가
대상이며 서로 다른 요청의 serial state/bytes를 유지합니다. 병렬 처리량 보장이 아닙니다.
Rust 요청에는 session 직렬화와 별도 Python child process 경계도 있습니다.

함수가 lock을 해제한 뒤 반환된 open Figure는 계속 호출자 소유입니다. 직접 pyplot/
Figure draw/save/close·Store mutation·같은 directory로의 동시 build·외부 Matplotlib
호출은 호출자가 조정해야 합니다. 병렬 작업은 독립 spawned process를 우선하고 threaded
render 도중 fork나 mutable Figure 공유의 안전성으로 확대하지 마세요.

## JSON과 버전

패키지·편집기 버전과 FigureSpec 저장 버전은 별개입니다. 패키지를 출시할 때마다 저장 버전을 올릴 필요는 없습니다.

- 지원 필드와 JSON 값은 손실 없이 왕복합니다. 기본 로더는 모르는 모델 필드를 거부합니다.
  사용자 전용 메타데이터는 별도로 보관하세요. `StatSpec`도 지원하지 않는 연산을 거부하며
  가중치·단위 재표본화는 문서화된 범위만 지원합니다.
- Optional 값은 모두 같은 뜻이 아닙니다. 생략은 model default를 선택하고 nullable의
  명시 null은 유지합니다. `StatSpec.errorbar` 기본 `"ci"`, `LayerSpec.inner` 기본 `"legacy"`는
  명시 null과 다릅니다. Marker size0도 자동 점 크기로 바꾸지 않고0으로 전달하며 생략/null
  기본은 유지합니다. Marker/line-style 옵션을 지원하는 layer의 명시 `""`는 자동 encoding이
  아닌 no-marker/no-line 의미를 유지하며 null과 다릅니다. KDE/ECDF 같은 개별 style 제한은
  그대로 검사합니다. 구조 필드 표만으로 전 필드 UI/CLI/Rust parity를 승인하지 않으며
 20-case render-token fixture도 명시한 범위만 검증합니다.
- spec version을 생략하면 Python/Rust 모두 내장된 현재 기본값을 사용합니다.
  명시한 null이나 잘못된 값은 생략이 아닙니다.
- 알 수 없는 spec version은 명확히 거부합니다. 향후 비호환 serialized shape는
  spec version을 올리고 이전 지원 파일의 migration을 제공해야 합니다.
  안전한 default를 가진 추가 필드는 version bump가 필요하지 않을 수 있습니다.
- JSON은 RFC 규약을 따릅니다. 재귀적 duplicate key, non-finite number,
  lone surrogate, 문자열이 아닌 key와 `$serde_json::private::Number`를 거부합니다.
  Rust는 Unicode escape를 포함한 원본 property 이름을 검사하여 serde big-number
  adapter가 예약 key object를 값으로 바꾸지 못하게 합니다. 일반 문자열 value 안의
  예약어 표기는 정상 텍스트로 유지합니다.
- 64-bit를 넘는 정수는 구조적으로 보존하지만 arbitrary-precision plotting까지
  보장하지 않습니다. action envelope는 문자열 `"type"`을 사용합니다.
- input adapter는 일반적인 missing value를 `null`, 날짜·시간을 ISO 문자열,
  NumPy scalar를 Python 값으로 정규화합니다. Infinity·`Decimal`·미지원 객체를
  조용히 변환하지 않으며 중복 열 이름은 거부합니다. Positional row 너비는 첫 행,
  DB result row는 cursor description과 같아야 하며 불일치 시 pivot 전에 행 index/
  기대 너비를 포함한 오류를 냅니다. 추가 값을 잘라내거나 짧은 행을 채우지 않습니다.
  각 record는 mapping이어야 하며 positional/DB 행에 문자열·bytes·mapping을 넣으면
  문자·key 데이터로 바꾸지 않고 해당 행 index를 포함한 오류를 냅니다. Record의
  누락 key는 기존처럼 첫 등장 열 순서와 null 채우기를 유지합니다. 열 길이 불일치는
  입력 단계에서 원값을 보존하고 렌더/editor commit 전 validation에서 거부합니다.
- 알려진 NumPy floating/temporal 및 pandas missing scalar만 null로 정규화하며
  임의 객체의 self-inequality와 Decimal NaN은 결측 sentinel로 보지 않습니다.
  `.item()`은 지원 plain/date 표현으로 변환될 때만 이어가고 미지원 same-type/순환
  객체 chain을 따라가지 않습니다. Complex/extended precision 등 미지원 값은
  반올림/문자열/null/무한 재귀 대신 strict JSON에서 명시적으로 거부합니다.
  호출자가 제공한 Python method를 sandbox하는 기능은 아닙니다.
- NumPy datetime64 scalar/column/row는 ISO 변환 전 dtype을 유지해 ns/ps/fs/as와
  NaT→null을 보존하고 epoch 정수로 바꾸지 않습니다. 기존 coarse 형식과 실제 숫자
  epoch 열은 유지합니다. Polars datetime(ns)는 native formatter와 parse/equality로
  검증하며 손실 있는 timezone 표현은 반올림 값 대신 오류를 냅니다. 모호한 2-D datetime
  column은 거부하므로 2-D 배열을 row 입력으로 넘기세요. Arrow는 upstream의 안전한
  temporal 변환을 따르며 ns에 pandas가 필요할 수 있습니다. 미지원 변환은 잘라내지 않고 실패합니다.
- Raw line/scatter의 범주 x 변환에서 null은 결측으로 유지해 선을 끊고 점을 mask하며
  가짜 `"None"` 범주를 만들지 않습니다. 실제 문자열 `"None"`은 범주로 유지합니다.
  ISO 날짜 문자열도 여기서는 같은 범주 경로이며 연속 날짜 축 계약을 추가한 것은 아닙니다.
  통계 layer는 사용 가능한 관측을 별도로 선택하며 원자료 행/결측은 spec에 남깁니다.
- SQL 값은 DB-API `params=`로 전달하며 mudplot이 query에 보간하지 않습니다.
  Connection+query로 내부 생성한 cursor만 close를 지원하면 성공/실패 뒤 정리합니다.
  호출자가 넘긴 executed cursor와 connection의 소유권은 호출자에게 있고 commit/
  rollback도 하지 않습니다. Close 오류는 숨기지 않고 전파하며 이전 실패는 예외 context에 남습니다.

## 폰트존재와Unicode

Font검색은optionalrender effect이지zero-dependencycorevalidation이아닙니다. 요청font/
text는spec에유지하며backend의family부재·weightfallback·glyph누락진단도출력과함께
확인하세요. 설치family가모든glyph를지원한다는뜻은아닙니다. 관찰Windows에서Malgun
Gothic은Hangul은있지만U+2212가없었고NotoSansKR은이corpus를지원하되normalweight대신
100선택log가있었습니다. DejaVuSans의Hangul누락·없는familyfallback도감지됐습니다.

Fontbinary/downloader·자동minus치환은추가하지않습니다. 선택systemCJK폰트가없으면
테스트는명시skip하고family/glyph부재case는별도로유지합니다. 파일hash/glyphindex는
해당환경의근거이지OS/fontversion간byteidentity나보편typography의보장이아닙니다.

## 문자열 문맥

HTML editor value/draft와 SVG text/href는 data로 escape하며 한 번 decode하면 원래
따옴표·ampersand·backslash·Unicode를 회복하고 script/event node가 추가되지 않습니다.
허용한 Matplotlib 수식은 그대로 수식입니다.

명시 PGF label은 보편 plain-text escaping이 아닌 backend의 신뢰하는 TeX 문법입니다.
Raw `A & B`는 TeX 측정에서 실패하지만 `A \\& B`·명시한 무해 macro/수식은 컴파일됩니다.
호출자/document의 TeX encoding·page 크기도 중요합니다. Citation key/href의 엄격한
별도 검증이 임의 TeX macro를 허용하지 않으며 자동 전형식 rewriting이나 untrusted-TeX
sandbox를 도입하지 않습니다.

## 팔레트report 범위

`Palette.report()`는최종양자화를포함한8-bitHEXsRGB를평가하고`evaluation`에표현·정상시각·
선택CVD유형·Machado2009fullseverity1·기존ΔE00≥8/L*gap≥3조건을냅니다. Floatmetric은
mappedfloatsRGB를측정하며nominalLCH는출력품질이아닙니다. Floatcolormap과HEXreport는
작은차이가날수있고기존key는유지하며조건만추가했습니다.

측정flag는보편인쇄/접근성인증이나문서의범주수를넘는새preset보장이아닙니다. N+1도
실제metric에따라pass/fail할수있습니다. 결정적sampling은`hue_start`와동률의첫미선택
candidate를쓰며새RNGseed옵션은추가하지않습니다.

## 흑백과중복pattern

흑백은linear-sRGBY가중치0.2126/0.7152/0.0722후sRGB로재encode한displayproxy이지
모든printer/viewer예측이아닙니다. 같은nominalL*는흑백범주분리를뜻하지않습니다.
기본hatch6/marker8/style4는유한하며marker/dash조합도32가아닌8group뒤반복됩니다.
Artist와legend의cue를여러panel에서함께검사합니다.

고정1-column에서0.6pt선/2ptmarker/hatch는색을보완하지만alpha.18band6개는흑백에서
많이섞입니다. 실제크기를확인하고적은범주/band·경계선/직접label·분리panel을고려하세요.
커밋comparison은synthetic렌더의agent시각검토이지printer/observer연구나접근성인증은아닙니다.

## 다항회귀수치경계

Legacy/typed다항회귀는covariance이전에predictor/response단위를정규화하고원단위로
복원해아주작거나큰response의band가조용히0폭/소실되는것을막습니다. 여전히문서의
normal-approximation **mean-fit** band이지predictioninterval이아닙니다. Rankwarning/
산술오류/nonfinite예측은원인있는fit오류이지pseudoinversefallback/가짜유효band가아닙니다.
극단단위에서유한계산이돼도Matplotlib축tick/layout까지그범위를지원하는것은아닙니다.
결측/상수/표본부족의기존명시validation은유지하고새모델가정/schemafield는추가하지않습니다.

## 의존성과 배포

선언적/state/JSON core의 필수 third-party 의존성은 없습니다. 색상 계산에는
NumPy, 렌더링에는 NumPy와 Matplotlib이 필요합니다. 공개 colour/render/save/preview·
CLI render·palette의 Matplotlib adapter에서 기대한 의존성이 없으면 `mudplot[color]` 또는
`mudplot[render]` 설치를 안내합니다. 무관한 transitive/compiled import 오류는 진단과
exception cause를 유지합니다. Color extra가 Matplotlib을 강제하지 않고 browser extra도
Playwright 패키지만 설치하므로 `playwright install chromium`은 별도 단계입니다.

관찰한 PowerShell7.6.7/LongPathsEnabled1 Windows에서 짧은 CWD+336문자 절대 파일
경로의 API/console/module/lock/render는 통과했지만260문자 초과 CWD의 console 시작은
실패했습니다. 짧은 CWD와 절대 경로를 사용하세요. 별도 대조에서 관찰한 uv venv는
321문자 `TMP`일 때 print program도 시작하지 못했고 `-S`/pipe/file capture도 같았습니다.
Base Python은 동작했고 긴 `TEMP`+짧은 `TMP`에서는 같은 venv도 동작했습니다. 이 구성의
bridge 시작/open/action/PNG도 통과했으며 interpreter를 자동 대체하지 않습니다. CWD/
`TMP`를 짧게 두고 의도한 환경에서 선택한 interpreter를 먼저 검사하세요. 관찰한 host/
interpreter 한계이지 모든 경로 임계값·process-tree 정리 보장이나 OS 설정 변경은 아닙니다.
Unreleased robust/logistic/
LOWESS effect는 optional `regression` extra(statsmodels>=0.14.1; all/dev 포함)를
fit 때만 불러옵니다. 일반 polynomial/residual/log-x는 statsmodels가 필요 없습니다.
이 extra는 Python3.10/NumPy1.23/Matplotlib3.8/statsmodels0.14.1에서 확인했으며
필수 의존성이나 기존 공개 자산을 바꾸지 않습니다. Unreleased clustermap은 별도
cluster extra(SciPy>=1.10, all/dev 포함)이며 SciPy1.10/Python3.10/NumPy1.23/
Matplotlib3.8에서 확인했습니다. Pure 설정/linkage JSON 검사는 stdlib만 사용합니다.
1.0 지원 하한은 Python
**3.10**, NumPy **1.23**, Matplotlib **3.8**, Rust editor **1.88**입니다.
이 하한은 1.x에서 계속 지원합니다. 계획된 runtime 하한 상향은 사전 deprecation과
major release가 필요합니다. 중대한 보안 수정은 의존성 조건을 강화할 수 있으며
changelog와 설치 안내에서 명시합니다.

GitHub release에는 검증된 sdist·engine-only wheel, SHA-256 checksum 및 OIDC
build provenance를 포함합니다. 공개 tag와 자산은 불변이며 수정은 tag 이동이나
자산 덮어쓰기가 아니라 새 release로 배포합니다. PyPI는 trusted publishing이
설정될 때까지 계속 보류합니다.
