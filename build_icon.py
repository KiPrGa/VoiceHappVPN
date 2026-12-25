from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "voicevpn" / "assets"
OUT.mkdir(parents=True, exist_ok=True)
S = 512
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle((18, 18, S-18, S-18), radius=112, fill=255)
base = Image.new("RGB", (S, S))
pixels = base.load()
for y in range(S):
    for x in range(S):
        glow=max(0.0,1.0-(((x-150)/430)**2+((y-70)/460)**2)**0.5)
        pixels[x,y]=(int(17+16*glow),int(16+10*glow),int(37+39*glow))
base.putalpha(mask)
draw=ImageDraw.Draw(base)
shield=[(256,79),(385,128),(376,257),(346,328),(303,376),(256,411),(209,376),(166,328),(136,257),(127,128),(256,79)]
draw.line(shield,fill=(194,184,255,255),width=19,joint="curve")
draw.line([(179,253),(231,253),(263,221),(329,221)],fill=(136,151,255,255),width=17,joint="curve")
draw.ellipse((158,232,200,274),fill=(66,220,155,255))
draw.ellipse((309,201,351,243),fill=(116,222,255,255))
draw.ellipse((240,204,282,246),fill=(194,184,255,255))
base.resize((256,256),Image.Resampling.LANCZOS).save(OUT/"app_icon.png")
base.save(OUT/"app_icon.ico",format="ICO",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
