# 서울 불법주정차 신고데이터 적합성 검토

## 팀 공유 자료 버전

- 기존 자료: https://team-project-6a5.pages.dev/ (기존 발행본 보존)
- 2주차 진행 상황 · 버전 2: https://team-project-6a5.pages.dev/week2/
- 3주차 로드뷰 수집과 가로환경 분석 계획: https://team-project-6a5.pages.dev/week3/
- 3주차 팀 사진 폴더: https://drive.google.com/drive/folders/1ZDO6Kf04TKx9bMP1CT1WBgbG8bPBZ0ON (팀원 편집 권한 설정 완료)
- 버전 2는 추가 환경자료, 후보 25곳과 비후보 25곳의 비교, 시설 보유 비율과 지표 선택 지도를 담습니다.
- `src/build_topic_brief.py`는 최신 공유 자료를 생성합니다. `src/package_week2.py`는 이를 `site/week2/`에 복사합니다. 기존 첫 화면의 기준본은 `output/published_before_week2.html`입니다.
- 배포: `npx --yes wrangler@latest pages deploy site --project-name team-project --branch main`
- 다운로드 원자료·인증정보·QA 스크린샷은 커밋하지 않습니다.

2026-11-20 수집·분석. 결과는 `output/report.html`, 독립 지도는 `output/seoul_map.html`입니다. 두 파일은 인증키나 외부 지도 호출 없이 열립니다. `output/share_report.zip`은 팀 공유용입니다.

## 실행

프로젝트 폴더(이 README가 있는 폴더)에서 기존 수업 가상환경을 사용합니다.

```powershell
$env:PYTHONIOENCODING='utf-8'
$projectPython = '..\20260907_1주차\code-main\code-main\.venv\Scripts\python.exe'
& $projectPython src/collect.py --all
& $projectPython src/analyze.py
& $projectPython src/build_report.py
```

수집은 이미 저장된 파일을 재사용합니다. 첫 실행은 인터넷 연결 필요. 요청 실패는 오류 유형만 기록하여 인증 URL이 로그로 나가지 않게 합니다. HTTP에는 공개 `sample`만 사용합니다. 실제 SEOUL_API_KEY는 HTTPS만 시험하였으며 연결 실패로 키의 유효성은 미확인입니다. 원본은 CP949이고 일부 자유서술 주소의 잘못된 바이트는 대체문자로 읽되 원본 바이트는 보존합니다.

분석은 공간결합 때문에 수 분 걸릴 수 있습니다. 별도 환경을 만들 때 `requirements.txt`를 참고하세요. scikit-learn 병렬처리는 Windows 샌드박스의 파이프 제한으로 `n_jobs=1`입니다.

`notebooks/01_parking_feasibility.ipynb`는 같은 집계 함수를 가져오며 현재 실행 결과를 저장했습니다. Jupyter에서 위 Python 환경을 커널로 선택하세요. 재분석은 `run()`의 주석을 해제합니다. 노트북 열기만으로 새 API를 호출하지 않습니다.

## 로컬 브이월드 지도

```powershell
& $projectPython src/serve.py
```

`http://localhost:8000/vworld_local_map.html`에서 확인합니다. 서버는 127.0.0.1에만 바인딩하고 output만 공개합니다. 원자료와 .env는 제공하지 않습니다. .env의 VWORLD_API_KEY는 서버가 읽고 타일을 HTTPS로 중계하며 브라우저에는 키가 전달되지 않습니다. 타일 영구 캐시 없음. 사용 도메인은 localhost로 제한해 시험했습니다. 계정의 실제 허용 도메인 설정 전체는 미확인입니다. 종료는 터미널에서 Ctrl+C입니다.

## 분석 범위와 규칙

- 공식 신고 CSV 7개를 수집. 분석은 정상 파일 6개에서 2023-01-01~2025-09-30만 사용.
- `reports_8.csv`는 383,956개의 NUL 바이트, 비정상 날짜·CSV 구조가 있어 전체 격리. 별도 재다운로드 `q4_repeat.csv`의 SHA-256도 같음. 손상 구간을 0으로 간주하지 않음.
- 2024-03-14~12-31의 날짜 열은 `단속일`로 되어 있어 의미 확인 필요. 전체기간 지도는 잠정 기록 분포. 예측은 2025년만 사용.
- 완전 동일 행 후보 및 같은 날짜·시간·좌표의 기록은 신고 식별자가 없어 삭제하지 않음.
- 경위도는 EPSG:4326으로 해석하나 공식 datum 확인은 남음. 격자 생성·면적·거리 기준 EPSG:5179, 웹 지도 EPSG:4326.
- 서울과 교차하는 전 격자(산지·하천 포함)를 사용. 경계 출처·제작연도는 기존 GeoJSON만으로 확정하지 못함.
- 주는 월~일. 7일 모두 행이 있고 일별 합계가 직전28일 중앙값(1일 시차)의 20% 미만/300% 초과가 아닌 주만 탐색 패널에 포함. 미수집·의심 구간 제외. 0은 공개자료 내 관측 0이며 수집 완전성은 조건부.
- 2025년 모델은 4주 과거 이력만 사용. 2~4월 목표 주 학습, 5~6월 검증, 7~9월 유효 주 평가. 검증 마지막 목표 주인 6월30일~7월6일까지 재학습 후 모델 고정. 매주 직전 주까지의 실제 관측을 입력하는 1주 순차 예측. 평가 중 모델 재학습 없음.
- 공휴일·환경 변수 미포함. 도로 단위 정확도 검증과 새로운 지역 일반화 실험 미수행.

## 파일

- `src/collect.py`: 공식 수집·재시도·캐시·소량 API 연결 시험.
- `src/analyze.py`: 품질 점검·공간결합·격자 비교·예측.
- `src/build_report.py`: 오프라인 보고서·지도·로컬 지도·결과 노트북 생성.
- `data/raw/`: 공식 원본, SHA-256·수집시각, 명세 및 연결 결과. 공유하지 않음.
- `data/processed/`: 일/주/월·시간·구·격자 집계, 품질·모델 설계 및 평가.
- `output/`: 공유용 HTML·ZIP, 브이월드 로컬 전용 지도와 그래프.

신고자료 출처: https://data.seoul.go.kr/dataList/OA-22189/S/1/datasetView.do (서울특별시, 공공누리 제1유형).

브이월드 약관: https://www.vworld.kr/v4po_prcint_a001.do . 결과물 출처표시 및 무단 저장 금지 확인. 타일·지오코딩 결과를 저장하거나 공유 ZIP에 넣지 않음. 공개 운영 전 등록 도메인·중계 정책 확인 필요.

.env는 이번 확인 당시 Git 저장소의 추적 대상이 아니었습니다. .gitignore에 향후 키 및 raw 데이터 추적 방지를 추가했습니다.
