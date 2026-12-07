#!/usr/bin/env python3
"""Summarize bounded player logs without exposing URLs or account information."""
import argparse,json,re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('log',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
s=a.log.read_text(errors='replace');rows=[]
for m in re.finditer(r'ZX300 stream time=([\d.e+-]+) decoder_drop=(\d+) display_drop=(\d+) cache_s=([\d.e+-]+) speed=(.*?) avsync_s=([\d.e+-]+) source_fps=([\d.e+-]+) video_fps=([\d.e+-]+)',s):
 rows.append(dict(zip(['time_s','decoder_drops','display_drops','cache_s','speed','avsync_s','source_fps','video_fps'],[float(m[1]),int(m[2]),int(m[3]),float(m[4]),m[5],float(m[6]),float(m[7]),float(m[8])])))
intervals=[]
for x,y in zip(rows,rows[1:]):
 d=y['time_s']-x['time_s']
 if d>0 and y['display_drops']>=x['display_drops']:
  intervals.append({'from_s':x['time_s'],'to_s':y['time_s'],'decoder_drops':y['decoder_drops']-x['decoder_drops'],'display_drops':y['display_drops']-x['display_drops'],'display_drops_per_s':(y['display_drops']-x['display_drops'])/d})
result={'samples':rows,'intervals':intervals,'buffer_pause_events':s.count('VIDEO PAUSED FOR CACHE'),'buffer_resume_events':s.count('VIDEO RESUME FROM CACHE'),'render_summaries':re.findall(r'ZX300 (?:render|swap|UI\+swap) count=\d+ mean_us=\d+ max_us=\d+',s),'note':'Output drop counters and CPU timings do not measure optical screen FPS; compare the same video and playback interval.'}
text=json.dumps(result,ensure_ascii=False,indent=2)
if a.output:a.output.write_text(text+'\n')
else:print(text)
