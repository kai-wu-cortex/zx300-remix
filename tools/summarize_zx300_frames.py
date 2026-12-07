#!/usr/bin/env python3
"""Summarize measured frame intervals, keeping loading/entry stalls visible."""
import sys,re,json,statistics
from pathlib import Path
text=Path(sys.argv[1]).read_text()
routes=[]
for block in re.split(r'(?=^route=)',text,flags=re.M):
 m=re.match(r'route=(\S+).*?period_us=(\d+)',block)
 if not m: continue
 period=int(m[2]);rows=[line.split(',') for line in block.splitlines() if re.match(r'^\d+,',line)]
 intervals=[float(r[4])*period for r in rows[1:] if float(r[4])>0]
 if not intervals:continue
 intervals.sort(); n=len(intervals)
 routes.append(dict(route=m[1],frames=len(rows),fps=round(1e6/statistics.mean(intervals),2),median_ms=round(statistics.median(intervals)/1000,3),p95_ms=round(intervals[min(n-1,int(n*.95))]/1000,3),worst_ms=round(max(intervals)/1000,3)))
print(json.dumps(routes,ensure_ascii=False,indent=2))
