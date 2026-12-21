"""Offline audio integrity and speech recognition QA; never publishes.

Requires ffmpeg and verified local Whisper.cpp CLI + model. ASR is not a
substitute for subjective listening: it detects many intelligibility issues,
not all voice artifacts/pronunciation or emotional tone.
"""
import argparse
import difflib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata
import hashlib

MODEL_SHA="921e4cf8686fdd993dcd081a5da5b6c365bfde1162e72b08d75ac75289920b1f"

def run(*a):
    return subprocess.run([str(x) for x in a],check=True,capture_output=True,text=True)

def normalized(v):
    return re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKD",v.lower()).replace("’", "'"))

def diff_words(expected,actual):
    a=normalized(expected);b=normalized(actual)
    ops=[]
    distance=0
    # SequenceMatcher identifies human-readable differences; algorithm is a
    # conservative edit estimate, not formal minimum Levenshtein WER.
    for action,i,j,k,l in difflib.SequenceMatcher(a=a,b=b,autojunk=False).get_opcodes():
        if action=="equal":continue
        distance+=max(j-i,l-k)
        ops.append({"type":action,"expected":" ".join(a[i:j]),"recognized":" ".join(b[k:l])})
    return distance/max(1,len(a)),ops

def main():
    p=argparse.ArgumentParser();p.add_argument("--manifest",type=Path,required=True);p.add_argument("--video",type=Path,required=True)
    p.add_argument("--format",choices=["full","teaser"],required=True);p.add_argument("--whisper",type=Path,required=True);p.add_argument("--model",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    with a.model.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=MODEL_SHA:raise ValueError("Unexpected ASR model hash")
    m=json.loads(a.manifest.read_text());scenes=m["scenes"]
    if a.format=="teaser":
        by={s["id"]:s for s in scenes};scenes=[by[i] for i in m["teaser_scene_ids"]]+([m["teaser_outro"]] if m.get("teaser_outro") else [])
    expected=" ".join(s["caption"] for s in scenes)
    with tempfile.TemporaryDirectory(prefix="private-offscript-qc-") as d:
        root=Path(d);wav=root/"narration.wav";out=root/"recognition"
        run("ffmpeg","-nostdin","-hide_banner","-loglevel","error","-i",a.video,"-vn","-ar","16000","-ac","1","-c:a","pcm_s16le",wav)
        res=run(a.whisper,"-m",a.model,"-f",wav,"-t","2","-otxt","-of",out)
        actual=out.with_suffix(".txt").read_text().strip()
    ratio,delta=diff_words(expected,actual)
    ff=run("ffmpeg","-nostdin","-hide_banner","-i",a.video,"-vn","-af","loudnorm=I=-16:LRA=9:TP=-1.5:print_format=json","-f","null","-")
    levels=json.loads(re.findall(r"\{\s*\"input_i\".*?\}",ff.stderr,re.S)[-1])
    lufs=float(levels["input_i"]);peak=float(levels["input_tp"])
    ff=run("ffmpeg","-nostdin","-hide_banner","-i",a.video,"-vn","-af","silencedetect=n=-40dB:d=1.0","-f","null","-")
    pauses=[float(x) for x in re.findall(r"silence_duration: ([0-9.]+)",ff.stderr)]
    report={"format":a.format,"match_estimate":round(1-ratio,4),"loudness_lufs":lufs,"true_peak_dbtp":peak,
            "longest_detected_pause_sec":max(pauses,default=0),"recognized_text":actual,"differences":delta,
            "technical_audio_pass":bool(math.isfinite(lufs) and -19<=lufs<=-13 and peak<=-0.5 and max(pauses,default=0)<=2 and ratio<=0.12),
            "subjective_listening_performed":False,"publish_ready":False,
            "note":"Inspect all transcription differences including names and numbers. Audio metrics and ASR cannot prove natural tone or flawless pronunciation."}
    a.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:report[k] for k in ("format","match_estimate","loudness_lufs","true_peak_dbtp","longest_detected_pause_sec","technical_audio_pass","subjective_listening_performed","publish_ready")},indent=2))

if __name__=="__main__":main()
