# Offscript Media content engine

Stage 1: reviewed script to portrait video. Install FFmpeg (with drawtext), Piper TTS and a voice model licensed for commercial output. Run `python offscript/render.py story.json --model /path/voice.onnx --output story.mp4`.

Manifest format: `{"approved":false,"sources":["https://source.example"],"scenes":[{"narration":"Original short scene narration."}]}`. Replace placeholder sources with verified sources and set approved only after editorial review. Each scene displays its narration as a caption card. No third-party footage or music is used. Preview the full video before scheduling.

Stage 2: daily research and script drafting via ChatGPT. Target three distinct stories per day. Verify claims, dates, rights, and AI disclosures. Avoid repetitive low-value content.

Stage 3: upload reviewed MP4 to a stable accessible HTTPS media URL, then schedule via connected Metricool in ChatGPT. YouTube needs title and audience designation; TikTok and Instagram require media. Keep secrets outside this public repository. Direct API access and plan limits must be verified before unattended scheduling. Never retry uncertain publishing results without reconciliation.

Not yet implemented: trend ingestion worker, hosted media storage, live dashboard integration, automatic publishing, individual comment retrieval. Renderer is an untested initial implementation. No live posts are created by this branch.
