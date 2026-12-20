"""Offscript private review render. Never publishes or uploads social media."""
import hashlib
import html
import json
import math
import pathlib
import re
import statistics
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

TITLE = "File:Jay-Z and Dean Baquet, in Conversation.webm"
SOURCE_PAGE = "https://commons.wikimedia.org/wiki/File:Jay-Z_and_Dean_Baquet,_in_Conversation.webm"
START = 1216
# End on the completed thought, before the interviewer begins a follow-up.
EXCERPT = 16.10
COMMENTARY = "Being honest about pain can be a form of strength."
CARD_SECONDS = 6
REVISION = "V4-review-candidate"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W, H, FPS = 1080, 1920, 30
ROOT = pathlib.Path("studio-output")

def run(*args):
    subprocess.run([str(a) for a in args], check=True)

def probe(path):
    return json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "OffscriptStudio/0.2 (private editorial pilot; https://github.com/Paulagyare/pulsehub)"})
    return urllib.request.urlopen(req, timeout=120)

def clean(s):
    return re.sub(r"[{}\\\r\n]", "", s).strip()

def stamp(s):
    ticks = max(0, round(s * 100))
    return f"{ticks//360000}:{(ticks//6000)%60:02}:{(ticks//100)%60:02}.{ticks%100:02}"

def groups(words, limit):
    """Keep punctuation/pause boundaries and never display words outside the excerpt."""
    group = []
    for w in words:
        if not (math.isfinite(w.start) and math.isfinite(w.end)) or w.end <= w.start:
            continue
        if w.start < 0 or w.end > limit or not clean(w.word):
            continue
        if group and (w.start - group[-1].end > .45 or len(group) >= 4 or sum(len(clean(x.word)) + 1 for x in group) + len(clean(w.word)) > 32):
            yield group
            group = []
        group.append(w)
        if re.search(r"[.!?][\"']?$", clean(w.word)):
            yield group
            group = []
    if group:
        yield group

def make_captions(segments, path, limit=EXCERPT):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,58,&H00FFFFFF,&H0000D4FF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,3,1,2,100,180,385,1
Style: Hook,DejaVu Sans,56,&H00FFFFFF,&H0000D4FF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,3,1,8,96,96,285,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    transcript = []
    for seg in segments:
        for g in groups(seg.words or [], limit):
            transcript.extend(clean(w.word) for w in g)
            for i, w in enumerate(g):
                end = min(g[i+1].start if i+1 < len(g) else w.end, limit)
                if round(end*100) <= round(w.start*100):
                    continue
                phrase = " ".join(r"{\c&H0000D4FF&}" + clean(v.word) + r"{\c&H00FFFFFF&}" if j == i else clean(v.word) for j,v in enumerate(g))
                lines.append(f"Dialogue: 0,{stamp(w.start)},{stamp(end)},Default,,0,0,0,,{phrase}")
    if not lines:
        raise RuntimeError("No usable captions; stop for review")
    lines.append("Dialogue: 1,0:00:00.00,0:00:02.50,Hook,,0,0,0,,WHAT DOES REAL STRENGTH LOOK LIKE?")
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return " ".join(transcript)

def speaker_hints(source):
    """Conservative visible-face/mouth-motion hints, not identity or diarization.
    Never crop a listener merely because their face is visible. Grouped hints
    identify review intervals; original framing is retained for all uncertain shots.
    """
    import cv2
    cap = cv2.VideoCapture(str(source))
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    rows = []
    previous = None
    # Sample at 5 Hz within the excerpt. Mouth motion above upper-face motion is
    # a weak cue only; do not claim it identifies the audible speaker.
    for i in range(int(EXCERPT * 5)):
        t = i / 5
        cap.set(cv2.CAP_PROP_POS_MSEC, (START+t)*1000)
        ok, frame = cap.read()
        if not ok:
            previous = None
            continue
        gray = cv2.cvtColor(cv2.resize(frame, (640, 360)), cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, 1.1, 5, minSize=(40,40))
        if len(faces) != 1:
            rows.append({"t":t,"faces":len(faces),"confidence":"uncertain"})
            previous = None
            continue
        x,y,w,h = map(int, faces[0])
        center = (x+w/2)/640
        face = cv2.resize(gray[y:y+h,x:x+w], (64,64))
        score = None
        if previous and abs(center-previous[0]) < .06 and abs(w-previous[1])/max(w,1) < .25:
            delta = cv2.absdiff(face, previous[2])
            mouth = float(delta[39:59,15:49].mean())
            upper = float(delta[6:31,12:52].mean())
            score = round(mouth - upper, 2)
        rows.append({"t":t,"faces":1,"center_x":round(center,4),"mouth_motion_delta":score,
                     "confidence":"possible_visible_speech" if score is not None and score > 3.5 else "uncertain"})
        previous = (center,w,face)
    cap.release()
    return rows

def archive_filter(captions):
    # Preserve both speakers and the source mark, including reaction shots.
    return (f"fps={FPS},split[bg][fg];[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:3[back];"
            f"[fg]scale={W}:-2[front];[back][front]overlay=(W-w)/2:(H-h)/2,"
            "drawbox=x=0:y=0:w=iw:h=250:color=black@0.75:t=fill,"
            f"drawtext=fontfile={BOLD}:text=OFFSCRIPT MEDIA:fontsize=38:fontcolor=white:x=72:y=72,"
            f"drawtext=fontfile={FONT}:text=JAY-Z / THE NEW YORK TIMES / 2017:fontsize=38:fontcolor=white:x=72:y=139,"
            f"ass={captions.as_posix()},setsar=1")

def narration(path):
    # FFmpeg's offline generic flite speaker: no clone, service, or paid API.
    # Never silently fall back to a fake or mislabeled voice.
    run("ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi","-i",
        f"flite=text='{COMMENTARY}':voice=slt","-ac","1","-ar","48000",path)
    if float(probe(path)["format"]["duration"]) > CARD_SECONDS-.3:
        raise RuntimeError("Narration too long for commentary card")

def render(source, captions, work, out):
    archive, card, voice = work/"archive.mp4", work/"card.mp4", work/"voice.wav"
    narration(voice)
    common = ["-c:v","libx264","-preset","fast","-crf","19","-pix_fmt","yuv420p","-r",FPS,
              "-c:a","aac","-ar","48000","-ac","2","-b:a","128k","-movflags","+faststart"]
    prefix = ["ffmpeg","-hide_banner","-loglevel","error","-y"]
    run(*prefix,"-ss",START,"-i",source,"-t",EXCERPT,"-vf",archive_filter(captions),
        "-af","highpass=f=75,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000",*common,archive)
    card_filter = (
        "drawbox=x=72:y=130:w=936:h=6:color=0xFFD34E:t=fill,"
        f"drawtext=fontfile={BOLD}:text=OFFSCRIPT COMMENTARY:fontsize=44:fontcolor=0xFFD34E:x=72:y=200,"
        f"drawtext=fontfile={BOLD}:text='Being honest about pain':fontsize=69:fontcolor=white:x=72:y=640,"
        f"drawtext=fontfile={BOLD}:text='can be a form of strength.':fontsize=62:fontcolor=white:x=72:y=735,"
        f"drawtext=fontfile={FONT}:text='ARCHIVAL INTERVIEW / 2017':fontsize=38:fontcolor=white:x=72:y=1300,"
        f"drawtext=fontfile={FONT}:text='The New York Times / CC BY 3.0':fontsize=32:fontcolor=white:x=72:y=1370,"
        f"drawtext=fontfile={FONT}:text='Original narration (synthetic voice)':fontsize=31:fontcolor=0xA4B3C2:x=72:y=1470")
    run(*prefix,"-f","lavfi","-i",f"color=c=0x101923:s={W}x{H}:r={FPS}:d={CARD_SECONDS}",
        "-i",voice,"-t",CARD_SECONDS,"-vf",card_filter,"-af","adelay=250:all=1,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad",
        *common,card)
    run(*prefix,"-i",archive,"-i",card,"-filter_complex","[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]",
        "-map","[v]","-map","[a]",*common,out)

def verify(out, expected):
    details = probe(out)
    v = next(x for x in details["streams"] if x["codec_type"]=="video")
    a = next(x for x in details["streams"] if x["codec_type"]=="audio")
    d = float(details["format"]["duration"])
    assert (v["width"],v["height"],v["codec_name"],v["pix_fmt"]) == (W,H,"h264","yuv420p")
    assert v["avg_frame_rate"] == "30/1"
    assert (a["codec_name"],a["sample_rate"],a["channels"]) == ("aac","48000",2)
    assert abs(d-expected) < .5
    run("ffmpeg","-v","error","-xerror","-i",out,"-f","null","-")
    return {"duration_seconds":d,"width":W,"height":H,"fps":FPS,"video_codec":"h264",
            "audio_codec":"aac","audio_sample_rate":48000,"audio_channels":2,
            "bytes":out.stat().st_size,"sha256":hashlib.sha256(out.read_bytes()).hexdigest()}

def main():
    ROOT.mkdir(exist_ok=True)
    # Never put source footage, audio intermediates, or credentials in the output artifact.
    with tempfile.TemporaryDirectory(prefix="offscript-") as temp:
        work = pathlib.Path(temp)
        q = urllib.parse.urlencode({"action":"query","titles":TITLE,"prop":"imageinfo","iiprop":"url|extmetadata","format":"json"})
        with get("https://commons.wikimedia.org/w/api.php?"+q) as r:
            data = json.load(r)
        info = next(iter(data["query"]["pages"].values()))["imageinfo"][0]
        meta = info["extmetadata"]
        license_name = meta.get("LicenseShortName",{}).get("value","")
        artist = html.unescape(re.sub("<[^>]*>","",meta.get("Artist",{}).get("value",""))).strip()
        license_url = meta.get("LicenseUrl",{}).get("value","")
        if license_name != "CC BY 3.0" or "The New York Times" not in artist or not license_url:
            raise SystemExit("Source rights or attribution changed; manual review required")
        url = info["url"]
        if urllib.parse.urlparse(url).hostname != "upload.wikimedia.org":
            raise SystemExit("Unexpected source host")
        source, audio = work/"source.webm", work/"speech.wav"
        with get(url) as r, source.open("wb") as f:
            import shutil
            shutil.copyfileobj(r,f)
        run("ffmpeg","-hide_banner","-loglevel","error","-y","-ss",START,"-i",source,"-t",EXCERPT,"-vn","-ac","1","-ar","16000",audio)
        from faster_whisper import WhisperModel
        segments,_ = WhisperModel("small",device="cpu",compute_type="int8").transcribe(str(audio),language="en",vad_filter=True,word_timestamps=True)
        captions = ROOT/"captions.ass"
        transcript = make_captions(segments,captions)
        hints = speaker_hints(source)
        (ROOT/"speaker-review.json").write_text(json.dumps({"method":"visible-face plus mouth-motion cue, not verified active-speaker identity","framing":"source framing retained; no forced crop","samples":hints},indent=2))
        out = ROOT/"pilot.mp4"
        render(source,captions,work,out)
        checked = verify(out,EXCERPT+CARD_SECONDS)
        # Low-resolution private preview poster, generated from the same verified render.
        run("ffmpeg","-hide_banner","-loglevel","error","-y","-ss",4,"-i",out,"-frames:v",1,"-vf","scale=540:960",ROOT/"preview.jpg")
        changes = "Edited excerpt; vertical layout; word-highlight captions; processed archival audio; original synthetic-voice commentary on separate end card."
        attribution = f"Source: Jay-Z and Dean Baquet, in Conversation (2017), {artist}. {SOURCE_PAGE} | {license_name}: {license_url} | Changes: {changes}"
        manifest = {"revision":REVISION,"status":"REVIEW_REQUIRED","publication_authorized":False,
                    "source":SOURCE_PAGE,"license":license_name,"license_url":license_url,"artist":artist,
                    "attribution":attribution,"source_start":START,"excerpt_seconds":EXCERPT,"commentary":COMMENTARY,
                    "commentary_voice":"generic offline synthetic voice, not Jay-Z or Dean Baquet",
                    "changes":changes,"media":checked,"transcript_automatic":transcript,
                    "handoff":{"file":"pilot.mp4","method":"Direct device upload inside Metricool Planner after explicit approval. Never submit a ZIP or temporary signed URL as a media URL.",
                               "verify":"Compare SHA-256, inspect attached MP4 in Planner, check duplicate posts and per-network status; no publishing without approval."},
                    "limitations":["Automatic transcript and exact edit boundary require human review",
                                   "Visible-face/mouth-motion cue is not validated speaker diarization",
                                   "No automatic upload or publication; V4 not the approved V3 artifact"]}
        (ROOT/"review.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
        (ROOT/"SHA256SUMS").write_text(f"{checked['sha256']}  pilot.mp4\n",encoding="utf-8")
        print("Private review created; publication disabled.",checked["sha256"])

def self_test():
    from types import SimpleNamespace as N
    words = [N(start=0,end=.4,word="Hello."),N(start=.5,end=.9,word="Speaker"),N(start=1,end=1.2,word="turn"),
             N(start=2,end=2.3,word="later"),N(start=16,end=16.5,word="cut")]
    result = list(groups(words,EXCERPT))
    assert [[x.word for x in g] for g in result] == [["Hello."],["Speaker","turn"],["later"]]
    assert stamp(59.999)=="0:01:00.00"
    with tempfile.TemporaryDirectory(prefix="offscript-test-") as temp:
        p=pathlib.Path(temp)
        tr=make_captions([N(words=words)],p/"captions.ass")
        assert tr=="Hello. Speaker turn later"
        assert "cut" not in (p/"captions.ass").read_text()
        narration(p/"voice.wav")
        assert float(probe(p/"voice.wav")["format"]["duration"]) < CARD_SECONDS
    print("PASS: caption boundaries, timestamps, and offline narration.")

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        main()
