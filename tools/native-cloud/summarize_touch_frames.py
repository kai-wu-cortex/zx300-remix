#!/usr/bin/env python3
"""Changed-scanout intervals inside measured drag windows; not EGL timestamps."""
import csv,json,re,statistics,sys
from pathlib import Path
p=Path(sys.argv[1]);times=[int(r['time_us']) for r in csv.DictReader(p.open())]
events=p.with_name(p.stem+'-events.txt').read_text()
out=[]
for m in re.finditer(r'(slow_\d+|fast_\d+)\s+move_start_us=(\d+)\s+release_us=(\d+)\s+end_us=(\d+)',events):
    name,start,release,end=m.groups();start,release,end=map(int,(start,release,end))
    values=[v for v in times if start<=v<=release]
    gaps=[(b-a)/1000 for a,b in zip(values,values[1:])]
    if len(gaps)<3:out.append(dict(gesture=name,changed_frames=len(values),insufficient=True));continue
    q=sorted(gaps)
    out.append(dict(gesture=name,changed_frames=len(values),drag_ms=round((release-start)/1000,2),fps=round(1000/statistics.mean(gaps),2),median_ms=round(statistics.median(gaps),2),p95_ms=round(q[min(len(q)-1,int(len(q)*.95))],2),worst_ms=round(max(gaps),2),gaps_over_25ms=sum(v>25 for v in gaps)))
print(json.dumps(out,indent=2))
