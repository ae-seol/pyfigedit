# PyFigEdit 사용 안내

[쉽게 시작하기](../README.ko.md#쉽게-시작하기) · [English](guide.md) · [설치와 업데이트](#설치와-업데이트)

## 저장된 그림에서 시작하기

[설치](../README.ko.md#codex-없이-실행)를 마친 뒤 저장소 폴더에서 아래 명령을 실행하세요. Windows에서는 `PyFigEdit.cmd`로 편집기를 열고 **Open**에서 [예제 프로젝트](../examples/page/figure-1.pyfig.zip)를 선택해도 됩니다. 프로젝트 자체는 압축을 풀지 마세요.

~~~sh
python install.py --check
python launch.py examples/page/figure-1.pyfig.zip
~~~

1. **Trace**와 **Map** 탭에서 Python 코드를 확인하고 **Figure 1**으로 돌아와 **Run linked figures**를 누르세요. 두 패널은 각각 별도 탭의 데이터를 사용합니다.
2. 왼쪽 패널을 더블클릭하고 **Model** 곡선을 선택하세요. **Line style**에서 점선을 고른 뒤 **Figure 1**으로 돌아와 바뀐 선을 확인하세요.
3. 오른쪽 지도를 더블클릭하고 **Layers → Image 1**에서 **3D surface**를 선택하세요. **Camera**를 켜고 그림을 드래그해 시점을 바꿔 보세요. 원래 지도로 돌아가려면 **2D**를 선택하세요.
4. **Ctrl+S**(Mac에서는 **Cmd+S**)로 현재 탭의 편집 상태와 미리보기를 **History → Pinned**에 고정하세요. 고정한 미리보기를 누르면 현재 데이터에 그때의 편집 상태가 적용됩니다. 자동 이력 100단계와 최근 미리보기 8개가 교체돼도 고정한 항목은 유지됩니다.
5. 편집기를 닫은 뒤에도 체크포인트를 남기려면 **Save** 옆 화살표에서 **Save all tabs**로 프로젝트를 저장하세요. 현재 탭과 연결된 원본만 저장하려면 **Ctrl+Shift+S**를 누르세요. 완성한 그림은 **Export**에서 PDF로 내보내 [예제 PDF](../examples/page/figure-1.pdf)와 비교할 수 있습니다.

마우스 휠 버튼을 누르고 있는 동안에는 선, 핸들, 3D 축 위에서도 **Pan (H)**이 우선합니다. 버튼을 놓으면 이전 도구로 돌아갑니다. 휠을 굴려 확대하고 잠깐 멈추면 보이는 영역을 고해상도로 다시 그립니다. 비트맵 자체의 해상도에는 원본 픽셀 수의 한계가 있습니다.

## 실제 데이터 점에 좌표 붙이기

2D 그래프에서 **Annotate → Point label**을 선택하세요. 커서를 곡선이나 산점도 근처에 놓고 **Shift**를 누르면 가장 가까운 실제 데이터 점에 링이 나타납니다. 좌표를 확인하고 Shift를 누른 채 클릭하세요. Shift를 놓고 클릭하면 커서 위치에 좌표를 붙입니다.

거리는 화면에서 재며 표시 중인 데이터 점만 후보가 됩니다. 피크를 표시하려면 원하는 꼭짓점이 선택됐는지 링과 좌표로 확인하세요. 도구 모음의 자석은 도형과 글자의 정렬을 제어합니다.

## 큰 그림을 나눠 편집하기

**Split by axes → One tab per axis**를 선택하면 축마다 탭을 만들고 첫 탭과 전체 페이지를 나란히 엽니다. 탭 수가 부족하면 남은 공간에 맞춰 여러 축을 묶습니다. 나머지 탭은 열 때 그립니다. 축이 하나이고 객체가 여러 개라면 **Split objects**로 나눌 수 있습니다.

격자 배치에서는 **One tab per row**를 선택하면 화면에서 같은 행에 놓인 축이 한 탭으로 묶입니다. 미리보기의 번호를 확인하고, 높이가 다른 패널은 드래그해서 직접 묶으세요. 그림 전체가 공유하는 범례는 한 탭에만 들어갑니다. **Exclude**로 제외한 객체는 원본에만 남습니다.

Figure 좌표에 `Line2D`로 선과 마커를 따로 그린 범례는 선 끝이나 마커 중심을 눌러 선택하세요. **Marker → Border width**에서 테두리 두께를 바꾸고 **Position**에서 위치를 조절합니다. Shift를 누르고 글자까지 추가 선택하면 함께 옮길 수 있습니다. 본문 곡선의 좌표는 유지됩니다. 일반 Matplotlib 범례는 기존 범례 도구로 편집합니다.

1. 그림을 실행하고 상단 **Split by axes**를 누르세요. 처음에는 **Tabs (0)**입니다. 미리보기 주변 여백에서 드래그해 함께 둘 축, 제목, 색상 막대와 범례를 감싸세요. **+**에서 개별 객체를 선택하거나 남은 축을 한 탭씩 만들 수 있습니다. 한 축 안에서 선이나 범례를 따로 두려면 Layers의 **Open as windowed view**를 사용하세요.
2. 그림 위의 제목과 글자도 축과 함께 감싸거나 원하는 축이나 탭 위로 끌어 놓으세요. 따로 두면 전체 페이지에 표시됩니다. 글자 옆 ×를 누르면 페이지로 돌아갑니다. **Reset groups**로 묶음을 초기화할 수 있습니다.
3. **Create page and tabs**를 누르면 왼쪽에서 소스 탭을 편집하고 오른쪽에서 원래 배치대로 조립한 페이지를 확인할 수 있습니다. 탭 목록은 마우스 휠로 옮깁니다. 각 탭은 열 때 실행됩니다. 빈 페이지로 시작하려면 **Keep page layout**을 해제하세요. 기존 페이지에서는 **Split by axes**로 연결된 소스를 나란히 엽니다.
4. 범례를 선택하고 **Ungroup legend entries** 또는 **Ctrl+Shift+G**를 누르면 기호와 문구가 항목별로 묶여 독립적으로 이동합니다. **Entry font**는 범례 항목의 글꼴입니다. 여러 항목의 글꼴은 한 줄에 하나씩 지정할 수 있습니다.
5. **Ctrl+C**는 선택한 객체를 배치 그대로 투명 PNG로 복사합니다. 글자를 입력하는 중에는 텍스트 복사가 우선합니다.

분할 화면은 열린 창 수가 표시된 상단 탭 하나에 묶입니다. 새 그림을 열었다가 묶음 탭으로 돌아오면 배치와 분할 비율이 복원됩니다. 닫은 창은 **Layers → Open as windowed view**로 다시 여세요.

**Merge → Merge edits into one figure**는 분해한 탭의 편집과 배치를 원본 객체에 반영합니다. **Undo split**은 원본으로 돌아갑니다. 같은 세션에서 **Redo split**으로 분해 탭을 다시 열 수 있습니다. 이력과 분해 구성을 파일에 보관하려면 합치기 전에 **Save all**로 저장하세요. 원본과 다른 Python 함수, 추가한 패널, 같은 소스를 여러 번 배치한 레이아웃은 **Export → Function + DB**로 통합합니다.

이동 가능한 객체를 선택하고 **Properties → Precise position**을 여세요. 기준을 그림으로 두거나 다른 객체의 모서리 또는 중심으로 바꾸고 mm, pt, % 단위로 지정합니다. X는 오른쪽, Y는 아래쪽이 양수입니다. 지정한 간격은 한 번 적용됩니다. **File → Close all tabs…**에서는 전체 저장 또는 저장 없이 닫기를 선택할 수 있습니다.

3D 패널에서 클릭으로 경로·점·화살표 묶음을 고르고 드래그로 패널을 옮깁니다. **Camera**를 켜면 드래그로 회전합니다. 다시 누르거나 Esc를 누르면 이동으로 돌아갑니다. 같은 위치를 다시 클릭하면 겹친 객체가 차례로 선택됩니다. 위치와 벡터 성분을 보존한 벡터장은 화살표 길이, 머리 비율, 기준점, 균일 길이를 조절할 수 있습니다.

**Axis limits**에서 축마다 Linear, Log, SymLog를 선택하세요. 2D 숫자 축은 Logit과 Asinh도 지원합니다. Log에는 양수만 나타납니다. 0을 지나는 자료라면 SymLog의 선형 구간을 설정하세요. 3D 비선형 축은 지원하는 Matplotlib 버전에서만 표시됩니다. 스케일을 바꾸면 축을 다시 그리므로 대형 그림은 시간이 더 걸릴 수 있습니다.

### 3D 변환 확인

변환할 때 2D 투영의 흔적을 발견하면 해당 축과 확인 방법을 안내합니다. 자동 감지는 일부 도형을 놓치거나 일반 2D 그림을 의심할 수 있습니다. 3D여야 하는 축에 고유한 `gid`를 지정하고 `pyfigedit.freeze(fig, out="converted", require_3d=["walk", "field"])`를 사용하면 해당 3D 축이 빠진 경우 저장을 중단합니다. `require_3d=True`는 3D 축이 하나 이상인지 확인합니다.

깊은 변환에는 투영 직전의 XYZ 경로 또는 위치와 UVW 벡터, 카메라가 필요합니다. `pyfigedit.from_spatial_data(paths=..., fields=..., cameras=...)`나 지원하는 정적 Plotly 3D Figure를 사용하세요. Plotly의 카메라 구도와 스타일은 다시 확인하세요. 평면 그림만으로 원래 깊이를 확정할 수 없습니다.

![같은 에너지 지도를 3D로 전환한 화면](images/pyfigedit-surface.png)

## 다른 예제 둘러보기

**File → Examples**에서 예제 24개를 바로 열어 보세요. [논문 그림 예제](../examples/page/figure-1.pyfig.zip)는 압축을 풀지 않고 **Open**에서 선택하세요.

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

## Jupyter 노트북으로 내보내기

**Export → Notebook + DB**를 선택하세요. ZIP을 풀고 `figure.ipynb`와 `results.sqlite`를 같은 폴더에 둡니다. Jupyter에서 그 폴더를 작업 디렉터리로 사용하면 경로를 바꾸지 않고 실행할 수 있습니다. [두 패널 예제](../examples/notebook/figure.ipynb)는 NumPy와 Matplotlib으로 실행됩니다. [노트북과 데이터 받기](../examples/notebook/figure_notebook.zip)

열면 각 패널의 미리보기가 보입니다. 첫 셀에서 패키지를 불러온 뒤 **Figure1.(a)** 같은 제목 아래에서 함수 정의와 실행 셀을 차례로 실행하세요. 바로 아래에 그림이 표시됩니다. **Run All**로 전체를 실행할 수도 있습니다.

한 그래프의 이중 축, 내장 인셋과 컬러바는 함께 표시됩니다. 여러 탭으로 조립한 페이지는 원본 탭별 그래프를 한 번씩 내보냅니다. 조립한 지면 전체를 재현하려면 **Function + DB**를 사용하세요. 두 방식 모두 마지막으로 실행에 성공한 상태를 사용합니다. 숨긴 계열도 데이터베이스에 포함될 수 있으니 공유 전에 확인하세요.

Python에서 편집기를 열어 둔 상태라면 아래 예시로 기본 탭을 내보낼 수도 있습니다. 기존 ZIP을 덮어쓰지 않도록 새 파일명을 사용하세요.

~~~python
from pathlib import Path
Path("figure_notebook.zip").write_bytes(editor.export_notebook())
~~~

실제 3D 축은 XYZ 좌표와 카메라 설정으로 다시 그립니다. 노트북에 저장된 미리보기는 정지 이미지입니다. Jupyter에서 직접 회전하려면 대화형 Matplotlib 백엔드로 실행하세요. 2D로 투영된 좌표만 있으면 깊이를 복원할 수 없습니다.

### 내보낸 코드의 숫자 정밀도

배치 좌표는 소수점 아래 네 자리까지 보여 줍니다. DPI는 원본 그림의 설정을 따르며 직접 지정한 소수 DPI도 유지합니다. 반올림으로 패널 위치나 축 범위가 바뀔 수 있는 경우 `view(...)`가 `results.sqlite`에서 정확한 값을 읽습니다. 괄호 안의 숫자 하나를 바꾸면 그 좌표만 새 값으로 적용됩니다. 측정 데이터와 3D 카메라 설정은 원래 정밀도를 유지합니다.

Matplotlib `streamplot`의 유선 경로, 색상에 쓰인 수치, 기본 화살표의 양 끝 좌표도 저장됩니다. 그림 크기를 바꿔도 화살표는 Matplotlib 객체로 다시 그려집니다. 유선을 새로 계산하려면 원본 벡터장을 보관하세요.

## 코드와 수치로 다시 그리기

**Export → Function + DB**로 내보낸 ZIP을 풀고 `figure.py`와 `results.sqlite`를 같은 폴더에 놓으세요. [예제 결과 ZIP](../examples/page/figure-1_results.zip)으로도 시험할 수 있습니다. 코드를 검토한 뒤 해당 폴더에서 PyFigEdit을 설치한 Python으로 다음 코드를 실행하세요.

~~~python
from figure import make_figure

fig = make_figure("results.sqlite")
fig.savefig("paper.pdf")
~~~

데이터베이스에는 가려진 계열이나 마스크가 적용된 값도 들어갈 수 있습니다. 공유 전에 확인하세요. 편집기 접속 링크는 비공개로 유지하고 **File → Quit editor**로 서버를 종료하세요.

## 설치와 업데이트

**Python으로 실행하기** — [저장소를 내려받아](../README.ko.md#codex-없이-실행) 해당 폴더에서 `python install.py`로 설치하고 `python install.py --check`로 확인하세요. Jupyter에서는 [기존 그림을 여는 방법](#내-그림-편집하기)을 참고하세요.

### Codex 연동 (선택 사항)

처음 설치할 때와 업데이트할 때 모두 아래 문장을 Codex에 보내세요. Git, Python 3.10 이상, Codex CLI가 필요합니다. 업데이트 전에는 작업을 저장하고 **File → Quit editor**로 편집기를 닫으세요.

~~~text
Install https://github.com/ae-seol/pyfigedit
~~~

- Codex는 공식 저장소 `main`의 [최신 설치 프로그램](https://raw.githubusercontent.com/ae-seol/pyfigedit/main/install.py)을 사용합니다. 처음에는 Codex 홈의 `tools/pyfigedit`에 설치하고, 이미 설치했다면 스킬의 설치 기록에서 원래 폴더를 찾습니다.
- 설치 프로그램은 Git 커밋을 비교하므로 릴리스 번호가 같아도 새 변경 사항을 반영합니다. 편집기와 플러그인, 스킬이 최신 상태이고 검사를 통과하면 재설치를 건너뜁니다. 편집기를 열 때는 업데이트를 확인하지 않습니다.
- 등록된 소스 ZIP은 기존 파일이 공개한 버전과 일치할 때 Git으로 관리하도록 전환합니다. 소스나 스킬을 직접 수정했다면 업데이트를 중단합니다. 수정본을 따로 보관하고 변경 사항을 확인하세요.
- 직접 업데이트하려면 위의 설치 프로그램을 임시 폴더에 받아 검토한 뒤 그곳에서 `python install.py --codex`를 실행하세요. 기존 설치 폴더에서 `python install.py --codex --check`를 실행하면 업데이트 없이 설치 상태만 검사합니다.

새 대화에서 “방금 만든 그림을 PyFigEdit으로 열어 줘”라고 요청하세요. 도구가 보이지 않으면 Codex를 다시 시작하세요. 설치한 폴더는 그대로 두세요.

다른 그림과 비교할 때는 “이 그림도 같은 창에 새 탭으로 추가해 줘”라고 요청하세요. 에이전트가 첫 번째 창의 비공개 링크를 `open_figure`의 `window`에 전달합니다. 편집 내용과 실행 취소 기록은 탭마다 유지됩니다. 명령줄에서는 `python launch.py link second.py --window "<비공개 링크>"`를 사용합니다. `#` 뒤의 값까지 포함한 링크는 외부에 공유하지 마세요.

[설치와 문제 해결](codex-skill.md) · [데이터 처리](workflow.md) · [논문 지면과 패널 배치](publication.md) · [글꼴과 스타일](styles.md) · [검증 범위](validation/README.md)
