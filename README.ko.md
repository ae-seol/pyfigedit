# <img src="pyfigedit/static/mark.svg" width="42" align="absmiddle" alt=""> PyFigEdit

[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?logo=buymeacoffee&logoColor=181818)](https://buymeacoffee.com/ae_seol)
[English](README.md) · [사용 안내](docs/guide.ko.md) · [설치와 업데이트](docs/guide.ko.md#설치와-업데이트)

**이미 그린 Matplotlib 그래프를 직접 편집하고 Python 코드로 재현하세요.**

AI에게 매번 다시 요청할 필요 없이 범례를 끌어 옮기고 축 범위를 조정하거나 선을 클릭해 점선으로 바꿔 보세요. PyFigEdit은 Python 스크립트와 Jupyter 노트북으로 만든 그래프를 내 컴퓨터의 브라우저에서 엽니다. 원본 코드는 그대로 유지됩니다.

## 쉽게 시작하기

**1. AI 에이전트에게 설치를 요청하세요.** 내 컴퓨터에서 명령을 실행할 수 있는 코딩 에이전트에 아래 문장을 보내세요. Codex에서는 같은 문장으로 플러그인도 업데이트할 수 있습니다.

~~~text
Install https://github.com/ae-seol/pyfigedit
~~~

**2. 그림을 편집할 수 있게 열어 달라고 하세요.** 원래 프로젝트에서 요청하거나 코드와 데이터를 첨부하세요. 아래 예시의 `figure.png`는 내 파일명으로 바꿔 주세요.

~~~text
figure.png를 그린 Python 코드와 데이터로 PyFigEdit에서 그림을 열어 줘. 곡선과 축, 범례는 내가 직접 편집할게.
~~~

**3D 그림이 평면으로 보이나요?** PNG나 이미 2D로 투영된 그림만으로는 깊이를 복원할 수 없습니다. 원래 XYZ 좌표와 카메라 설정을 함께 사용하세요.

**Jupyter에 이미 그린 그림이 있나요?** [노트북 환경에 설치](docs/guide.ko.md#내-그림-편집하기)한 뒤 Matplotlib `fig` 객체를 여세요. 원래 3D 축이 있다면 깊이가 유지됩니다.

~~~python
import pyfigedit as pfe
editor = pfe.edit(fig)
~~~

**Export → Notebook + DB**로 내보내면 Jupyter에서 패널마다 함수를 실행하고 그 아래에 그림을 볼 수 있습니다. [예제 미리보기](examples/notebook/figure.ipynb) · [노트북과 데이터 받기](examples/notebook/figure_notebook.zip)

![시간에 따른 신호와 에너지 지도를 한 페이지에서 편집하는 PyFigEdit 화면](docs/images/pyfigedit-page.png)

**Save**로 프로젝트를 저장해 나중에 다시 편집하세요. **Export → Function + DB**로 함수와 데이터를 내보내면 [Python으로 수정한 그림을 재현](docs/guide.ko.md#코드와-수치로-다시-그리기)할 수 있습니다. PDF·SVG·PNG로도 저장할 수 있습니다.

<a name="codex-없이-실행"></a>

<details>
<summary><strong>Python으로 직접 실행하기</strong></summary>

Python 3.10 이상과 브라우저만 있으면 에이전트나 Codex 플러그인 없이도 쓸 수 있습니다. 환경에 따라 `python3`을 사용하세요.

~~~sh
git clone https://github.com/ae-seol/pyfigedit.git
cd pyfigedit
python install.py
python launch.py --demo measurements
~~~

**Open**에서 내 스크립트나 노트북을 입력 파일과 함께 여세요. 실행 전에 코드를 확인하고 접속 링크는 비공개로 유지하세요. **File → Examples**에서 기본 예제 24개를 열어 볼 수 있습니다.

</details>

<details>
<summary><strong>AI가 그린 그래프를 편집 가능한 그림으로 바꾸기</strong></summary>

PNG만으로는 곡선과 축을 개별 요소로 편집할 수 없습니다. 에이전트에게 프로젝트에서 그림을 만든 코드와 데이터를 찾아 달라고 요청하세요.

여러 패널이 있는 그림은 곡선을 바로 편집하거나 **Split by axes**로 나눠 편집한 뒤 **Merge**로 합치세요. **Ctrl+S**는 편집 상태와 미리보기를 **History**에 고정합니다. 프로젝트로 보관하려면 **Save**를 사용하세요.

</details>

<details>
<summary><strong>Codex 플러그인 설치와 업데이트</strong></summary>

선택 사항인 플러그인과 [스킬](skills/pyfigedit/SKILL.md)을 설치하려면 Git, Python 3.10 이상, Codex CLI가 필요합니다. 업데이트 전에는 작업을 저장하고 편집기를 닫으세요. Codex는 [AGENTS.md](AGENTS.md)에 따라 `main`의 최신 설치 프로그램을 임시 폴더에서 확인합니다. [업데이트 안내](docs/guide.ko.md#설치와-업데이트)

</details>

[운영체제별 검증](docs/guide.md#where-weve-tested-pyfigedit) · [출처와 라이선스](pyfigedit/DATA-NOTICES.md) · [검증 범위](docs/validation/README.md)
