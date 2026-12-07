#!/usr/bin/env python3
"""Describe changed scanout bursts; do not count submissions as displayed FPS.

Gap threshold partitions independent interactions. Long gaps remain reported;
this is an animation cadence measurement, not an input/loading latency test.
"""
import csv,json,statistics,sys
from pathlib import Path
p=Path(sys.argv[1]);times=[int(r['time_us']) for r in csv.DictReader(p.open())]
groups=[]
for t in times:
 if not groups or t-groups[-1][-1]>120000:groups.append([])
 groups[-1].append(t)
result={'method':'2 ms read-only scanout hash; changed-frame bursts separated by >120 ms; effective FPS includes endpoints, not loading/input latency. Every burst retained below.','bursts':[]}
for g in groups:
 dt=[(b-a)/1000 for a,b in zip(g,g[1:])]
 d={'start_us':g[0],'end_us':g[-1],'changed_frames':len(g)}
 if dt:d.update(effective_fps=round(1000/statistics.mean(dt),2),median_ms=round(statistics.median(dt),3),p95_ms=round(sorted(dt)[min(len(dt)-1,int(len(dt)*.95))],3),max_ms=round(max(dt),3))
 result['bursts'].append(d)
print(json.dumps(result,ensure_ascii=False,indent=2))
