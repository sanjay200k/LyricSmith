# golden/ — reference run for the refactor

- `score.json`: score of `tests\data\tamil_one.txt` (seed 1, ta-IN-PallaviNeural, octave 0, backing on).
- `hashes.json`: SHA-256 of the wav, mid, lrc and delivery.txt from that run (no audio is committed).

Check:       `.venv311\Scripts\python.exe tools\check_golden.py`  (prints SAME or DIFFERENT)
Regenerate:  `.venv311\Scripts\python.exe tools\check_golden.py --make`  (only when a change of output is intended)

The audio hash needs the edge-tts clip in `cache\` (it is there after the first run; edge is online).
