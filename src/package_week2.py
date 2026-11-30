"""Package week 2 separately; retain the previously published entry page."""
from pathlib import Path
import shutil

R=Path(__file__).resolve().parents[1]
S=R/'site'; W=S/'week2'; O=R/'output'
W.mkdir(exist_ok=True)
for name in ('hotspot_candidates','yeoksam_map_assets'):
    shutil.copytree(O/name,W/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('qa_*.png'))
shutil.copy2(O/'yeoksam_points.html',W/'yeoksam_points.html')
matched_report=W/'hotspot_candidates/matched_comparison/index.html'
if matched_report.exists():
    matched_report.write_text(matched_report.read_text('utf8').replace('../../topic_brief.html','../../index.html'),'utf8')
text=(O/'topic_brief.html').read_text('utf8')
text=text.replace('<title>서울 불법주정차 신고 · 팀 주제 검토</title>','<title>2주차 진행 상황 · 버전 2 | 서울 불법주정차 신고 분석</title>')
text=text.replace('팀 공유용 · 현재까지의 분석 결과','2주차 진행 상황 · 버전 2 · 2026.11.29')
text=text.replace('<main>','<main><p><a href="/">기존 자료 보기</a></p>',1)
(W/'index.html').write_text(text,'utf8')
old=(O/'published_before_week2.html').read_text('utf8')
notice='<nav aria-label="공유 자료 버전" style="padding:16px;text-align:center;border-bottom:1px solid #ccc;background:white;color:black"><a href="/week2/" style="color:black;font-weight:bold">2주차 진행 상황 · 버전 2 보기</a> — 추가자료 결합과 후보·비후보 환경 비교</nav>'
(S/'index.html').write_text(old.replace('<body>','<body>'+notice,1),'utf8')
print('Packaged /week2/ and preserved the previously published home page.')
