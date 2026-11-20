from pathlib import Path
import re,json
for p in (Path(__file__).resolve().parents[1]/'data/raw').glob('reports_*.csv'):
    b=p.read_bytes()
    print(p.name,'lines',b.count(b'\n'),'date_starts',len(re.findall(rb'(?m)^"?202[2345][0-9]{4}"?,',b)),flush=True)
    if p.name=='reports_8.csv':
        print('all_line_dates',len(re.findall(rb'(?m)^[^0-9\r\n]*202[2345][0-9]{4}',b)))
        from collections import Counter
        print('prefixes',Counter(re.findall(rb'(?m)^([^0-9\r\n]*)202[2345][0-9]{4}',b)))
        records=re.split(r'(?m)(?=^"?202\d{5}"?,)',b.decode('cp949',errors='replace'))[1:]
        print('first_date',records[0].split(',')[0],'last_date',records[-1].split(',')[0],'records',len(records))
        bad=0
        for r in records:
            a=r.strip().split(',',2)
            if len(a)<3:bad+=1;continue
            tail=a[2].rsplit(',',2)
            try: float(tail[-1].strip('"'));float(tail[-2].strip('"'))
            except: bad+=1
        print('invalid_numeric_tail',bad)
