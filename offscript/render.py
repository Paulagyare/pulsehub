"""Render a reviewed, original story manifest into a vertical narrated MP4.
Requires ffmpeg, ffprobe, piper and a commercially permitted voice model.
"""
import argparse,json,pathlib,subprocess,tempfile,textwrap
def run(*args,**kw):
    return subprocess.run(args,check=True,**kw)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("manifest");p.add_argument("--model",required=True);p.add_argument("--output",default="offscript.mp4")
    a=p.parse_args()
    m=json.loads(pathlib.Path(a.manifest).read_text())
    if not m.get("approved") or not m.get("sources") or not m.get("scenes"):
        raise ValueError("Reviewed script, sources and scenes required")
    with tempfile.TemporaryDirectory() as tmp:
        d=pathlib.Path(tmp)
        for i,s in enumerate(m["scenes"]):
            narration=s["narration"].strip()
            if not narration: raise ValueError("Empty narration")
            wav=d/f"{i}.wav"
            run("piper","--model",a.model,"--output_file",str(wav),input=narration,text=True)
            caption=d/f"{i}.txt"
            caption.write_text("\n".join(textwrap.wrap(narration,30)))
            if len(caption.read_text().splitlines())>12: raise ValueError("Split long scenes")
            vf=f"drawtext=text=OFFSCRIPT MEDIA:fontsize=52:fontcolor=white:x=(w-tw)/2:y=180,drawtext=textfile={caption}:expansion=none:fontsize=54:fontcolor=white:line_spacing=14:x=(w-tw)/2:y=(h-th)/2"
            run("ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=0x111827:s=1080x1920:r=30","-i",str(wav),"-vf",vf,"-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-ar","48000","-ac","1","-shortest",str(d/f"{i}.mp4"))
        listing=d/"concat.txt"
        listing.write_text("".join(f"file '{i}.mp4'\n" for i in range(len(m["scenes"]))))
        run("ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",str(listing),"-c","copy","-movflags","+faststart",a.output)
if __name__=="__main__": main()
