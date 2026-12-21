"""Offscript original newsroom renderer. Local rendering only; never uploads or publishes.

Usage:
  python studio/newsroom.py --manifest /private/story.json --output /private/out \
    --piper-model /private/models/en_US-ljspeech-medium.onnx
  python studio/newsroom.py --smoke --output /tmp/offscript-smoke

The manifest and assets are intentionally kept outside the public repository.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter

FPS = 30
FULL = (1920, 1080)
VERTICAL = (1080, 1920)
TECH = (960, 540)
TECH_VERT = (540, 960)
MAX_WORDS = 13
LICENSES = {"own-original", "public-domain", "cc0", "cc-by-3.0", "cc-by-4.0", "explicit-commercial-license"}
IMAGE_MOTIONS = (None, "slow-push", "pull-back", "pan-left", "pan-right")
PIPER_VOICE_SOURCE = "https://huggingface.co/rhasspy/piper-voices/blob/v1.0.0/en/en_US/ljspeech/medium/MODEL_CARD"
PIPER_MODEL_SHA256 = "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22"
PIPER_DATA_SOURCE = "https://keithito.com/LJ-Speech-Dataset/"
PALETTE = {"navy": "#0c1426", "ink":"#101929", "paper":"#f3f5ff", "muted":"#bac6df", "mint":"#75eed2", "violet":"#aebaff"}
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def run(*parts, input_text=None):
    return subprocess.run([str(p) for p in parts], input=input_text, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
def ff(*parts):
    return run("ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *parts)
def probe(path):
    return json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of","json",path).stdout)
def duration(path):
    return float(probe(path)["format"]["duration"])
def url(v):
    u=urlparse(v or "")
    return u.scheme=="https" and bool(u.netloc) and not u.username and not u.password
def string(v, label, limit=300):
    if not isinstance(v,str) or not v.strip() or len(v)>limit or any(ord(c)<32 and c not in '\n\t' for c in v):
        raise ValueError(f"Invalid {label}")
    return v.strip()
def local(root, value):
    p=(root / string(value,"asset path",1000)).resolve()
    if not p.is_relative_to(root.resolve()) or not p.is_file():
        raise ValueError("Missing asset or path outside story folder")
    return p
def rights(r, field):
    if not isinstance(r,dict) or r.get("commercial_use_verified") is not True or r.get("license") not in LICENSES:
        raise ValueError(f"{field}: commercial reuse/derivative rights require verification (NC/ND rejected)")
    string(r.get("credit"),"credit",150)
    if r["license"]!="own-original" and not url(r.get("source")):
        raise ValueError(f"{field}: public source/license documentation required")
    if r["license"]=="explicit-commercial-license" and not r.get("evidence"):
        raise ValueError(f"{field}: private documentary evidence required")
def validate(m, root, smoke=False):
    if not isinstance(m,dict): raise ValueError("Manifest must be an object")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{3,90}",m.get("story_id","")): raise ValueError("Invalid story ID")
    string(m.get("title"),"title",100);string(m.get("category"),"category",45)
    sources=m.get("sources",[])
    if not isinstance(sources,list) or len(set(sources))<2 or not all(url(x) for x in sources): raise ValueError("At least two distinct verified source URLs required")
    if not smoke and any(urlparse(x).hostname in {"example.com","example.org","example.net"} for x in sources):raise ValueError("Placeholder sources not allowed")
    if m.get("facts_verified") is not True or m.get("original_editorial") is not True: raise ValueError("Originality and facts must be verified before production")
    scenes=m.get("scenes",[])
    if not isinstance(scenes,list) or not (3<=len(scenes)<=90): raise ValueError("Need 3–90 scenes")
    ids=set()
    for s in scenes:
        i=s.get("id")
        if not isinstance(i,str) or not re.fullmatch(r"[a-z0-9-]{1,60}",i) or i in ids: raise ValueError("Invalid/duplicate scene ID")
        ids.add(i);string(s.get("headline"),"headline",67);string(s.get("caption"),"caption",115)
        if len(s["caption"].split())>MAX_WORDS: raise ValueError("Caption must be a short, naturally paced phrase (13 words maximum)")
        if s.get("kind") not in ("image","video"): raise ValueError("An original or licensed visual is required for each scene")
        local(root,s["visual"]);rights(s.get("visual_rights"),f"{i} visual")
        if "vertical_visual" in s:
            local(root,s["vertical_visual"]);rights(s.get("vertical_visual_rights"),f"{i} vertical visual")
        if s.get("image_motion") not in IMAGE_MOTIONS:raise ValueError("Unknown image motion")
        if s.get("image_motion") and (s["kind"]!="image" or s["visual_rights"]["license"]!="own-original" or ("vertical_visual" in s and s["vertical_visual_rights"]["license"]!="own-original")):
            raise ValueError("Illustration motion allowed only on own-original stills")
        if "audio" in s:
            local(root,s["audio"]);rights(s.get("audio_rights"),f"{i} audio")
        if s.get("kind")=="video":
            start=s.get("start",0)
            if not isinstance(start,(int,float)) or not math.isfinite(start) or start<0: raise ValueError("Invalid clip start")
    teaser=m.get("teaser_scene_ids",[])
    if not isinstance(teaser,list) or len(teaser)<2 or len(teaser)!=len(set(teaser)) or not all(i in ids for i in teaser): raise ValueError("Choose at least two distinct report scenes for the teaser")
    if "teaser_outro" in m:
        s=m["teaser_outro"]
        if not isinstance(s.get("id"),str) or not re.fullmatch(r"[a-z0-9-]{1,60}",s["id"]) or s["id"] in ids: raise ValueError("Invalid or duplicate teaser outro ID")
        if s.get("kind")=="video" and (not isinstance(s.get("start",0),(int,float)) or not math.isfinite(s.get("start",0)) or s.get("start",0)<0):raise ValueError("Invalid outro clip start")
        local(root,s["visual"]);rights(s.get("visual_rights"),"outro visual")
        if "vertical_visual" in s:
            local(root,s["vertical_visual"]);rights(s.get("vertical_visual_rights"),"outro vertical visual")
        if s.get("image_motion") not in IMAGE_MOTIONS:raise ValueError("Unknown outro image motion")
        if s.get("image_motion") and (s["kind"]!="image" or s["visual_rights"]["license"]!="own-original" or ("vertical_visual" in s and s["vertical_visual_rights"]["license"]!="own-original")):
            raise ValueError("Illustration motion allowed only on own-original stills")
        string(s.get("headline"),"outro headline",67);string(s.get("caption"),"outro caption",115)
        if s.get("kind") not in ("image","video") or len(s["caption"].split())>MAX_WORDS: raise ValueError("Invalid outro")
        if s.get("audio"):local(root,s["audio"]);rights(s.get("audio_rights"),"outro audio")
    if not smoke and len(scenes)<16:raise ValueError("Full report needs varied visuals and substantial original context (at least 16 scenes)")
    return m

def font(size,bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, max(10,int(size)))
def wrap(draw, text, f, max_width):
    out=[];line=""
    for word in text.split():
        test=(line+" "+word).strip()
        if draw.textlength(test,font=f)>max_width and line:
            out.append(line);line=word
        else:line=test
    if line:out.append(line)
    if any(draw.textlength(line,font=f)>max_width for line in out):raise ValueError("One word exceeds usable width")
    return out
def fit_text(draw, text, size, width, rows, bold=False):
    for n in range(int(size),int(size*.61)-1,-2):
        f=font(n,bold)
        try:lines=wrap(draw,text,f,width)
        except ValueError:continue
        if len(lines)<=rows:return f,lines
    raise ValueError(f"Cannot safely fit text: {text[:50]}")
def text_lines(draw,lines,f,x,y,fill,step,center=False,width=0):
    for row in lines:
        xx=x+(width-draw.textlength(row,font=f))/2 if center else x
        draw.text((xx,y),row,font=f,fill=fill,anchor="lt")
        y+=step
def layout(size):
    w,h=size;v=h>w;scale=w/(1080 if v else 1920);margin=int((76 if v else 66)*scale)
    if v:
        return {"v":v,"scale":scale,"margin":margin,"top":int(104*scale),"headline_y":int(200*scale),
                "visual_y":int(370*scale),"visual_h":int(920*scale),"caption_y":int(1320*scale),
                "caption_h":int(310*scale),"right":int(160*scale),"bottom":int(1710*scale)}
    return {"v":v,"scale":scale,"margin":margin,"top":int(42*scale),"headline_y":int(98*scale),
            "visual_y":int(240*scale),"visual_h":int(590*scale),"caption_y":int(855*scale),
            "caption_h":int(155*scale),"right":margin,"bottom":int(1040*scale)}
def overlay(scene,manifest,size,output,idx,total,smoke):
    w,h=size;L=layout(size);k=L["scale"];m=L["margin"];v=L["v"]
    im=Image.new("RGBA",size,(12,20,38,0));d=ImageDraw.Draw(im)
    d.rectangle((0,0,w,L["visual_y"]+int(4*k)),fill=PALETTE["navy"])
    d.rectangle((0,L["visual_y"]+L["visual_h"],w,h),fill=PALETTE["navy"])
    # Header: concise category label and persistent brand. No decorative filler.
    d.rounded_rectangle((m,L["top"],m+int(18*k),L["top"]+int(46*k)),radius=int(5*k),fill=PALETTE["mint"])
    d.text((m+int(34*k),L["top"]), "OFFSCRIPT MEDIA",font=font((36 if v else 36)*k,True),fill=PALETTE["paper"],anchor="lt")
    if v:
        category=manifest["category"].upper()
        cf,_=fit_text(d,category,26*k,w-m-L["right"],1,True)
        d.text((m,L["headline_y"]-int(39*k)),category,font=cf,fill=PALETTE["mint"],anchor="lt")
    else:
        txt=manifest["category"].upper()
        cf,_=fit_text(d,txt,27*k,w*.32,1,True)
        d.text((w-m-d.textlength(txt,font=cf),L["top"]+int(5*k)),txt,font=cf,fill=PALETTE["mint"],anchor="lt")
    f,lines=fit_text(d,scene["headline"],(62 if v else 63)*k,w-m-L["right"],2,True)
    text_lines(d,lines,f,m,L["headline_y"],PALETTE["paper"],int(f.size*1.17))
    # Narrow provenance strip, credits displayed on the actual scene.
    credit=scene["visual_rights"]["credit"]
    f,lines=fit_text(d,credit, (23 if v else 21)*k,w-m-L["right"],1,False)
    d.rectangle((0,L["visual_y"]+L["visual_h"]-int(42*k),w,L["visual_y"]+L["visual_h"]),fill=(8,15,28,216))
    d.text((m,L["visual_y"]+L["visual_h"]-int(31*k)),lines[0],font=f,fill=PALETTE["muted"],anchor="lt")
    # Fixed safe caption zone. Captions never cover the visual or app controls.
    f,lines=fit_text(d,scene["caption"],(55 if v else 48)*k,w-m-L["right"]-int(44*k),3 if v else 2,True)
    x0=m;y0=L["caption_y"]
    d.rounded_rectangle((x0,y0,w-L["right"],y0+L["caption_h"]),radius=int(22*k),fill="#172641")
    d.rounded_rectangle((x0,y0,x0+int(7*k),y0+L["caption_h"]),radius=int(3*k),fill=PALETTE["mint"])
    step=int(f.size*1.26);start=y0+(L["caption_h"]-len(lines)*step)//2
    text_lines(d,lines,f,x0+int(24*k),start,PALETTE["paper"],step)
    # Small progress line is functional: marks this report's scene sequence.
    by=L["bottom"];width=w-m-L["right"];d.rounded_rectangle((m,by,m+width,by+int(6*k)),radius=int(3*k),fill="#26354e")
    d.rounded_rectangle((m,by,m+int(width*(idx+1)/total),by+int(6*k)),radius=int(3*k),fill=PALETTE["mint"])
    if smoke:
        d.text((m,by-int((39 if v else 25)*k)),"TECHNICAL TEST — DO NOT PUBLISH",font=font(22*k,True),fill="#ffd49c",anchor="lt")
    im.save(output)

def picture_canvas(path, size, dst, motion=None):
    w,h=size
    im=ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    # A solid newsroom backdrop prevents duplicate ghost imagery from a blurred
    # image, and preserves the complete credited source.
    bg=Image.new("RGB",(w,h),"#0c1426")
    # Pan and pull-back start at a 4.5% digital zoom. The 4.5% border
    # on every side exceeds the maximum total crop (1 - 1/1.045).
    factor=.955 if motion=="slow-push" else (.91 if motion else 1.)
    safe=(int(w*factor),int(h*factor))
    fg=ImageOps.contain(im,safe,Image.Resampling.LANCZOS)
    bg.paste(fg,((w-fg.width)//2,(h-fg.height)//2))
    bg.save(dst)

def illustration_motion(motion, w, h, frames):
    """Safe camera motion for original padded illustrations only."""
    p=f"min(on/{max(1,frames)},1)"
    center_x="(iw-iw/zoom)/2"
    y="(ih-ih/zoom)/2"
    if motion=="slow-push":z=f"1+0.02*{p}";x=center_x
    elif motion=="pull-back":z=f"1.045-0.045*{p}";x=center_x
    elif motion=="pan-left":z="1.045";x=f"(iw-iw/zoom)*(1-{p})"
    elif motion=="pan-right":z="1.045";x=f"(iw-iw/zoom)*{p}"
    else:raise ValueError("Unknown image motion")
    return (f"scale={w*2}:{h*2},zoompan=z='{z}':x='{x}':y='{y}':"
            f"d=1:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p")

def synth(scene,root,out,model,smoke):
    if scene.get("audio"):
        src=local(root,scene["audio"])
    else:
        src=out.with_suffix(".raw.wav")
        if smoke and not model:
            # Flite is deliberately a test voice only; no substitution in real mode.
            inp=out.with_suffix(".txt");inp.write_text(scene["caption"],encoding="utf-8")
            ff("-f","lavfi","-i",f"flite=textfile={inp.as_posix()}:voice=slt","-c:a","pcm_s16le",src)
        elif model:
            piper=shutil.which("piper")
            if not piper:raise RuntimeError("Piper not installed; no paid or fallback TTS")
            run(piper,"--model",model,"--output_file",src,input_text=scene["caption"]+"\n")
        else:
            raise RuntimeError("Provide rights-cleared narration audio or verified offline Piper model")
    # Convert to consistent PCM and leave a small natural breath between phrases.
    ff("-i",src,"-vn","-af","highpass=f=65,apad=pad_dur=0.14","-ar","48000","-ac","2","-c:a","pcm_s16le",out)
    sec=duration(out)
    if not math.isfinite(sec) or sec<0.5 or sec>13:raise ValueError(f"Unusable narration duration for {scene['id']}: {sec}")
    return math.ceil(sec*FPS)/FPS

def render_scene(scene,m,root,tmp,size,audio,sec,idx,total,smoke):
    w,h=size;L=layout(size)
    # Reserve the credit strip separately. Never place it over factual artwork,
    # labels, lower thirds or footage (verified issue found in the real pilot).
    vh=((L["visual_h"]-int(42*L["scale"]))//2)*2;vy=L["visual_y"]
    if L["v"] and scene.get("vertical_visual"):
        scene={**scene,"visual":scene["vertical_visual"],"visual_rights":scene["vertical_visual_rights"]}
    cover=tmp/f"overlay-{idx}.png";overlay(scene,m,size,cover,idx,total,smoke)
    vid=local(root,scene["visual"]);path=tmp/f"scene-{idx:03}.mp4"
    args=[]
    if scene["kind"]=="image":
        pic=tmp/f"visual-{idx}.jpg";motion=scene.get("image_motion")
        picture_canvas(vid,(w,vh),pic,motion)
        args=["-loop","1","-framerate",str(FPS),"-i",pic]
        if motion:
            # Original padded artwork only; no crop of labels or data, and no
            # artificial motion applied to third-party evidence.
            frames=max(1,round(sec*FPS)-1)
            source=f"[0:v]{illustration_motion(motion,w,vh,frames)}[v];"
        else:source=f"[0:v]scale={w}:{vh},setsar=1,format=yuv420p[v];"
    else:
        start=float(scene.get("start",0));available=duration(vid)-start
        if available+0.04<sec:raise ValueError(f"Video scene {scene['id']} exceeds authorized source interval")
        args=["-ss",str(start),"-i",vid]
        # Keep the complete original clip, no ghosted duplicate background,
        # no stretch or cropped labels. Portrait sources can be supplied
        # separately via vertical_visual with their own verified rights.
        source=(f"[0:v]fps={FPS},scale={w}:{vh}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad={w}:{vh}:(ow-iw)/2:(oh-ih)/2:color=0x0c1426,setsar=1,format=yuv420p[v];")
    graph=source+f"[v]pad={w}:{h}:0:{vy}:color=0x0c1426[canvas];[canvas][1:v]overlay=0:0:shortest=1,format=yuv420p[out];[2:a]apad[a]"
    ff(*args,"-loop","1","-framerate",str(FPS),"-i",cover,"-i",audio,
       "-filter_complex_threads","2","-filter_complex",graph,"-map","[out]","-map","[a]",
       "-t",f"{sec:.6f}","-r",str(FPS),"-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p","-threads","2",
       "-c:a","aac","-b:a","192k","-ar","48000","-ac","2",path)
    return path

def assemble(scenes,m,root,tmp,size,audios,secs,dest,smoke):
    tmp.mkdir(parents=True,exist_ok=True)
    files=[render_scene(s,m,root,tmp,size,audios[s["id"]],secs[s["id"]],i,len(scenes),smoke) for i,s in enumerate(scenes)]
    # Absolute paths are generated locally; avoid concat escape/path traversal by using basenames.
    concat=tmp/"list.txt";concat.write_text("".join(f"file '{p.name}'\n" for p in files))
    ff("-f","concat","-safe","1","-i",concat,"-map","0:v:0","-map","0:a:0","-c:v","copy",
       "-af","loudnorm=I=-16:LRA=9:TP=-1.5","-c:a","aac","-b:a","192k","-ar","48000","-ac","2",
       "-movflags","+faststart",dest)
    # Decode every frame and check streams; no upload here.
    ff("-i",dest,"-f","null","-")
    pr=probe(dest);vs=next(s for s in pr["streams"] if s["codec_type"]=="video");au=next(s for s in pr["streams"] if s["codec_type"]=="audio")
    if (vs["width"],vs["height"])!=size or vs["codec_name"]!="h264" or au["codec_name"]!="aac":raise RuntimeError("Output stream validation failed")
    expected=sum(secs[s["id"]] for s in scenes);actual=float(pr["format"]["duration"])
    if abs(actual-expected)>max(1.2,len(scenes)*.05):raise RuntimeError(f"Duration mismatch: {actual} vs {expected}")
    with dest.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
    return {"file":dest.name,"duration":round(actual,3),"width":size[0],"height":size[1],"video":"h264","audio":"aac",
            "sha256":digest,"caption_count":len(scenes)}
def smoke_fixture(root):
    root.mkdir(parents=True,exist_ok=True)
    for i in range(4):
        im=Image.new("RGB",(1280,720),("#0f263c","#293757","#173e43","#173249")[i]);d=ImageDraw.Draw(im)
        for j in range(8):
            x=120+j*145;y=365-int((j+1)*(18+4*i))
            d.rounded_rectangle((x,y,x+95,610),radius=18,fill=("#4b9595","#9aaade","#6bc4ad","#879ed5")[i])
        d.text((80,68),f"ORIGINAL TEST DIAGRAM {i+1}",font=font(46,True),fill=PALETTE["paper"])
        d.text((80,130),"Synthetic data • mechanical render validation only",font=font(27),fill=PALETTE["muted"])
        im.save(root/f"visual-{i}.png")
    caps=["This is a mechanical test of the original report renderer.","Each scene has synchronized captions and a separate visual.","The vertical version preserves the complete image and credits.","Watch the complete report on YouTube after publication."]
    r={"license":"own-original","credit":"Offscript original test graphic","commercial_use_verified":True}
    scenes=[{"id":f"test-{i}","headline":h,"caption":caps[i],"kind":"image","visual":f"visual-{i}.png","visual_rights":r,"image_motion":("slow-push","pull-back","pan-right","pan-left")[i]}
        for i,h in enumerate(["Original report","Context and evidence","Designed for vertical viewing","Full report on YouTube"])]
    # Example URLs are deliberately restricted to this synthetic fixture; never use in production.
    return {"story_id":"technical-smoke","title":"Offscript Technical Smoke Test","category":"TEST / NOT FOR PUBLICATION",
            "sources":["https://example.com/fixture-a","https://example.com/fixture-b"],"facts_verified":True,"original_editorial":True,
            "scenes":scenes[:3],"teaser_scene_ids":["test-0","test-2"],"teaser_outro":scenes[3]}
def main():
    a=argparse.ArgumentParser();a.add_argument("--manifest",type=Path);a.add_argument("--output",type=Path,required=True);a.add_argument("--piper-model",type=Path);a.add_argument("--smoke",action="store_true");a.add_argument("--smoke-full-res",action="store_true");p=a.parse_args()
    if p.smoke_full_res and not p.smoke:raise ValueError("Full-resolution smoke flag requires smoke mode")
    if p.smoke and p.manifest:raise ValueError("Smoke mode accepts no real media")
    if not p.smoke and not p.manifest:raise ValueError("Missing story manifest")
    out=p.output.resolve();out.mkdir(parents=True,exist_ok=True)
    if any((out/x).exists() for x in ("full.mp4","teaser.mp4","review.json")):raise FileExistsError("Use new output folder to avoid duplicate/stale media")
    with tempfile.TemporaryDirectory(prefix="offscript-news-") as d:
        tmp=Path(d)
        if p.smoke:
            root=tmp/"fixture";m=smoke_fixture(root)
            # CI also exercises real moving-video framing. Synthetic testsrc2
            # is generated locally; no third-party media is fetched or posted.
            ff("-f","lavfi","-i","testsrc2=size=960x540:rate=30","-t","10","-c:v","libx264","-preset","ultrafast","-pix_fmt","yuv420p",root/"motion-fixture.mp4")
            m["scenes"].append({"id":"test-moving-video","kind":"video","visual":"motion-fixture.mp4",
                "headline":"Original moving test pattern","caption":"The moving clip retains its original aspect ratio and separate credits.",
                "visual_rights":m["scenes"][0]["visual_rights"]})
            m["teaser_scene_ids"].append("test-moving-video")
        else:root=p.manifest.resolve().parent;m=json.loads(p.manifest.read_text())
        validate(m,root,p.smoke)
        if p.piper_model:
            model=p.piper_model.resolve()
            if model.name!="en_US-ljspeech-medium.onnx" or not model.is_file() or not Path(str(model)+".json").is_file():
                raise ValueError("Only the verified LJ Speech model/config is accepted; no silent alternate voice")
            with model.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=PIPER_MODEL_SHA256:raise ValueError("Piper model hash does not match pinned verified voice")
        else:model=None
        all_scenes=m["scenes"]+([m["teaser_outro"]] if "teaser_outro" in m else [])
        audios={};secs={}
        for s in all_scenes:
            path=tmp/f"{s['id']}.wav";secs[s["id"]]=synth(s,root,path,model,p.smoke);audios[s["id"]]=path
        by={s["id"]:s for s in m["scenes"]};teaser=[by[i] for i in m["teaser_scene_ids"]]+([m["teaser_outro"]] if "teaser_outro" in m else [])
        full_len=sum(secs[s["id"]] for s in m["scenes"]);short_len=sum(secs[s["id"]] for s in teaser)
        if not p.smoke and (not 120<=full_len<=480 or not 30<=short_len<=60 or full_len<short_len*2):
            raise ValueError(f"Report needs 120–480 seconds and a 30–60 second teaser; actual {full_len:.1f}s / {short_len:.1f}s")
        f=assemble(m["scenes"],m,root,tmp/"full",TECH if p.smoke and not p.smoke_full_res else FULL,audios,secs,out/"full.mp4",p.smoke)
        t=assemble(teaser,m,root,tmp/"teaser",TECH_VERT if p.smoke and not p.smoke_full_res else VERTICAL,audios,secs,out/"teaser.mp4",p.smoke)
        review={"story_id":m["story_id"],"technical_pass":True,"publish_ready":False,"smoke_only":p.smoke,
                "full":f,"teaser":t,"sources":m["sources"],"narration":("Piper LJ Speech synthetic test only" if model else "flite test only") if p.smoke else "provided licensed narration or Piper LJ Speech",
                "piper_model_card":PIPER_VOICE_SOURCE,"piper_dataset":PIPER_DATA_SOURCE,
                "asset_attribution":[{"id":s["id"],"visual":s["visual_rights"],"vertical_visual":s.get("vertical_visual_rights"),"audio":s.get("audio_rights")} for s in all_scenes],
                "required_review":["Verify every factual claim and commercial right","Watch full and teaser; inspect framing/captions/attribution","Listen to audio; natural pacing, no distortion, accurate pronunciation","Check descriptions, platform compliance and duplicate posts","Verify full YouTube public URL before releasing teaser"]}
        (out/"review.json").write_text(json.dumps(review,indent=2)+"\n")
        print(json.dumps({k:review[k] for k in ("story_id","technical_pass","publish_ready","smoke_only","full","teaser")},indent=2))
if __name__=="__main__":main()
