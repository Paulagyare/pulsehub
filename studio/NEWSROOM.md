# Offscript newsroom renderer (development)

This code renders an original landscape explainer and a derivative vertical promotional cut. It **never publishes or uploads** and never marks a render publication-ready. The older archival clip renderer is unchanged.

## Install and test

Python 3.11+, FFmpeg/ffprobe with libx264, AAC, flite (test only), Pillow, and DejaVu fonts. Use a new private output folder. For production, supply scene narration audio with verified commercial rights, or install offline Piper 1.2.0 and the LJ Speech medium model and matching configuration pinned to v1.0.0:

- https://huggingface.co/rhasspy/piper-voices/tree/v1.0.0/en/en_US/ljspeech/medium
- Model card: https://huggingface.co/rhasspy/piper-voices/blob/v1.0.0/en/en_US/ljspeech/medium/MODEL_CARD
- Public-domain dataset: https://keithito.com/LJ-Speech-Dataset/

The ONNX hash is enforced in code. Download the config from the exact same release. Do not substitute a voice with uncertain or noncommercial terms. A local voice must be reviewed for naturalness and pronunciation; mechanical test voice is not publishable.

```sh
cd studio
python -m unittest -v test_newsroom.py
python newsroom.py --smoke --smoke-full-res --output /tmp/offscript-smoke
python newsroom.py --manifest /private/story/story.json --output /private/story/rendered --piper-model /private/models/en_US-ljspeech-medium.onnx
```

## Private manifest contract

Never commit a real manifest or media on the public repository. Use a unique story ID (lowercase hyphenated) and a local private directory. Inputs:
- story_id, title, category, sources (at least two distinct verified HTTPS URLs), facts_verified=true, original_editorial=true
- scenes array (at least 16, realistically 25–70 depending on duration); unique id, headline max 67 characters, caption/narration phrase at most 13 words and 115 characters, kind image or video, visual (relative local asset), start (seconds for video; default 0), visual_rights
- optional audio (relative local narration file) with audio_rights. Otherwise verified offline voice model is mandatory.
- optional vertical_visual (relative local asset of the same kind) with separate vertical_visual_rights; create purposeful portrait composition for vertical clips.
- optional image_motion: slow-push, pull-back, pan-left, pan-right. These are restrained, non-cropping camera movements only for own-original illustrations, including any vertical asset. Omit for third-party evidence or video. Moving clips are aspect-preserving with a plain background, never ghosted duplicates.
- teaser_scene_ids (ordered, distinct ids from scenes); optional teaser_outro with the same fields and distinct id.
- rights object: license (own-original, public-domain, cc0, cc-by-3.0, cc-by-4.0, explicit-commercial-license), commercial_use_verified=true, credit, source (HTTPS rights documentation for non-original), evidence (required for explicit commercial licenses; store private evidence securely). A field asserting verification is not evidence; independently verify factual claims and license terms including derivative, commercial, third-party, attribution, territory and platform permissions before setting flags. Do not use NC/ND or missing rights. No music by default. Retain credit and license URLs in publication metadata.

Compose substantive original context, varied relevant visuals with source attribution and clear captions. Use video motion and credited footage when available; still-image scenes preserve image framing but do not artificially animate factual evidence. Label illustrations. No filler/padding. Full length 120–480 seconds and teaser 30–60 seconds; choose 3–6 minutes when justified by substance. The video narrator pronounces the caption phrase for each scene; provided audio must match captions.

## Output and quality gates

full.mp4 1920x1080 and teaser.mp4 1080x1920, H.264/AAC with normalized audio and faststart. Each scene has a distinct caption safe zone. review.json records technical results, file hashes, sources and asset rights, and stays private. A clean technical decode **does not establish editorial or playback quality**. Watch both videos, listen to narration, check captions, factual claims, licenses, sources, rights, visual clarity, no watermark, and exact publishing metadata. Never publish smoke fixtures or render failures; hold if no free delivery route or if actual playback review cannot be done.

Production handoff: use the authorized free vidIQ file-upload bridge (absolute local MP4 path) solely for media ingestion, then pass the ephemeral signed media URL directly to the authorized Metricool connector. Never commit or display signed URLs, upload drafts to a public release, or use paid options. Only post fully checked reports, deduplicate targets, verify full YouTube watch link before Instagram/TikTok teaser publication. Record actual public links and statuses, not merely scheduled timestamps. No “link in bio” claim without actual link verification.
