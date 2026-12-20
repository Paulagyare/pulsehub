import json, pathlib, urllib.request, urllib.parse, subprocess, re
ROOT=pathlib.Path("studio-output"); ROOT.mkdir(exist_ok=True)
TITLE="File:Jay-Z and Dean Baquet, in Conversation.webm"
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"OffscriptStudio/0.1 (private editorial pilot; https://github.com/Paulagyare/pulsehub)"}),timeout=120)
q=urllib.parse.urlencode({"action":"query","titles":TITLE,"prop":"imageinfo","iiprop":"url|extmetadata","format":"json"})
with get("https://commons.wikimedia.org/w/api.php?"+q) as r: data=json.load(r)
info=next(iter(data["query"]["pages"].values()))["imageinfo"][0]
meta=info["extmetadata"]; license=meta.get("LicenseShortName",{}).get("value","")
if license not in {"CC BY 3.0","CC BY 4.0","CC BY 2.0"}: raise SystemExit("Source license requires review: "+license)
url=info["url"]
if urllib.parse.urlparse(url).hostname!="upload.wikimedia.org": raise SystemExit("Unexpected source host")
source=ROOT/"source.webm"
with get(url) as r, source.open("wb") as f:
    import shutil
    shutil.copyfileobj(r,f)
# Use a candidate excerpt around the documented vulnerability discussion.
# This is a review candidate, not an approved editorial cut.
start=1216; duration=25
audio=ROOT/"speech.wav"
def run(*args): subprocess.run(args,check=True)
run("ffmpeg","-y","-ss",str(start),"-i",str(source),"-t",str(duration),"-vn","-ac","1","-ar","16000",str(audio))
from faster_whisper import WhisperModel
model=WhisperModel("small",device="cpu",compute_type="int8")
segments,_=model.transcribe(str(audio),language="en",vad_filter=True)
def stamp(s):
    h=int(s//3600); m=int(s//60)%60; sec=s%60
    return f"{h}:{m:02}:{sec:05.2f}"
def clean(s): return s.replace("{","").replace("}","").replace(chr(92),"").strip()
ass=ROOT/"captions.ass"
header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,52,&H00FFFFFF,&H0000D4FF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,3,1,2,90,90,320,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
lines=[f"Dialogue: 0,{stamp(s.start)},{stamp(s.end)},Default,,0,0,0,,{clean(s.text)}" for s in segments]
ass.write_text(header+"\n".join(lines),encoding="utf-8")
# Preserve the full interview frame rather than guessing speaker position.
vf="split[bg][fg];[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30:3[back];[fg]scale=1080:-2[front];[back][front]overlay=(W-w)/2:(H-h)/2,drawbox=x=0:y=0:w=iw:h=260:color=black@0.7:t=fill,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text=OFFSCRIPT MEDIA:fontsize=38:fontcolor=white:x=72:y=76,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text=JAY-Z / ARCHIVE 2017:fontsize=42:fontcolor=white:x=72:y=145,ass=studio-output/captions.ass"
run("ffmpeg","-y","-ss",str(start),"-i",str(source),"-t",str(duration),"-vf",vf,"-af","highpass=f=75,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11","-c:v","libx264","-preset","fast","-crf","18","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",str(ROOT/"pilot.mp4"))
(ROOT/"review.json").write_text(json.dumps({"status":"REVIEW_REQUIRED","source":info.get("descriptionurl"),"license":license,"license_url":meta.get("LicenseUrl",{}).get("value"),"artist":meta.get("Artist",{}).get("value"),"source_start":start,"duration":duration,"editorial_note":"Vulnerability can challenge conventional ideas about strength. Review the actual excerpt for context before using this commentary.","limitations":["Automatic transcript needs review","Full-frame composition; speaker tracking not implemented","No spoken commentary yet","No publishing"],"changes":"Excerpt, vertical layout, captions, audio processing"},indent=2))
source.unlink(); audio.unlink()
