# <img src="pyfigedit/static/mark.svg" width="42" align="absmiddle" alt=""> PyFigEdit

[![Version](https://img.shields.io/badge/version-v0.4.1-2563eb)](https://github.com/ae-seol/pyfigedit/releases/tag/v0.4.1)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?logo=buymeacoffee&logoColor=181818)](https://buymeacoffee.com/ae_seol)
[English](README.md)

**AI가 그린 그래프에서 범례만 살짝 옮기고 싶나요?**<br>
PyFigEdit은 Matplotlib 그래프 편집기이자 Codex 플러그인입니다. 마우스로 범례를 옮기고 축 범위나 선 색을 직접 바꾼 뒤, 수정된 Python 코드와 데이터를 내보내세요.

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

새 Codex 대화에 그림을 첨부하고 이렇게 요청하세요.

> Transfer figure.png and open PyFigEdit.

PNG는 이미지 한 장으로 열립니다. 선과 범례를 각각 편집하거나 3D 카메라를 움직이려면 그림을 그린 코드와 데이터도 함께 첨부하세요.

<details>
<summary>어떤 변환을 테스트했나요?</summary>

- PNG를 이미지 레이어로 열고 배치와 내보내기 확인
- Python·Matplotlib 그림에서 연결 데이터, 인셋, 여러 범례, 서브플롯 편집
- 투영 전 XYZ 좌표와 벡터 성분, 카메라 설정으로 3D 궤적과 비균일한 벡터장 변환
- 여러 탭을 포함한 페이지와 프로젝트를 Windows와 WSL의 Ubuntu에서 편집하고 다시 열기

평면으로 투영한 그림에서는 투영 직전의 수치 자료가 필요합니다. 자세한 내용은 [변환 안내](skills/pyfigedit/references/authoring.md)를 참고하세요.

</details>

기본 예제 `examples/page/figure-1.pyfig.zip`을 열어 보거나 [Codex 없이 실행](#codex-없이-실행)해도 됩니다.

![시간에 따른 신호와 에너지 지도를 폭 178 mm의 한 페이지에 배치한 PyFigEdit 화면](docs/images/pyfigedit-page.png)

[편집용 프로젝트](examples/page/figure-1.pyfig.zip) · [PDF](examples/page/figure-1.pdf) · [Python 함수와 SQLite](examples/page/figure-1_results.zip)

**Trace**와 **Map** 탭에서 코드를 확인하고 페이지로 돌아와 **Run linked figures**를 누르세요. 오른쪽 지도를 더블클릭하면 원본 탭이 열립니다. **Layers → Image 1**에서 **3D surface**를 선택하고 **Camera**를 켠 뒤 그림을 드래그하면 시점을 바꿀 수 있습니다.

- **Save**는 편집 이력과 함께 프로젝트를 저장합니다. **Export → Function + DB**로 받은 `figure.py`와 `results.sqlite`가 있으면 분석을 다시 돌리지 않고 그림을 재현할 수 있습니다.
- **File → Examples**에는 3D 예제 7개를 포함해 총 24개가 있습니다. **Code transfer**에서는 논문 저자의 코드 5건을 직접 실행하고 편집 전후의 그림과 생성된 코드를 비교할 수 있습니다.

## Codex 없이 실행

Python 3.10 이상과 브라우저가 필요합니다. Python 실행 명령이 `python3`이면 아래의 `python`을 바꿔 쓰세요.

~~~sh
git clone https://github.com/ae-seol/pyfigedit.git
cd pyfigedit
python install.py
python launch.py examples/page/figure-1.pyfig.zip
~~~

편집기는 내 컴퓨터에서 실행됩니다. 접속 링크는 공유하지 말고 실행 전에 Python 코드를 확인하세요. Windows와 WSL 2의 Ubuntu 22.04에서 테스트했습니다. macOS는 호환성만 확인했고 실제 Mac과 Safari에서는 테스트하지 않았습니다.

[사용 안내](docs/guide.ko.md) · [Codex 설정](docs/codex-skill.md) · [예제 내려받기](https://github.com/ae-seol/pyfigedit/releases/download/v0.4.1/PyFigEdit-examples-24.zip) · [출처와 라이선스](pyfigedit/DATA-NOTICES.md) · [검증 범위](docs/validation/README.md)
