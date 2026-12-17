# mudplot 기여 가이드

*[English: CONTRIBUTING.md](CONTRIBUTING.md)*

변경은 작고 재현 가능하며 spec 중심이어야 합니다. `FigureSpec`과 action은
Python API, 대시보드, 저장 JSON, Rust editor가 공유하는 계약입니다.

## 개발 환경

Python 3.11+와 [uv](https://docs.astral.sh/uv/)가 필요합니다.

```bash
git clone https://github.com/mud-the-developer/mudplot.git
cd mudplot
uv sync --locked --extra dev
```

실제 브라우저 에디터 테스트까지 실행하려면:

```bash
uv sync --locked --extra dev --extra browser
uv run playwright install chromium
```

TeX 엔진이 없으면 TeX 의존 테스트는 건너뜁니다. 일반 CI는
Tectonic/pdflatex로 PGF 테스트를 실행하며, nightly/release 매트릭스는
LuaLaTeX, BibTeX, biber까지 검사합니다.

## 문서 사이트

`docs/`, `examples/`, 저장소 루트의 원본 Markdown을 수정하세요. 공개할 새 문서는
앱에 복제하지 말고 `site/content.mjs`의 언어 및 탐색 목록에 추가합니다.
Node 22 이상에서 `site/`의 lockfile을 사용해 빌드합니다.

```sh
cd site
npm ci --ignore-scripts
npm run build
python3 scripts/check-export.py
python3 -m http.server --directory out 8000
```

PR 검사는 Pages 설정을 조회하지 않고 저장소 접두사가 있는 정적 출력을 확인합니다.
기본 브랜치 배포에는 GitHub Pages에 설정된 기본 경로를 사용합니다. 문서 앱과
빌드 산출물은 Python 소스 아카이브에 포함하지 않습니다.

## 필수 CI 경로와 skip 증거

일반 PR은 병합 예정 트리와 기준 커밋의 차이를 보고 변경분과 기존 소비자 테스트를
선택합니다. 작업 브랜치 push가 전체 검사를 한 번 더 시작하지 않습니다. 로컬에서는
검사할 커밋을 체크아웃한 뒤 선택 결과를 볼 수 있습니다.

```bash
python -m scripts.select_ci --base "$(git merge-base origin/main HEAD)" --head "$(git rev-parse HEAD)"
```

`Affected checks`는 선택된 작업이 모두 통과해야 성공합니다. `main`은 PR에서 실제로
검사한 트리·PR 헤드·원래 기준 커밋이 같고 PR 검사가 성공한 경우에만 결과를 재사용합니다.
직접 push하거나 병합 결과가 달라지면 push 범위의 영향을 다시 검사합니다. 근거를 확인할
수 없거나 공통 런타임·설정이 바뀐 경우 단일 Python 환경에서 검사 범위를 넓힐 수 있습니다.
`CI` 수동 실행도 변경분 검사입니다. Pages는 문서 입력을 따로 확인해 `main`에서만 배포합니다.
부분 검사나 재사용 결과로 릴리스 전체 검사를 대신하지 않습니다.

터미널 뷰어 명령만 추가하면 뷰어와 기존 명령행 소비자를 검사합니다. 별도 프로세스로
호출하는 테스트, 테스트 도우미, Rust 편집기 연동도 포함합니다. 기존 진입점에서 새 명령
등록 외에는 바뀐 것이 없을 때만 이 범위를 적용합니다. 공통 인자 처리·명령 실행·오류
처리가 바뀌면 Python 테스트 전체를 선택합니다. 함께 수정한 다른 파일의 검사나 릴리스
후보의 전체 검증은 생략하지 않습니다.

오프라인 대시보드가 읽는 가이드·그림을 바꾸면 해당 대시보드나 Chromium 테스트
함수도 선택합니다. 지목된 함수는 매개변수별 사례까지 실행해야 하며 skip은 통과가
아닙니다. 최소 의존성 자체를 바꿀 때에는 별도 Python 3.11 환경도 확인합니다.

로컬에서는 도구가 없어 선택 검사를 건너뛸 수 있지만 이는 실행 성공이 아닙니다.
릴리스 후보 검사와 태그 검사는 JUnit 보고서를 보관합니다. `scripts/check_required_test_paths.py`는
필수 사례가 누락·중복되거나 skip·xfail·실패하면 거부합니다. 다른 테스트의 성공으로
대신할 수 없습니다. 이 판독기는 64 MiB 이하의 UTF-8 pytest JUnit 전용입니다.

| Profile | 필수 경로 |
| --- | --- |
| `browser` | 브라우저 테스트 파일을 선택했을 때 실제 범례 드래그 |
| `ci` | 실제browserlegenddrag/nativePGF참조/Tectonic논문compile |
| `minimum` | 격리floor의PGF/Tectonic, browser요구없음 |
| `tex` | pdflatex+BibTeX/LuaLaTeX+BibTeX/LuaLaTeX+biber논문compile |
| `release` | Browser/PGF/Tectonic과전체TeXmatrix |

실제전체browser/reference검사예시이며임의의focusedsubset에적용하는명령은아닙니다.

```bash
uv run pytest -q tests/test_editor_browser.py tests/test_references.py --junitxml=paths.xml
uv run python scripts/check_required_test_paths.py ci paths.xml
```

무관한optional skip은그대로보이고허용합니다. 필수case검사/reportupload는실패뒤에도실행하지만
pytest/job실패를성공으로바꾸지않습니다. Linuxfull은Python3.11/3.12,격리floor는3.11,
RustMSRV1.88/Python3.12bridge는Windows/Linux이며모든OS/minor증명은아닙니다. UVcache접미사는
Python/minimum/Rust·OSlane을분리하고lock입력은명시합니다. Nightly/releasecache는비활성이고
결과artifact는matrix/sourceSHA이름으로release `dist`와분리합니다. JUnitidentity검사는서명된
buildprovenance/악성test방어/전체runtime정확성인증이아닙니다.

## 리뷰 체크리스트와 증거

[2026-10-16 상세 체크리스트](mudplot_review_checklist_detailed_2026-10-16.md)와
[ID/증거 대장](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/REVIEW_CHECKLIST_STATUS.md)을 함께 사용합니다. 150개는 검증
과제이지 확인된 결함 수가 아닙니다. Batch/listener/JSON/출력 계약을 유지하고,
ID를 닫기 전에 HEAD+로컬 변경·환경·명령·종료 코드·skip·증거를 기록합니다.
부족한 검증은 OPEN으로 두며 과거 대상 통과를 전체 릴리스 gate 통과로 바꾸지 않습니다.

## Visual baseline과수치의미

고정환경이미지와독립data/group/axis/canvasassert를함께쓰고이미지유사도만으로통과시키지않습니다.
[대표근거](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/visual_contract_verification.json)는pixel이같아도group의미가틀린
control/색만다른diff를포함합니다. 같은pinned환경repeat는0pixeldelta,이fixture의정확한integer좌표/
canvas는수치slack이필요없습니다. 이를다른font/OS/backend의포괄오차로확대하지마세요. 전체평균오차는
작지만중요한영역을숨길수있고1channelnoisecontrol은그점수이하의모든차이승인이아닙니다.

실패baseline을맹목재생성하지말고원본/control/diff와의미assert를본뒤env/source/font지문·reviewer역할·
승인사유를기록합니다. Test는tmp결과만쓰며repo baseline을갱신하지않습니다. 새대표baseline은작성자검토이지
독립사람AT/미관평가가아니고기존baseline을교체하지않았습니다.

## 변경 영역별 로컬 검사

위의 변경분 선택 결과를 먼저 확인하고 해당 영역의 명령만 실행하세요. 전체 환경
조합은 릴리스 후보 검사에서 실행합니다.

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -q tests/test_bib.py tests/test_lint.py  # 예: 참고문헌 사전 검사
uv run --python 3.11 --locked --script scripts/check_minimum_versions.py
uv run --locked --script scripts/audit_dependencies.py
uv run python scripts/check_schema_sync.py
uv run python scripts/check_wheel.py
```

브라우저 테스트에는 `browser` marker가 없으므로 파일명으로 선택합니다.
Chromium을 설치했다면 다음도 실행합니다.

```bash
uv run pytest -q tests/test_editor_browser.py
uv run python scripts/editor_smoke_test.py
```

`mudplot-editor/` 변경에는 Rust 1.88+가 필요합니다.

```bash
rustup toolchain install 1.88.0 --profile minimal
cargo +1.88.0 check --locked --all-targets --manifest-path mudplot-editor/Cargo.toml
cargo fmt --check --manifest-path mudplot-editor/Cargo.toml
cargo clippy --locked --all-targets --manifest-path mudplot-editor/Cargo.toml -- -D warnings
cargo test --locked --manifest-path mudplot-editor/Cargo.toml
uv run python scripts/rust_editor_smoke_test.py
# Chromium이 있으면 CSP 아래 실제 htmx swap도 확인합니다.
uv run python scripts/rust_editor_smoke_test.py --browser
```

## Codec·interpreter 집중 검사

```bash
uv run pytest -q tests/test_review_full_spec_fields.py
# 모델 필드를 바꿀 때만 structural fixture를 명시적으로 재생성합니다.
uv run python tests/test_review_full_spec_fields.py
uv run python scripts/check_python_bridge_paths.py
uv run python scripts/check_request_body_limits.py
```

Codec stress fixture는 schema-valid지만 옵션 충돌을 의도해 렌더용이 아닙니다.
등록 예제는 따로 검사합니다. Interpreter probe는 한글/공백 경로의 venv를 만들고
정리하며 같은 NumPy/Matplotlib 버전을 내려받을 수 있습니다. PATH/env/flag 선택을
검사하되 프로젝트 패키지/lock은 바꾸지 않고 recorder의 .pth/module 쌍도 그 venv 안에만
새로 만듭니다. 외부 sitecustomize를 보존하는 self-check로 lookup 우선순위 가정을 피합니다.
CI는 Windows/Linux 양쪽을 구성했지만 로컬 Windows 성공을 미실행 Linux 통과로 세지 않습니다.
Body probe는 로컬 N-1/N/N+1을 순차 실행하고 실제 서버 PID의 RSS/수명 peak만 기록하며
native 렌더 자식은 제외합니다. 부하 테스트나 hard resource 보장은 아닙니다.

Protocol skip이 아니라 실제 optional table 라이브러리를 검사하려면:

```bash
uv run --no-sync --with pyarrow==26.0.0 --with polars==2.0.0 python -m pytest -q tests/test_review_table_formats.py tests/test_review_missing_data.py tests/test_review_sql_ownership.py
```

격리된 테스트 요구사항이며 core 의존성/lock 변경은 아닙니다. 실제 optional 버전을
기록하고 기본/최소 환경의 skip과 구분하세요. CI는 pytest 전에 두 라이브러리를 직접
import하여 부재를 정상 optional 검사 성공으로 오인하지 않도록 합니다.

## 프로젝트 규칙

- 선언적 core는 의존성 0을 유지합니다. spec, action, reducer, store, IO,
  validation, schema 생성, TeX 크기 계산은 NumPy/Matplotlib 없이 import되어야
  합니다. NumPy는 색상 effect, Matplotlib은 렌더 effect에만 둡니다.
- 상태 변경은 action과 `reduce()`를 거칩니다. 대시보드나 fluent API만을 위한
  별도 mutation 경로를 만들지 않습니다.
- 설정된 실제 출력 크기를 기본적으로 보존합니다. 크롭은 `tight=True`로만
  명시합니다.
- 표준 라이브러리, Matplotlib 기본 기능, 기존 프로젝트 패턴을 우선합니다.
  작은 용도 하나를 위해 의존성이나 추상화를 추가하지 않습니다.
- DOI/arXiv/reference 해석은 결정적이고 오프라인이어야 합니다.
- 버그나 비단순 분기에는 집중된 회귀 테스트 하나를 추가합니다. 레지스트리나
  생성 표현이 여러 개면 모듈 간 일치성 테스트를 추가합니다.
- 사용자 동작이 바뀌면 영문·한글 문서를 함께 갱신합니다.
- 사용자에게 보이는 변경은 `CHANGELOG.md`의 **Unreleased**에 기록합니다.

## 스키마와 생성 문서

Spec 필드, action, capability, 저널, 레이어 메타데이터를 바꾸면 체크인된
계약을 다시 생성해야 할 수 있습니다.

```bash
uv run python -m mudplot schema --out schemas/figure_spec.schema.json
uv run python -m mudplot capabilities > schemas/capabilities.json
uv run python -m mudplot docs --out docs/REFERENCE.md
uv run python scripts/check_schema_sync.py
```

생성 파일을 손으로 고치지 않습니다. 마지막 명령은 임시 디렉터리에서 모두
재생성하고 드리프트가 있으면 실패합니다.

## 데모와 대시보드

```bash
uv run python -m scripts.render_docs_demo
uv run python -m dashboard --out /tmp/mudplot-dashboard
uv run python -m dashboard serve
```

이 명령은 `docs/PLOT_GALLERY.md`와 등록된 모든 layer의 PNG·편집 가능한
spec도 재생성합니다. Gallery coverage는 `capabilities.LAYER_TYPES`와 정확히
일치해야 합니다. 데모 데이터는 seed를 고정한 합성 데이터여야 합니다.
화면 출력이 의도적으로 바뀐 경우가 아니면 재생성된 바이너리 자산을
커밋하지 않습니다.

입력·공유/비공유evidence·기존계약결정은 [review준비](docs/REVIEW_PREPARATION.md)에
정리했습니다. Syntheticfixture입력과범위있는결과receipt를구분하고raw환경/Temp로그나
미공개연구자료를게시하지마세요. 제한된masking검사가secret-free인증은아닙니다.

## Lock과 격리 build 검사

`uv.lock`은 checkout의 dev 환경을 재현하며 wheel의 선언 의존성 범위로 설치하는 모든
사용자 환경을 제한하지 않습니다. Fresh-install 버전과 build backend/전이 의존성 버전은
근거에서 구분하세요. Backend pin만으로 모든 환경의 byte-identical build를 보장하지 않습니다.

`scripts/check_wheel.py`의 기본 모드는 빠른 contents/core 검사입니다. Locked
dev/render 환경과 `uv`가 준비되어 있으면 다음 검사도 실행하세요:

```bash
uv run python scripts/check_wheel.py --render
```

Checkout 밖의 임시 prefix에 wheel을 offline 설치하여 기본/smart PNG,
smart-print SVG, 설치된 CLI와 JSON visual lint를 검사합니다. 활성 환경의
render 의존성을 사용하므로 fresh resolver/의존성 범위 검사는 아닙니다.
CI와 release build는 이 모드를 요구하며, core-only `-S` 검사는 계속 별도입니다.

비어 있는 출력 디렉터리에서 PEP 517 격리도 따로 확인하세요:

```bash
uv build --sdist --out-dir dist-isolated
uv build --wheel dist-isolated/mudplot-1.1.0.tar.gz --out-dir dist-isolated
```

Audit 설치는 별도 `UV_PROJECT_ENVIRONMENT`를 써서 기존 개발 환경을 덮어쓰지 마세요.
Source-tree editor는 matching checkout에서 실행하며 engine wheel 설치가 dashboard/
Rust source asset까지 설치한다는 뜻은 아닙니다.

## Release

검토를 거쳐 공식 `main` 브랜치에 반영된 커밋에서 새 `v*` 릴리스를 만드세요.
해당 커밋을 직접 가리키는 주석 태그(annotated tag)가 필요합니다. SSH나 GPG
서명 키는 필요하지 않습니다. 서명할 경우에는 GitHub가 서명을 검증해야 합니다.

병합한 뒤 릴리스할 정확한 `main` 커밋을 체크아웃하고 **Release qualification**을 한 번
실행합니다. 요청한 SHA가 실행 시점의 `main`과 다르거나 다른 브랜치면 전체 검사를 시작하지 않습니다.

```bash
gh workflow run qualify.yml --ref main -f candidate_sha="$(git rev-parse HEAD)"
gh run list --workflow qualify.yml --branch main --json databaseId,headSha,status,conclusion
```

SHA가 일치하는 실행을 `gh run watch RUN_ID --exit-status`로 확인하세요. Python 두 버전,
최소 의존성, Linux·Windows Rust가 모두 성공해야 합니다. 일반 `ci.yml`, 태그, 다른 커밋의
성공은 릴리스 근거가 아닙니다. 이미 통과한 후보는 다시 실행하지 않습니다. 태그에서는 전체
검사를 반복하지 않습니다. 새 러너에서 태그·버전과 최신 의존성 권고를 확인하고
브라우저·PGF·참고문헌 검사와 함께, 다른 디렉터리로 옮긴 예제 논문을 컴파일합니다.
`test-results-release-<sha>`에는 이 검사 결과가 들어 있습니다. 전체 JUnit 보고서는 해당 후보의
qualification 실행에서 받습니다. 태그 커밋을 `git archive`로 두 번 독립 추출해 배포 파일이 동일한지
비교하고, 설치한 wheel로 실제 렌더링을 확인합니다. PR 산출물과 작업 폴더의 테스트
보고서는 배포 파일에 넣지 않습니다. 검증된 커밋을 체크아웃하고 릴리스 노트를
체크아웃 밖에 저장한 뒤 실행하세요.

```bash
python -m scripts.check_release_source --check-qualification mud-the-developer/mudplot
uv run --locked python -m scripts.check_release_version vX.Y.Z
git -c tag.gpgSign=false tag --no-sign -a vX.Y.Z -F /tmp/mudplot-tag-message.txt
git push origin refs/tags/vX.Y.Z
```

기존 태그를 옮기거나 재사용하지 말고, 산출물을 교체하거나 직접 릴리스를 만들지
마세요. 워크플로는 산출물 검증과 빌드 출처 증명을 마친 뒤 태그의 주석을 릴리스
노트로 게시합니다. [릴리스 검증](SECURITY.ko.md#release-검증)을 참고하세요.

아키텍처는 [`DESIGN.md`](DESIGN.md), 우선순위 작업은
[`ROADMAP.md`](ROADMAP.md)를 참고하세요. 패치되지 않은 취약점은 public
issue가 아니라 [`SECURITY.ko.md`](SECURITY.ko.md)의 비공개 경로로 제보하세요.
