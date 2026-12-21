# PyFigEdit 사용 안내

[처음으로](../README.ko.md) · [English](guide.md) · [예제 ZIP](https://github.com/ae-seol/pyfigedit/releases/download/v0.4.1/PyFigEdit-examples-24.zip)

## 저장된 그림에서 시작하기

[설치](../README.ko.md#codex-없이-실행)를 마친 뒤 저장소 폴더에서 아래 명령을 실행하세요. Windows에서는 `PyFigEdit.cmd`로 편집기를 열고 **Open**에서 [예제 프로젝트](../examples/page/figure-1.pyfig.zip)를 선택해도 됩니다. 프로젝트 자체는 압축을 풀지 마세요.

~~~sh
python install.py --check
python launch.py examples/page/figure-1.pyfig.zip
~~~

1. **Trace**와 **Map** 탭에서 Python 코드를 확인하고 **Figure 1**으로 돌아와 **Run linked figures**를 누르세요. 두 패널은 각각 별도 탭의 데이터를 사용합니다.
2. 왼쪽 패널을 더블클릭하고 **Model** 곡선을 선택하세요. **Line style**에서 점선을 고른 뒤 **Figure 1**으로 돌아와 바뀐 선을 확인하세요.
3. 오른쪽 지도를 더블클릭하고 **Layers → Image 1**에서 **3D surface**를 선택하세요. 그림을 드래그해 시점을 바꿔 보세요. 원래 지도로 돌아가려면 **2D**를 선택하세요.
4. **Save** 옆 화살표에서 **Save all tabs**로 저장한 뒤 다시 열어 보세요. 완성본은 **Export**에서 PDF로 내보내 [예제 PDF](../examples/page/figure-1.pdf)와 비교할 수 있습니다.

![같은 에너지 지도를 3D로 전환한 화면](images/pyfigedit-surface.png)

## 다른 예제 둘러보기

상단 **Examples**에서 바로 열거나, [예제 묶음](https://github.com/ae-seol/pyfigedit/releases/download/v0.4.1/PyFigEdit-examples-24.zip)의 바깥쪽 ZIP만 풀고 개별 `.pyfig.zip`을 여세요.

| 예제 | 해 볼 일 |
| --- | --- |
| **05 Traces** | Sensor A를 선택하고 **Line style**과 **Shape**에서 선과 마커를 바꿉니다. |
| **10 Wave interference** | **D**를 눌러 X를 −3부터 2까지, Y를 2부터 3까지로 설정하고 Z에 **Fit visible X / Y**를 적용합니다. |
| **Code transfer → Research papers → Field sweep** | **Original figure**와 **Edited figure**를 비교합니다. **Generated code → Jump to edits**로 변경한 부분을 찾고 **Try it yourself → Run edited**에서 직접 편집합니다. 실행 직후 한 번 실행 취소하면 원본으로 돌아갑니다. |

논문 예제를 공유할 때는 **Sources & licenses**에서 원저자, 출처, 이용 조건, 변경 내역을 확인하세요. [예제별 고지](../pyfigedit/DATA-NOTICES.md)에 자세히 정리했습니다.

## 내 그림 편집하기

- **데이터 파일**을 열면 표나 배열을 먼저 확인할 수 있습니다. X와 Y 열, 단위, 그룹 구분을 확인하고 **Create figure**를 누르세요.
- **Python 파일이나 노트북**은 입력 자료와 함께 엽니다. 노트북에서는 필요한 셀만 고르고 **Review Python**으로 순서를 확인하세요. 코드는 내 계정 권한으로 실행됩니다. 신뢰할 수 있는 코드만 실행하세요.
- **이미 그린 Matplotlib 그림**이 있다면 해당 Python 환경에 이 저장소를 `python -m pip install -e ".[tables]"`로 설치한 뒤 아래처럼 열 수 있습니다. `fig`는 기존 Matplotlib Figure입니다.

~~~python
import pyfigedit as pfe

editor = pfe.edit(fig, block=False)
~~~

## 코드와 수치로 다시 그리기

**Export → Function + DB**로 내보낸 ZIP을 풀고 `figure.py`와 `results.sqlite`를 같은 폴더에 놓으세요. [예제 결과 ZIP](../examples/page/figure-1_results.zip)으로도 시험할 수 있습니다. 코드를 검토한 뒤 해당 폴더에서 PyFigEdit을 설치한 Python으로 다음 코드를 실행하세요.

~~~python
from figure import make_figure

fig = make_figure("results.sqlite")
fig.savefig("paper.pdf")
~~~

데이터베이스에는 가려진 계열이나 마스크가 적용된 값도 들어갈 수 있습니다. 공유 전에 확인하세요. 편집기 접속 링크는 비공개로 유지하고 **File → Quit editor**로 서버를 종료하세요.

## 설치와 업데이트

처음 설치할 때와 업데이트할 때 모두 아래 문장을 Codex에 보내세요. Git, Python 3.10 이상, Codex CLI가 필요합니다. 업데이트 전에는 작업을 저장하고 **File → Quit editor**로 편집기를 닫으세요.

~~~text
https://github.com/ae-seol/pyfigedit 저장소의 main에서 최신 install.py만 임시 폴더에 받아 검토한 뒤 python install.py --codex 명령으로 PyFigEdit을 설치하거나 업데이트해 줘.
~~~

- 처음에는 Codex 홈의 `tools/pyfigedit` 폴더에 설치합니다. 이미 0.4.0 이상을 Codex와 함께 설치했다면 스킬의 설치 기록을 확인하고 원래 위치에서 업데이트합니다. 기존 설치 폴더 이름은 달라도 됩니다.
- 공식 저장소의 main을 확인하고 편집기, 플러그인, 스킬을 함께 검사합니다. 같은 버전과 설치 상태가 확인되면 재설치를 건너뜁니다. 개인 프로젝트와 글꼴, 설정은 유지합니다.
- 등록된 소스 ZIP은 기존 파일이 공개한 버전과 일치할 때 Git으로 관리하도록 전환합니다. 소스나 스킬을 직접 수정했다면 업데이트를 중단합니다. 수정본을 따로 보관하고 변경 사항을 확인하세요.
- 저장소 폴더에서 직접 실행할 때는 `python install.py --codex` 명령을 사용하세요. 0.4.0의 설치 프로그램에는 업데이트 기능이 없으므로 첫 업데이트에는 위 문장을 사용하세요. 편집기를 실행할 때는 업데이트를 확인하지 않습니다.

새 대화에서 “방금 만든 그림을 PyFigEdit으로 열어 줘”라고 요청하세요. 도구가 보이지 않으면 Codex를 다시 시작하세요. 설치한 폴더는 그대로 두세요.

[설치와 문제 해결](codex-skill.md) · [데이터 처리](workflow.md) · [논문 지면과 패널 배치](publication.md) · [글꼴과 스타일](styles.md) · [검증 범위](validation/README.md)
