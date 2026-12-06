# TODO_TAMIL — unclear cases (NOT guessed in v0)

The Tamil front-end v0 (`text_frontend/tamil.py`) does only what the spec says. Each case below
needs a native speaker or a grammar source to decide. Next to each one is what v0 does today.

| # | Case | Example | What v0 does today |
|---|------|---------|----------------|
| 1 | ஐ / ஔ as diphthongs (ai / au): one long vowel or a glide? | ஐந்து, ஔவை | nedil, one syllable, may hold |
| 2 | ஐகாரக் குறுக்கம் (ai shortened when not word-initial) | மாலை, கை | nedil (not shortened) |
| 3 | குற்றியலுகரம் / word-final உ (half-length u after a stop) | பாட்டு, காற்று, அன்பு | normal open kuril: never stretched, the hold moves back |
| 4 | Coda type of grantha meis ஷ் ஸ் ஜ் ஹ் and of ஃ | புஷ்பம், எஃகு | coda_type None: heavy weight but never holds |
| 5 | Multi-mei coda type (sonorant + stop) | வாழ்க், மலர்ந் | "stop" if any stop mei is in it, else "sonorant" |
| 6 | Open-kuril fallback: the spec says "nearest earlier heavy", but a stop-coda kuril is heavy and also "stays short" | லக்ஷ்மி, விளக்கு | goes to the nearest earlier *holdable* syllable (never a stop-coda kuril) |
| 7 | Moving the hold across words | தமிழ் என் மொழி (no holdable syllable in மொழி) | same word only: kept short |
| 8 | Word-initial clusters other than ஸ்ரீ / க்ஷ / ஸ்வ | ப்ரியா, ஸ்டார் | every mei before the first vowel attaches forward (onset) |
| 9 | Digits, Latin letters or stray signs inside a Tamil word | 2கண், loveஅம்மா | glued to the current syllable; romanizer passes them through |
| 10 | Tamil function / emotion / sound word lists (auto rules) | என், ஒரு, அன்பு | English lists only, so no Tamil word gets "func" or "emotion" |
| 11 | Edge WordBoundary marks for Tamil (word count vs score) | all | tamil_one.txt matched (no warning); other lines not checked |
| 12 | A short (not held) kuril + long coda: the coda takes most of the note | ணம் with --no-heavy-coda-hold: 76 % of the note is coda | not capped (cap only for held syllables). Should short notes get a cap too? |
| 13 | Romanizer: ISO-15919 "ṉ ṟ ḻ ḵ", no sandhi / voicing (க = k even when it sounds g) | பயணம் -> payaṇam | letter-by-letter; used only for MIDI lyrics + alignment |
| 14 | Female voice range check warns at 285-403 Hz (known O4) | ta-IN-PallaviNeural --octave 0 | warning only |

Please mark each row with the decision. Then the rule can be coded and tested.
