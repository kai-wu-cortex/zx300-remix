#!/usr/bin/env python3
"""Prepare local ZX300 desktop assets from decoded, unmodified nano 7 bitmaps.

Run extract_ipod_resources.py and extract_silver_images.py first. This converts
assets for display; it does not decrypt an operating system or write a device.
"""
import argparse, hashlib, json, struct, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

ICONS = [('music','0dad029a'), ('video','0dad02a3'), ('podcasts','0dad029b'),
         ('photos','0dad029c'), ('books','0dad0299'), ('settings','0dad029d')]
EDGE=200
CUSTOM=[('covers',(224,65,57)),('pcm',(50,103,149)),
        ('artists',(128,70,174)),('files',(38,157,174)),('system',(116,139,75))]

def custom_icon(role,color):
    """Original ZX300 glyphs, supersampled to match the stock 144px disks."""
    scale=4;size=EDGE*scale
    im=Image.new('RGBA',(size,size));shadow=Image.new('RGBA',(size,size))
    d=ImageDraw.Draw(shadow);d.ellipse((28*scale,34*scale,172*scale,178*scale),fill=(0,0,0,75))
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6*scale)))
    mask=Image.new('L',(size,size));md=ImageDraw.Draw(mask)
    md.ellipse((28*scale,28*scale,172*scale,172*scale),fill=255)
    fill=Image.new('RGBA',(size,size));fd=ImageDraw.Draw(fill)
    for y in range(28*scale,173*scale):
        t=(y/scale-28)/144
        light=.58*(1-t)**3
        c=tuple(round((v+(255-v)*light)*(.86+.14*t)) for v in color)
        fd.line((0,y,size,y),fill=(*c,255))
    im.paste(fill,(0,0),mask);d=ImageDraw.Draw(im)
    def box(v):return tuple(round(n*scale) for n in v)
    def line(p,w=4):d.line([(round(x*scale),round(y*scale)) for x,y in p],fill='white',width=w*scale,joint='curve')
    d.ellipse(box((28,28,172,172)),outline=(100,105,110,255),width=scale)
    d.arc(box((30,30,170,170)),190,345,fill=(255,255,255,225),width=2*scale)
    # Gloss is a smooth translucent cap, without the old hard midline.
    gloss=Image.new('RGBA',(size,size));gd=ImageDraw.Draw(gloss)
    for y in range(33*scale,92*scale):
        dy=y/scale-100;w=math.sqrt(max(0,67*67-dy*dy))
        gd.line((int((100-w)*scale),y,int((100+w)*scale),y),fill=(255,255,255,int(30*(92*scale-y)/(59*scale))))
    im.alpha_composite(gloss);d=ImageDraw.Draw(im)
    if role=='covers':
        for b in [(56,64,111,122),(76,78,132,137)]:d.rounded_rectangle(box(b),radius=4*scale,outline='white',width=4*scale)
        d.ellipse(box((102,91,114,103)),fill='white');line([(82,128),(96,111),(106,121),(116,108),(126,128)],3)
    elif role=='pcm':
        for i,h in enumerate([20,36,59,80,59,36,20]):
            x=62+i*12;d.rounded_rectangle(box((x,100-h/2,x+6,100+h/2)),radius=3*scale,fill='white')
    elif role=='artists':
        d.ellipse(box((83,61,117,95)),fill='white')
        d.rounded_rectangle(box((67,102,133,139)),radius=19*scale,fill='white')
    elif role=='files':
        d.rounded_rectangle(box((58,69,94,88)),radius=4*scale,fill='white')
        d.rounded_rectangle(box((58,80,142,137)),radius=5*scale,outline='white',width=4*scale)
        line([(63,92),(137,92)],3)
    else:
        points=[]
        for i in range(48):
            a=2*math.pi*i/48;r=39 if i%6 in [0,1,2] else 31
            points.append(((100+r*math.cos(a))*scale,(100+r*math.sin(a))*scale))
        d.polygon(points,fill='white');d.ellipse(box((83,83,117,117)),fill=(*color,255))
    return im.resize((EDGE,EDGE),Image.Resampling.LANCZOS)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('images',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args(); a.output.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((a.images/'manifest.json').read_text())
    rows={e['id']:e for e in manifest['entries'] if e['status']=='decoded'}
    atlas=Image.new('RGB',(EDGE,EDGE*(len(ICONS)+len(CUSTOM))),'#abada3')
    sheet=Image.new('RGB',(EDGE*3,220*4),'#abada3');draw=ImageDraw.Draw(sheet)
    entries=[]
    for i,(role,ident) in enumerate(ICONS):
        e=rows[ident]; file=a.images/e['file'];im=Image.open(file).convert('RGBA')
        if im.size!=(112,112): raise ValueError('Unexpected stock icon dimensions')
        # Opaque disk is 88x86 inside a 112px padded canvas. Normalize the
        # disk itself to 144px; all twelve home entries share this geometry.
        disk=im.resize((184,184),Image.Resampling.LANCZOS)
        scaled=Image.new('RGBA',(EDGE,EDGE));scaled.alpha_composite(disk,(8,18))
        atlas.paste(scaled,(0,i*EDGE),scaled)
        x=i%3*EDGE;y=i//3*220;sheet.paste(scaled,(x,y),scaled)
        draw.text((x+8,y+202),role+' / '+ident,fill='black')
        entries.append(dict(slot=i,role=role,resource_id=ident,
                            source_png_sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                            source_record_sha256=e['raw_sha256'],source_size=[112,112]))
    for i,(role,color) in enumerate(CUSTOM,start=len(ICONS)):
        tile=custom_icon(role,color);atlas.paste(tile,(0,i*EDGE),tile)
        x=i%3*EDGE;y=i//3*220;sheet.paste(tile,(x,y),tile)
        draw.text((x+8,y+202),role+' / original ZX300',fill='black')
        entries.append(dict(slot=i,role=role,origin='Original ZX300 vector drawing; no Apple resource ID'))
    atlas.save(a.output/'stock-icons.bmp')
    sheet.save(a.output/'stock-icons-preview.png')
    out=dict(source_database_sha256=manifest['source_sha256'],
             provenance='Apple nano 7 1.1.2 (39A10023), plaintext RSRC / SilverImagesDB',
             operation='Decode BGRA/palette; alpha composite onto #abada3; Preserve full shadow; normalize 88px opaque disk to 144px in 200px canvas; BMP RGB24',
             semantics='Role labels visually identified, not recovered executable symbols',
             bitmap_sha256=hashlib.sha256((a.output/'stock-icons.bmp').read_bytes()).hexdigest(),icons=entries)
    (a.output/'provenance.json').write_text(json.dumps(out,indent=2)+'\n')
    # Small transparent controls, one fixed 64x64 RGBA slot each. Original IDs
    # and unmodified source hashes remain recorded separately from the atlas.
    controls=[('previous','0dad0676'),('play','0dad0678'),('pause','0dad0679'),
              ('next','0dad0677'),('queue','0dad067a'),('lyrics','0dad067b'),
              ('speaker','0dad067e'),('knob','0dad0699')]
    payload=bytearray(b'NUI1'+struct.pack('<3I',64,len(controls),1))
    for role,ident in controls:
        e=rows[ident];f=a.images/e['file'];im=Image.open(f).convert('RGBA')
        im=im.resize((56,56),Image.Resampling.LANCZOS)
        tile=Image.new('RGBA',(64,64));tile.alpha_composite(im,((64-im.width)//2,(64-im.height)//2))
        payload.extend(tile.tobytes())
        entries.append(dict(role=role,resource_id=ident,source_png_sha256=hashlib.sha256(f.read_bytes()).hexdigest()))
    (a.output/'nano-ui.bin').write_bytes(payload)
    out['controls_sha256']=hashlib.sha256(payload).hexdigest()
    out['visible_icon_diameter']=144
    (a.output/'provenance.json').write_text(json.dumps(out,indent=2)+'\n')
    print(a.output/'stock-icons.bmp')

if __name__=='__main__':main()
