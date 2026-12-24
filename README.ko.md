# <img src="pyfigedit/static/mark.svg" width="42" align="absmiddle" alt=""> PyFigEdit

[![최신 릴리스](https://img.shields.io/github/v/release/ae-seol/pyfigedit?label=release&color=2563eb)](https://github.com/ae-seol/pyfigedit/releases/latest)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?logo=buymeacoffee&logoColor=181818)](https://buymeacoffee.com/ae_seol)
[English](README.md)

**이미 그린 Matplotlib 그래프를 직접 편집하고 Python 코드로 재현하세요.**

범례를 끌어 옮기고 축 범위를 조정하거나 선을 클릭해 점선으로 바꿔 보세요. PyFigEdit은 Python 스크립트와 Jupyter 노트북으로 만든 그래프를 내 컴퓨터의 브라우저에서 편집하는 도구입니다. 원본 코드는 그대로 두고 수정한 그림을 재현할 함수와 데이터를 함께 내보낼 수 있습니다.

**Jupyter에 이미 그린 그림이 있나요?** [노트북 환경에 PyFigEdit을 설치](docs/guide.ko.md#내-그림-편집하기)한 뒤 기존 `fig` 객체를 여세요.

~~~python
import pyfigedit as pfe
editor = pfe.edit(fig)
~~~

![브라우저에서 열린 PyFigEdit 편집기에 시간에 따른 신호와 에너지 지도가 나란히 놓인 모습](docs/images/pyfigedit-page.png)

<a name="codex-없이-실행"></a>

## Python으로 실행하기

Python 3.10 이상과 브라우저로 실행할 수 있습니다. Codex는 선택 사항입니다. 환경에 따라 `python3`을 사용하세요.

~~~sh
git clone https://github.com/ae-seol/pyfigedit.git
cd pyfigedit
python install.py
python launch.py --demo measurements
~~~

내 그림을 편집하려면 **Open**에서 Python 스크립트나 노트북을 입력 파일과 함께 여세요. 실행 전에 코드를 확인하고 접속 링크는 비공개로 유지하세요. [운영체제별 검증 범위](docs/guide.md#where-weve-tested-pyfigedit)

## 편집과 내보내기

**여러 패널을 편집할 때는** 패널을 더블클릭해 원본 탭을 여세요. **Split by axes**로 행이나 축을 별도 탭에서 편집하고 **Merge**로 변경 사항을 반영할 수 있습니다. 직접 그린 범례는 선 끝이나 가운데 마커를 클릭해 선택하세요.

**File → Examples**에서 기본 예제 24개를 바로 열 수 있습니다. 2D는 **Traces**, 3D는 **Wave interference**로 시작해 보세요.

**Export → Function + DB**로 내보낸 ZIP에는 `figure.py`와 `results.sqlite`가 들어 있습니다. 저장된 데이터로 함수를 실행하면 수정한 그림을 다시 그릴 수 있습니다. [Python 예제](docs/guide.ko.md#코드와-수치로-다시-그리기)

**Ctrl+S**를 누르면 파일 다운로드 없이 현재 탭의 편집 상태와 미리보기가 **History → Pinned**에 고정됩니다. 다음에 다시 열 때도 보려면 **Save**로 `.pyfig.zip` 프로젝트를 저장하세요. **Export**에서는 PDF·SVG·PNG를 선택할 수 있습니다.

## Codex 플러그인 사용하기 (선택 사항)

편집기와 [스킬](skills/pyfigedit/SKILL.md), 플러그인을 설치하거나 업데이트하려면 아래 문장을 Codex에 보내세요.

~~~text
Install https://github.com/ae-seol/pyfigedit
~~~

업데이트할 때는 작업을 저장하고 편집기를 닫은 뒤 같은 한 줄을 다시 보내세요. [업데이트 안내](docs/guide.ko.md#설치와-업데이트)

<details>
<summary>Codex가 실행할 설치 절차</summary>

처음 설치할 때와 업데이트할 때 모두 [AGENTS.md](AGENTS.md)를 따릅니다. main의 최신 [install.py](https://github.com/ae-seol/pyfigedit/blob/main/install.py)를 임시 폴더에 받아 검토한 뒤 그곳에서 `python install.py --codex`를 실행합니다. 설치 프로그램이 기존 편집기와 플러그인, 스킬을 찾습니다. Git과 Python 3.10 이상, Codex CLI가 필요합니다.

</details>

### AI가 그린 그래프를 편집 가능한 그림으로 바꾸기

`figure.png`를 만든 프로젝트에서 Codex에 요청하거나 원본 코드와 데이터를 함께 첨부하세요. PNG만으로는 곡선이나 축을 개별 요소로 편집할 수 없습니다.

> 원래 코드와 데이터로 `figure.png`를 PyFigEdit에서 편집할 수 있게 열어 줘. 범례는 내가 옮기고 선 스타일도 직접 바꿀게. 3D 그래프는 회전할 수 있게 해 줘.

**3D 그림이 평면으로 보이나요?** 2D로 투영하면 깊이 정보가 사라집니다. Codex에 “투영 전 XYZ 좌표와 카메라 설정을 찾아서 이 패널을 회전 가능한 3D로 다시 만들어 줘”라고 요청하세요.

[사용 안내](docs/guide.ko.md) · [Codex 설정](docs/codex-skill.md) · [출처와 라이선스](pyfigedit/DATA-NOTICES.md) · [검증 범위](docs/validation/README.md)
