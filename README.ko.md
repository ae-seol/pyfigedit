# <img src="pyfigedit/static/mark.svg" width="42" align="absmiddle" alt=""> PyFigEdit

[![최신 릴리스](https://img.shields.io/github/v/release/ae-seol/pyfigedit?label=release&color=2563eb)](https://github.com/ae-seol/pyfigedit/releases/latest)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?logo=buymeacoffee&logoColor=181818)](https://buymeacoffee.com/ae_seol)
[English](README.md)

**AI가 그린 그래프를 직접 편집하고, 결과를 재현할 수 있는 Python 코드를 받으세요.**<br>
PyFigEdit은 Matplotlib 그래프 편집기이자 Codex 플러그인입니다. Python 스크립트나 Jupyter 노트북으로 그린 그래프의 선과 축을 마우스로 조정하세요. 3D 그래프를 회전하거나 여러 패널을 한 장의 논문 그림으로 구성할 수도 있습니다.

**여러 패널을 편집할 때는** 전체 그림에서 바꿀 선이나 축을 바로 클릭하세요. 지원되는 2D 그림에서는 바뀌지 않은 패널의 화면을 재사용합니다. 작업 공간이 더 필요하면 **Split by axes**로 행이나 축을 별도 탭에 열고, **Merge**로 변경 사항을 원본에 반영하세요.

**Codex로 설치하거나 업데이트하기**

~~~text
Install https://github.com/ae-seol/pyfigedit
~~~

업데이트할 때는 작업을 저장하고 편집기를 닫은 뒤 같은 한 줄을 다시 보내세요. [업데이트 안내](docs/guide.ko.md#설치와-업데이트)

<details>
<summary>Codex가 실행할 설치 절차</summary>

처음 설치할 때와 업데이트할 때 모두 [AGENTS.md](AGENTS.md)를 따릅니다. main의 최신 [install.py](https://github.com/ae-seol/pyfigedit/blob/main/install.py)를 임시 폴더에 받아 검토한 뒤 그곳에서 `python install.py --codex`를 실행합니다. 설치 프로그램이 기존 편집기와 플러그인, 스킬을 찾습니다. Git과 Python 3.10 이상, Codex CLI가 필요합니다.

</details>

## 사용 방법

`figure.png`를 만든 프로젝트에서 Codex에 아래처럼 요청하세요. 새 대화라면 그림을 그린 코드와 데이터를 함께 첨부하세요.

> `figure.png`를 그린 코드와 데이터를 PyFigEdit으로 옮겨서 열어 줘. 곡선, 축, 범례, 패널을 각각 편집할 수 있게 하고, 3D 그래프는 회전할 수 있게 해 줘.

**3D 그림이 평면으로 보이나요?** 2D로 투영하면 깊이 정보가 사라집니다. Codex에 “투영 전 XYZ 좌표와 카메라 설정을 찾아서 이 패널을 회전 가능한 3D로 다시 만들어 줘”라고 요청하세요.

![브라우저에서 열린 PyFigEdit 편집기에 시간에 따른 신호와 에너지 지도가 나란히 놓인 모습](docs/images/pyfigedit-page.png)

**원하는 대로 편집하세요.** 곡선을 클릭해 스타일을 바꾸고 범례를 끌어 옮겨 보세요. 직접 그린 범례는 선 끝이나 가운데 마커를 클릭해 각각 선택하세요. 패널을 더블클릭하면 원본 탭이 열립니다.

**File → Examples**에서 기본 예제 24개를 바로 열 수 있습니다. 2D는 **Traces**, 3D는 **Wave interference**로 시작해 보세요.

## 작동 방식

Codex가 [PyFigEdit 스킬](skills/pyfigedit/SKILL.md)로 검토된 코드와 데이터를 브라우저에서 바로 열어 곡선과 축, 범례를 하나씩 편집할 수 있게 합니다. “파일로만 변환해 줘”라고 하면 창을 열지 않고 재실행 검증을 마친 그림 함수(`figure.py`)와 데이터(`results.sqlite`)를 저장합니다. 편집기에서는 **Function + DB**로 두 파일을 ZIP에 묶을 수 있습니다.

**Ctrl+S**를 누르면 파일 다운로드 없이 현재 탭의 편집 상태와 미리보기가 **History → Pinned**에 고정됩니다. 다음에 다시 열 때도 보려면 **Save**로 `.pyfig.zip` 프로젝트를 저장하세요. **Export**에서는 PDF·SVG·PNG나 **Function + DB**를 선택할 수 있습니다.

<a name="codex-없이-실행"></a>

<details>
<summary><strong>Codex 없이 실행</strong></summary>

Python 3.10 이상과 브라우저가 필요합니다. Python 실행 명령이 `python3`이면 아래의 `python`을 바꿔 쓰세요.

~~~sh
git clone https://github.com/ae-seol/pyfigedit.git
cd pyfigedit
python install.py
python launch.py --demo measurements
~~~

편집기는 내 컴퓨터에서 실행됩니다. 접속 링크는 공유하지 말고 실행 전에 Python 코드를 확인하세요. Windows와 WSL 2의 Ubuntu 22.04에서 테스트했습니다. macOS는 호환성만 확인했고 실제 Mac과 Safari에서는 테스트하지 않았습니다.

</details>

[사용 안내](docs/guide.ko.md) · [Codex 설정](docs/codex-skill.md) · [출처와 라이선스](pyfigedit/DATA-NOTICES.md) · [검증 범위](docs/validation/README.md)
