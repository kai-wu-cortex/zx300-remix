#!/usr/bin/env python3
"""Convert a local video to ZX300's portable ZXV1 RGB565 + PCM WAV pair.
Uses installed ffmpeg/ffprobe. Does not modify the source or overwrite outputs.
"""
import argparse, json, shutil, struct, subprocess, tempfile
from pathlib import Path

def convert(source, output, fps=24):
    source, output = Path(source).resolve(), Path(output).resolve()
    if not source.is_file(): raise ValueError('Source is not a file')
    if output.suffix.lower() != '.zxv': raise ValueError('Output must end in .zxv')
    wav = output.with_suffix('.wav')
    if output.exists() or wav.exists(): raise FileExistsError('Output pair already exists')
    probe = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(source)]))
    streams = probe['streams']; video = next(s for s in streams if s['codec_type']=='video')
    width, height = int(video['width']), int(video['height'])
    from fractions import Fraction
    sar = video.get('sample_aspect_ratio','1:1')
    try: width = max(1,round(width*float(Fraction(sar.replace(':','/')))))
    except (ValueError,ZeroDivisionError): pass
    rotation = float(video.get('tags',{}).get('rotate',0))
    for side in video.get('side_data_list',[]):
        if 'rotation' in side: rotation = float(side['rotation'])
    if round(rotation)%180: width,height = height,width
    scale = min(480/width,640/height)
    w, h = max(2,int(width*scale)//2*2), max(2,int(height*scale)//2*2)
    seconds = float(video.get('duration') or probe.get('format',{}).get('duration') or 0)
    if seconds and (int(seconds*fps)+1)*w*h*2+32 > 0x7fffffff:
        raise ValueError('Video exceeds 2 GiB after conversion; split it into shorter clips')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='zxv-',dir=output.parent) as temporary:
        temp = Path(temporary); raw=temp/'frames.rgb'; audio=temp/'audio.wav'; container=temp/'video.zxv'
        subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(source),'-map','0:v:0','-an','-vf',f'fps={fps},scale={w}:{h}:flags=lanczos,setsar=1','-pix_fmt','rgb565le','-f','rawvideo','-fs',str(0x7fffffff-32),str(raw)],check=True)
        frames = raw.stat().st_size//(w*h*2)
        if not frames or raw.stat().st_size + 32 > 0x7fffffff: raise ValueError('Video empty or exceeds 2 GiB; split the source into shorter clips')
        duration = frames/fps
        if any(s['codec_type']=='audio' for s in streams):
            audio_args=['-i',str(source),'-map','0:a:0','-af','apad']
        else:
            audio_args=['-f','lavfi','-i','anullsrc=r=44100:cl=stereo']
        subprocess.run(['ffmpeg','-nostdin','-v','error',*audio_args,'-vn','-t',str(duration),'-ar','44100','-ac','2','-c:a','pcm_s16le',str(audio)],check=True)
        with container.open('wb') as dst, raw.open('rb') as src:
            dst.write(struct.pack('<4s7I',b'ZXV1',w,h,fps,frames,44100,0,0));shutil.copyfileobj(src,dst)
        # Exclusive publication: never replace a file that appeared during conversion.
        published=[]
        try:
            for src,dst in [(audio,wav),(container,output)]:
                with dst.open('xb') as target:
                    published.append(dst)
                    with src.open('rb') as data: shutil.copyfileobj(data,target)
        except Exception:
            for p in published: p.unlink(missing_ok=True)
            raise
    return {'video':str(output),'audio':str(wav),'width':w,'height':h,'fps':fps,'frames':frames}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--fps',type=int,choices=(15,24,25,30),default=24)
    args=parser.parse_args()
    print(json.dumps(convert(args.source,args.output,args.fps),ensure_ascii=False,indent=2))
