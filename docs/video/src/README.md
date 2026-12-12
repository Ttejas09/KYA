# How the tutorial videos were made

`vid.py` turns each `partN.py` (narration + whiteboard drawings + real browser actions) into a video:
the narration is spoken by Microsoft's online neural voice (edge-tts, en-IN-NeerjaNeural), each drawing
appears on the word that names it, and the console and bank scenes are real Playwright recordings of
`python kya.py console` (port 8290, golden replays) and a spare bank (port 8095, record mode).
Tools (not project dependencies): `pip install --target <scratch> edge-tts imageio-ffmpeg`, then
`PYTHONPATH="<this folder>;<scratch>" python vid.py part1.py ... part6.py`. The MP4s are git-ignored.
