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
segments,_=model.transcribe(str(audio),language="en",vad_filter=True,word_timestamps=True)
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
Style: Default,DejaVu Sans,64,&H00FFFFFF,&H0000D4FF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,3,1,2,90,90,320,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
lines=[]
for seg in segments:
    words=seg.words or []
    for i in range(0,len(words),4):
        group=words[i:i+4]
        for j,w in enumerate(group):
            end=group[j+1].start if j+1<len(group) else group[-1].end
            if end<=w.start: continue
            phrase="".join((r"{\c&H0000D4FF&}"+clean(v.word)+r"{\c&H00FFFFFF&}" if k==j else clean(v.word))+" " for k,v in enumerate(group)).strip()
            lines.append(f"Dialogue: 0,{stamp(w.start)},{stamp(end)},Default,,0,0,0,,{phrase}")
lines.append("Dialogue: 1,0:00:00.00,0:00:02.50,Default,,0,0,650,,WHAT DOES REAL STRENGTH LOOK LIKE?")
lines.append("Dialogue: 1,0:00:25.00,0:00:30.00,Default,,0,0,0,,OFFSCRIPT TAKE: Vulnerability can challenge conventional ideas about strength.")
ass.write_text(header+"\n".join(lines),encoding="utf-8")
# Detect faces on sampled frames; use a stable crop only for single-face shots.
import cv2, statistics
cap=cv2.VideoCapture(str(source))
detector=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
centers=[]
for t in range(start,start+duration,2):
    cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
    ok,frame=cap.read()
    if not ok: continue
    gray=cv2.cvtColor(cv2.resize(frame,(640,360)),cv2.COLOR_BGR2GRAY)
    faces=detector.detectMultiScale(gray,1.1,5,minSize=(40,40))
    if len(faces)==1:
        x,y,w,h=faces[0]; centers.append((x+w/2)/640)
cap.release()
face_crop=len(centers)>=8 and max(centers)-min(centers)<0.18
center=statistics.median(centers) if face_crop else 0.5
# Conservative stable face-aware crop, not active-speaker tracking.
vf="split[bg][fg];[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30:3[back];[fg]scale=1080:-2[front];[back][front]overlay=(W-w)/2:(H-h)/2,drawbox=x=0:y=0:w=iw:h=260:color=black@0.7:t=fill,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text=OFFSCRIPT MEDIA:fontsize=38:fontcolor=white:x=72:y=76,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text=JAY-Z / NYT / 2017 / CC BY:fontsize=42:fontcolor=white:x=72:y=145,ass=studio-output/captions.ass"
if face_crop:
    vf=f"crop=ih*9/16:ih:clip(iw*{center}-ih*9/32\\,0\\,iw-ih*9/16):0,scale=1080:1920,drawbox="+vf.split("drawbox=",1)[1]
vf="trim=duration=25,"+vf.replace(",ass=",",tpad=stop_mode=clone:stop_duration=5,ass=")
run("ffmpeg","-y","-ss",str(start),"-i",str(source),"-t",str(duration+5),"-vf",vf,"-af","atrim=duration=25,highpass=f=75,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11,apad=pad_dur=5","-c:v","libx264","-preset","fast","-crf","18","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",str(ROOT/"pilot.mp4"))
probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(ROOT/"pilot.mp4")]))
video=next(x for x in probe["streams"] if x["codec_type"]=="video")
assert (video["width"],video["height"])==(1080,1920), "Unexpected output dimensions"
assert abs(float(probe["format"]["duration"])-30)<0.5, "Unexpected duration"
assert any(x["codec_type"]=="audio" for x in probe["streams"]), "Missing audio"
(ROOT/"review.json").write_text(json.dumps({"status":"REVIEW_REQUIRED","source":info.get("descriptionurl"),"license":license,"license_url":meta.get("LicenseUrl",{}).get("value"),"artist":meta.get("Artist",{}).get("value"),"source_start":start,"duration":duration+5,"face_crop":bool(face_crop),"editorial_note":"Vulnerability can challenge conventional ideas about strength. Review the actual excerpt for context before using this commentary.","limitations":["Automatic transcript needs review","Face-aware stable crop when reliable; no active-speaker tracking","Original text commentary, no voiceover yet; word-highlight captions need visual review","No publishing"],"changes":"Excerpt, vertical layout, captions, audio processing"},indent=2))
source.unlink(); audio.unlink()
