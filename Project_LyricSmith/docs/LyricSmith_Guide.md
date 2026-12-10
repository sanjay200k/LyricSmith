# LyricSmith - Guide

# PART A - For everyone

This part is for the owner, friends and partners, in plain English. A computer word gets a one-line explanation the first time it is used. More words are in the **Glossary** at the end.

Guide version 3.6, 2026-12-10. Every number comes from a result file on this PC (`docs\guide_numbers.json` lists them). If something was never measured, the guide says "not measured yet". Nothing is guessed.

## A1. What LyricSmith is

> In short: you give LyricSmith the words of a song. It plans how to sing every syllable and gives you back a sound file where a voice sings your words to a new tune. Tamil, English and Tanglish all work.

![Lyrics to song](img/flow.png)

**Lyrics.** A plain text file, one sung line per line and a blank line between verses. It can be Tamil script (தமிழ்), English, or Tanglish (Tamil words written in English letters).

**Delivery plan.** For every syllable the program picks one of four lengths: **fast, normal, slow or hold** (a long, dragged note). It also picks a note, a loudness, and where to pause and breathe. The plan is like sheet music, written into a file called `score.json`.

**Voice.** A free Microsoft computer voice (**edge-tts**, a text-to-speech voice) says each line. A tool called **WORLD** (it changes the pitch and length of a recorded voice) bends that speech onto the notes and stretches the vowels.

**Singer's colour (optional).** **SVC** (singing voice conversion, a trained AI model) re-creates the bent voice so it sounds like a real singer, taken from a short recording. It needs a graphics card. If it fails, you still get the WORLD voice.

**Mix and files.** The program evens out the loudness, adds a little room sound and saves a `.wav` and `.mp3`, plus `.lrc` (lyrics with times, for karaoke) and `.mid` (the notes). Everything goes into one folder, `out\<tag>\`.

## A2. Current status in one page

> In short: English works well, and SVC makes it sound like a singer. Tamil words are clearest with the plain WORLD voice. With SVC the Tamil singing is smoother, but the words are still unclear. **Tamil SVC clarity is NOT solved.**

**Works well**

- Lyrics in, sung song out, with one command. Tune and timing are exact (SVC keeps {{en.s25_c0.9_k2.pitch}} % of English moments on the right note, and {{ta.s25_c0.9_k2.pitch}} % in Tamil).
- **English with SVC.** On the English test song the default SVC setting scores voice match **{{en.s25_c0.9_k2.spk}}** (the talking voice: {{en.world.spk}}; the real singer against themself: {{en.ceiling.spk}}). Word error **{{en.s25_c0.9_k2.err}}** (WER, share of words heard wrong), the same as the voice before conversion ({{en.world.err}}). In short: it sounds much more like the singer, and the words stay as clear.
- **Tamil with WORLD** (the Tamil preset: octave 0, light expression on held vowels only, 80 bpm). By ear the words are clear. This is the recommended Tamil path today (A4).
- Tamil syllables, long and short vowels and hold rules follow real Tamil grammar.
- Safety net: if anything in SVC fails, the song is still written with the WORLD voice.

**Works partly**

- **Tamil with SVC.** The singing sounds smoother and more like a singer. But by ear many words are still unclear, even after the v3.3 fixes: pitch match, consonant blend and clarity mix. On the same 8 lines, the speech checker made more mistakes after SVC than before: error {{cmp.tamilC_medium.err_a}} before and {{cmp.tamilC_medium.err_b}} after (whisper-medium).
- **Measuring Tamil.** The speech-to-text program we use as a checker (whisper) reads Tamil singing badly. The clear WORLD Tamil song scores letter error (CER) {{cmp.tts_vs_worldB_small.err_b}} (whisper-small) and {{cmp.tts_vs_worldB_medium.err_b}} (whisper-medium), and plain Tamil speech scores {{cmp.tts_vs_worldB_small.err_a}} and {{cmp.tts_vs_worldB_medium.err_a}}. So a Tamil number on its own does not tell you whether the words are clear. Only "before vs after" on the same lines means something, and your ears decide.
- **Voice match.** Close, but not the same person: about {{en.s25_c0.9_k2.pct}} of the real singer's own score in English, {{ta.s25_c0.9_k2.pct}} in Tamil.
- **Speed.** SVC takes minutes for a short song on this PC (GTX 1650 graphics card). The English test song (19.1 s) took {{en.s25_c0.9_k2.convert_s}} s to convert with the default setting.

**Does not work yet**

- **Clear Tamil words with SVC** (see above). The biggest open problem. v3.5 adds focus clarity: crisp starts only on the important words (B13). Your blind ratings will decide whether it helps.
- **Learning delivery from real songs.** The code exists (a pattern database and a learned speed model), but it has only been tried on a tiny made-up test set. Fixed rules still decide fast / slow / hold.
- A real singing model (SVS) that sings straight from notes: placeholder only.
- Publishing songs: not allowed yet (A11).

## A3. Quick start

> In short: five commands take you from zero to a song. Run them in PowerShell, from the project folder. The song appears in `out\<tag>\`.

Open PowerShell and go to the project folder. The path has spaces, so keep the quotes:

```
cd "F:\AI automation\LyricSmith\LyricSmith\MainFIle\LyricSmith\Project_LyricSmith"
```

**1. Check the setup.** Prints OK / WARN / FIX lines. Each FIX shows the exact command to fix it.

```
.venv311\Scripts\python.exe tools\doctor.py
```

**2. Check the program still makes the same song.** It must print `SAME`.

```
.venv311\Scripts\python.exe tools\check_golden.py
```

**3. An English song** (WORLD voice; works without a graphics card):

```
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --tag en1
```

**4. A Tamil song** (Tamil preset turns on by itself when the file has Tamil):

```
.venv311\Scripts\python.exe sing_world.py --lyrics songs\ta_amma.txt --voice ta-IN-PallaviNeural --tag ta1
```

**5. Listen.** The last line of each run prints the exact `start` command. For the English song:

```
start out\en1\sing_worlden1.wav
```

**With a singer's voice (SVC, English, needs `.venv_svs` and a graphics card):**

```
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --renderer svc --voice-name me --svc-server start --tag en1svc
```

`--voice-name me` needs your reference voice first (A5). When you are done with SVC, free the graphics card:

```
.venv_svs\Scripts\python.exe workers\svc_worker.py --stop
```

## A4. How to make a Tamil song, step by step

> In short: type the lyrics in PyCharm, save them as UTF-8, run one command with the Tamil voice and play the file from `out\<tag>\`. Use the plain WORLD voice: today it gives the clearest Tamil words.

**Step 1: make the lyrics file in PyCharm.**

- In PyCharm: right-click the `songs` folder -> New -> File -> name it `tamil.txt`.
- Type or paste your Tamil lyrics: one sung line per line, a blank line between verses.
- Check the encoding at the bottom right of PyCharm: it must say **UTF-8**. If not, click it and choose UTF-8.
- Save (Ctrl+S).

Do **not** type or paste Tamil into PowerShell. PowerShell 5 turns Tamil letters into `???`.

**Step 2: check the syllables (no sound, a few seconds).**

```
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil.txt --dump-syllables
```

You see each line split into Tamil syllables (aksharas) with long / short and the romanized form. If the Tamil is garbled here, the file is not UTF-8.

**Step 3: sing it (recommended today: WORLD + Tamil preset).**

```
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil.txt --voice ta-IN-PallaviNeural --tag tamil1
```

The program prints `Tamil preset: ...`. That means it chose octave 0, light expression (held vowels only), 80 bpm, a stretch cap of 2, the geminate fix, and focus clarity (B13). It also switches to ta-IN-PallaviNeural if your `--voice` cannot read Tamil script. These settings gave the clearest Tamil words by ear.

**Step 4: play it.**

```
start out\tamil1\sing_world_tamil1.wav
```

**Optional: try SVC on the same song** (smoother singing, but the words are less clear today):

```
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil.txt --voice ta-IN-PallaviNeural --renderer svc --voice-name me --svc-server start --tag tamil1svc
```

Listen to both versions and choose by ear. Use a new `--tag` for every try, so old and new files never mix.

## A5. How to use your own voice

> In short: record 30-60 seconds of clean, dry singing. Run `prepare_voice` with `--name me`, read its report, then render with `--voice-name me`. Only your own voice (or a singer who agreed in writing) may be used for anything you share.

**1. Record.** 30-60 s of your own singing, not speech.

- Quiet room, no music, no echo or reverb effect.
- Not too loud: the loudest parts should stay well below the top of the meter (clipping = distortion that SVC copies).
- Sing in the range your songs use. For Tamil, sing Tamil.

Save it, for example as `input_voice_data\me.wav` (mp3, m4a, wav or flac all work).

**1b. Check the recording before you use it** (v3.6). It reads the file only and prints PASS or FAIL with a plain fix:

```
.venv311\Scripts\python.exe tools\check_recording.py input_voice_data\me.wav
```

| Check | PASS when |
|---|---|
| peak | below -6 dBFS (the loudest note stays well under the top) |
| clipped frames | 0 % (also finds a clipped take that was turned down later) |
| quiet room | background noise at or below -60 dBFS, and the voice at least 25 dB above it |
| length | 30-60 s of singing after the silent ends are cut |
| sample rate, echo | warnings only: record at 44100 or 48000 Hz; an echo tail over 150 ms means a bare room |

The test voice `test2` FAILS two checks: it is too short, and the background is too loud for a clean voice (it was cut from a song). It is fine for local tests only.

**Three takes to record** (one file each, quiet room, phone or headset mic 10-20 cm away, no music in the headphones bleeding into the mic):

1. `me_tamil.wav`: 30-60 s of a Tamil song you know, your normal singing range.
2. `me_english.wav`: 30-60 s of an English song.
3. `me_vowels.wav`: sustained vowels "aa ee oo ai" on 3-4 comfortable notes, 3-4 s each, low to high.

Check each take, then prepare the Tamil one (the voice the songs will use) and render with it:

```
.venv311\Scripts\python.exe tools\check_recording.py input_voice_data\me_tamil.wav
.venv311\Scripts\python.exe tools\check_recording.py input_voice_data\me_english.wav
.venv311\Scripts\python.exe tools\check_recording.py input_voice_data\me_vowels.wav
.venv311\Scripts\python.exe tools\prepare_voice.py --in input_voice_data\me_tamil.wav --name me
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil.txt --renderer svc --voice-name me --voice ta-IN-PallaviNeural --tag mine1
```

**2. Prepare it.**

```
.venv311\Scripts\python.exe tools\prepare_voice.py --in input_voice_data\me.wav --name me
```

If there is music behind your voice, add `--demucs` (it separates the voice first; slow, CPU).

**3. Read the report.** It writes `voices\me_ref.wav` (the chosen 10-30 s piece), three candidates in `voices\me_candidates\` and `voices\me_info.json`. The quality lines mean:

| Report line | What it means | Good |
|---|---|---|
| clipping | share of the recording that hit full volume (distortion) | at most 1 % |
| length | seconds of singing after trimming silence | 20-60 s |
| SNR | how much louder your voice is than the background noise | at least 25 dB |
| voice share | how much of the time someone is singing | at least 50 % |
| music detected / clean vocal | whether there is music behind the voice | clean vocal |
| speaker pick | which candidate sounds most like the other two (it becomes `me_ref.wav`) | - |
| confidence | high / medium / low overall | high |

Each warning comes with a plain fix (for example "record again further from the microphone"). Warnings never stop the program.

**4. Use it.**

```
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --renderer svc --voice-name me --tag mine1
```

The program prints `svc pitch gap` and `svc pitch match`: how far the song is from your voice's own range, and the octave it moved to. Pitch is explained in A6 (octave, semitone).

## A6. Every setting in plain words

> In short: the settings you may want to change. Each one says what it does, when to change it, and a safe value. The defaults are safe: you can leave everything alone.

| Setting | What it does | When to change it | Safe value |
|---|---|---|---|
| `--svc-quality fast/balanced/best` | How carefully SVC works. fast = 15 refining passes, balanced = 25, best = 30 and one line at a time | `fast` for a quick test, `best` for a final take | `balanced` (default) |
| `--svc-seed N` | The "dice" of SVC. Same seed = same result every run | Change it to hear another take of the same song | 1234 (default) |
| `--octave N` | Moves the whole tune up or down by octaves (12 piano keys) | -1 = male range, 0 = female range | English -1 (default), Tamil 0 (preset) |
| `--svc-semitone N` | Moves only the SVC voice by N semitones (one piano key each). Turns automatic pitch match off | Only if you know the exact shift you want | leave unset |
| `--svc-pitch-match on/off` | Moves the song into the reference voice's range before SVC: first by whole octaves, semitones only without backing | Off only to compare | on (default) |
| `--source-voice auto/off` | Picks a male or female talking voice (and octave) closest to your reference voice | Try `auto` when your voice and the default voice are far apart | off (default) |
| `--onset-blend 0..1` | Mixes the clear start of each word (the consonant) from the WORLD voice into the SVC voice | Higher if word starts sound blurred; lower if you hear doubled consonants | Tamil 0.4, English 0 |
| `--clarity-mix 0..0.3` | Mixes a thin, bright copy of the WORLD voice under the SVC voice, for crisper words | Higher if words are dull; lower if the voice sounds "doubled" | Tamil 0.15, English 0 |
| `--tamil-preset auto/on/off` | For Tamil or Tanglish lyrics: octave 0, expression light, 80 bpm, stretch cap 2, onset blend 0.4, clarity mix 0.15, geminate fix on, focus on (0.7), ta-IN voice. Settings you type always win | `off` only to compare with the old sound | auto (default) |
| `--stretch-cap N` | If a line is sung more than N times longer than it is spoken, the talking voice speaks slower instead of stretching vowels a lot | Tamil preset uses 2; 0 = off | off (English), 2 (Tamil) |
| `--speed-source rules/learned/auto` | Who decides fast / normal / slow / hold: fixed rules or the learned model | Keep `rules`: the learned model has no real data yet | rules (default) |
| `--no-cache` | SVC normally reuses lines it already converted (same audio + same settings). This switch always converts again | Only when testing speed | cache on (default) |
| `--svc-retry-budget-s N` | After SVC, a speech checker listens to each line; an unclear line is converted once more. This caps the extra time in seconds | 0 = no retries (faster) | 180 (default) |
| `--no-asr-retry` | Turns the clarity check and retry off | When you are in a hurry | check on (default) |
| `--out-dir PATH` | Where all files go | Rarely; `.` = the current folder (old behaviour) | `out\<tag>\` (default) |
| `--tag NAME` | Name of the run: the folder and the file names | Always: use a new tag for every try | e.g. `ta1`, `ta2` |
| `--voice NAME` | The talking voice | `ta-IN-PallaviNeural` for Tamil | en-US-GuyNeural (default) |
| `--bpm N` | Tempo, beats per minute | Slower = clearer words | 80 (default) |
| `--expression on/off` | Human touches: slides, drift, late vibrato, breaths | Off when words must be as clear as possible | on (English), off (Tamil preset) |
| `--backing` | Adds chords, bass and drums | When you want a full demo | off (default) |

## A7. Reading the output

> In short: what the lines printed during a run mean, and which ones need action. `WARN` means "the song was still made, but look at this".

| Printed line (start of it) | What it means | Action |
|---|---|---|
| `Tamil preset: ...` | Tamil or Tanglish lyrics found; the preset settings were filled in | none |
| `sung range 120-300 Hz (octave -1)` | The lowest and highest pitch the voice sings | none |
| `WARN sung range ... is outside 75-400 Hz; try --octave ...` | The tune is too high or low for the talking voice | Try the octave it suggests. With a female voice at octave 0 this warns early; listen first |
| `svc pitch gap: song centre MIDI ..., reference voice centre ... (-X st)` | How far the song sits from your reference voice, in semitones (st) | Big gaps (more than 5 st) strain the voice; pitch match fixes most |
| `svc pitch match: ... (voice centre ...)` | The shift chosen automatically (octave first) | none |
| `WARNING ... no reference voice` (boxed, at the start) | `--renderer svc` without `--voice-name` or `--svc-ref` | Stop (Ctrl+C) and add `--voice-name me` |
| `chunk 1: 0.00-4.10 s, 25 steps, 41.2 s (RTF 10.0), cuda, peak VRAM 2390 MB` | One SVC piece: time range, passes, seconds taken, **RTF** (seconds of work per second of song), **VRAM** (graphics card memory used) | VRAM near 4000 MB = danger of "out of memory" |
| `chunk 2: ... from cache` | This line was converted before with the same settings; reused | none |
| `ASR check: 4 lines, 1 retried, 1 kept` | The speech checker heard one unclear line; converting again helped, so the new take is kept | none |
| `ASR line 3: ... -> retry 30 steps: err ...` | A retry of one line, with its error before and after | none |
| `Seed-VC: load 104.6 s, 4 chunks in ... s` | Model load time (only the first run of a server) and total convert time | none |
| `... out of memory -> 12 steps` / `-> shorter chunks` / `-> CPU (slow)` | The graphics card ran out of memory; the program tries smaller jobs | Close browsers, Discord and games |
| `WARN --renderer svc ...; using the WORLD vocal` | SVC did not work; you got the WORLD voice | Run `tools\doctor.py` |
| `fallbacks/warnings:` (at the end) | Summary of everything that went wrong | Read it |
| `render time ... sample peak ... true peak ... LUFS` | Loudness check of the final file (aim: -14 LUFS, true peak at most -1 dBTP) | none |
| `listen: start "...\out\<tag>\sing_world<tag>.wav"` | The exact command to play the new song | Copy it |

(The numbers in the example lines show the format only. Real numbers are in A8.)

## A8. Results explained

> In short: three tables from real runs: the English settings test, the Tamil before/after, and the speed test. Each table says what a good number is.

**The three measures.**

- **Voice match** (`spk_sim`): a computer "voice fingerprint" compares the song with the singer's sample. 1.0 = the same voice. The real singer against themself scores {{en.ceiling.spk}} here, so that is the practical top.
- **Clear words**: a speech-to-text program writes down what it hears. **WER** (word error rate) for English, **CER** (character error rate) for Tamil. 0 = perfect, lower is better.
- **Melody kept**: the share of moments still on the right note (within half a semitone). Higher is better.

**English settings test (sweep).** {{en.settings}} settings on the English test song (4 lines, 23 words, 19.1 s). One wrong word = 0.043 WER. Close match = WER at most 0.18 and voice match at least 0.65: {{en.close_pass}} of {{en.settings}} pass.

{{table:sweep_en_svc}}

How to read it: the default (`s25_c0.9_k2`, rank {{en.s25_c0.9_k2.rank}}) is as clear as the voice before conversion and much closer to the singer, at about half the time of rank 1. A difference of one word (0.043) is not proof: the same setting can differ by a few words between runs.

**Tamil settings test.** The best English settings, tried on a 4-line Tamil song (14.6 s). Here CER is untrusted in absolute terms (A2). One row (`s30_c0.7_k1`, CER above 1) is a checker failure: whisper repeated itself on one line.

{{table:sweep_ta_svc}}

**Tamil before / after (same 8 lines, same checker).** The question is: does SVC make the words worse than the WORLD voice? Lower is better. "Loss" = after minus before (positive = SVC worse).

| Comparison | Checker | Before | After | Loss |
|---|---|---|---|---|
| plain Tamil speech (TTS) vs WORLD song `tamilB` | whisper-small | {{cmp.tts_vs_worldB_small.err_a}} | {{cmp.tts_vs_worldB_small.err_b}} | {{cmp.tts_vs_worldB_small.loss}} |
| plain Tamil speech (TTS) vs WORLD song `tamilB` | whisper-medium | {{cmp.tts_vs_worldB_medium.err_a}} | {{cmp.tts_vs_worldB_medium.err_b}} | {{cmp.tts_vs_worldB_medium.loss}} |
| WORLD vs SVC, song `tamilC` | whisper-medium | {{cmp.tamilC_medium.err_a}} | {{cmp.tamilC_medium.err_b}} | {{cmp.tamilC_medium.loss}} |
| WORLD vs SVC, song `tamilC` | whisper-small | {{cmp.tamilC_small.err_a}} | {{cmp.tamilC_small.err_b}} | {{cmp.tamilC_small.loss}} |

What it says:

- Even the clear WORLD song scores about 0.5-0.6. A good Tamil singing score with this checker would be close to the WORLD score, not close to 0.
- With whisper-medium, SVC made the `tamilC` lines worse (+{{cmp.tamilC_medium.loss}}). This matches what the ear hears.
- The whisper-small `tamilC` row is unusable: its "before" error is above 1 because the checker looped on some lines. That file was made before errors were capped at 1.0 per line.
- The later run `tamilD` (pitch match one octave down, 15 steps) has a mean per-line loss of {{run.tamilD.asr_mean_loss}} in the worker's own check (whisper-small). By ear the words were still unclear. **Tamil SVC clarity is not solved.**

**Speed test** (English test song, 19.11 s of audio, setting cfg 0.9 with 2 lines per piece; graphics card GTX 1650). RTF = convert seconds divided by song seconds; lower = faster.

{{table:bench}}

What it says: on this graphics card, in this one benchmark run, **fp32 was much faster than fp16** (fp32 = full precision numbers, fp16 = half precision). For 15 steps: {{bench.fp32_s15_c0.9_k2.convert_s}} s against {{bench.fp16_s15_c0.9_k2.convert_s}} s. The default is still fp16 (`--svc-fp16 on`), so `--svc-fp16 off` is worth trying. The fp32 run with 25 steps was not finished, so it is "not measured yet". Memory use stays near 2.4 GB of 4 GB either way.

## A9. Problems and fixes

> In short: real problems we hit on this PC, each with its fix.

| Problem you see | Why | Fix |
|---|---|---|
| "can't open file ... sing_world.py" / "No such file" | PowerShell is in the wrong folder | Use the `cd` command of A3. The prompt must end with `Project_LyricSmith>` |
| `py` runs but packages are missing / "py is not recognized" | `py` is the Windows launcher; it does not use the project's packages | Always `.venv311\Scripts\python.exe` (and `.venv_svs\Scripts\python.exe` only where the guide says) |
| Strange errors right after pasting | Printed lines (`wrote ...`, `SAME`, `listen: ...`) were pasted back as commands | Paste only command lines, one at a time |
| "file not found" for `NAME_ref.wav`, or `<name>` in an error | A placeholder name from the guide was typed as is | Replace it with your real name, e.g. `--voice-name me` |
| "lyrics file not found" | The file is not where the command looks, or the name lacks `.txt` | Put lyrics in `songs\` and type `songs\tamil.txt` exactly |
| Tamil turns into `???` | Tamil was typed or pasted into PowerShell 5 | Write Tamil only in PyCharm, saved as UTF-8 (A4) |
| `UnicodeEncodeError: 'charmap' codec` (cp1252 crash) | The Windows console cannot print Tamil letters | Fixed in the main scripts. For your own `python -c` commands, run `$env:PYTHONIOENCODING="utf-8"` first |
| The old song plays | Older versions wrote into the current folder; a failed run left the old file | Outputs now go to `out\<tag>\`. Use a new `--tag` each time and play the path from the `listen:` line |
| `--renderer svc` but you hear the robot voice | No reference voice was given, so the WORLD voice was used | Add `--voice-name me`. The boxed WARNING at the start now says so |
| Tamil words muddy at `--octave -1` | The Tamil female voice an octave too low blurs the words | Use octave 0 (the Tamil preset does this) |
| `svc pitch gap ... -10.8 st` (owner's run) | The song sat far above the reference voice; SVC strained | Pitch match (default on) now moves by octaves; or `--source-voice auto` |
| "CUDA out of memory" | Other programs use the graphics card memory | Close browsers, Discord and games. The program also tries smaller jobs by itself |
| A usage-limit message stopped the work in the middle | The AI assistant that helps with the code hit its plan limit; this is not LyricSmith | Wait for the reset. A render you started yourself in PowerShell keeps running |
| A long run stopped halfway | Windows went to sleep | Settings -> Power: never sleep while plugged in during long runs |
| Golden check prints `DIFFERENT` | A code change altered the old WORLD path | Do not commit; tell the developer (B8) |
| Two voices in one song (a "girl" line in a "boy" song) | Before v3.5/v3.6: the clarity blend mixed in the unshifted TTS voice, and `--svc-source raw` converted in the TTS register | Fixed (B14). Check a render with `tools\voice_check.py --tag TAG --spk`; render.json `voice_ok` false = the whole song is far from the reference voice |
| A new flag seems to change nothing | Several columns share one Seed-VC take; the clarity flags only change consonant onsets, a small part of the sound | `tools\diag_voice.py --packs PACK` shows how much each pair of columns differs (B14) |
| Results look old after a code change | A server or cache from before the change | Nothing to do: the server restarts itself when the worker code changes ("server restarted: code changed"), and the cache key holds the code hash and every flag. To be sure: `ab_pack.py ... --force-fresh` or `--no-cache` |
| Not sure a cached take was reused | - | render.json `cache.hits` per render; the pack prints the flags every column really used |

## A10. FAQ

> In short: short answers to the questions people ask most.

**Tamil words are unclear with SVC: why, and what next?** Three reasons we know of. First, the SVC model was not made for Tamil: its training data is not documented, and Tamil consonants such as ழ, ள, ண, ற may be rare in it. Second, it copies the voice from one short clip ("zero-shot"), and the test clip is not Tamil singing. Third, our measuring tool reads Tamil singing badly, so we cannot tune by numbers. What we tried (v3.3): pitch match, consonant blend, clarity mix, Tamil preset. They help a little, but not enough by ear. Next (B11): a clean Tamil singing reference of your own voice, then training SVC on 10-30 minutes of one voice. Until then, use the WORLD Tamil preset.

**Why does it sound robotic?** The WORLD voice starts as speech. WORLD changes the pitch and the length, but keeps the talking "colour" of the voice. Effects do not change that colour. SVC does; that is why the SVC voice sounds like a singer.

**Why is SVC slow?** It runs a big AI model 15-30 times per piece of the song on a small graphics card. See the speed table in A8. Loading the model took {{run.tamilC.load_s}} s and {{run.tamilD.load_s}} s in two of our runs; `--svc-server start` keeps it loaded for 30 minutes after the last job.

**Can I publish songs?** Not yet. The SVC model's training-data licence is not stated, so it is test-only. The test voice "test2" may never be published. For anything shared you need your own voice (or a singer's written OK), and the model licence must be checked first. Selling songs is not decided yet.

**Does it copy songs?** No. It never stores another song's notes or words. From a reference song it keeps only the skeleton (tempo, sections, rhythm slots).

**Do I need a graphics card?** Only for SVC. The WORLD voice (and the recommended Tamil path) runs on any Windows PC with Python 3.11 and internet for the first run of each line.

## A11. Safety and licence

> In short: SVC is for private tests. Never publish the test voice, never clone a voice without permission, and keep keys out of git.

- **Seed-VC** (the SVC model): code licence GPL-3.0; the singing model's **training data licence is not stated**. So everything made with SVC is **test only** until that is checked.
- **Voice "test2"**: cut from a song file with an unknown licence. **Test only. Never publish anything made with it.**
- **No cloning without permission.** Use your own voice, or a singer who agreed in writing.
- **Your lyrics**: should be your own, or ones you may use.
- **Pattern data** (`patterns.db`): karaoke files are usually copyrighted. Keep the database private.
- **Keys** (for example an API key) live only in `.env` and are never committed to git. Audio, voices, `out\` and models are git-ignored too.

## A12. Where everything is

> In short: the folders you will use, the three Python setups, and what runs where.

![Folder map](img/folders.png)

| Folder | What is in it |
|---|---|
| `Project_LyricSmith` | The main folder. Run every command from here |
| `songs\` | Your lyrics files (`ta_amma.txt`, `my_song.txt`, ...) |
| `tests\data\` | Test lyrics: `en_50.txt`, `tanglish_50.txt`, `ta_40.txt`, `tamil_one.txt` |
| `input_voice_data\` | Raw recordings you drop in. Private, git-ignored |
| `voices\` | Prepared voices: `NAME_ref.wav`, `NAME_candidates\`, `NAME_info.json` |
| `out\<tag>\` | Finished songs: `.wav`, `.mp3`, `.lrc`, `.mid`, `score<tag>.json`, `delivery<tag>.txt` |
| `out\eval\` | Measurements: sweep reports, Tamil compares |
| `out\cache\svc\` | Converted SVC pieces for reuse |
| `out\svc_work\<tag>\` | SVC job files: `job.json`, `result.json`, `dry_world.wav` |
| `out\sweep\`, `out\bench\` | Settings tests and speed tests |
| `cache\` | Talking-voice clips (so the internet is needed only once per line) |
| `docs\` | This guide, `DECISIONS.md`, `build_guide.py` |
| `tools\`, `workers\` | Helper scripts; the SVC worker |

**The three Python setups (venvs)** - a venv is a separate Python folder with its own packages:

| Venv | Python | Runs |
|---|---|---|
| `.venv311` | 3.11 | **Everything you type**: sing_world, prepare_voice, doctor, golden check, sweep prep/gate/report, this guide |
| `.venv_svs` | 3.11 + torch (CUDA) | Only the SVC worker, eval_svc, sweep run, bench, spk_pick (started for you by `--renderer svc`) |
| `.venv` | 3.14 | Old light scripts (make_song, delivery, fit_template) and the tests |

# PART B - For developers

Exact detail for people who change the code. Paths are relative to `Project_LyricSmith` (the git root is its **parent** folder). Code file:line references are in `PROJECT_SCAN.txt` (MODULE MAP); Part C has the function tables.

## B0. Architecture map

> In short: one CLI (`sing_world.py` -> `lyricsmith/main.py`) builds a score, renders a WORLD vocal, optionally sends it to an SVC worker in another venv through `job.json` / `result.json`, then mixes and writes files to `out\<tag>\`. Every failure falls back to the WORLD vocal.

![SVC pipeline](img/svc.png)

**Data flow (sing_world / `python -m lyricsmith.main`).**

| Stage | Module (function) | Output |
|---|---|---|
| 1. Read lyrics, markup, stanzas | `lyricsmith/lyrics_parser.py` (`read_lyrics`, `parse`), `song_structure.py` | lines + labels |
| 2. Tamil / Tanglish detection, preset | `lyricsmith/tamil_preset.py` (`detect`, `resolve`) | filled flags (B3) |
| 3. Tamil syllables + tags | `lyricsmith/tamil_prosody.py` (`split_aksharas`, `tag`, `hold_index`) | aksharas, kuril/nedil, coda |
| 4. Delivery: speed level per syllable, notes, loudness | `delivery.build_score` (rules, or `speed_model` with `--speed-source`) or `template_engine.fit` (`--template`) | `score<tag>.json` (schema 2) |
| 5. WORLD vocal | `lyricsmith/vocal_renderer.py` (`render_world`: `tts_for_line` -> `analyse` -> `plan_line(_fix)` -> `synth_line`) | dry vocal (numpy) |
| 6. Renderer | `lyricsmith/renderers/` (`get_renderer("world"/"svc"/"svs")`) | same array, converted or not |
| 7. Vocal chain + master | `lyricsmith/audio_mixer.py` (`vocal_chain`, `master`, `limit`) | -14 LUFS, -1 dBTP |
| 8. Files | `audio_mixer.write_wav24`, mp3 via ffmpeg, `export.py` | `out\<tag>\sing_world<tag>.wav/.mp3/.mid/.lrc`, `delivery<tag>.txt` |

**SVC contract: `job.json` -> `result.json`.** The main side (`.venv311`) never imports torch. `renderers/svc.py` (`SvcRenderer.render_array`) writes `out\svc_work\<tag>\dry_world.wav` + `job.json`, then runs `workers/svc_worker.py` in `.venv_svs` (one-shot, or through the server queue in `out\svc_work\server\queue`).

| `job.json` key | Meaning |
|---|---|
| `in_wav`, `out_wav`, `ref_wav` | dry WORLD vocal, converted output, reference voice |
| `steps`, `cfg_rate`, `chunk_lines`, `length_adjust` (1.0) | Seed-VC settings (from `svc_settings.resolve_svc`) |
| `chunks`, `score_chunks`, `lines` | sample ranges (grouped by `chunk_lines`), one range per lyric line, line texts |
| `semitone`, `f0_condition` (true), `auto_f0_adjust` (false) | pitch: shift from pitch match / `--svc-semitone` |
| `seed` | base seed (1234); each chunk uses seed + its start sample |
| `fp16`, `cache`, `cache_dir` | precision; chunk cache on/off |
| `asr_retry`, `asr_max`, `asr_model`, `asr_device`, `retry_budget_s` | clarity check + retry (B2) |

| `result.json` key | Meaning |
|---|---|
| `ok`, `error`, `warnings` | success; message; OOM / retry / cache notes |
| `load_s`, `convert_s`, `retry_s`, `seconds`, `audio_s` | timing (model load only on a cold worker) |
| `peak_vram_mb`, `peak_vram_reserved_mb`, `device`, `fp16` | GPU use |
| `chunks[]` | per chunk: time range, steps, seconds, RTF, cached |
| `asr{lines[], retries, kept, mean_err, mean_loss}` | clarity check per line |
| `cache{hits, misses, stored}` | chunk cache counts |

**Worker server.** `--svc-server start` launches `svc_worker.py --serve` (idle exit after 30 min); state in `out\svc_work\server\alive.json`; `--svc-server auto` uses it when alive; `svc_worker.py --stop` asks it to exit. Models load once per process.

**Fallback chain.**

![Fallback chain](img/fallback.png)

1. Setup missing (no `.venv_svs`, no Seed-VC, no reference) -> `WARN --renderer svc: ...; using the WORLD vocal`.
2. Server not alive -> one-shot worker (loads models).
3. Per chunk on CUDA OOM: fewer steps (half, minimum 5) -> split the chunk at its quietest point -> CPU (`out of memory on GPU -> CPU (slow)`).
4. Worker error, no output, or a silent / invalid result -> WORLD vocal + WARN.
5. Clarity check fails (ASR error) -> warning, line kept as is; never a failed render.
6. `--renderer svs` -> placeholder: WARN + WORLD vocal.

## B1. Delivery engine

> In short: every syllable gets one of 4 speed levels by rules (or the learned model), times `BEAT_UNIT`. Templates in `templates.json` give the old delivery path its shape. Stretch caps keep the TTS from being stretched too far.

**Speed levels** (`lyricsmith/melody_generator.py`): `LEVELS = {1: fast 0.5, 2: normal 1.0, 3: slow 1.5, 4: hold 2.5}` beat units, multiplied by `BEAT_UNIT = 0.5`, so fast / normal / slow / hold = **0.25 / 0.5 / 0.75 / 1.25 beats**. `speed_level(w, is_func, final_syl, tags)` picks the level: function words fast, key words slow, the last syllable of a line held, drag markup `~` x1 -> slow, x2+ -> hold, `[slow]` / `[fast]` one level up / down. The melody is squeezed into the median +-4 semitones (`squeeze_notes`, `PITCH_WINDOW`).

**Rules vs learned** (`--speed-source`): `rules` (default) = `speed_level`; `learned` = k-NN from `patterns.db` with the rule as fallback (B6); repeats (`word*N`) and `[slow]/[fast]` tags always stay rules.

**templates.json** (old delivery path, `fit_template.py`): 10 templates (`lullaby`, `ballad`, `sad_slow`, `pop_bounce`, `power_chorus`, `hook_chant`, `kuthu`, `rap_burst`, `folk_story`, `prayer`) + 8 mood word lists. **Auto pick:** `song_features` (syllables per line mean + spread, stanzas, repeated lines / words, sound words, `!` `?`, line-end punctuation, mood hits, repeat 0..1, energy 0..1) -> `score_template` with `WEIGHTS = dict(syl=1.0, pattern=0.3, mood=2.0, repeat=1.0, energy=1.0)` -> top 3 + a one-line reason in `fit<tag>.txt`. `--template ID` overrides.

**Template engine** (`--template X.template.json`): skeleton of a reference song (tempo, sections, slots, contour shapes; never notes or lyrics); DP fits syllables into slots; nedil takes long slots. Details: C7.

**Stretch caps.**

| Where | Cap | What happens past it |
|---|---|---|
| `sing_voice.py` (old renderer) | `MAX_STRETCH = 3.0` per clip; `MAX_SHIFT = 4.0` st | longer = `hold_vowel` loops the 30-70 % middle |
| `sing_world` WORLD path, English | `--stretch-cap` off (default) | vowel core stretched as needed (onset fix keeps consonants 1:1) |
| `sing_world` WORLD path, Tamil preset | `--stretch-cap 2` | line sung > 2x longer than spoken -> edge-tts rate -10 .. -50 % (`tts_for_line`, cache key `_r-20` etc.) |

## B2. Renderers

> In short: `world` = edge-tts + WORLD (default, golden path). `svc` = WORLD vocal -> Seed-VC in `.venv_svs`, plus pitch match, consonant blend and clarity mix. `svs` = placeholder.

| Renderer | What | Status |
|---|---|---|
| `world` | `render_world` unchanged; golden check stays SAME | works |
| `svc` | `SvcRenderer`: WORLD vocal -> `job.json` -> Seed-VC (DiT f0-conditioned 44 kHz) -> join -> onset blend / clarity mix -> pause gate | works, test only |
| `svs` | singing model from notes (DiffSinger idea) | placeholder: WARN + WORLD vocal |

**Presets** (`lyricsmith/svc_settings.py`, stdlib only so `.venv_svs` can import it): `fast` = 15 steps, cfg 0.9, 2 lines/chunk; `balanced` (default) = 25, 0.9, 2; `best` = 30, 0.9, 1. `--svc-steps / --svc-cfg / --svc-chunk-lines` override single values. Old default (before v3.2) = 15 / 0.7 / 1.

**Seed and cache.** `seed_all(seed + chunk start sample)` before every chunk: the same input gives the same take whatever the grouping. Cache key = sha256 of the chunk samples + the reference **audio** (decoded, not file bytes) + steps / cfg / length / semitone / f0 flags / chunk seed / GPU / fp16 / engine / model -> `out\cache\svc\<2>\<key>.wav`. Only full-quality takes are stored (no OOM step cut / split / CPU).

**Clarity check + retry** (worker, whisper-small on CPU). Per lyric line: English WER > 0.25 -> retry; Tamil (no `--svc-asr-max`): the dry WORLD line is transcribed too, `loss = min(err, 1) - base`, retry when loss > 0.20; skipped when the WORLD line itself has CER > 0.85 (garbage baseline). The retry converts that line alone with the next preset's steps (25 -> 30; at 30: same steps, seed + 7919), spliced in with an equal-power crossfade, **kept only if its error drops**. Total retry time is capped by `--svc-retry-budget-s` (180 s). Example of why: run `tamilC` spent {{run.tamilC.retry_s}} s on {{run.tamilC.retries}} retries before the budget existed.

**Pitch match** (`pitch_gap.plan_match`, default on). Song centre = median MIDI of the score after `--octave`; reference centre from `NAME_info.json` (or autocorrelation of the wav).

1. |gap| <= 4 st (`TOL_ST`): no shift.
2. Else the nearest whole octave, if it lands within 4 st **or** `--backing` is on (an octave keeps the key of the chords).
3. Else whole semitones (no backing only) + a warning that the voice stays in the reference range.
4. The shift goes into the job `semitone` (Seed-VC f0 condition); the content still comes from the unshifted WORLD vocal. **No shift back after SVC**: it could only land within 4 st when the octave already does, and a second WORLD pitch pass adds artefacts.

An explicit `--svc-semitone` turns pitch match off. `--auto-pitch` (older) applies `suggest_semitone` (rounded gap, +-12; whole octaves with backing).

**Source voice** (`--source-voice auto`, opt-in): `pick_source` chooses the TTS gender by the reference centre (below MIDI 60 = male: `ta-IN-ValluvarNeural` / `en-US-GuyNeural`; else `ta-IN-PallaviNeural` / `en-US-JennyNeural`) and octave 0 or -1, whichever is nearest. Typed `--voice` / `--octave` win.

**Consonant onset detection + blend** (`lyricsmith/clarity.py`). For every word start (syllable `sidx` 0) in the score, search -80 .. +40 ms around the planned time; the vowel onset is the first frame with energy >= half the local peak and zero-crossing rate < 0.08; the consonant span reaches 20-40 ms back to the first noisy frame (fallback: 30 ms at the word start). `onset_blend(svc, world, spans, amount)` crossfades the level-matched WORLD consonant into the SVC vocal with 6 ms raised-cosine edges. Applied after `fit_length`, before `pause_gate`. Detection is by signal, not from the WORLD plan (the renderer does not keep the plan).

**Clarity mix** (`clarity_mix`): the WORLD vocal through a 4th-order Butterworth high-pass at 2 kHz (`sosfiltfilt`, zero phase), level-matched, mixed under the SVC vocal at 0..0.3. 0 = input returned unchanged. The extra result is saved as `out\svc_work\<tag>\svc_clarity.wav`.

**Pause gate**: where the WORLD vocal is below -45 dB for >= 150 ms, the SVC vocal is silenced too.

## B3. Tamil preset logic

> In short: Tamil script or enough Tanglish words turn the preset on. It fills only options you did not type. `--tamil-preset off` restores the old defaults (golden uses it).

**Detection** (`tamil_preset.detect`): any Tamil letter -> `ta`. Else Tanglish when at least 2 words **and** at least 15 % of the words are in a list of about 100 common Tamil words in Latin letters (`TANGLISH`, e.g. `nee naan kadhal nenje uyire mazhai`). Otherwise none.

**Defaults** (`resolve`):

| Option | Preset value | Without preset | Why |
|---|---|---|---|
| `--octave` | 0 | -1 | ta-IN voices are female: their own range |
| `--expression` | off | on | scoops and drifts smear short Tamil syllables |
| `--bpm` | 80 | 80 (template: its own) | room for every akshara |
| `--stretch-cap` | 2 | off | slower TTS instead of long vowels |
| `--svc-pitch-match` | on | on | - |
| `--onset-blend` | 0.4 | 0 | crisper word starts after SVC |
| `--clarity-mix` | 0.15 | 0 | articulation above 2 kHz |

**Override rules.** A flag you type always wins (argparse defaults are `None`, so "typed" is detectable). `--tamil-preset on` forces it, `off` disables it, `auto` (default) uses detection. It applies to every renderer (owner's choice). It prints `Tamil preset: ...` with what it filled. `check_golden.py` passes `--tamil-preset off --onset-fix off --out-dir .`, so golden stays the old path.

## B4. Evaluation

> In short: `tools/eval_svc.py` scores voice match (CAMPPlus), clarity (whisper WER/CER) and melody (RMVPE). For Tamil only `--compare` (clarity_loss = SVC - WORLD on the same lines) is trusted.

**Metrics.**

| Metric | How | Caveat |
|---|---|---|
| `spk_sim` | CAMPPlus embedding cosine, reference vs file (loud frames only) | Seed-VC steers with the same encoder: biased in SVC's favour. Ceiling = another piece of the same singer ({{en.ceiling.spk}}) |
| WER (en) / CER (ta) | whisper transcript per lyric line (chunks from `job.json`) vs the score text with markup stripped; own Levenshtein; Tamil NFC, no spaces | per-line error **capped at 1.0** in means and loss (one whisper loop scored CER 7.3) |
| pitch | RMVPE f0 of SVC vs WORLD on frames voiced in both: median difference (st) and % within 0.5 st | WORLD row = base |

**`--compare A B --score S`**: A and B are wavs cut by the score's line times, or folders of `01.wav 02.wav ...`. Prints both error rates and `clarity_loss = B - A` per line and the mean -> `out\eval\compare_<tag>.json`. `tools/tts_lines.py` makes raw TTS lines (the ASR ceiling).

**whisper-small vs medium.** small = the worker's retry check (CPU, fast); medium = Tamil evaluation only (about 1.5 GB, about 3x slower on CPU, download approved). Measured on `tamil.txt` (8 lines), mean CER:

| Audio | whisper-small | whisper-medium |
|---|---|---|
| raw TTS speech | {{cmp.tts_vs_worldB_small.err_a}} | {{cmp.tts_vs_worldB_medium.err_a}} |
| WORLD song `tamilB` (clear by ear) | {{cmp.tts_vs_worldB_small.err_b}} | {{cmp.tts_vs_worldB_medium.err_b}} |
| WORLD `tamilC` -> SVC `tamilC` | {{cmp.tamilC_small.err_a}} -> {{cmp.tamilC_small.err_b}} (uncapped file, invalid) | {{cmp.tamilC_medium.err_a}} -> {{cmp.tamilC_medium.err_b}} (loss {{cmp.tamilC_medium.loss}}) |

**Why absolute Tamil scores are untrusted:** a Tamil song that native ears find clear scores CER 0.5-0.6, while plain speech scores 0.1-0.2. Whisper fails on Tamil singing in general, not only on our voice. So for Tamil the worker and the guide use the **difference** to the WORLD line on the same lines with the same model, and the final judge is a native listener.

**Commands** (stop the SVC server first to free VRAM):

```
.venv_svs\Scripts\python.exe workers\svc_worker.py --stop
```

```
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag full --job out\svc_work\en_svc\job.json --score out\full\score_en_svc.json --extra voices\test2_candidates\2.wav
```

```
.venv_svs\Scripts\python.exe tools\eval_svc.py --compare out\svc_work\tamilC\dry_world.wav out\svc_work\tamilC\svc_out.wav --score scoretamilC.json --lang ta --asr-model medium --tag tamilC_medium
```

## B5. Sweep and speed tools

> In short: `sweep_svc.py` tries settings (prep / run / gate / report, seeds for mean ± SD); `bench_svc.py` times fp16 vs fp32 x steps. Sweeps and benchmarks turn the cache and the retry off so they measure real conversions.

**Sweep steps** (three venvs):

```
.venv311\Scripts\python.exe tools\sweep_svc.py prep --song tests\data\en_50.txt
```

```
.venv_svs\Scripts\python.exe tools\sweep_svc.py run --song en_50 --seeds 1,2,3
```

```
.venv311\Scripts\python.exe tools\sweep_svc.py gate --song en_50
```

```
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag sweep_en_50 --sweep out\sweep\en_50 --score out\full\score_en_50.json
```

```
.venv311\Scripts\python.exe tools\sweep_svc.py report --song en_50
```

- `prep` renders with `--svc-job-only` (dry vocal + `job.json`, no conversion), `--out-dir out\full --tamil-preset off --svc-pitch-match off` (same input as the v3.2 sweeps), prints the run command + a time estimate. Voice by language: `en-US-GuyNeural` -1, `en-IN-PrabhatNeural` -1 for Tanglish, `ta-IN-PallaviNeural` 0.
- `run` default set = the 3 presets + the old default; `--only` any grid name `sNN_cX_kK`; `--seeds 1,2,3` -> `<setting>_seedN`. Resumes (done settings are skipped).
- `report` ranks by gated WER/CER, then speaker, then time; close match = WER <= 0.18 and speaker >= 0.65; with seeds: mean ± SD.
- Test set: `tests\data\en_50.txt` (50 words), `tanglish_50.txt` (50), `ta_40.txt` (40). **Seed sweeps on this set: not measured yet** (no `out\eval\sweep_en_50.md` on disk).

**Speed benchmark:**

```
.venv_svs\Scripts\python.exe tools\bench_svc.py --song en_svc --score out\full\score_en_svc.json
```

It writes `out\bench\<song>\<setting>\result.json` per cell and `out\eval\speed.md` at the end. The last run stopped after 5 of 6 cells, so `speed.md` was never written. The table in A8 is built from the 5 `result.json` files. Note: the first cell includes the model load ({{bench.fp16_s15_c0.9_k2.load_s}} s); `convert_s` excludes it.

**Cache keys:** B2. **Seeds:** default 1234 (`--svc-seed`); sweeps set the job seed per run.

## B6. Pattern DB and learned speed model

> In short: code complete, data missing. `extract_patterns.py` turns YOUR karaoke files into `patterns.db`; `speed_model.py` is a numpy k-NN. It was tested only on a 3-song fixture, so the default stays `rules`.

- **`tools/extract_patterns.py`** (stdlib): UltraStar `.txt` (`#BPM`, `#GAP`, `: * F R G` notes, `-` line breaks, `~` melisma joined) and Standard MIDI / `.kar` (tempo, notes, lyric FF05 / text FF01 events, KAR `/` `\` new line; melody = the channel matching most lyric ticks). Per syllable: duration in beats, pitch, beat position, line / word position, line end, punctuation, language. Label = speed level from the duration **relative to the song's median** syllable: < 0.7 fast, < 1.25 normal, < 2.0 slow, else hold (tempo and file units do not matter). -> SQLite `songs` + `syllables`. Local files only; the db is git-ignored.
- **`lyricsmith/features.py`**: `syllable_features` -> 8 features (`n_syl`, `vowel_long`, `pos`, `line_end`, `punct`, `lang`, `last_syl`, `func`), weighted `vector`, `rule_level` baseline.
- **`lyricsmith/speed_model.py`**: `SpeedModel` k-NN, k = 7, ties -> rule. `choose(rules|learned|auto)`: auto uses learned only with >= 500 syllables in the db. `evaluate` = leave-one-song-out.
- **Hook:** `delivery.build_score(speed_model=None)` right after `speed_level`; flags `--speed-source`, `--patterns-db` (delivery + sing_world).
- **Status:** fixture only (`tests\data\patterns\fixture_a/b.txt`): model 0.98 vs rules 0.74 on 42 syllables. **This is NOT a real result.** No real `patterns.db` exists; real accuracy is not measured yet. PLAN v4 milestones M3 / M5 stay open.

```
.venv311\Scripts\python.exe tools\extract_patterns.py --in FOLDER --db patterns.db
```

## B7. doctor.py checks

> In short: one command checks the 3 venvs, GPU, models, disk, `.env` key names and the SVC server. FIX lines carry the exact command. Exit 0 = all OK (WARN allowed).

```
.venv311\Scripts\python.exe tools\doctor.py
```

Checks: `.venv311` (numpy, scipy, pyworld, edge_tts, soundfile); `.venv` (numpy); `.venv_svs` (torch, transformers, soundfile, librosa); torch + CUDA; free VRAM (SVC needs about 2600 MB); ffmpeg; Seed-VC SVC model, CAMPPlus, RMVPE and whisper-small in `external\seed-vc\checkpoints`; Seed-VC weights licence (always WARN: not stated); free disk (want >= 10 GB); `.env` key **names** only (never values): `SVS_PYTHON`, `SEEDVC_DIR`, `SVC_REF_WAV`; SVC server state. `--skip-env`, `--skip-gpu`.

**Result on 2026-12-10:**

```text
16 checks: 14 OK, 2 WARN, 0 FIX
WARN  Seed-VC weights licence: not stated by the authors: TEST USE ONLY, do not publish outputs
WARN  reference voice: SVC_REF_WAV not set; voices found: test1, test2
OK    free VRAM: 3296 MB of 4095 MB (SVC needs about 2600 MB)
```

## B8. Testing

> In short: 17 test files, 223 tests, all pass in `.venv311` and in `.venv` (2026-12-10, HEAD `eb0ce39`). Golden check: SAME. SVC tests use fakes: no GPU, no torch.

Run one file:

```
.venv311\Scripts\python.exe tests\test_basic.py
```

Golden check:

```
.venv311\Scripts\python.exe tools\check_golden.py
```

**Result (2026-12-10, both venvs, run one after another):**

| File | Tests | .venv311 | .venv (3.14) |
|---|---|---|---|
| `test_basic.py` | 30 | 30/30 | 30/30 |
| `test_tamil.py` | 16 | 16/16 | 16/16 |
| `test_expression.py` | 18 | 18/18 | 18/18 |
| `test_template.py` | 21 | 21/21 | 21/21 |
| `test_onset.py` | 11 | 11/11 | 11/11 |
| `test_renderers.py` | 17 | 17/17 | 17/17 |
| `test_svc_voice.py` | 14 | 14/14 | 14/14 |
| `test_prepare_voice.py` | 9 | 9/9 | 9/9 |
| `test_eval_svc.py` | 14 | 14/14 | 14/14 |
| `test_sweep_svc.py` | 10 | 10/10 | 10/10 |
| `test_asr_retry.py` | 14 | 14/14 | 14/14 |
| `test_voice_match.py` | 10 | 10/10 | 10/10 |
| `test_svc_cache.py` | 8 | 8/8 | 8/8 |
| `test_speed_model.py` | 10 | 10/10 | 10/10 |
| `test_pitch_match.py` | 9 | 9/9 | 9/9 |
| `test_clarity.py` | 7 | 7/7 | 7/7 |
| `test_tamil_preset.py` | 5 | 5/5 | 5/5 |
| **Total** | **223** | **223/223** | **223/223** (22 SKIP) |
| `tools/check_golden.py` | - | **SAME** | not run (needs pyworld) |

A SKIP counts as passed in the tiny runner: tests that need pyworld or the TTS cache skip in `.venv`. `.venv_svs` was not re-run for this guide.

**Golden check meaning.** `check_golden.py` renders `tests\data\tamil_one.txt` (ta-IN-PallaviNeural, octave 0, seed 1, `--backing`, `--onset-fix off`, `--tamil-preset off`, `--out-dir .`) in a temp folder and compares `score.json` field by field plus the SHA-256 of wav / mid / lrc / delivery with `golden\`. SAME = the old WORLD path is byte-identical. Scope: the WORLD path only; SVC, expression-on and onset-fix-on have their own tests. `--make` rewrites the golden files: only when an output change is intended and approved.

**How to add a test.** Tests are plain functions `test_*` in `tests\test_<area>.py`; the file's `__main__` block runs every `test_*` and prints `PASS name` and `N/N passed`. Use synthetic audio (numpy sines / noise) and fakes for Seed-VC (`test_svc_voice.py` shows the mocked worker). Make it run in both `.venv311` and `.venv` (skip cleanly when pyworld is missing). Then add the file and its count to CLAUDE.md and this chapter.

## B9. CLI index

> In short: every flag of `sing_world.py` with its default and the version that added it, then the tools. Taken from `--help` on 2026-12-10.

**`sing_world.py` / `python -m lyricsmith.main`** (version: "v1" = before the guide versions; commits in B12).

| Flag | Default | Added |
|---|---|---|
| `--lyrics`, `--bpm` (80), `--scale` (minor/major/pentatonic), `--seed`, `--tag`, `--auto on/off`, `--voice` (en-US-GuyNeural), `--backing`, `--beat`, `--formant`, `--octave` (-1), `--wiggle`, `--split-test` | as shown | v1 |
| `--dump-syllables`, `--heavy-coda-hold` / `--no-heavy-coda-hold` (on) | - | v1 (Tamil step 4, `815125a`) |
| `--expression on/off/light` (on; Tamil preset light, v3.5), `--gamaka`, `--expr-config` (expression.json) | - | v1 (`c5428e8`) |
| `--onset-fix on/off` | on | v1 (`89bf2ae`) |
| `--template`, `--layout compact/full` | - / compact | v1 (`68152b7`) |
| `--renderer world/svc/svs` | world | v2.1 (`32ff9e5`) |
| `--svc-ref`, `--svc-engine seed-vc/soulx` | `SVC_REF_WAV` / seed-vc | v2.1 (`32ff9e5`) |
| `--voice-name`, `--svc-semitone`, `--svc-server auto/start/off` | - / pitch match / auto | v3.0 (`29dad8c`) |
| `--svc-steps` | from preset (25) | v2.1; preset-aware v3.2 |
| `--svc-quality fast/balanced/best`, `--svc-cfg`, `--svc-chunk-lines` | balanced / 0.9 / 2 | v3.2 (`b5a8ef5`) |
| `--svc-seed`, `--no-asr-retry`, `--svc-asr-max` | 1234 / check on / 0.25 en, 0.60 ta | v3.2 (`38788b3`) |
| `--auto-pitch` | off | v3.2 (`38788b3`) |
| `--svc-fp16 on/off`, `--no-cache`, `--svc-job-only` | off for fast/balanced, on for best (v3.5) / cache on / off | v3.2 (`c763c8a`) |
| `--speed-source rules/learned/auto`, `--patterns-db` | rules / patterns.db | v3.2 (`c763c8a`) |
| `--svc-pitch-match on/off`, `--source-voice auto/off` | on / off | v3.3 (`cf5f3fb`) |
| `--onset-blend 0..1`, `--clarity-mix 0..0.3` | 0.4 / 0.15 Tamil, 0 English | v3.3 (`cf5f3fb`) |
| `--tamil-preset auto/on/off`, `--stretch-cap N` | auto / off (Tamil 2) | v3.3 (`cf5f3fb`) |
| `--out-dir`, `--svc-retry-budget-s` | `out\<tag>\` / 180 | v3.3 (`edcbfcd`) |
| `--geminate-fix on/off`, `--focus on/off`, `--focus-strength` (0.7 Tamil, 0.5 other), `--svc-source world/raw`, `--dump-importance`, `--expression light` | off (Tamil preset on) / off (Tamil on) / - / world / - / - | v3.5 (B13) |
| `--onset-search v2/v1`, `--voice-gate v2/v1`, `--svc-raw-register on/off`, `--svc-level-match on/off` | v2 / v2 / on / on (old value = old behaviour) | v3.6 (B14) |

**Tools.**

| Script (venv) | Flags (default) | Added |
|---|---|---|
| `tools/doctor.py` (any) | `--skip-env`, `--skip-gpu` | v3.2 (`c763c8a`) |
| `tools/check_golden.py` (.venv311) | `--make` | v1 (`0d77557`) |
| `tools/prepare_voice.py` (.venv311) | `--in` `--name` (required), `--out-dir` (voices), `--min-s` (10), `--max-s` (30), `--target-lufs` (-20), `--demucs`, `--no-spk-pick` | v2.1; quality report + spk pick v3.2 |
| `tools/spk_pick.py` (.venv_svs) | candidate wavs (positional) | v3.2 (`38788b3`) |
| `tools/eval_svc.py` (.venv_svs) | `--job` `--score` (repeat), `--extra`, `--ref`, `--lang auto/en/ta`, `--device auto/cuda/cpu`, `--tag`, `--out-dir`, `--asr-model medium/small`, `--compare A B`, `--sweep DIR` | v3.0; `--compare`, `--asr-model` v3.3 (`1e2ab73`) |
| `tools/tts_lines.py` (.venv311) | `--lyrics`, `--voice`, `--out` | v3.3 (`1e2ab73`) |
| `tools/sweep_svc.py` (both) | step `prep/run/gate/report`, `--song`, `--only`, `--seeds`, `--tag`, `--voice`, `--octave`, `--voice-name` (test2) | v3.0; prep / seeds v3.2 |
| `tools/bench_svc.py` (.venv_svs) | `--song`, `--score` (required), `--steps` (15,20,25), `--precision` (fp16,fp32), `--cfg` (0.9), `--chunk-lines` (2), `--seed` (1234) | v3.2 (`c763c8a`) |
| `tools/diag_stages.py` (.venv311) | `--lang` (folder name), `--base` (SVC render tag), `--extra NAME=TAG ...`, `--geminate` (auto for Tamil), `--out` (out\diag) | v3.5 (B13) |
| `tools/ab_pack.py --focus-set` (.venv311) | `--lyrics`, `--lines`, `--voice-name`, `--tag`, `--seed` (1), `--reuse`, `--no-metrics`; blind A B G H I J K, key in key.json | v3.5 (B13) |
| `tools/ab_pack.py --final-set` (.venv311) | as `--focus-set` + `--force-fresh`, `--strict-dups`; blind A-G, ratings natural / clear_important / clear_all / robotic / voice_ok | v3.6 (B14) |
| `tools/diag_voice.py` (.venv311) | `--packs PACK ...` (focus_ta focus_en focus_ta2), `--spk` | v3.6 (B14) |
| `tools/check_recording.py` (both) | `WAV`, `--json` | v3.6 (A5) |
| `tools/voice_check.py` (.venv311) | `--pack TAG` or `--tag TAG`, `--spk` | v3.5 (B13) |
| `tools/extract_patterns.py` (any) | `--in` (required), `--db` (patterns.db), `--lang auto/en/ta` | v3.2 (`c763c8a`) |
| `tools/debug_onsets.py` (.venv311) | `--words`, `--lyrics`, `--out`, `--octave` | v1 (`89bf2ae`) |
| `workers/svc_worker.py` (.venv_svs) | `JOB.json` / `--serve [--idle-min 30]` / `--stop` (reads `sys.argv`) | v2.1; server v3.0 |

Old scripts (`make_song.py`, `delivery.py`, `sing_voice.py`, `fit_template.py`, `export.py`, `eval_voice.py`) and the template engine: flags in CLAUDE.md "Commands" and C1.

## B10. Decision log

> In short: every recorded decision with its date and reason. Source: `docs\DECISIONS.md` (v3.2 onward) and the older guide log. Each can be undone with the flag in the last column.

**Older decisions (before v3.2)**

| Date | Decision | Why |
|---|---|---|
| 2026-12-05 | WORLD vocoder renderer as the best voice | keeps formants while changing pitch and length; no GPU, no dataset |
| by 2026-12-05 | edge-tts as the base voice | free neural voices incl. Tamil, word timings; risk: unofficial client, needs internet |
| 2026-12-06 | One voice per song | per-word voices sounded like many people (note error 1.76 -> 0.38 st) |
| 2026-12-06 | 4 speed levels | small fixed set, easy to learn later |
| by 2026-12-06 | Python 3.11 venv for WORLD / ML | pyworld has no 3.14 Windows wheel |
| 2026-12-07 | Templates keep only a song's skeleton | copyright: never copy melodies or words |
| 2026-12-07 | Golden check after every refactor step | proves a code move changed no output |
| 2026-12-08 | Seed-VC (f0-conditioned) for the singing timbre | the robotic sound is the TTS timbre; Seed-VC keeps our melody and timing, zero-shot |
| 2026-12-08 | Separate `.venv_svs`; torch 2.4.1 | heavy packages must not touch `.venv311`; 2.4.0 needs a missing DLL |
| 2026-12-08 | WORLD stays the default and the fallback | a song is always written |
| 2026-12-08 | Voice test2 local test only; commercial use undecided | licence unknown; Seed-VC training data licence not stated |
| 2026-12-09 | Sweep ranks gated WER/CER, then speaker, then time; length_adjust 1.0 | clarity first; 1.0 keeps our timing |
| 2026-12-09 | Guide in English only; no hosted LLM (Groq) in the pipeline | owner decisions |

**v3.2 / v3.3 decisions (`docs\DECISIONS.md`)**

| Date | Decision | Why | Undo |
|---|---|---|---|
| 2026-12-09 | `.mcp.json` git-ignored | machine-specific IDE config | remove the `.gitignore` line |
| 2026-12-09 | Default SVC = `balanced` = `s25_c0.9_k2` | sweep: 3rd English (WER {{en.s25_c0.9_k2.err}}, speaker {{en.s25_c0.9_k2.spk}}), best Tamil (CER {{ta.s25_c0.9_k2.err}}), about half the time of `s30_c0.9_k1` | `--svc-quality best`, or 15 / 0.7 / 1 |
| 2026-12-09 | Presets in stdlib-only `svc_settings.py` | sweep and worker run in `.venv_svs` and must not import scipy | - |
| 2026-12-09 | Retry limits WER 0.25 en, CER 0.60 ta | most Tamil lines score CER >= 0.57; 0.25 would retry everything | `--svc-asr-max` |
| 2026-12-09 | Whisper for the retry on the **CPU** (owner) | Seed-VC peaks ~2.4 GB of 4 GB; CPU = no VRAM risk | job key `asr_device` |
| 2026-12-09 | Retry = one line alone, next preset's steps, kept only if better | never worse; at most one retry per line | `--no-asr-retry` |
| 2026-12-09 | Default seed 1234; chunk seed = seed + start sample | same input = same output; needed for the cache | `--svc-seed N` |
| 2026-12-09 | `--auto-pitch` with `--backing`: whole octaves only | a voice-only shift of e.g. 5 st leaves the key of the chords | `--svc-semitone N` |
| 2026-12-09 | Reference = clip-free candidate most similar to the others (CAMPPlus) | the most typical slice of the singer | `--no-spk-pick` |
| 2026-12-09 | Speaker pick on CPU in a `.venv_svs` subprocess | prepare_voice runs in `.venv311` (no torch) | - |
| 2026-12-09 | Quality limits: clipping 1 %, length 20-60 s, SNR 25 dB, voice 50 % (warn only) | owner's limits + two plain checks | `QUALITY_LIMITS` |
| 2026-12-09 | Cache key hashes reference **audio**, not file bytes | float WAVs carry a timestamped PEAK chunk | `CACHE_VERSION` |
| 2026-12-09 | Only full-quality chunks cached | a degraded take must not be reused | - |
| 2026-12-09 | Cache on for renders, off for sweeps / bench | renders repeat lines; measurements must convert | `--no-cache` |
| 2026-12-09 | Test-set voices Guy -1, Prabhat -1 (Tanglish), Pallavi 0 | same as the 2026-12-09 runs; Indian-English voice reads Tanglish better | `prep --voice --octave` |
| 2026-12-09 | Test-set sweep = 3 presets + old default x seeds 1,2,3 | mean ± SD separates real differences from seed noise | `--only`, `--seeds` |
| 2026-12-09 | Speed model = numpy k-NN (k 7), 8 features, relative-duration labels | numpy only, explainable, little data needed | `--speed-source rules` |
| 2026-12-09 | Learned mode keeps repeats and `[slow]/[fast]` as rules | explicit markup is not a guess | - |
| 2026-12-09 | Default `--speed-source rules` | only a 3-song fixture exists | `--speed-source learned/auto` |
| 2026-12-09 | Tamil clarity judged by `clarity_loss` (SVC - WORLD), not absolute CER | clear WORLD Tamil scores CER 0.5-0.6 | `--svc-asr-max X` |
| 2026-12-09 | Retry stays on whisper-small; eval uses whisper-medium for Tamil only | medium is ~3x slower on CPU; the retry needs only the difference | `asr_model`, `--asr-model` |
| 2026-12-09 | Per-line error capped at 1.0; retry skipped when WORLD CER > 0.85 | one whisper loop scored CER 7.3 | `ERR_CAP`, `BASE_BAD` |
| 2026-12-09 | Pitch match on: octave first, semitones only without backing, **no shift back** | an octave keeps the key; a shift back only helps when the octave already does, and adds a second WORLD pass | `--svc-pitch-match off` |
| 2026-12-09 | `--source-voice auto` opt-in; gender by reference centre vs MIDI 60 | changes the voice colour, so the owner chooses | `--source-voice off` |
| 2026-12-09 | Consonant onsets by signal around word starts, not from the WORLD plan | the renderer throws the plan away; 30 ms fallback | `--onset-blend 0` |
| 2026-12-09 | Tamil preset applies to every renderer (owner); golden passes `--tamil-preset off` | the settings help WORLD too; golden must stay the old path | `--tamil-preset off` |
| 2026-12-09 | Stretch cap = slower TTS instead of capping vowel length | a vowel cap leaves gaps or needs loops | `--stretch-cap 0` |
| 2026-12-10 | Guide numbers only from files; build fails on a missing number | owner rule: never invent numbers | mark that number "not measured yet" in the .md |

## B11. Known limits and roadmap

> In short: Tamil SVC clarity is the biggest open problem. The roadmap is ranked by expected impact. A box is ticked only with proof in the repo.

**Known limits now**

- Tamil words unclear after SVC (A2, A8); absolute Tamil ASR scores untrusted.
- Zero-shot voice match: about {{en.s25_c0.9_k2.pct}} of the ceiling in English, {{ta.s25_c0.9_k2.pct}} in Tamil. The test reference test2 has 1.79 % clipped frames.
- `spk_sim` is biased toward SVC (same encoder).
- Small test songs: one English word = 0.043 WER; seed sweeps on the 50-word set are not measured yet.
- fp32 is now the default for `fast` / `balanced` (B13: same quality, faster, less VRAM on the GTX 1650).
- Speed levels come from rules; the learned model has no real data.
- `--svc-engine soulx` and `--renderer svs` are placeholders.
- 14 open Tamil grammar cases (`TODO_TAMIL.md`), female-voice range warning at octave 0 fires early.

**Roadmap (ranked by expected impact)**

| # | Item | What | Why | Effort | Risk | Status |
|---|---|---|---|---|---|---|
| 1 | Own clean Tamil singing reference | Record 30-60 s of the owner's dry Tamil singing; `prepare_voice --name me`; render the Tamil test set with `--voice-name me`; compare with `eval_svc --compare` + by ear | The reference sets the voice colour and articulation; test2 is clipped, not Tamil, and test-only | Small: one recording session + 1-2 h of renders | Low; may still not fix clarity if the model is the limit | [ ] |
| 2 | Fine-tune SVC on one voice | 10-30 min of one consenting voice; Seed-VC fine-tune (or RVC training) | Zero-shot copies from one clip; fine-tuning usually improves match and articulation | Medium-high: data collection, training on a 4 GB GPU (slow; may need a cloud GPU), a new venv step | Licence of the base weights still unstated; time; VRAM | [ ] |
| 3 | Other SVC / SVS models for Tamil | Research RVC, DiffSinger (Tamil voicebanks), others: licences, Tamil support, VRAM | Seed-VC may simply be weak on Tamil consonants | Research only (a few hours); **no install without asking the owner** (downloads > 500 MB need OK) | Licences; Windows support; GPU size | [ ] |
| 4 | Real pattern data for the speed model | Collect UltraStar / KAR files you may use; `extract_patterns.py`; `evaluate` leave-one-song-out; compare with rules | Drag / hold choice by rules often picks the wrong word | Medium: data + licence check | Copyright of karaoke files: keep the db private | [x] code, [ ] data |
| 5 | Speed on the GTX 1650 | Finish the bench (fp32, 25 steps); if fp32 wins, consider `--svc-fp16 off` as default (with owner OK + golden SAME) | fp32 was about 3.5x faster at 15 steps | Small: one bench run (~10 min) | Low; VRAM is about the same | [x] v3.5 (B13) |

**Done in v3.0-v3.3** (proof = commits in B12): [x] SVC renderer + server + fallbacks; [x] eval + sweep; [x] default preset `balanced`; [x] clarity retry + budget; [x] seed + cache; [x] voice quality report + speaker pick; [x] pitch gap / pitch match / source voice; [x] consonant blend + clarity mix; [x] Tamil preset + stretch cap; [x] `--out-dir out\<tag>\`; [x] doctor; [x] pattern extractor + k-NN model (code); [ ] Tamil SVC clarity by ear; [ ] native listener approval (M6); [ ] listener ratings (M2, M4).

## B12. Changelog v3.0 -> v3.5

> In short: what changed per version, with commit hashes (git log, 2026-12-10).

| Version | Commit(s) | Changes |
|---|---|---|
| v3.0 | `29dad8c` (2026-12-09 "7:30_12/09/26") | Seed-VC lib mode, `--voice-name`, `--svc-semitone`, `--svc-server` + background worker, crossfade join, pause gate; `tools/eval_svc.py`, `tools/sweep_svc.py`; guide v3.0 (Part A / Part B) |
| v3.1 | `92e9e18` | Real sweep + Tamil results in the guide, worked example, problems, FAQ; builder checks (placeholders, titles), cross-links |
| v3.2 phase 1 | `b5a8ef5` | Presets `fast/balanced/best`, default `balanced` = `s25_c0.9_k2`; `--svc-quality`, `--svc-cfg`, `--svc-chunk-lines`; `svc_settings.py` |
| v3.2 phases 2-3 | `38788b3` | Clarity retry (whisper-small, CPU) + `--svc-seed`; prepare_voice quality report, CAMPPlus speaker pick (`spk_pick.py`), `pitch_gap.py`, `--auto-pitch` |
| v3.2 phases 4-6 | `c763c8a` (2026-12-09 "9:28_12/09/26") | `--svc-fp16`, chunk cache + `--no-cache`, `bench_svc.py`; test set (en_50, tanglish_50, ta_40), `--svc-job-only`, sweep prep + seeds; `extract_patterns.py`, `features.py`, `speed_model.py`, `--speed-source`; `doctor.py` |
| v3.3 phase 1 | `1e2ab73` | `eval_svc --compare` + `--asr-model`, `clarity_loss`, error cap 1.0, loss-based Tamil retry, `tts_lines.py`, cp1252 print fix |
| v3.3 phases 2-4 | `cf5f3fb` | Pitch match + `--source-voice`; `clarity.py` onset blend + clarity mix; `tamil_preset.py` + `--stretch-cap` |
| v3.3 phase 5 | `edcbfcd` | `--out-dir` (default `out\<tag>\`), early boxed no-reference warning, `--svc-retry-budget-s` |
| - | `eb0ce39` (2026-12-09 "10:39_12/09/26") | Tamil test scores / delivery files `tamilB`, `tamilC` (data only) |
| v3.5 | `fa03b04` + this commit | Geminate fix (sonorant x1.75; stop closure kept, no inserted silence), stage diagnosis `tools\diag_stages.py`, word metric, importance map, `--focus` / `--focus-strength`, `--svc-source raw`, `--expression light`, fp32 default for fast/balanced, Tamil voice auto-pick, blind focus pack (`ab_pack.py --focus-set`), guide fixes (B13) |
| v3.4 | `8027bfd` | Guide rewritten: Part A (A1-A12), Part B (B0-B12), Part C appendix, glossary. Builder: numbers read from result files (`docs\guide_numbers.json`), unknown number = build stops, "not measured yet" marker, commands never break mid-word, clickable TOC verified, PDF self-check, `_prev.pdf` kept, new pictures (flow, fallback, folders) |

**Outdated in v3.1 and fixed in v3.4:** default SVC "pending" (now `balanced`); commands that `cd out\full` with `..\..\` paths (now `--out-dir`); no Tamil preset; "Tamil SVC sounds good" (now: words unclear, not solved); svc picture said 15 steps; roadmap "pick the default"; test counts (147 -> 223); old chapter numbers (now A/B/C).

## B13. Clarity where it matters

> In short: a new measuring tool shows WHERE a Tamil word loses its shape. Each word gets an importance score. With `--focus on`, only the important words get extra clarity, and the rest stays natural. All of it sits behind flags; with the flags off, the old output is byte-identical.

**For the listener (no code).** A real singer does not sing every word equally clearly. Small words (என், உன்னை, "the") can be soft and quick. The words that carry the meaning, and the last word of a line, are crisp. LyricSmith now does the same:

- **key** words (about 30 %) get a crisp consonant start, taken from the clear WORLD voice.
- **normal** words get the old mild blend.
- **soft** words stay pure Seed-VC: natural, a little smeared.

You choose the strength with `--focus-strength` (0 = mild, 1 = strongest). Tamil songs get all of this from the Tamil preset.

**Stage diagnosis (`tools\diag_stages.py`).** The tool saves every line at every stage:

| Stage | What it is |
|---|---|
| S0 | the raw edge-tts speech |
| S0w | the same speech through WORLD with nothing changed (calibration) |
| S1 | WORLD with stretch + pitch |
| S2 | S1 plus expression |
| S3 | after Seed-VC |
| S4 | after onset blend + clarity mix |

Then it compares every word with the S0 word. No speech recogniser is used, so it works for Tamil. Measured on the 8 Tamil test lines (`out\diag\focus_ta\summary.txt`):

| Stage | Word distance to the TTS (lower = closer) | Burst kept |
|---|---|---|
| S0w WORLD vocoder only | {{diag.focus_ta.S0w.dtw}} | {{diag.focus_ta.S0w.burst_kept_pct}} % |
| S1 WORLD stretch + pitch | {{diag.focus_ta.S1.dtw}} | {{diag.focus_ta.S1.burst_kept_pct}} % |
| S2 + expression | {{diag.focus_ta.S2.dtw}} | {{diag.focus_ta.S2.burst_kept_pct}} % |
| S3 Seed-VC | {{diag.focus_ta.S3.dtw}} | {{diag.focus_ta.S3.burst_kept_pct}} % |
| S4 blend + mix (today's Tamil preset) | {{diag.focus_ta.S4.dtw}} | {{diag.focus_ta.S4.burst_kept_pct}} % |

How to read it:
- The biggest step is the WORLD stage. Part of that step is the vocoder itself (S0w). Part is the change from speech to singing (longer vowels, a new pitch), which every singing renderer must make.
- Seed-VC adds less on top of that. Part of what it adds is the new voice colour, which is its job.
- Only {{diag.focus_ta.S0w.burst_words}} words have a clear consonant burst in the TTS, so the burst column is thin evidence.

**Importance map (`lyricsmith\importance.py`, `--dump-importance`).** Each word gets a score from 0 to 1:

| Rule | Points |
|---|---|
| Content word | 0.45 (a filler word starts at 0.05; list `TA_LOW` / `EN_LOW`) |
| Line end | +0.2 |
| Line start | +0.05 |
| Chorus line | +0.1 |
| Rhyme at the line end | +0.1 |
| Heavy first syllable | +0.05 |
| Held note | +0.05 |
| `^` on the word | always 1.0 |

The top 30 % of the non-filler words are **key**. Filler words, and words with a score of 0.2 or less, are **soft**.

**Focus clarity (`clarity.focus_mix`).** `--focus on` builds a time mask per word, with s = `--focus-strength`:

- **Key word:** the WORLD consonant start is blended in at 0.6 + 0.4·s over 60 + 30·s ms, with 15-25 ms smooth ramps and the level matched to Seed-VC. The first syllable's vowel gets 0.35 + 0.15·s of the WORLD voice. Syllables after a Tamil cluster or geminate get their own crisp start.
- **Held vowel:** after 150 ms it is never touched.
- **Lost burst:** if a word still loses its burst, its blend goes up by 0.25. This happens at most 2 times (auto-repair).

**One pass (`--svc-source raw`).** Today the voice is made by WORLD and then made again by Seed-VC, which is two re-syntheses. With `raw`, Seed-VC gets the raw TTS instead, only stretched in time (WSOLA, no vocoder). After Seed-VC, one WORLD pass sets the melody. The default stays `world` until your ratings decide.

**fp32.** On the GTX 1650, 8 Tamil lines at 25 steps took {{run.fp16_off.convert_s}} s in fp32 and {{run.fp16_on.convert_s}} s in fp16. Peak VRAM was {{run.fp16_off.peak_vram_mb}} vs {{run.fp16_on.peak_vram_mb}} MB, and the word distance was the same (5.463 vs 5.460). So `fast` and `balanced` now use fp32. `best` keeps fp16. You can always set `--svc-fp16 on|off` yourself.

**Bug found and fixed: two voices in one song.** In the first focus pack, some lines sounded like a girl and a boy singing together. There were two causes, both found by measuring pitch and speaker similarity (`tools\voice_check.py`):

1. **The clarity blend used the wrong pitch.** The Tamil TTS voice is female. Pitch match moves the converted voice down 12 semitones, to the target voice's range. But the blend that makes consonants crisp mixed in the WORLD vocal *without* that move. That vocal was an octave higher (about 392 Hz, against 197 Hz for the converted voice) and in the TTS voice. So every word start had a second, higher voice. **Fix:** the WORLD vocal is now moved by the same semitones before any blend or fallback. Vowels are never blended from it; only consonant noise and the high band are.
2. **`--svc-source raw` forgot the move.** It set the melody without the -12, so that column sang an octave too high. **Fix:** melody + the pitch-match shift.

So that one song is always one voice:
- A **voice gate** checks every converted chunk: the speaker match and the pitch.
- A chunk that fails is converted again: a new seed, then fewer steps, then the other precision, then smaller pieces.
- If it still fails, it uses the pitch-moved WORLD vocal, with a clear warning. It never falls back to the raw TTS voice.
- Chunk joins use one short 40 ms crossfade and match the loudness, so two takes never play at once.
- The cache key now includes every setting and a code fingerprint, and the SVC server restarts by itself when the code changed.
- `ab_pack.py --force-fresh` renders every column fresh and warns if two columns are the same.

To find a "wrong voice" line without listening to everything: `.venv311\Scripts\python.exe tools\voice_check.py --pack focus_ta2 --spk`.

**For the developer.**
- Word windows: S0 words come from the edge-tts word times; the later stages use the score times (first syllable − 100 ms .. end + 30 ms).
- Metric (`lyricsmith\word_metrics.py`):
  - **dtw:** the mean DTW path cost of 13 MFCC + deltas. The MFCC come from a cepstrum liftered at 1.5 ms, so pitch barely counts, and are CMVN-normalised.
  - **onset_ratio:** the 2-8 kHz share in the first 80 ms, vs S0.
  - **burst_kept:** the high-band burst score is at least half that of S0 (`None` when S0 has no burst).
  - **vuv_flips:** voiced/unvoiced changes.
- Run it after a pack: `.venv311\Scripts\python.exe tools\diag_stages.py --lang ta --base TAG --extra H=TAG_H`.

**Run from:** `Project_LyricSmith` · **venv:** `.venv311` · **expect:** `MOST CLARITY LOST AT: ...` and `wrote ...report.csv`

```
.venv311\Scripts\python.exe sing_world.py --lyrics tests\data\ta_40.txt --voice ta-IN-PallaviNeural --renderer svc --voice-name test2 --tag ta_focus --dump-importance
.venv311\Scripts\python.exe tools\ab_pack.py --focus-set --lyrics tests\data\ta_40.txt --lines 8 --voice-name test2 --tag focus_ta --voice ta-IN-PallaviNeural
.venv311\Scripts\python.exe tools\diag_stages.py --lang ta --base focus_ta_B --extra H=focus_ta_H
```

## B14. One voice and the final flow test (v3.6)

> In short: v3.6 looked at the packs the owner heard and measured why there were two voices and why columns sounded the same. It fixed four real bugs and built one blind pack per language to choose the flow. Your ratings decide; the numbers below only show what changed.

**What the diagnosis found** (`tools\diag_voice.py`, packs of 2026-12-10; before = focus_ta, after the v3.5 one-voice fix = focus_ta2):

1. **The "girl voice" was the raw-source column.** Before: it sang {{p0.focus_ta.I.f0}} Hz, {{p0.focus_ta.I.f0err}} semitones above the melody (the other columns {{p0.focus_ta.B.f0}} Hz). After the first fix the pitch was right ({{p0.focus_ta2.I.f0err}} st off), but the voice match was only {{p0.focus_ta2.I.spk}} against {{p0.focus_ta2.B.spk}} for the normal path. Seed-VC changed the voice in the high TTS range, and WORLD moved it an octave down afterwards: right notes, another person's sound.
2. **Columns sounded the same because they were nearly the same.** The clarity columns share one Seed-VC take. After the one-voice fix, focus 0.7 vs 1.0 differed by {{p0.focus_ta2.diff.H-J}} % and focus vs no clarity at all by {{p0.focus_ta2.diff.G-H}} % (before the fix: {{p0.focus_ta.diff.H-J}} % and {{p0.focus_ta.diff.G-H}} %). Not the cache, not a stale server.
3. **Word starts were found in the wrong place.** For {{p0.focus_ta.onset_edge.v1}} of {{p0.focus_ta.onset_words}} Tamil words and {{p0.focus_en.onset_edge.v1}} of {{p0.focus_en.onset_words}} English words, the consonant was looked for inside the previous word's vowel (80 ms early). Now: {{p0.focus_ta.onset_edge.v2}} and {{p0.focus_en.onset_edge.v2}}.
4. **Seed-VC set each chunk's loudness itself.** Converted minus source level per chunk: {{p0.focus_ta2.B.level_offsets}} dB.

Not causes: the TTS voice (one voice per song, no SAPI fallback lines), the server (none running, one code version), the cache (packs built with `--no-cache`; the key changes with every flag).

**What changed** (all on by default; the old value gives exactly the old sound):

| Flag | Does | Old behaviour |
|---|---|---|
| `--svc-raw-register on` | raw source: Seed-VC converts in the target singer's range | `off` |
| `--onset-search v2` | word starts are found after the previous vowel | `v1` |
| `--voice-gate v2` | a chunk more than an octave from the reference singer fails; clarity retakes must pass the gate; joins keep one level; a loud warning and `voice_ok: false` in render.json when the whole song is far from the reference voice; one log line per chunk (seed, steps, voice match, pitch) | `v1` |
| `--svc-level-match on` | each chunk keeps its loudness relative to the WORLD vocal | `off` |

**The final flow pack.** Same lines, seed, voice and speed in every column, hidden order per line:

| Column | Flow |
|---|---|
| A | plain TTS speech (the reference; a different voice on purpose) |
| B | WORLD -> Seed-VC, consonant blend 0.4 + clarity mix 0.15, no focus, no expression |
| C | B with the raw TTS as Seed-VC input (`--svc-source raw`) |
| D | C + focus 0.7 |
| E | B + focus 0.7 |
| F | the better of D and E by the word metric, + light expression on held vowels |
| G | Seed-VC only: no clarity, no expression |

```
.venv311\Scripts\python.exe tools\ab_pack.py --final-set --force-fresh --lyrics tests\data\ta_40.txt --lines 8 --voice-name test2 --tag final_ta --voice ta-IN-PallaviNeural
.venv311\Scripts\python.exe tools\ab_pack.py --final-set --force-fresh --lyrics tests\data\en_50.txt --lines 7 --voice-name test2 --tag final_en --voice en-US-GuyNeural --octave -1
start out\ab\final_ta\index.html
```

Rate natural, clear_important, clear_all, robotic (5 = very robotic, so higher is worse) and voice_ok. Press **Save ratings** and put `ab.csv` into the pack folder. F was built from **{{final.final_ta.f_pick|nm}}** (Tamil) and **{{final.final_en.f_pick|nm}}** (English).

Hidden metrics, Tamil (per column, mean over the 8 lines; word DTW and bursts vs the plain TTS words):

{{table:final_ta}}

English (7 lines):

{{table:final_en}}

These numbers are not the answer: a lower DTW means closer to the speech words, not nicer singing. The flow is chosen by your ratings.

# PART C - Reference appendix

Detail kept from guide v3.1 (file by file, data formats, Tamil front-end, audio, expression, onset fix, template engine), renumbered C1-C7. Function tables come from an AST scan of 2026-12-07 plus later hand edits; line numbers may have moved since (PROJECT_SCAN.txt has the current MODULE MAP). For SVC, evaluation, tests and flags see Part B.

## C1. File by file

> In short: Every function per file with inputs, output and call sites (AST scan 2026-12-07), plus the SVC files listed by hand (C1.23-C1.25) and the new eval / sweep tools (C1.28-C1.29).

Every function found by a Python `ast` scan of each file on 2026-12-07: **236 definitions** in 20 code files (plus 6 test files with 96 tests). In those files there are **no classes** except `expression.Expr`. The SVC files of 2026-12-08 (renderers, worker, prepare_voice) are in C1.23-C1.26, listed by hand. "Called from" lists real call sites as `file:line function` (AST scan; calls through the re-export wrappers count). "main" = the `if __name__ == "__main__"` block. "used as a value" = the function is passed or picked as a value (e.g. `plan = plan_line_fix if onset_fix else plan_line`). Line numbers are from the current files (the MODULE MAP in PROJECT_SCAN section 2 has the same numbers).

Thin wrappers (no functions of their own):

- `sing_world.py` (41 lines): docstring, `from lyricsmith.vocal_renderer import *`, audio_mixer names, `from lyricsmith.main import main`, then `main()`. Old commands and `import sing_world as sw; sw.render_world(...)` still work.
- `text_frontend/tamil.py` (4 lines): `from lyricsmith.tamil_prosody import *` and `_units`.
- `make_song.py` and `delivery.py` are **partly** wrappers: they keep their own functions (below) and re-export every moved name.

Not split yet (each does several jobs; to be split later with a golden check): `delivery.build_score`, `delivery.auto_decide`, `make_song.annotate`, `make_song.voice_audio`.

No caller found (checked by AST scan and grep):

- `lyricsmith/tamil_prosody.py:155 dump_word` - debug helper (delivery `dump_syllables` is used instead).
- `fit_template.py:121 to_json` - PROJECT_SCAN says it is a manual helper to regenerate templates.json.

### C1.1 `lyricsmith/lyrics_parser.py` (9 functions, 178 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_lyrics` :21 | `path` | list of parsed lines | Opens the lyrics file (BOM-safe) and parses it. Stops with a clear message if the file is missing or empty. | `delivery.py:280 main`, `fit_template.py:441 main`, `make_song.py:296 main`, `sing_voice.py:525 main` (+4 more) |
| `require_notes` :32 | `score, path=''` | nothing (may exit) | Stops the program if the score has no syllables at all. | `delivery.py:283 main`, `make_song.py:297 main`, `sing_voice.py:527 main`, `lyricsmith/main.py:87 main` |
| `end_punct` :37 | `text` | punctuation string | Finds the punctuation at the end of a line, ignoring markup. | `make_song.py:62 annotate` |
| `parse` :45 | `text` | list of (role, text, stanza, k) | Splits lyrics into lines, finds role labels (Male:, Females Part), counts stanzas, normalizes Tamil lines. | `lyricsmith/lyrics_parser.py:26 read_lyrics`, `lyricsmith/template_engine/fit.py:77 block_score`, `tests/expr_fixture.py:51 tamil_one_score`, `tests/test_basic.py:29 _score` (+6 more) |
| `_onset_ok` :74 | `c` | True / False | Can this consonant group start an English syllable? | `lyricsmith/lyrics_parser.py:95 syllables` |
| `syllables` :78 | `word` | list of syllables | Splits a word into syllables. Tamil words go to tamil.split_aksharas; English uses vowel groups + onset rules. | `delivery.py:73 auto_decide`, `delivery.py:142 build_score`, `fit_template.py:185 tokens`, `make_song.py:67 annotate` (+4 more) |
| `build_line` :103 | `line` | (phrases, end marks) | Splits a line into phrases at , ; : . ! ? | `make_song.py:55 annotate` |
| `parse_line` :126 | `line` | (tags, words) | Reads markup: [tags], ~ drag, *N repeat, ^ loud, _ soft, \| pause, ... long pause, looove drag. | `delivery.py:103 build_score`, `fit_template.py:391 markup_to_plan`, `tests/test_basic.py:135 test_markup_underscore_and_soft` |
| `show` :170 | `words, tags` | text | Writes the words back as markup (for the report OUTPUT line). | `delivery.py:238 build_score` |

### C1.2 `lyricsmith/tamil_prosody.py` (10 functions, 158 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `has_tamil` :37 | `s` | True / False | Does the text contain Tamil letters (U+0B80-0BFF)? | `delivery.py:143 build_score`, `lyricsmith/lyrics_parser.py:50 parse`, `lyricsmith/lyrics_parser.py:81 syllables` |
| `normalize` :41 | `text` | text | NFC, removes ZWJ/ZWNJ, one space. Markup untouched. | `lyricsmith/lyrics_parser.py:51 parse`, `lyricsmith/tamil_prosody.py:43 normalize`, `tests/test_tamil.py:79 test_normalize_keeps_markup`, `tests/test_tamil.py:81 test_normalize_keeps_markup` |
| `_units` :49 | `word` | list of units | Splits a word into letter units: V (vowel-bearing), C (mei or ஃ), X (other). | `lyricsmith/tamil_prosody.py:75 split_aksharas`, `lyricsmith/tamil_prosody.py:89 romanize`, `lyricsmith/tamil_prosody.py:104 tag` |
| `split_aksharas` :71 | `word` | list of syllables | Each vowel unit starts a syllable; a mei joins the syllable before (coda). | `lyricsmith/lyrics_parser.py:82 syllables`, `lyricsmith/tamil_prosody.py:124 syllables_tagged`, `tests/test_tamil.py:191 test_world_borders_match_aksharas` |
| `romanize` :87 | `s` | text | Letter-by-letter ISO-15919-style romanizer. | `lyricsmith/tamil_prosody.py:120 tag`, `lyricsmith/vocal_renderer.py:849 split_test` |
| `tag` :99 | `syl` | dict | Tags a syllable: vowel, kuril/nedil, coda, coda_type, weight, romanized. | `delivery.py:143 build_score`, `lyricsmith/tamil_prosody.py:124 syllables_tagged`, `tests/test_tamil.py:71 test_vowel_and_coda_fields`, `tests/test_tamil.py:73 test_vowel_and_coda_fields` (+1 more) |
| `syllables_tagged` :123 | `word` | list of dicts | split_aksharas + tag. | `lyricsmith/tamil_prosody.py:158 dump_word`, `tests/test_tamil.py:65 test_gold_splits_and_tags`, `tests/test_tamil.py:85 test_hold_index_rules` |
| `holdable` :127 | `t, heavy_coda_hold=None` | True / False | May this syllable hold? nedil yes; kuril + sonorant coda only if heavy_coda_hold. | `delivery.py:185 build_score`, `lyricsmith/tamil_prosody.py:143 hold_index`, `lyricsmith/tamil_prosody.py:148 hold_index`, `lyricsmith/template_engine/fit.py:94 wants_long` |
| `hold_index` :136 | `tags, heavy_coda_hold=None` | index or None | Which syllable of a word takes the drag (same word only). | `delivery.py:146 build_score`, `tests/test_tamil.py:86 test_hold_index_rules`, `tests/test_tamil.py:87 test_hold_index_rules`, `tests/test_tamil.py:88 test_hold_index_rules` (+3 more) |
| `dump_word` :155 | `word` | list of rows | Debug rows for one word. | **no caller found** (AST scan + grep) |

### C1.3 `lyricsmith/song_structure.py` (4 functions, 56 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `is_closed` :13 | `punct, k, final=False` | True / False | Shared rule: does the line sound finished? Final line, . ! ? = closed; ... , ; = open; no punctuation alternates. | `delivery.py:108 build_score`, `fit_template.py:289 fit_song`, `fit_template.py:393 markup_to_plan`, `make_song.py:62 annotate` (+3 more) |
| `line_gap` :25 | `closed, stanza_end, beat` | seconds | Rest after a line: 0.9 beat if closed, 0.5 if open, +1 beat at a stanza end. | `delivery.py:236 build_score`, `make_song.py:77 annotate`, `make_song.py:227 annotate` |
| `line_info` :30 | `lines, i` | (role, text, stanza, k, last_in_stanza) | Reads one parsed line, also works with old 2-item lines. | `delivery.py:102 build_score`, `make_song.py:54 annotate` |
| `split_stanzas` :40 | `text` | list of stanzas | Splits lyrics at blank lines, drops role labels. | `fit_template.py:278 fit_song`, `fit_template.py:306 song_features`, `fit_template.py:370 choose`, `fit_template.py:385 markup_to_plan` |

### C1.4 `lyricsmith/melody_generator.py` (5 functions, 87 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `midi_hz` :18 | `m` | Hz | MIDI note number to frequency (A4 = 69 = 440 Hz). | `make_song.py:260 voice_audio`, `lyricsmith/audio_mixer.py:325 backing_audio`, `lyricsmith/audio_mixer.py:326 backing_audio`, `lyricsmith/vocal_renderer.py:740 synth_line` (+1 more) |
| `speed_level` :30 | `w, is_func, final_syl, tags` | 1..4 | Picks the speed level of a syllable: repeat/small word 1, normal 2, slow word 3, drag x2+ 4. [slow]/[fast] move one level. | `delivery.py:184 build_score` |
| `squeeze_notes` :45 | `score, scale` | centre note or None | Squeezes the melody into centre +-4 semitones and snaps to the scale (keeps the shape). | `delivery.py:242 build_score`, `lyricsmith/template_engine/fit.py:353 fit` |
| `note_name` :72 | `m` | text like 'D4' | MIDI number to note name. | `lyricsmith/melody_generator.py:86 level_summary` |
| `level_summary` :77 | `score` | text | Counts syllables per speed level and the pitch range, for printing. | `delivery.py:299 main`, `fit_template.py:482 main`, `sing_voice.py:535 main` |

### C1.5 `lyricsmith/vocal_renderer.py` (56 functions, 867 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `_key` :37 | `text, voice` | 16-char hash | Cache key = sha1('voice|text')[:16]. | `lyricsmith/vocal_renderer.py:76 tts_line`, `lyricsmith/vocal_renderer.py:614 plan_line`, `lyricsmith/vocal_renderer.py:659 plan_line_fix`, `lyricsmith/vocal_renderer.py:844 split_test` (+3 more) |
| `_edge` :41 | `text, voice, mp3` | word marks | Async edge-tts call: saves the mp3 and collects WordBoundary times. | `lyricsmith/vocal_renderer.py:81 tts_line` |
| `_sapi` :55 | `text, wav` | nothing (writes wav) | Fallback: Windows SAPI voice via PowerShell (values in env vars). No word times. | `lyricsmith/vocal_renderer.py:87 tts_line` |
| `to_sr` :65 | `x, sr0` | audio | Resamples audio to 44.1 kHz. | `lyricsmith/vocal_renderer.py:89 tts_line`, `lyricsmith/vocal_renderer.py:96 tts_line` |
| `tts_line` :72 | `text, voice` | (audio, marks or None) | Says one whole line with edge-tts (cached in cache/); falls back to SAPI. | `lyricsmith/vocal_renderer.py:613 plan_line`, `lyricsmith/vocal_renderer.py:658 plan_line_fix`, `lyricsmith/vocal_renderer.py:843 split_test` |
| `list_voices` :99 | `prefix=''` | nothing (prints) | Print edge-tts voices whose name starts with prefix (needs internet). | `lyricsmith/main.py:62 main` |
| `_norm` :109 | `w` | text | Lower-case word without punctuation, for matching. | `lyricsmith/vocal_renderer.py:116 align_words`, `lyricsmith/vocal_renderer.py:123 align_words` |
| `align_words` :113 | `marks, words, total_s` | list of (start_s, end_s) | Matches edge word times to score words; if counts differ, spreads words by letter count (warning). | `lyricsmith/vocal_renderer.py:616 plan_line`, `lyricsmith/vocal_renderer.py:661 plan_line_fix`, `lyricsmith/vocal_renderer.py:846 split_test` |
| `snap_spans` :133 | `spans, en, win_s=0.03` | list of spans | Moves touching word borders to the quietest frame within +-30 ms. | `lyricsmith/vocal_renderer.py:616 plan_line`, `lyricsmith/vocal_renderer.py:661 plan_line_fix`, `lyricsmith/vocal_renderer.py:846 split_test` |
| `analyse` :154 | `x, key` | (f0, sp, ap) | WORLD analysis (harvest, stonemask, cheaptrick, d4c), cached as _world.npz. | `lyricsmith/vocal_renderer.py:614 plan_line`, `lyricsmith/vocal_renderer.py:659 plan_line_fix`, `lyricsmith/vocal_renderer.py:844 split_test` |
| `kbin` :168 | `nb, hz` | bin index | Frequency in Hz to spectrum bin index. | `lyricsmith/vocal_renderer.py:174 band_db`, `lyricsmith/vocal_renderer.py:184 vowel_like`, `lyricsmith/vocal_renderer.py:198 spectral_flux`, `lyricsmith/vocal_renderer.py:206 flatness` (+1 more) |
| `band_db` :173 | `sp, lo, hi` | dB per frame | Energy of a frequency band in dB. | `lyricsmith/vocal_renderer.py:179 frame_energy`, `lyricsmith/vocal_renderer.py:191 vowel_strength` |
| `frame_energy` :177 | `sp` | dB per frame | Energy under 3 kHz, smoothed (vowels high, s/f low). | `lyricsmith/vocal_renderer.py:212 features` |
| `vowel_like` :182 | `f0, ap, thr=0.5` | bool per frame | Voiced and periodic below 3 kHz = vowel-like frame. | `lyricsmith/vocal_renderer.py:211 features`, `lyricsmith/vocal_renderer.py:731 synth_line` |
| `vowel_strength` :188 | `sp, voiced` | dB per frame | 300-3500 Hz energy minus a penalty when the low band dominates (m n l lower). | `lyricsmith/vocal_renderer.py:212 features` |
| `spectral_flux` :196 | `sp` | dB per frame | How fast the spectrum changes (big at sound borders). | `lyricsmith/vocal_renderer.py:212 features` |
| `flatness` :204 | `sp` | 0..1 per frame | Spectral flatness 300-4000 Hz (0 tonal, 1 noisy). | `lyricsmith/vocal_renderer.py:213 features` |
| `features` :210 | `f0, sp, ap` | dict en, vs, fx, fl | All frame features for one line. | `sing_voice.py:175 world_shift_stretch`, `lyricsmith/vocal_renderer.py:615 plan_line`, `lyricsmith/vocal_renderer.py:660 plan_line_fix`, `lyricsmith/vocal_renderer.py:845 split_test` (+1 more) |
| `find_nuclei` :217 | `vs, a, b, n` | frame list | Finds up to n vowel peaks at least 40 ms apart with a 2 dB dip between. | `lyricsmith/vocal_renderer.py:291 syllable_cuts` |
| `has_coda` :232 | `txt` | True / False | Does the spelled syllable end in a consonant? | `lyricsmith/vocal_renderer.py:253 cut_in_valley` |
| `has_onset` :236 | `txt` | True / False | Does the spelled syllable start with a consonant? | `lyricsmith/vocal_renderer.py:253 cut_in_valley` |
| `cut_in_valley` :240 | `lo, hi, left, right, F` | frame | Fallback cut point inside the low vowel-strength valley. | `lyricsmith/vocal_renderer.py:302 syllable_cuts` |
| `cut_between` :263 | `p, q, left, right, F` | frame | Cut between two vowel peaks: consonants go to the syllable that spells them. | `lyricsmith/vocal_renderer.py:293 syllable_cuts` |
| `syllable_cuts` :286 | `a, b, texts, F` | (cuts, peaks) | Cut frames for all syllables of a word. | `lyricsmith/vocal_renderer.py:333 split_syllables` |
| `vowel_core` :306 | `s0, s1, F, peak=None` | (core start, core end) | Steady vowel part: grows from the peak while within 7 dB, low flux, low flatness. | `sing_voice.py:176 world_shift_stretch`, `lyricsmith/vocal_renderer.py:267 cut_between`, `lyricsmith/vocal_renderer.py:268 cut_between`, `lyricsmith/vocal_renderer.py:337 split_syllables` |
| `split_syllables` :330 | `a, b, texts, F` | list of (onset, core0, core1, coda) | Word frames -> per-syllable onset/core/coda frames. | `lyricsmith/vocal_renderer.py:626 plan_line`, `lyricsmith/vocal_renderer.py:667 plan_line_fix`, `lyricsmith/vocal_renderer.py:849 split_test` |
| `drift_walk` :342 | `n, amp, rng` | array | Slow random walk so a held vowel does not sound frozen. | `lyricsmith/vocal_renderer.py:368 map_syllable` |
| `map_syllable` :350 | `seg, T, rng=None, coda_frac=None` | (source frame map, out counts) | Time map: consonants keep speed (x0.3..1.3), only the vowel core stretches; Tamil held coda <= 15 %. | `sing_voice.py:178 world_shift_stretch`, `lyricsmith/vocal_renderer.py:399 map_syllable_fix`, `lyricsmith/vocal_renderer.py:630 plan_line` |
| `onset_consonant` :374 | `seg, F, text=None` | frame k (end of the onset consonant) | Onset consonant of a syllable: frames from its start that are unvoiced/noisy or voiced murmur (> MURMUR_DB 7 dB below the vowel peak); min 30 ms, max 120 ms; text starting with a vowel = none. | `lyricsmith/vocal_renderer.py:668 plan_line_fix`, `tests/test_onset.py:31 test_unvoiced_onset_found`, `tests/test_onset.py:39 test_nasal_murmur_counted`, `tests/test_onset.py:46 test_short_consonant_gets_minimum_but_not_past_core` (+5 more) |
| `map_syllable_fix` :394 | `seg, k, T, rng=None, coda_frac=None` | (consonant frames, vowel-part frames, counts) | --onset-fix: consonant frames copied 1:1 (no time scale, no interpolation); only the vowel part goes through map_syllable. | `lyricsmith/vocal_renderer.py:687 plan_line_fix`, `tests/test_onset.py:72 test_consonant_frames_copied_exactly` |
| `consonant_leads` :403 | `n_cons, offs, Ts, first_room` | (leads, new Ts) | Frames each onset consonant is placed BEFORE its note start (<= consonant, <= 120 ms; uses the rest first, then <= half of the previous note). | `lyricsmith/vocal_renderer.py:672 plan_line_fix`, `tests/test_onset.py:82 test_leads_rules`, `tests/test_onset.py:86 test_leads_rules` |
| `smooth_cuts` :423 | `lsp, ap, src, xf=XF` | nothing (edits lsp, ap) | 10 ms crossfade of log-spectrum + aperiodicity at every cut where the source frame jumps. | `lyricsmith/vocal_renderer.py:722 synth_line`, `tests/test_onset.py:96 test_smooth_cuts_only_at_jumps` |
| `cons_glide` :443 | `midi, spans` | nothing (edits midi) | --onset-fix: f0 over each voiced onset consonant = cosine from the previous note into the new one, arriving at vowel onset. | `lyricsmith/vocal_renderer.py:739 synth_line`, `tests/test_onset.py:108 test_cons_glide_arrives_at_vowel`, `tests/test_onset.py:112 test_cons_glide_arrives_at_vowel`, `tools/debug_onsets.py:34 plan_both` |
| `interp_frames` :455 | `m, src` | array | Linear interpolation of frames at fractional positions. | `sing_voice.py:180 world_shift_stretch`, `sing_voice.py:181 world_shift_stretch`, `lyricsmith/vocal_renderer.py:562 warp_formant`, `lyricsmith/vocal_renderer.py:719 synth_line` (+1 more) |
| `note_midi` :464 | `e, n, octave` | MIDI curve | Pitch over one note core: note + octave + detune + scoop + fall. | `lyricsmith/vocal_renderer.py:522 pitch_curve`, `lyricsmith/vocal_renderer.py:542 pitch_curve_expr` |
| `bridge` :475 | `base, a, b` | nothing (edits array) | Cosine pitch slide between two notes. | `lyricsmith/vocal_renderer.py:450 cons_glide`, `lyricsmith/vocal_renderer.py:526 pitch_curve`, `lyricsmith/vocal_renderer.py:552 pitch_curve_expr` |
| `transition` :482 | `c_prev, c_next, glide` | (a, b) frames | Where the pitch moves between two vowel cores (on the consonant). | `lyricsmith/vocal_renderer.py:524 pitch_curve` |
| `add_vibrato` :500 | `base, syls, offs, cores, rng` | nothing (edits array) | Vibrato on vowel cores: 5.5 Hz +-0.3, depth grows 60 % -> 100 %. | `lyricsmith/vocal_renderer.py:529 pitch_curve` |
| `pitch_curve` :515 | `syls, offs, cores, N, octave, rng, expr=None` | MIDI per frame | The whole new pitch line for a sung line: notes, transitions, vibrato, drift. | `lyricsmith/vocal_renderer.py:737 synth_line`, `tests/expr_fixture.py:46 pitch_off`, `tests/test_expression.py:142 test_glide_inside_word_not_at_word_start`, `tools/debug_onsets.py:32 plan_both` |
| `pitch_curve_expr` :535 | `syls, offs, cores, N, octave, X` | MIDI per frame | --expression on: note + scoop/release/gamaka, bridges (glide only inside a word), then drift + jitter + late vibrato. | `lyricsmith/vocal_renderer.py:519 pitch_curve` |
| `warp_formant` :558 | `sp, alpha` | sp | Shifts the spectral envelope (--formant) for a darker/brighter colour. | `lyricsmith/vocal_renderer.py:730 synth_line` |
| `shimmer` :565 | `n, rng, db=0.35` | gain array | Slow small loudness wobble (3-6 Hz, +-0.35 dB). | `lyricsmith/vocal_renderer.py:587 syllable_gain` |
| `edge_air` :574 | `n` | array | Extra breathiness at note start (30 ms) and end (50 ms). | `lyricsmith/vocal_renderer.py:634 plan_line`, `lyricsmith/vocal_renderer.py:696 plan_line_fix` |
| `syllable_gain` :580 | `e, n, rng` | gain array | Per-frame loudness of a syllable: vol_db, swell, fade, shimmer. | `lyricsmith/vocal_renderer.py:633 plan_line`, `lyricsmith/vocal_renderer.py:694 plan_line_fix` |
| `line_words` :591 | `line` | - | Score words of a line in order: [(word, [syllables])]. | `lyricsmith/vocal_renderer.py:607 plan_line`, `lyricsmith/vocal_renderer.py:652 plan_line_fix`, `tests/expr_fixture.py:55 tamil_cached`, `tests/test_tamil.py:187 test_world_borders_match_aksharas` |
| `plan_line` :604 | `line, voice, octave, rng, expr=None` | plan dict | Everything WORLD needs for one line: TTS, analysis, word borders, syllable split, time map, gains. | `lyricsmith/vocal_renderer.py:861 frame_report`, `tests/test_tamil.py:190 test_world_borders_match_aksharas` |
| `plan_line_fix` :648 | `line, voice, octave, rng, expr=None` | plan dict | --onset-fix version of plan_line: consonants copied 1:1 and led before the beat, vowel on the beat; expression cores start at vowel onset. | used as a value: `lyricsmith/vocal_renderer.py:750`, `tools/debug_onsets.py:31` |
| `synth_line` :712 | `P, octave, formant, rng` | (audio, start_s, breath) | WORLD synthesis of a planned line -> (audio, start_s, breath). | `lyricsmith/vocal_renderer.py:751 render_line` |
| `render_line` :748 | `line, voice, octave, formant, rng, expr=None, onset_fix=False` | (audio, start_s, breath) | plan_line + synth_line for one line. | `lyricsmith/vocal_renderer.py:805 render_world`, `tests/test_basic.py:319 test_render_short_line_world` |
| `breath_noise` :754 | `rng, dur` | audio | Inhale-like noise burst. | used as a value: `lyricsmith/vocal_renderer.py:776`, `lyricsmith/vocal_renderer.py:788`, `lyricsmith/vocal_renderer.py:820` |
| `add_breaths` :769 | `out, marks, rng, clip=None` | nothing (edits audio) | Puts a breath before lines that follow a gap of 0.3 s or more. | `lyricsmith/vocal_renderer.py:816 render_world`, `lyricsmith/vocal_renderer.py:821 render_world` |
| `add_phrase_breaths` :781 | `out, marks, expr` | nothing (edits audio) | Rule 7: soft breath before each phrase inside a line that follows a pause; length gap - 40 ms (max breath.max_len_s), level breath.level_db below the voice peak. | `lyricsmith/vocal_renderer.py:823 render_world` |
| `render_world` :794 | `score, voice=VOICE, octave=-1, formant=0.0, seed=1, expr=None, onset_fix=False` | dry mono audio | Renders every line and places it at its start time; peak 0.9. | `lyricsmith/main.py:107 main`, `tests/expr_fixture.py:69 main`, `tests/test_basic.py:90 test_empty_score_no_crash`, `tests/test_expression.py:229 test_expression_off_render_is_old` (+6 more) |
| `check_range` :828 | `score, octave` | nothing (may warn) | Warns if sung notes leave 75-400 Hz (issue O4). | `lyricsmith/main.py:96 main` |
| `split_test` :840 | `words, voice` | nothing (prints) | --split-test: shows how words said alone are split. | `lyricsmith/main.py:64 main` |
| `frame_report` :855 | `score, voice, octave, names, seed=1` | rows | Source vs output onset/core/coda frame counts (used by eval_voice --frames). | `eval_voice.py:83 main` |

### C1.6 `lyricsmith/audio_mixer.py` (28 functions, 362 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `warn` :27 | `msg` | nothing | Prints a WARN line and remembers it for the end summary. | `lyricsmith/audio_mixer.py:226 write_mp3`, `lyricsmith/main.py:66 main`, `lyricsmith/main.py:77 main`, `lyricsmith/main.py:101 main` (+5 more) |
| `peaking` :33 | `f0, gain_db, q=1.0` | filter (b, a) | Peaking EQ filter design. | `lyricsmith/audio_mixer.py:123 vocal_chain`, `lyricsmith/vocal_renderer.py:760 breath_noise` |
| `env_follow` :40 | `x_db, att_ms, rel_ms, step_ms=1.0` | array | Attack/release smoothing for a dB curve. | `lyricsmith/audio_mixer.py:62 deess`, `lyricsmith/audio_mixer.py:72 compress` |
| `block_db` :51 | `x, blk` | (dB per block, n) | Level per 1 ms block. | `lyricsmith/audio_mixer.py:61 deess`, `lyricsmith/audio_mixer.py:71 compress` |
| `deess` :57 | `x, thr_db=-30, max_cut_db=6` | audio | De-esser: cuts 6-8 kHz up to 6 dB above -30 dB. | `lyricsmith/audio_mixer.py:125 vocal_chain` |
| `compress` :69 | `x, thr_db=-18, ratio=3.0, att=5, rel=80` | audio | Compressor: -18 dB threshold, 3:1, 5 ms attack, 80 ms release. | `lyricsmith/audio_mixer.py:126 vocal_chain` |
| `_comb` :78 | `x, D, fb, damp` | audio | Freeverb comb filter. | `lyricsmith/audio_mixer.py:113 plate_reverb` |
| `_allpass` :91 | `x, D, g=0.5` | audio | Freeverb all-pass filter. | `lyricsmith/audio_mixer.py:115 plate_reverb` |
| `plate_reverb` :107 | `x, fb=0.84, damp=0.3, spread=23, predelay_ms=20` | (left, right) | Plate-style reverb, ~1.2 s decay, 20 ms pre-delay. | `lyricsmith/audio_mixer.py:128 vocal_chain` |
| `vocal_chain` :120 | `x, wet=0.15` | stereo audio | HP 80 Hz -> EQ +2 dB at 3 kHz -> de-ess -> compressor -> peak 0.9 -> reverb 15 % wet. | `lyricsmith/main.py:110 main` |
| `k_weighting` :135 | `sr` | (shelf, hp) filters | BS.1770 K-weighting filters for any sample rate. | `lyricsmith/audio_mixer.py:153 lufs` |
| `lufs` :149 | `st, sr=SR` | LUFS number | Integrated loudness (BS.1770-4, gated). | `eval_voice.py:38 evaluate`, `lyricsmith/audio_mixer.py:202 master`, `lyricsmith/audio_mixer.py:204 master`, `lyricsmith/audio_mixer.py:207 master` (+2 more) |
| `true_peak_track` :170 | `st, os_=4` | array | Per-sample true peak with 4x oversampling. | `lyricsmith/audio_mixer.py:178 true_peak_db`, `lyricsmith/audio_mixer.py:186 limit`, `lyricsmith/audio_mixer.py:191 limit` |
| `true_peak_db` :177 | `st` | dBTP | Highest true peak. | `eval_voice.py:37 evaluate`, `lyricsmith/main.py:122 main`, `tests/test_basic.py:308 test_true_peak_limiter` |
| `limit` :181 | `st, ceil_db=-1.0, look_ms=5` | audio | Lookahead true-peak limiter, ceiling -1 dBTP. | `lyricsmith/audio_mixer.py:206 master`, `tests/test_basic.py:307 test_true_peak_limiter` |
| `master` :197 | `voice_st, back=None, target=-14.0` | audio | Balances backing (voice -3 dB), sets -14 LUFS, limits, re-checks loudness. | `lyricsmith/main.py:115 main` |
| `write_wav24` :214 | `path, st` | nothing (writes file) | 24-bit stereo 44.1 kHz WAV. | `lyricsmith/main.py:117 main` |
| `write_mp3` :223 | `wav` | mp3 path or None | 320 kbit/s MP3 via ffmpeg, only if ffmpeg is on PATH. | `lyricsmith/main.py:118 main` |
| `pick_chords` :239 | `score, bpm, scale` | (chords, triads, bar, key) | One chord per bar: the triad that best covers the sung notes in that bar. | `lyricsmith/audio_mixer.py:318 backing_audio`, `tests/test_basic.py:85 test_empty_score_no_crash` |
| `_add` :277 | `audio, sig, start_s, sr, gain` | nothing | Adds a sound into the audio buffer at a time with a gain. | `lyricsmith/audio_mixer.py:325 backing_audio`, `lyricsmith/audio_mixer.py:327 backing_audio`, `lyricsmith/audio_mixer.py:328 backing_audio`, `lyricsmith/audio_mixer.py:334 backing_audio` (+6 more) |
| `_pad` :284 | `freq, dur, sr` | audio | Soft chord pad tone. | `lyricsmith/audio_mixer.py:325 backing_audio` |
| `_bass` :292 | `freq, dur, sr` | audio | Bass note tone. | `lyricsmith/audio_mixer.py:327 backing_audio`, `lyricsmith/audio_mixer.py:328 backing_audio` |
| `_kick` :299 | `sr` | audio | Synth kick drum. | `lyricsmith/audio_mixer.py:331 backing_audio` |
| `_snare` :305 | `sr, rng` | audio | Synth snare (noise + 190 Hz tone). | `lyricsmith/audio_mixer.py:331 backing_audio` |
| `_hat` :311 | `sr, rng` | audio | Synth hi-hat (short noise). | `lyricsmith/audio_mixer.py:331 backing_audio` |
| `backing_audio` :316 | `score, bpm, scale, length, beat_style='pop', sr=PREVIEW_SR` | (audio, chord names) | Builds the backing track: pad chords, bass on beats 1 and 3, drums (pop / ballad / none). | `delivery.py:303 main`, `fit_template.py:486 main`, `make_song.py:305 main`, `sing_voice.py:539 main` (+1 more) |
| `write_wav` :350 | `path, audio, sr=PREVIEW_SR` | nothing (writes file) | Writes 16-bit mono WAV, peak 0.8. | `delivery.py:306 main`, `fit_template.py:489 main`, `make_song.py:309 main`, `make_song.py:310 main` (+2 more) |
| `smooth` :358 | `x, n` | array | Moving-average smoothing. | `lyricsmith/audio_mixer.py:189 limit`, `lyricsmith/vocal_renderer.py:193 vowel_strength`, `lyricsmith/vocal_renderer.py:346 drift_walk`, `lyricsmith/vocal_renderer.py:528 pitch_curve` (+3 more) |

### C1.7 `lyricsmith/main.py` (1 functions, 181 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `main` :28 | `-` | files + printed summary | sing_world CLI: parse flags, build the score (build_score, or template fit with --template), render the vocal (`--renderer world` = render_world as before; `svc` / `svs` = `renderers.get_renderer`), vocal_chain, optional backing, master, write wav/mp3/mid/lrc/score/delivery. | `sing_world.py:41 main`, `lyricsmith/main.py:181 main` |

### C1.8 `lyricsmith/template_engine/schema.py` (3 functions, 128 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `_walk_keys` :18 | `x, path=''` | (path, key) pairs | Walks every key in nested dicts/lists (used to find forbidden keys anywhere). | `lyricsmith/template_engine/schema.py:22 _walk_keys`, `lyricsmith/template_engine/schema.py:25 _walk_keys`, `lyricsmith/template_engine/schema.py:67 validate` |
| `check_lines` :28 | `lines, w, bars, cpb, need, e` | nothing (adds errors to e) | Validate a list of line objects (section lines or group canonical lines). | `lyricsmith/template_engine/schema.py:105 validate`, `lyricsmith/template_engine/schema.py:120 validate` |
| `validate` :57 | `t` | list of error strings ([] = valid) | Checks a template against schema v1: name/version, tempo, meter, 12/8 rule, sections, groups, slots, contour shapes; refuses note/lyrics/audio keys anywhere. | `lyricsmith/template_engine/analyze.py:788 analyze`, `lyricsmith/template_engine/fit.py:224 fit`, `tests/test_template.py:58 test_schema_tiny_template_valid`, `tests/test_template.py:67 test_schema_rejects_bad_values` (+8 more) |

### C1.9 `lyricsmith/template_engine/analyze.py` (29 functions, 905 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `note` :33 | `msg` | nothing | Prints a note and keeps it for the report. | `lyricsmith/template_engine/analyze.py:97 split_vocals`, `lyricsmith/template_engine/analyze.py:99 split_vocals`, `lyricsmith/template_engine/analyze.py:500 pitch_track`, `lyricsmith/template_engine/analyze.py:571 load_override` (+1 more) |
| `sha16` :38 | `path` | 16-char hash | sha1 of the WAV file, first 16 hex chars (stem cache key + source id). | `lyricsmith/template_engine/analyze.py:59 split_vocals`, `lyricsmith/template_engine/analyze.py:774 analyze` |
| `load` :46 | `path, sr=SR` | mono float32 at sr | Reads an audio file as mono at the analysis sample rate. | `lyricsmith/template_engine/analyze.py:64 split_vocals`, `lyricsmith/template_engine/analyze.py:95 split_vocals`, `lyricsmith/template_engine/analyze.py:100 split_vocals`, `lyricsmith/template_engine/analyze.py:607 analyze` |
| `split_vocals` :57 | `path, use_demucs=True` | (vocal, accompaniment, method) | Demucs htdemucs vocal split on CPU, stems cached in cache/stems/<sha16>/ (or the full mix with --no-demucs). | `lyricsmith/template_engine/analyze.py:609 analyze` |
| `beats_and_bars` :105 | `mix, bpm_hint=None` | dict tempo, beats, beats_per_bar, phase, downbeats, meter_scores | librosa beat tracking, then 4 vs 3 beats per bar and downbeat phase from low-band onset accents + chord change per beat. | `lyricsmith/template_engine/analyze.py:611 analyze` |
| `pick_subdiv` :146 | `onset_times, beats, forced=None` | - | Grid cells per beat: 2 (8ths), 3 (triplets / 6/8 feel) or 4 (16ths), by quantize error. | `lyricsmith/template_engine/analyze.py:626 analyze` |
| `bar_features` :169 | `mix, voc, bars` | (features per bar, vocal dB per bar, mix dB per bar) | Chroma + MFCC per bar and RMS levels. | `lyricsmith/template_engine/analyze.py:632 analyze` |
| `ssm` :190 | `F` | bars x bars matrix | Self-similarity matrix (cosine) of the bar features. | `lyricsmith/template_engine/analyze.py:634 analyze` |
| `novelty` :195 | `S, k=4` | value per bar | Checkerboard-kernel novelty on the similarity matrix (peaks = section borders). | `lyricsmith/template_engine/analyze.py:207 segment` |
| `segment` :204 | `S, voiced, min_bars=4, max_bars=16` | - | Boundaries (bar indices) from novelty peaks + vocal on/off changes. | `lyricsmith/template_engine/analyze.py:639 analyze` |
| `seg_similarity` :235 | `S, a, b, shift=2` | - | Mean diagonal similarity of segment a vs b, best of start shifts -shift..shift bars, 0..1. | `lyricsmith/template_engine/analyze.py:256 sim_matrix`, `lyricsmith/template_engine/analyze.py:257 sim_matrix` |
| `sim_matrix` :248 | `S, segs` | (similarity n x n, length-ok n x n) | Section-to-section similarity (symmetric, best of both shifts); pairs with lengths outside 0.6-1.67x are not allowed to group. | `lyricsmith/template_engine/analyze.py:267 group_segments`, `lyricsmith/template_engine/analyze.py:641 analyze` |
| `group_segments` :262 | `S, segs, thr` | - | Average-linkage clustering: merge the two most similar groups while their mean pairwise similarity >= thr (no chaining A~B~C when A and C differ). | `lyricsmith/template_engine/analyze.py:644 analyze` |
| `label_segments` :289 | `segs, gid, vocal_frac` | - | intro / outro / interlude for instrumental parts; pallavi / charanam / bridge for sung. | `lyricsmith/template_engine/analyze.py:654 analyze` |
| `vocal_events` :321 | `voc, gate_db` | (onset times, strengths, gate times, gate, rms dB) | Vocal onsets and an on/off gate from the vocal stem. | `lyricsmith/template_engine/analyze.py:625 analyze` |
| `cell_grid` :336 | `beats, subdiv, end_s` | - | Cell start times: each beat split in `subdiv`, extended past the last beat. | `lyricsmith/template_engine/analyze.py:656 analyze` |
| `notes_on_grid` :347 | `on_t, on_s, tt, gate, cells` | [(cell, len_cells, strength)] | Quantizes onsets to grid cells; one note per cell; a note lasts until the next onset or until the vocal gate closes. | `lyricsmith/template_engine/analyze.py:658 analyze` |
| `split_lines` :376 | `items, cpb, sub, max_slots=16, min_slots=4` | lines (lists of notes) | Cuts notes into sung lines at rests or after about 2 bars / 16 slots. | `lyricsmith/template_engine/analyze.py:684 analyze` |
| `canonical_pattern` :399 | `members, cpb, sub, max_slots=16, min_slots=3` | - | ONE slot pattern for a repeat group (pure function, no audio). | `lyricsmith/template_engine/analyze.py:741 analyze`, `tests/test_template.py:294 test_canonical_pattern_median_and_majority`, `tests/test_template.py:300 test_canonical_pattern_median_and_majority` |
| `bar_rests` :472 | `slots, cpb, sub` | - | Add rest slots (>= one beat of silence) between the notes of one bar. | `lyricsmith/template_engine/analyze.py:701 analyze`, `lyricsmith/template_engine/analyze.py:744 analyze` |
| `pitch_track` :484 | `voc, method='crepe'` | (times, f0 with nan, confidence, method) | torchcrepe tiny (viterbi) pitch of the vocal stem; pyin fallback. | `lyricsmith/template_engine/analyze.py:630 analyze` |
| `bar_voicing` :514 | `voc, pt, conf, bars, vdb` | (voiced per bar, sung share per bar) | Voice gate per bar: crepe confidence > 0.6 and stem within 30 dB of its loud level; 3-bar median. | `lyricsmith/template_engine/analyze.py:633 analyze`, `tests/test_template.py:247 test_bar_voicing_marks_silent_bars_rest` |
| `parse_time` :532 | `x` | seconds | 5 or "1:09.0" -> seconds. | `lyricsmith/template_engine/analyze.py:560 load_override` |
| `load_override` :540 | `path, bars` | [(start_bar, label, group)] | Reads a --sections-override json; times snapped to the nearest bar; adds an intro if the first start is not bar 0. | `lyricsmith/template_engine/analyze.py:635 analyze`, `tests/test_template.py:221 test_sections_override_loader`, `tests/test_template.py:226 test_sections_override_loader` |
| `contour` :576 | `times, f0, t0, t1, n_notes, long_frac` | (shape, range_st) | Pitch SHAPE of a phrase (up/down/flat/hold/arch/dip) + range in semitones, relative to the phrase median; no note values kept. | `lyricsmith/template_engine/analyze.py:710 analyze`, `lyricsmith/template_engine/analyze.py:755 analyze` |
| `analyze` :602 | `path, out_path, bpm_hint=None, use_demucs=True, pitch='crepe', subdiv='auto', report=None, override=None, repeat_threshold=None` | template dict (+ json + report files) | Whole analysis: load, vocal split, beats/bars, onsets, grid, pitch, voicing, sections, groups, labels, slots, canonical patterns, contours, energy; validate; write template + report. | `lyricsmith/template_engine/analyze.py:900 main` |
| `mmss` :804 | `s` | text m:ss.s | Seconds to m:ss.s for the report. | `lyricsmith/template_engine/analyze.py:814 make_report`, `lyricsmith/template_engine/analyze.py:824 make_report`, `lyricsmith/template_engine/analyze.py:825 make_report` |
| `make_report` :808 | `t, secs=0.0` | report text | Human report: tempo, meter, section table, similarity matrix, group patterns, notes. | `lyricsmith/template_engine/analyze.py:796 analyze` |
| `main` :882 | `-` | files | analyze CLI (wav, -o, --report, --bpm-hint, --no-demucs, --pitch, --subdiv, --repeat-threshold, --sections-override). | `lyricsmith/template_engine/analyze.py:905 main` |

### C1.10 `lyricsmith/template_engine/fit.py` (14 functions, 404 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_blocks` :44 | `path` | [dict(label, name, lines)] | Reads [pallavi]/[charanam]/[hook]/[bridge] blocks from the lyrics file. | `lyricsmith/template_engine/fit.py:234 fit` |
| `block_score` :73 | `block, bpm, seed, scale, auto, heavy_coda_hold` | score lines (syllables with Tamil tags, | Run the normal front-end on one block -> score lines (syllables with Tamil tags, markup, auto rules), each with its file line number. | `lyricsmith/template_engine/fit.py:243 fit` |
| `wants_long` :89 | `e, hch` | - | True = this syllable wants a long slot. | `lyricsmith/template_engine/fit.py:283 fit` |
| `rest_slots` :99 | `slots, cpb, n_rest` | - | Up to n_rest 1-cell 'virtual' slots in the rest right after the line. | `lyricsmith/template_engine/fit.py:114 align`, `lyricsmith/template_engine/fit.py:166 timings` |
| `align` :106 | `want, slots, sub, cell_s=None, n_rest=0, cpb=None` | list of (i0, a, j0, b) | DP: syllables -> slots (a syllables on b slots). Long syllable on a short slot costs 1.0 (3.0 when < 0.25 s); each borrowed rest cell 0.6. | `lyricsmith/template_engine/fit.py:162 timings`, `tests/test_template.py:146 test_dp_merges_and_splits`, `tests/test_template.py:147 test_dp_merges_and_splits` |
| `uniform` :152 | `n, slots, cpb` | - | Fallback: n syllables spread evenly from the first slot start to the last slot end. | `lyricsmith/template_engine/fit.py:164 timings` |
| `timings` :160 | `want, slots, sub, cpb, cell_s=None, n_rest=0` | [(start_cell, len_cells)] per syllable | Cell start + length of every syllable from the DP result. | `lyricsmith/template_engine/fit.py:287 fit`, `tests/test_template.py:148 test_dp_merges_and_splits` |
| `chord_tones` :190 | `n` | set of degrees | Chord-tone degrees for a 7-note or 5-note scale. | `lyricsmith/template_engine/fit.py:295 fit` |
| `line_degrees` :194 | `n_syl, shape, range_st, energy, label, rnd` | - | Scale degrees for one line: NEW melody from shape + range (relative), seeded. | `lyricsmith/template_engine/fit.py:294 fit` |
| `snap` :212 | `d, ok` | - | Nearest degree whose (d mod 7/5) is in ok, preferring down. | `lyricsmith/template_engine/fit.py:298 fit`, `lyricsmith/template_engine/fit.py:300 fit` |
| `fit` :220 | `template, lyrics_path, seed=1, scale='minor', layout='compact', auto=True, heavy_coda_hold=None, bpm=None` | (score, report dict) | Template + lyrics -> normal schema-2 score: blocks to sections, syllables to slots, new seeded melody from contour + range, squeeze_notes, warnings. | `lyricsmith/main.py:73 main`, `lyricsmith/template_engine/fit.py:392 main`, `tests/test_template.py:87 test_fit_two_sections_tamil`, `tests/test_template.py:102 test_fit_nedil_gets_long_kuril_short` (+9 more) |
| `report_text` :361 | `rep, template_path, lyrics_path` | text | Fit report: tempo, section map, warnings. | `lyricsmith/main.py:78 main`, `lyricsmith/template_engine/fit.py:395 main` |
| `load_template` :370 | `path` | dict | Reads a template json; exits if the file is missing. | `lyricsmith/main.py:72 main`, `lyricsmith/template_engine/fit.py:391 main` |
| `main` :377 | `-` | score.json + report | fit CLI (--template, --lyrics, -o, --seed, --scale, --layout, --auto, --bpm, --report). | `lyricsmith/template_engine/fit.py:404 main` |

### C1.11 `expression.py` (13 functions, 303 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `load_config` :54 | `path=None` | (cfg, notes) | Reads expression.json; missing file/keys = defaults; numbers clamped to LIMITS; each *_min <= *_max. | `lyricsmith/main.py:99 main`, `tests/test_expression.py:25 _cfg`, `tests/test_expression.py:40 test_config_defaults_when_missing`, `tests/test_expression.py:48 test_config_clamps_out_of_range` (+3 more) |
| `_u` :105 | `rng, lo, hi` | float | Random number in lo..hi (lo if the range is empty). | `expression.py:147 humanize`, `expression.py:189 pitch_parts`, `expression.py:190 pitch_parts`, `expression.py:201 pitch_parts` (+4 more) |
| `_smooth` :109 | `x, n` | array | Moving average with edge padding. | `expression.py:198 pitch_parts` |
| `_smoothstep` :116 | `p` | 0..1 | Smooth 0->1 curve p*p*(3-2p). | `expression.py:218 pitch_parts`, `expression.py:268 gain_db_parts` |
| `phrases` :121 | `syls, gap_s` | - | Index runs of syllables; a new phrase starts after a time gap >= gap_s (that is where '\|' or '...' put a pause inside a line). | `expression.py:134 phrase_ends`, `expression.py:257 gain_db_parts`, `lyricsmith/vocal_renderer.py:644 plan_line`, `lyricsmith/vocal_renderer.py:708 plan_line_fix` |
| `phrase_ends` :133 | `syls, gap_s` | set of indexes | Last syllable of every phrase. | `expression.py:177 pitch_parts`, `tests/test_expression.py:114 test_release_only_phrase_end` |
| `humanize` :138 | `syls, cfg, rng, stats=None` | - | Copies of syls with note starts moved +-ms_min..ms_max ms (random sign). | `lyricsmith/vocal_renderer.py:609 plan_line`, `lyricsmith/vocal_renderer.py:654 plan_line_fix`, `tests/test_expression.py:174 test_humanize_limits_and_order` |
| `pitch_parts` :172 | `syls, offs, cores, N, cfg, rng, gamaka=False, stats=None` | dict name -> cents per frame | Scoop, release, gamaka, drift, jitter, late vibrato parts of the pitch curve (rules 1-4, 6, 10). | `lyricsmith/vocal_renderer.py:538 pitch_curve_expr`, `tests/test_expression.py:31 _parts`, `tools/debug_onsets.py:36 plan_both` |
| `glide_span` :236 | `c_prev, c_next, cfg, rng` | (a, b) frames | Portamento inside a word: 40-80 ms, ends a little inside the next vowel core. | `lyricsmith/vocal_renderer.py:547 pitch_curve_expr` |
| `word_start_span` :244 | `c_prev, c_next` | - | No glide at a new word: pitch moves only on the consonant gap (max 60 ms), never in a core. | `lyricsmith/vocal_renderer.py:550 pitch_curve_expr` |
| `gain_db_parts` :251 | `syls, offs, N, cfg` | dict(dynamics, fade) dB per frame | Phrase dynamics (-3 -> +2 -> -1.5 dB) and the phrase-end fade (-12 dB over 100 ms). | `lyricsmith/vocal_renderer.py:642 plan_line`, `lyricsmith/vocal_renderer.py:706 plan_line_fix`, `tests/test_expression.py:158 test_dynamics_and_fade_limits` |
| `breath_marks` :273 | `syls, cfg` | - | (start_s of the phrase, gap_s) for every phrase INSIDE a line that follows a pause. | `lyricsmith/vocal_renderer.py:807 render_world`, `tests/test_expression.py:187 test_breath_marks_and_fallback`, `tests/test_expression.py:198 test_breath_marks_from_markup_pause` |
| `breath_clip` :287 | `rng, dur, cfg, noise_fn, sr` | - | Breath of dur seconds, peak 1. | `lyricsmith/vocal_renderer.py:788 add_phrase_breaths`, `lyricsmith/vocal_renderer.py:820 render_world`, `tests/test_expression.py:192 test_breath_marks_and_fallback` |

### C1.12 `make_song.py` (3 functions, 315 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `utf8_console` :33 | `-` | nothing | Sets the console to UTF-8 so Tamil text prints without a crash. | `delivery.py:279 main`, `fit_template.py:430 main`, `make_song.py:291 main`, `sing_voice.py:522 main` (+7 more) |
| `annotate` :43 | `lines, bpm, seed=1, scale='minor', off=frozenset()` | score list | v2 score builder for the sine preview: melody, rhythm and 15 singer tricks. Its score has no word ids, so WORLD cannot sing it. | `make_song.py:296 main`, `tests/test_basic.py:102 test_tamil_line_no_crash` |
| `voice_audio` :233 | `score, sr=SR` | mono audio array | Robot sine voice: plays each syllable as a tone with glide, scoop, fall, vibrato, swell/fade, breath noise. | `delivery.py:300 main`, `make_song.py:301 main`, `tests/test_basic.py:84 test_empty_score_no_crash`, `tests/test_basic.py:104 test_tamil_line_no_crash` (+1 more) |

### C1.13 `delivery.py` (4 functions, 307 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `auto_decide` :36 | `words, closed, final` | nothing (edits words) | Auto rules: repeat runs, sound words, key word slow, emotion drag, ! loud, line-end drag, ? rise. Manual markup wins. | `delivery.py:110 build_score` |
| `build_score` :85 | `lines, bpm, seed, scale, auto, song_speed=None, wiggle=0.2, heavy_coda_hold=None` | (score, report) | MAIN score builder: phrases, syllables, Tamil tags + hold rules, melody arch, speed levels, volume, tricks, start times. | `delivery.py:281 main`, `fit_template.py:478 main`, `sing_voice.py:526 main`, `lyricsmith/main.py:85 main` (+6 more) |
| `dump_syllables` :246 | `score` | text | One row per syllable: text \| length \| coda_type \| weight \| romanized \| level (+HOLD). | `delivery.py:285 main`, `lyricsmith/main.py:89 main`, `tests/test_tamil.py:176 test_dump_syllables_text` |
| `add_tamil_flags` :258 | `ap` | nothing | Adds --dump-syllables and --heavy-coda-hold / --no-heavy-coda-hold to a CLI parser. | `delivery.py:277 main`, `lyricsmith/main.py:58 main` |

### C1.14 `sing_voice.py` (25 functions, 543 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_wav` :48 | `path` | (audio, sr) | Reads a WAV clip. | `sing_voice.py:237 synth_all`, `sing_voice.py:243 synth_all` |
| `resample` :61 | `x, sr0` | audio | Simple linear resample. | `sing_voice.py:58 read_wav`, `sing_voice.py:258 synth_all`, `sing_voice.py:309 edge_line` |
| `trim` :68 | `x` | audio | Cuts silence at start/end, normalizes peak. | `sing_voice.py:237 synth_all`, `sing_voice.py:243 synth_all`, `sing_voice.py:258 synth_all` |
| `est_f0` :79 | `x, lo=70, hi=350, n=1024, hop=256, default=120.0` | Hz | Median speaking pitch of a clip. | `sing_voice.py:431 render_sung`, `sing_voice.py:434 render_sung`, `tests/test_basic.py:284 test_world_shift` |
| `_stft` :98 | `x, n=1024, hop=256` | spectrum frames | Short-time Fourier transform. | `sing_voice.py:120 stretch` |
| `_istft` :107 | `S, n=1024, hop=256` | audio | Inverse STFT. | `sing_voice.py:132 stretch` |
| `stretch` :118 | `x, rate, n=1024, hop=256` | audio | Phase-vocoder time stretch. | `sing_voice.py:157 shift_stretch` |
| `hold_vowel` :135 | `seg, need` | audio | Makes a clip longer by looping its steady middle (30-70 %). | `sing_voice.py:155 shift_stretch`, `tests/test_basic.py:264 test_hold_vowel_len` |
| `shift_stretch` :151 | `seg, L, semis` | audio | Phase-vocoder: exact length + pitch shift (stretch cap 3x). | `sing_voice.py:473 render_sung`, `tests/test_basic.py:272 test_stretch_cap` |
| `world_shift_stretch` :165 | `seg, L, semis` | audio | Same with WORLD (keeps formants). | `sing_voice.py:471 render_sung`, `tests/test_basic.py:282 test_world_shift` |
| `pick_shifter` :194 | `shifter` | 'world' or 'vocoder' | auto = world if pyworld is installed. | `sing_voice.py:412 render_sung` |
| `_ps` :202 | `script, env=None` | process result | Runs a fixed PowerShell script (values in env vars). | `sing_voice.py:210 list_voices`, `sing_voice.py:231 synth_all` |
| `list_voices` :209 | `-` | nothing (prints) | Lists Windows SAPI voices (--list-voices). | `sing_voice.py:524 main` |
| `synth_all` :216 | `words, engine, voice, workdir` | dict word -> clip | Old per-word TTS with sapi / espeak / edge. | `sing_voice.py:426 render_sung` |
| `pick_voice` :263 | `engine, voice` | voice name | The one voice for the song: --voice, else EDGE_VOICE from .env, else Jenny. | `sing_voice.py:413 render_sung`, `tests/test_basic.py:172 test_pick_voice_single`, `tests/test_basic.py:176 test_pick_voice_single`, `tests/test_basic.py:181 test_pick_voice_single` |
| `_key` :273 | `text, voice` | 16-char hash | Cache key = sha1('voice|text')[:16] (same cache as sing_world). | `sing_voice.py:297 edge_line`, `tests/expr_fixture.py:56 tamil_cached`, `tests/test_basic.py:316 test_render_short_line_world`, `tests/test_tamil.py:188 test_world_borders_match_aksharas` |
| `_edge` :277 | `text, voice, mp3` | word marks | Async edge-tts call: saves the mp3 and collects WordBoundary times. | `sing_voice.py:303 edge_line` |
| `edge_line` :293 | `text, voice` | (audio, marks) | Says a whole line once (cached). | `sing_voice.py:387 edge_clips` |
| `word_spans` :312 | `marks, n, total_s` | spans or None | Word times from edge marks. | `sing_voice.py:389 edge_clips`, `tests/test_basic.py:165 test_word_spans_from_marks`, `tests/test_basic.py:166 test_word_spans_from_marks` |
| `split_by_silence` :324 | `x, n, wts=None` | spans | No word times: cut at the longest quiet gaps. | `sing_voice.py:393 edge_clips`, `tests/test_basic.py:155 test_split_by_silence_three_words` |
| `rms_norm` :356 | `x, target=TARGET_RMS` | audio | Every word clip to -20 dBFS RMS. | `sing_voice.py:430 render_sung`, `tests/test_basic.py:146 test_rms_norm_equal_loudness` |
| `line_words` :371 | `line` | [(wid, word), | Score line -> [(wid, word), ...] in singing order (a repeat fa*4 = 4 wids). | `sing_voice.py:384 edge_clips`, `tests/expr_fixture.py:55 tamil_cached`, `tests/test_tamil.py:187 test_world_borders_match_aksharas` |
| `edge_clips` :380 | `score, voice` | (clips, all audio) | Each line = one edge utterance, cut into word clips. | `sing_voice.py:418 render_sung` |
| `_fade` :400 | `n` | array | Raised-cosine fade curve. | `sing_voice.py:144 hold_vowel`, `sing_voice.py:482 render_sung`, `sing_voice.py:486 render_sung` |
| `render_sung` :405 | `score, engine, voice, shift=0.0, depth=1.0, shifter='auto'` | mono audio | Old renderer: clips -> equal loudness -> stretch + pitch to the score -> crossfades. | `fit_template.py:484 main`, `sing_voice.py:537 main`, `tests/test_basic.py:87 test_empty_score_no_crash` |

### C1.15 `fit_template.py` (15 functions, 490 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `T` :36 | `id, name, bpm, scale, pats, dyn, pref, end_drag, rep, mood, speed, profile=None` | template dict | Helper to write one built-in template. | `fit_template.py:86 main`, `fit_template.py:89 main`, `fit_template.py:92 main`, `fit_template.py:95 main` (+7 more) |
| `to_json` :121 | `tpls, moods` | dict | Builds the templates.json structure from Python lists (manual helper). | **no caller found** (AST scan + grep) |
| `load_templates` :132 | `path=TEMPLATES_JSON` | (templates, moods, source) | Reads templates.json; falls back to the built-in list with a WARN. | `fit_template.py:173 main`, `tests/test_basic.py:192 test_templates_json_same_as_builtin`, `tests/test_basic.py:199 test_templates_json_fallback`, `tests/test_basic.py:202 test_templates_json_fallback` (+1 more) |
| `parse_pat` :160 | `p` | dict | Reads a pattern like 'xxxx\|xxxXX' (slots, pause, favourite holds). | `fit_template.py:148 load_templates`, `fit_template.py:190 line_cost`, `fit_template.py:198 fit_line` |
| `tokens` :177 | `line` | list of word dicts | Words with punctuation and syllable count. | `fit_template.py:285 fit_song`, `fit_template.py:308 song_features`, `fit_template.py:345 score_template` |
| `line_cost` :189 | `M, tpl, k_in_stanza` | number | How badly a line fits the template patterns. | `fit_template.py:345 score_template` |
| `fit_line` :196 | `words, tpl, k, dyn, closed, final` | (markup, plan line, reasons) | Fits one line into a pattern: adds drags / repeats / pauses / loud-soft. | `fit_template.py:290 fit_song` |
| `fit_song` :277 | `text, tpl` | (marked, plan, report, stanzas) | fit_line for every line. | `fit_template.py:463 main` |
| `_in` :300 | `w, group` | True / False | Word in a mood list (also plural -s). | `fit_template.py:322 song_features` |
| `song_features` :304 | `text` | dict | Numbers about the lyrics: syllables per line, repeats, sound words, mood hits, energy. | `fit_template.py:371 choose`, `tests/test_basic.py:211 test_song_features_hook`, `tests/test_basic.py:214 test_song_features_hook` |
| `score_template` :340 | `t, F, stanzas` | dict | Weighted score of one template for these lyrics. | `fit_template.py:372 choose` |
| `reason` :356 | `r, F` | text | One-line reason why a template fits. | `fit_template.py:446 main`, `fit_template.py:459 main`, `tests/test_basic.py:224 test_auto_pick_and_override` |
| `choose` :368 | `text, name` | (template, ranking, features) | auto = best score, else the named template. | `fit_template.py:444 main`, `tests/test_basic.py:220 test_auto_pick_and_override`, `tests/test_basic.py:221 test_auto_pick_and_override`, `tests/test_basic.py:222 test_auto_pick_and_override` |
| `pitch_hint` :377 | `punct, last, closed` | 'up' / 'fall' / 'mid' | ? rises, last word of a closed line falls. | `fit_template.py:270 fit_line`, `fit_template.py:403 markup_to_plan` |
| `markup_to_plan` :382 | `path` | plan dict | Edited marked_X.txt -> plan JSON. | `fit_template.py:436 main` |

### C1.16 `export.py` (9 functions, 121 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `_vlq` :10 | `n` | bytes | MIDI variable-length number. | `export.py:21 _meta`, `export.py:51 write_midi` |
| `_meta` :20 | `kind, data` | bytes | MIDI meta event. | `export.py:39 midi_events`, `export.py:48 write_midi`, `export.py:53 write_midi` |
| `velocity` :24 | `vol_db` | 40..120 | vol_db -30..-3 -> MIDI velocity. | `export.py:40 midi_events` |
| `midi_events` :29 | `score, bpm, octave` | sorted events | Note-on/off + lyric events for every syllable. | `export.py:50 write_midi` |
| `write_midi` :45 | `path, score, bpm, octave=0, name='LyricSmith melody'` | path | Writes a format-0 MIDI file with tempo, track name, notes and lyrics. | `export.py:121 main`, `lyricsmith/main.py:119 main`, `tests/test_basic.py:231 test_midi_and_lrc`, `tests/test_tamil.py:161 test_old_score_still_exports` (+1 more) |
| `clean_text` :60 | `text` | text | Line text without markup. | `export.py:76 write_lrc` |
| `stamp` :66 | `s` | '[mm:ss.xx]' | LRC time stamp. | `export.py:76 write_lrc` |
| `write_lrc` :71 | `path, score, title=''` | path | Writes an .lrc lyric file, one line per sung line. | `export.py:121 main`, `lyricsmith/main.py:120 main`, `tests/test_basic.py:235 test_midi_and_lrc`, `tests/test_tamil.py:171 test_midi_romanized_lrc_tamil` |
| `read_midi_notes` :82 | `path` | (tpb, notes) | Tiny MIDI reader, used by the tests. | `tests/test_basic.py:231 test_midi_and_lrc`, `tests/test_tamil.py:161 test_old_score_still_exports` |

### C1.17 `eval_voice.py` (2 functions, 85 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_wav` :20 | `path` | (audio, sr) | Reads 8/16/24/32-bit WAV. | `eval_voice.py:35 evaluate` |
| `evaluate` :34 | `path, score_path, octave` | dict of numbers | Pitch error (cents), voiced %, peak, true peak, LUFS of a wav vs its score. | `eval_voice.py:75 main` |

### C1.18 `config.py` (1 functions, 43 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `load_env` :15 | `path=None` | list of key names | Loads .env into environment variables (never prints values). | `config.py:41 main`, `sing_voice.py:268 pick_voice` |

### C1.19 `tools/check_golden.py` (2 functions, 80 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `run` :20 | `workdir` | (score, hashes) | Runs sing_world.py with the golden args (tamil_one, Pallavi, octave 0, seed 1, --backing, --onset-fix off) in a temp folder; returns the score and SHA-256 of wav/mid/lrc/delivery.txt. | `tools/check_golden.py:60 main` |
| `diff` :36 | `a, b, path='', out=None` | list of 'path: golden -> new' | Field-by-field compare of two JSON values. | `tools/check_golden.py:46 diff`, `tools/check_golden.py:51 diff`, `tools/check_golden.py:72 main` |

### C1.20 `tools/debug_onsets.py` (3 functions, 174 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `plan_both` :25 | `line, octave` | {False: (P, midi), True: (P, midi)} with a fresh rng/expr pe | -> {False: (P, midi), True: (P, midi)} with a fresh rng/expr per run (same seed). | `tools/debug_onsets.py:68 main` |
| `scoop_start` :41 | `sc, c0, c1` | - | A scoop always starts at its note's c0 (expression.pitch_parts); None = no scoop. | `tools/debug_onsets.py:87 main`, `tools/debug_onsets.py:88 main`, `tools/debug_onsets.py:139 main` |
| `main` :46 | `-` | prints table + out/debug_onsets/*.png | Onset diagnosis CLI (--words, --lyrics, --out, --octave): per syllable consonant/core spans, OFF vowel delay after the beat + scoop, ON lead + scoop. | `tools/debug_onsets.py:174 main` |

### C1.21 `sing_world.py` (0 functions, 41 lines)

No functions of its own: a **thin re-export wrapper** (see the list at the top of this chapter).
### C1.22 `text_frontend/tamil.py` (0 functions, 4 lines)

No functions of its own: a **thin re-export wrapper** (see the list at the top of this chapter).

### C1.23 `lyricsmith/renderers/` (new 2026-12-08, 6 files, 521 lines)

All renderers have the same two methods: `render_array(score, voice, ...)` -> mono float array, and `render(score, out_wav, voice, ...)` -> writes a wav (`base.py:19 Renderer`). `get_renderer(name, **kw)` (`__init__.py:12`) picks one by name.

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `WorldRenderer.render_array` world.py:24 | score, voice, octave, formant, seed, expr, onset_fix | dry vocal | Calls `render_world` unchanged (golden stays SAME) | svc, svs, tests |
| `SvcRenderer.render_array` svc.py:162 | score, voice, tag, opts | converted vocal (or WORLD vocal) | WORLD vocal -> `dry_world.wav` + job.json -> worker -> resample to 44.1 kHz, fit length, pause gate, peak 0.9. Any failure = WARN + WORLD vocal | `lyricsmith/main.py` |
| `SvcRenderer.job` svc.py:152 | in_wav, out_wav, chunks | dict | Builds the job.json contract | render_array, tests |
| `voice_paths` svc.py:31 | name | (ref wav, info json) | `--voice-name NAME` -> `voices/NAME_ref.wav`; error lists the voices that exist | main |
| `pitch_advice` svc.py:63 | score, octave, ref MIDI, semitone | warning text or None | Gap > 5 st between voice and song -> suggests `--svc-semitone` (and `--octave` when >= 9 st) | main |
| `line_chunks` svc.py:79 | score, length | [[start, end], ...] | One chunk per lyric line, 0.25 s before and 0.35 s after | render_array |
| `pause_gate` svc.py:97 | converted, dry | gated vocal | Where WORLD is below -45 dB for >= 150 ms, SVC is silenced too (30 ms ramps) | render_array |
| `SvsRenderer.render_array` svs.py:20 | score, voice | WORLD vocal | Placeholder: warns "not built yet" | main |
| `run_worker` job.py:172 | worker, job, workdir, server | result dict | Runs the worker in .venv_svs: on the server (auto / start) or as a one-shot process (off) | SvcRenderer |
| `start_server` / `run_on_server` / `server_state` job.py:103 / 134 / 93 | - | - | Start a detached server, drop a ticket in its queue, read alive.json | run_worker |
| `svs_python` job.py:27 | - | path or None | `SVS_PYTHON` or `.venv_svs\Scripts\python.exe` | SvcRenderer.available |
| `write_wav_mono` / `read_wav_mono` / `resample` / `fit_length` job.py:35 / 45 / 70 / 83 | - | - | Small wav helpers (also used by prepare_voice) | svc, prepare_voice |

### C1.24 `workers/svc_worker.py` (runs only in .venv_svs)

Table as of v3.1 (414 lines). Since then the worker gained the clarity retry, seed, chunk cache, fp16 switch and retry budget (`convert_ranges`, `asr_retry`, `seed_all`, cache helpers); see B0 and B2. Line numbers below are from v3.1.

| Function (line) | What it does |
|---|---|
| `main` :392 | `svc_worker.py job.json` = one job; `--serve [--idle-min 30]` = background server; `--stop` = ask the server to stop |
| `run_job` :290 | Reads job.json, runs the engine, writes result.json (ok, error, seconds, device, chunks, peak VRAM, fp16, load_s, convert_s, cfg_rate, length_adjust) |
| `SeedVC.convert` :135 | One Seed-VC call; passes `cfg_rate` (inference_cfg_rate; job default 0.7, renderer preset 0.9) and `length_adjust` (default 1.0) from the job |
| `run_seedvc_lib` :197 | Default mode: imports Seed-VC `inference.py`, converts **one chunk per line**, OOM fallbacks, then `assemble` |
| `SeedVC` :94, `get_engine` :154 | Loads the Seed-VC models once per process and keeps them (fp16 on GPU) |
| `assemble` :173 | Joins the line chunks: equal-power (sin/cos) crossfade over the overlap, 10 ms edges elsewhere |
| `serve` :336 | Server loop: alive.json heartbeat every 2 s, queue tickets, exits 30 min after the last job |
| `run_seedvc` :46, `seedvc_cmd` :31 | Old "cli" mode (runs Seed-VC's own command line) |
| `run_soulx` :281 | Not wired: always returns an error ("soulx engine not wired yet") |

### C1.25 `tools/prepare_voice.py` (new, 479 lines)

| Function (line) | What it does |
|---|---|
| `main` :458 | Flags `--in` `--name` `--out-dir` (voices) `--min-s` (10) `--max-s` (30) `--target-lufs` (-20) `--demucs` |
| `load_audio` :64 | Any format -> mono 44.1 kHz (soundfile, else ffmpeg) |
| `music_check` :148 | Mean of 5 indicators (active share, < 70 Hz, > 10 kHz, beat, unvoiced) -> score; >= 0.45 = music |
| `pick_segments` :231 | Best 10-30 s windows (voiced share, steady pitch, SNR, no clipping), top 3 with < 50 % overlap |
| `loud_gain` :271 | -20 LUFS, lowered so the true peak stays <= -1 dBTP |
| `demucs_vocal` :283 | With `--demucs` and music found: vocal split with the template engine's Demucs (CPU) |
| `prepare` :294 | The whole job; writes the 4 outputs + info json |
| `report` :421 | Prints the human report (chapter A5) |

### C1.26 Function count

The 2026-12-07 scan above counted 236 definitions. The 3 new parts add 89 more (functions, classes, methods and inner helpers: renderers 38, svc_worker 25, prepare_voice 26). The new code has classes (`Renderer`, `WorldRenderer`, `SvcRenderer`, `SvsRenderer`, `RenderError`, `SeedVC`). They were listed by hand from the code for v2.1, not with the AST call-site scan.

### C1.27 Tests

Each test file has a tiny runner at the bottom: it calls every function whose name starts with `test_`, prints PASS / FAIL / SKIP and "N/M passed". No pytest. Details in chapter B8.

### C1.28 `tools/eval_svc.py` (new 2026-12-09, 361 lines, models run only in .venv_svs)

Measures SVC quality per `job.json`. The pure helpers at the top need only the standard library + numpy (so its tests run in every venv); torch, torchaudio, transformers and the Seed-VC modules are imported inside `Models`.

What it scores (`rows_for` :212): for every `--job` a **world** row (`job["in_wav"]` = the dry WORLD vocal, before the vocal chain = the baseline), an **svc** row (`job["out_wav"]` = raw Seed-VC output, before the pause gate and the chain) and, if the job has `gated_wav` (written by `sweep_svc.py gate`), an **svc_gated** row. `--extra WAV` adds a speaker-only row (used for the ceiling).

| Metric | How it is computed | Function (line) | Read it as |
|---|---|---|---|
| `spk_sim` | CAMPPlus speaker embedding (192-d, 80-bin Kaldi fbank at 16 kHz, same recipe as Seed-VC `inference.py`) of the file vs the reference voice, cosine. Only loud frames count: 10 ms frames within 45 dB of the loudest (`GATE_DB` = -45, same as the pause gate) | `Models.embed` :189, `loud_frames` :113, `cosine` :94 | 1 = same voice. **Biased toward SVC**: Seed-VC steers with the same encoder. Compare rows, do not read it as "what ears hear" |
| `WER` (English) | whisper-small transcribes each **lyric line** (chunks from `score_chunks` or `chunks` of the job; chunks < 0.3 s are skipped). Reference = the score text with markup removed (`strip_markup`). Words: NFKC, lower case, `[a-z0-9']` only (`norm_words`). Levenshtein distance / reference length | `Models.transcribe` :203, `wer` :86, `edit_distance` :68, `error_rate` :79 | 0 = every word right. Can be > 1 (inserted words) |
| `CER` (Tamil) | Same, on letters: NFC, letters + marks + digits, no spaces (`norm_chars`). Language from `--lang` or `lang_guess` (any U+0B80-0BFF letter = ta) | `cer` :90, `norm_chars` :62 | whisper-small is weak on Tamil and on singing: compare rows only |
| `pitch` | RMVPE f0 (threshold 0.03) of the svc / gated file vs the world file, frames voiced in both: median of 12*log2(svc/world) and % of frames within 0.5 st | `Models.pitch` :199, `pitch_stats` :100 | world row = `base`. median 0 st and > 90 % = melody kept |
| `err_per_line` | WER/CER per lyric line | `eval_job` :237 | Finds the line that breaks |

Files: reads `job.json` (+ the wavs it names) and the score json; writes `out/eval/eval_<tag>.json` (`tag`, `date`, `reference`, `device`, `peak_vram_mb`, `models`, `notes`, `rows`, `seconds`) and prints a table. Transcripts of a shared file (the dry WORLD vocal of every sweep job) are computed once (`M.memo`).

Flags: `--job` (repeat) with a matching `--score` (repeat, same order), `--extra WAV` (repeat), `--ref WAV` (default: `ref_wav` of the first job), `--lang auto/en/ta`, `--device auto/cuda/cpu`, `--tag` (run), `--out-dir` (out\eval), `--sweep DIR` (adds every `DIR\*\job.json`; needs one `--score`).

Models (all in `external\seed-vc\checkpoints`, whisper tokenizer files download once): CAMPPlus (Apache-2.0), RMVPE (MIT), whisper-small (Apache-2.0). **Stop the SVC server first** (VRAM). Peak VRAM of a full eval: 976 MB.

**Run from:** `Project_LyricSmith` · **venv:** `.venv_svs` · **expect:** `stop requested` (or `no server running`), then `wrote ...\out\eval\eval_full.json  (N s, peak VRAM N MB)`

```
.venv_svs\Scripts\python.exe workers\svc_worker.py --stop
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag full --job out\svc_work\ta_svc\job.json --score out\full\score_ta_svc.json --job out\svc_work\en_svc\job.json --score out\full\score_en_svc.json --extra voices\test2_candidates\2.wav
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag ceiling --ref voices\test2_ref.wav --extra voices\test2_candidates\1.wav --extra voices\test2_candidates\2.wav
```

### C1.29 `tools/sweep_svc.py` (new 2026-12-09, 230 lines)

Tries many Seed-VC settings on **one already rendered song** and ranks them by clarity, then speaker match, then time. Standard library at the top; each step imports what it needs, so each step runs in its own venv.

| Step | Venv | What it does | Function (line) |
|---|---|---|---|
| `run` | .venv_svs | Reads `out/svc_work/<song>/job.json` (its dry WORLD vocal + line chunks) and converts it once per setting with `svc_worker.run_job` (models load once). Skips settings that are already done (`done` :67 = result.json ok + svc_out.wav), so a stopped run resumes. Prints `[n/24] name: ok=... convert ... s peak VRAM ... MB | elapsed, ETA` | `cmd_run` :86, `make_job` :45, `group_chunks` :38 |
| `gate` | .venv311 | Applies the renderer's pause gate (`lyricsmith.renderers.svc.pause_gate`) to every finished `svc_out.wav` -> `svc_gated.wav`; writes `gated_wav` into that job.json | `cmd_gate` :113 |
| (eval) | .venv_svs | `eval_svc.py --sweep out\sweep\<song>` scores world + svc + svc_gated of every setting | C1.28 |
| `report` | any | Reads `out/eval/eval_<tag>.json` (default tag `sweep_<song>`), one row per setting (gated + raw numbers, convert time from result.json), ranks and writes `out/eval/sweep_<song>.md` | `cmd_report` :192, `collect` :138, `rank` :166, `table` :171 |

Grid (`grid` :34): `STEPS` (15, 25, 30) x `CFGS` (0.3, 0.5, 0.7, 0.9) x `CHUNK` (1, 2) = **24 settings**. `CHUNK` = lyric lines per Seed-VC chunk (2 = two line chunks merged into one, `group_chunks`). Names: `s<steps>_c<cfg>_k<lines>`, e.g. `s15_c0.7_k1` (= the renderer default before v3.2; since v3.2 the default is `balanced` = `s25_c0.9_k2`). `--only a,b` runs a list; names outside the grid are accepted (`pick` :72).

Folder layout:

```
out/sweep/<song>/s<steps>_c<cfg>_k<lines>/
    job.json       the worker job (+ "setting", "score_chunks", later "gated_wav")
    result.json    worker result (ok, chunks with time / RTF / VRAM, cfg_rate, length_adjust, load_s, convert_s)
    svc_out.wav    raw Seed-VC output
    svc_gated.wav  after the pause gate (gate step)
out/sweep/run_en.log   console log of the English run (a redirect of the printed output; the script writes no log)
out/eval/eval_sweep_<song>.json, out/eval/sweep_<song>.md
```

New job.json keys, read by `workers/svc_worker.py` (`SeedVC.convert` :135): `cfg_rate` -> Seed-VC `inference_cfg_rate` (default **0.7**) and `length_adjust` (default **1.0**). Missing keys = the old behaviour (test `test_worker_cfg_and_length_defaults_unchanged`). The sweep always writes `length_adjust` 1.0: any other value changes our timing. The renderer (`--renderer svc`) writes both keys too: `cfg_rate` from `--svc-quality` (default `balanced` = 0.9; `--svc-cfg X` wins) and `length_adjust` always 1.0.

Rank rule (`rank`): gated WER/CER ascending, then speaker descending, then convert time. "Close match" (`MAX_ERR`, `MIN_SPK`): WER <= 0.18 **and** speaker >= 0.65 (English only; Tamil rows say "n/a (CER)").

**Run from:** `Project_LyricSmith` · **venv:** `.venv_svs` for run and eval, `.venv311` for gate and report · **expect:** `[24/24] s30_c0.9_k2: ok=True convert ... s peak VRAM ... MB`, then `<setting>: gated` per setting, `wrote ...eval_sweep_en_svc.json`, `wrote ...sweep_en_svc.md`

```
.venv_svs\Scripts\python.exe tools\sweep_svc.py run --song en_svc
.venv311\Scripts\python.exe tools\sweep_svc.py gate --song en_svc
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag sweep_en_svc --sweep out\sweep\en_svc --score out\full\score_en_svc.json --extra voices\test2_candidates\2.wav
.venv311\Scripts\python.exe tools\sweep_svc.py report --song en_svc
```

## C2. Data formats

> In short: score.json schema 2, the markup language (debug only), templates.json, plan JSON, template.json schema v1, sections override, expression.json, MIDI + LRC.

### C2.1 score.json (schema 2)

A score is a list of lines. Each line has a list of syllables. Written by `sing_world.py`, `delivery.py`, `sing_voice.py`, `fit_template.py --sing` (all through `delivery.build_score`) and by `make_song.py` (its own `annotate`, no word ids, no schema key).

Line keys:

| Key | Type | Meaning |
|---|---|---|
| `id` | int | Line index in the parsed lyrics (0-based) |
| `role` | str | `male_solo`, `males_group`, `female_solo`, `females_group` (stored only; one voice sings all) |
| `text` | str | Raw line with markup |
| `syllables` | list | One dict per sung syllable (repeats are separate entries) |
| `schema` | int | `2` (delivery `SCHEMA`). Missing = old file (v1). Old files still export. |

Syllable keys:

| Key | Type | Meaning |
|---|---|---|
| `t` | str | Syllable text. `~` = melisma tail (make_song only) |
| `note` | int | MIDI note. Tonic 62 = D4 |
| `start_s` | float | Absolute start time in seconds |
| `dur_s` | float | Slot length in seconds |
| `vol_db` | float | Loudness, -30 to -3 dB |
| `style` | str | `normal`, `hold`, `chant`, `shout` (info only) |
| `gate` | float | Part of the slot that sounds (0.75 function words, 0.8 chant) |
| `glide_from` | int | Previous note: slide into this note (portamento) |
| `bend_start_st`, `bend_end_st` | float | Scoop / fall in semitones (make_song only) |
| `vib_cents`, `vib_delay` | int, float | Vibrato depth (35 or 45 cents) and start (fraction of the note) |
| `shape` | str | `swell` or `fade` |
| `breath` | float | Breathiness (whisper lines 0.5) |
| `detune_cents` | float | Small random pitch offset (delivery -6..+6) |
| `tricks` | list | Labels such as `drag x1`, `portamento` (info) |
| `speed` | int | Speed level 1-4 |
| `word`, `wid`, `sidx`, `nsy` | str, int | Word text, word id, syllable index, syllables in word. **Needed** by sing_world and sing_voice |
| `wiggled` | bool | True when the random wiggle moved the note |
| `length` | str | Tamil only: `kuril` or `nedil` |
| `coda` | str/null | Tamil only: consonant(s) after the vowel, e.g. `ம்` |
| `coda_type` | str/null | Tamil only: `sonorant`, `stop` or null |
| `weight` | str | Tamil only: `heavy` or `light` |
| `rom` | str | Tamil only: romanized syllable, used as MIDI lyric and as WORLD alignment hint |

Real example: last syllable of `tests/data/tamil_one.txt`, rendered on 2026-12-07:

```
{"t": "ணம்", "note": 62, "style": "hold", "word": "பயணம்", "wid": 3, "sidx": 2,
 "nsy": 3, "length": "kuril", "coda": "ம்", "coda_type": "sonorant",
 "weight": "heavy", "rom": "ṇam", "speed": 4, "vib_cents": 45, "vib_delay": 0.35,
 "shape": "fade", "detune_cents": 2.7, "dur_s": 0.938, "vol_db": -14.0,
 "tricks": ["drag x4 -> level 4", "fade_out"], "start_s": 2.624}
```

Line keys of the same file: `{"id": 0, "role": "male_solo", "text": "வாழ்க்கை ஒரு பயணம்", "schema": 2}`.

Extra keys when the score comes from the template engine (`--template`): line keys `section` (label), `section_id`, `tpl_line` (template line index); syllable keys `slot` (`long` / `short`) and `stress` (true on a stressed slot). `delivery{tag}.txt` is empty in that case (the fit report is printed instead).

### C2.2 Lyrics markup language

**Debug only.** The project rule is that the code decides the delivery, not hand markup (chapter A1). Markup is for testing one effect, or for checking what `fit_template.py` decided (`marked{tag}.txt` is written in this language). Read by `delivery.parse_line`. Times at bpm 80 (1 beat = 0.75 s). Speed levels: 1 = 0.25 beat, 2 = 0.5, 3 = 0.75, 4 = 1.25 beat.

| Write | Example | Effect |
|---|---|---|
| `word~` | `Hold me~ tonight` | Drag: last syllable goes to level 3 (slow) |
| `word~~` (or more) | `love~~` | Drag x2+: level 4 (hold), style hold, vibrato if >= 0.55 s, swell |
| `looove`, `heyyy` | `I looove you` | Same as a drag (extra letters, max 4); sung as "love" |
| `word*N` | `fa*4` | N fast copies (level 1), style chant, volume rises. N = 1..12 |
| `word^` | `no^` | +4 dB on that word |
| `word_` | `quiet_` | -4 dB. A `_` inside a word (`rock_n_roll`) is kept as text |
| `\|` | `I wait \| for you` | Phrase break, 0.4 beat rest |
| `word...` | `and then...` | Phrase break 0.9 beat; line counts as open |
| `.` or `...` alone | `wait ... go` | Long pause 0.9 beat |
| `,` `;` `:` | `rain, rain` | Phrase break 0.35 beat |
| `?` at line end | `are you there?` | Melody ends 2 scale steps higher |
| `!` on a word | `run!` | Auto rule: that word loud (+4 dB) |
| `[slow]` | `[slow] the night is long` | Every syllable one speed level longer |
| `[fast]` | `[fast] go go go` | Every syllable one speed level shorter |
| `[loud]` | `[loud] stand up` | Line base +5 dB |
| `[soft]` | `[soft] sleep now` | Line base -5 dB |
| `[whisper]` | `[whisper] goodnight` | Line base -8 dB, breath 0.5 (WORLD: airier, breath -22 dB) |
| blank line | | New stanza: +1 beat rest |
| `Male:` `Females :` `Male Part` | `Males : hey hey` | Role label (needs `:` or `Part`) |

Note: README.md still says `[slow]` = "x1.5 longer" and `[fast]` = "x0.7 shorter". The code (`delivery.speed_level`) now moves one speed level. The `SPEED` constant with 1.5 / 0.7 is unused.

Tamil: a drag on a Tamil word goes to the syllable chosen by `tamil.hold_index` (C3).

Template lyrics: blocks start with a tag line `[pallavi]`, `[charanam]`, `[hook]`, `[bridge]` (also `[chorus]` = pallavi, `[verse]` = charanam, with an optional number like `[charanam 2]`). The markup above still works inside the blocks.

### C2.3 templates.json (old delivery templates)

`{"_help", "moods": {group: "space separated words"}, "templates": [...]}`. 8 mood groups: calm, love, sad, happy, power, prayer, story, street. 10 templates: lullaby, ballad, sad_slow, pop_bounce, power_chorus, hook_chant, kuthu, rap_burst, folk_story, prayer.

Each template: `id`, `name`, `bpm`, `scale`, `patterns` (3 strings: `x` = syllable slot, `X` = favourite hold slot, `|` = pause), `dynamics` per stanza (soft / normal / loud), `extra_pref`, `end_drag`, `allow_repeat`, `mood` (words), `speed` (slow / normal / fast), `profile` {`syl` [lo, hi], `repeat`, `mood` group, `energy` 0..1}. A broken or missing file prints WARN and uses the built-in list in `fit_template.py`.

Note: these are the **old** delivery templates of `fit_template.py`. They are not the same as the template engine's `*.template.json` (C2.4).

Auto pick (`--template auto`): each template gets a score = `-1.0 x syl miss - 0.3 x pattern cost + 2.0 x mood share + 1.0 x repeat match + 1.0 x energy match` (`fit_template.WEIGHTS`). The highest score wins. The printed reason line looks like: `lullaby: 7 syl/line fits 6-9 range, 3 calm words, no repeats, low energy (0.10 vs 0.1)`.

### C2.3b plan JSON (`plan{tag}.json`, `plan_from_markup{tag}.json`)

Written by `fit_template.py` (`fit_song`) and by `fit_template.py --markup-to-plan FILE` (`markup_to_plan`). **No renderer reads it yet** (O6): it is a readable record of the delivery decisions.

```
{"song": {"template": "lullaby", "speed": "slow", "bpm": 66, "scale": "pentatonic",
          "lang": "en", "stanzas": 2, "reason": "lullaby: 7 syl/line fits ..."},
 "lines": [{"id": 1, "stanza": 1, "text": "...", "pattern": "xxxxxxxxXX", "slots": 10,
            "syllables": 8, "extras": 2, "surplus": 0, "tags": ["soft"],
            "words": [{"w": "sleep", "punct": "", "dur": 2, "repeat": 1, "vol": -4,
                       "pitch": "mid", "pause_after": 0.0}, ...]}]}
```

| Key | Meaning |
|---|---|
| `song.template`, `song.speed` | Template id and its speed (slow / normal / fast). `custom` + `normal` from `--markup-to-plan` |
| `song.bpm`, `song.scale`, `song.reason` | Tempo, scale, why this template (not in `--markup-to-plan` output) |
| `song.lang`, `song.stanzas` | Always `en` today; number of stanzas |
| `lines[].id`, `stanza`, `text` | Line number (1-based), stanza (1-based), text without markup |
| `pattern`, `slots`, `syllables`, `extras`, `surplus` | Chosen pattern, its slot count, sung syllables, spare slots, missing slots (fit_template only) |
| `tags` | Line tags such as `soft`, `loud` |
| `words[].w`, `punct` | Word and its punctuation |
| `words[].dur` | 1 + number of drags (`~`) |
| `words[].repeat` | Repeat count (`*N`) |
| `words[].vol` | dB offset: soft -4, normal 0, loud +4 (`VOL`); `^` / `_` add +-4 in markup_to_plan |
| `words[].pitch` | `up` (on `?`), `fall` (last word of a closed line), else `mid` |
| `words[].pause_after` | Beats of rest: 0.4 after `\|`, 0.35 after `, ; :`, else 0 |

### C2.4 template.json (template engine, schema v1)

Full spec: `docs/template_schema.md`. Validator: `lyricsmith/template_engine/schema.py` (`validate`). Made by `analyze`, read by `fit`.

A template is the **abstract skeleton** of a reference song: tempo, meter, bar grid, sections, syllable rhythm, stress, energy and the **shape** of the pitch contour. It never holds note values, absolute pitch, lyrics or audio. `validate()` rejects any key named `note notes midi pitch_hz f0 lyrics text words audio`, anywhere in the file.

Units: **bar** = bar index (inside a section, from 0). **cell** = one grid step; `grid.subdiv` cells per beat (2 = 8ths, 3 = triplets, 4 = 16ths); `cells_per_bar = beats_per_bar x subdiv`. **pos** = cell inside a bar. **len** = length in cells.

| Top-level key | Meaning |
|---|---|
| `schema`, `version` | `"lyricsmith.template"`, `1` |
| `source` | `name`, `sha1_16` (hash of the WAV), `duration_s`, `comment` |
| `tempo_bpm` | median beat spacing -> bpm (30..300) |
| `beats_per_bar` | 4 or 3 |
| `time_signature` | `"4/4"`, `"12/8"` (4 beats on a triplet grid, subdiv 3), `"6/8"` (3 beats), `"3/4"` accepted. **12/8 must have beats_per_bar 4 + subdiv 3** |
| `grid` | `subdiv`, `cells_per_bar` |
| `bars_total` | bars in the song |
| `sections` | list in time order (below) |
| `groups` | optional: ONE canonical slot pattern per repeat group (below) |
| `analysis` | tools, `downbeat_phase`, `meter_scores`, `subdiv_error`, `repeat_threshold`, `voiced_bars` (`v` / `.` per bar), `sections_from` (`auto` or `override: FILE`), `similarity` (n x n), `similarity_len_ok`, `energy_scale_db`, `warnings` |

| Section key | Meaning |
|---|---|
| `id`, `label` | 0.. in time order; `intro pallavi charanam bridge interlude outro` |
| `group` | repeat group (same number = same music) |
| `start_bar`, `bars`, `start_s`, `dur_s` | position + length |
| `energy` (0..1), `rms_db` | mean mix dB over the section's voiced bars, scaled 5th..95th percentile; sung sections >= 0.1 |
| `uses_group` | sung sections: the group whose canonical pattern fit sings |
| `vocal`, `vocal_frac` | sung section?; share of bars with voice |
| `syl_per_bar`, `density` | syllable onsets per bar / per second |
| `rhythm` | per bar `{bar, voiced, slots: [{pos, len, type: short/long/rest, stress}]}` |
| `lines` | sung phrases: `{start, end, slots, contour, range_st, rhyme}` |
| `rhyme_slots` | `{bar, pos}` where a line ends before a rest |

Slot `type`: `long` = the note lasts >= 1 beat (**L**), `short` = less (**S**), `rest` (only in `rhythm`) = >= 1 beat of silence. `stress` = strong onset (top 35 % in the section, or a fairly strong onset on beat 1). Line `contour` = pitch SHAPE: `up down flat hold arch dip`; `range_st` = range in semitones (p90 - p10, 0.5 steps, 0..12).

Group (canonical pattern): `{group, sections, bars, rhythm, lines}`. Built by `analyze.canonical_pattern()` - see chapter C7.

Real example (top of `templates/fa_fa_fa.template.json`, tracked in git):

```
"schema": "lyricsmith.template", "version": 1,
"source": {"name": "fa_fa_fa", "sha1_16": "30df7add98f58a49", "duration_s": 176.24,
           "comment": "abstract skeleton only: no notes, no lyrics, no audio"},
"tempo_bpm": 129.2, "beats_per_bar": 4, "time_signature": "12/8",
"grid": {"subdiv": 3, "cells_per_bar": 12}, "bars_total": 95,
"sections": [{"id": 0, "label": "intro", "group": 0, "start_bar": 0, "bars": 5,
              "start_s": 0.0, "dur_s": 8.52, "energy": 0.0, "rms_db": -19.7,
              "vocal": false, "vocal_frac": 0.8, ...
```

Version rule: adding an optional key = still v1. Renaming / removing a key or changing a meaning = v2.

### C2.5 Sections override json (`analyze --sections-override FILE`)

Your section map by ear replaces the automatic section guesser. Example file: `docs/sections_override.example.json` (the same content is in `my_sections.json`).

```
{"comment": "...",
 "sections": [
   {"start": "0:00",   "label": "intro"},
   {"start": "0:08.5", "label": "pallavi",  "group": 1},
   {"start": "0:23.6", "label": "charanam", "group": 2},
   {"start": "0:52.0", "label": "pallavi",  "group": 1},
   {"start": "1:09.0", "label": "charanam", "group": 3},
   {"start_bar": 45,   "label": "charanam", "group": 3},
   ...
   {"start": "2:46.8", "label": "outro"}]}
```

- `start_bar` (int), or `start` = seconds or `"m:ss.s"` (snapped to the nearest bar start).
- `label` must be one of `intro pallavi charanam bridge interlude outro`.
- `group` is optional: same number = same music; missing = automatic grouping. Override groups always win.
- If the first start is not bar 0, an intro is added. Everything else (rhythm, lines, contour, energy) is still measured.

### C2.6 expression.json (defaults)

File: `expression.json` next to `expression.py` (flag `--expr-config PATH`). Missing file or keys = built-in defaults (`expression.DEFAULTS`, same values; test `test_repo_config_matches_defaults`). Every number is clamped to `expression.LIMITS` and each `*_min <= *_max`; fixes are printed as `WARN expression: ...`. Set `"on": false` to switch one rule off.

| Block | Key = default | Allowed range (LIMITS) |
|---|---|---|
| `scoop` | on true, cents_min 30, cents_max 80, ms_min 60, ms_max 120 | cents 0-80, ms 20-120 |
| `drift` | on true, min_note_ms 300, cents_min 5, cents_max 15 | min_note_ms 300-2000, cents 0-15 |
| `jitter` | on true, cents_min 2, cents_max 5, lowpass_hz 25 | cents 0-5, lowpass 5-60 Hz |
| `vibrato` | on true, min_note_ms 400, start_frac 0.4, rate_min 5.0, rate_max 6.0, depth_cents 30, ramp_frac 0.35 | min_note_ms 400-3000, start_frac 0.4-0.9, rate 5-6 Hz, depth 0-30, ramp 0.05-0.6 |
| `glide` | on true, ms_min 40, ms_max 80 | 40-80 ms |
| `release` | on true, fall_cents_min 20, fall_cents_max 40, fall_ms 150, fade_ms 100, fade_db -12 | fall 0-40 c, fall_ms 50-300, fade_ms 20-100, fade_db -30..0 |
| `breath` | on true, min_gap_s 0.12, max_len_s 0.25, level_db -28, sample null | gap 0.05-2.0 s, len 0.05-0.4 s, level -40..-15 dB |
| `dynamics` | on true, start_db -3, peak_db 2, end_db -1.5 | each -3..3 dB |
| `humanize` | on true, ms_min 10, ms_max 25 | 0-25 ms |
| `gamaka` | step_st 2, width_frac 0.3 (used only with `--gamaka`) | step 0.5-3 st, width 0.1-0.6 |
| top level | phrase_gap_s 0.1 | - |

`breath.sample` = path to a .wav breath (relative to expression.json); `null` = filtered noise (`vocal_renderer.breath_noise`).

### C2.7 MIDI lyric format (`export.write_midi`)

Format 0, one track, 480 ticks per beat, tempo from `--bpm`, track name "LyricSmith melody". For each syllable: a lyric meta event (type 0x05; skipped for `~`), note-on at `start_s`, note-off at `start_s + dur_s x gate`. Lyric text = `rom` for Tamil (romanized, e.g. `ṇam`), else `t`. Note = score note + 12 x octave, clamped 0-127. Velocity = 40 + 80 x (vol_db + 30) / 27, so -30 dB -> 40 and -3 dB -> 120.

### C2.8 LRC format (`export.write_lrc`)

```
[ti:tamil_one.txt]
[re:LyricSmith]
[00:00.00]வாழ்க்கை ஒரு பயணம்
```

One `[mm:ss.xx]` line per sung line, at its first syllable. Markup removed (`export.clean_text`). Tamil stays in Tamil script.

### C2.9 Other outputs

- `delivery{tag}.txt`: per line `LINE n`, `INPUT :`, `OUTPUT:` (markup after rules) and `- reason` lines.
- `delivery{tag}.json` (delivery.py only): per line and per word decisions.
- `plan{tag}.json`, `marked{tag}.txt`, `fit{tag}.txt` (fit_template). No renderer reads the plan JSON (PROJECT_SCAN O6).
- Template engine: `templates/NAME.template.json` + `NAME.report.txt` (analyze), `<out>.fit.txt` (fit CLI; with `sing_world --template` the fit report is printed).
- Golden check: nothing in the project (runs in a temp folder).
- `tools/debug_onsets.py`: `out/debug_onsets/WORD.png` + a printed table.

## C3. Tamil front-end

> In short: Tamil front-end v0 (lyricsmith/tamil_prosody.py): aksharas, kuril/nedil, coda type, weight, hold rules. 14 open grammar cases in TODO_TAMIL.md.

![Tamil front-end](img/tamil.png)

File: `lyricsmith/tamil_prosody.py` (stdlib only; moved from `text_frontend/tamil.py` on refactor day 1, the old path is a shim). Version 0, made on 2026-12-06 in 7 commits.

### C3.1 Splitting rules (`split_aksharas`)

- Text is normalized first: Unicode NFC, ZWJ/ZWNJ removed, one space (`normalize`).
- Letters are read as units (`_units`): **V** = a vowel-bearing unit (an independent vowel like அ, or a consonant with a vowel sign like மா, or a consonant with the inherent "a" like த), **C** = a mei (consonant with pulli, like ம்) or ஃ, **X** = anything else.
- Each V starts a new syllable.
- A C after a vowel joins the syllable before it as its **coda** (அம்மா -> அம் | மா).
- C units before the first vowel of a word join forward as onset (ஸ்ரீ stays one syllable).
- Other characters (digits, Latin) are glued to the current syllable (TODO_TAMIL #9).

### C3.2 Tags (`tag`)

| Tag | Values | Rule |
|---|---|---|
| `length` | kuril / nedil | kuril = அ இ உ எ ஒ (and the inherent a). nedil = ஆ ஈ ஊ ஏ ஐ ஓ ஔ |
| `coda` | text or None | The mei(s) after the vowel |
| `coda_type` | sonorant / stop / None | sonorant = ம ன ண ங ஞ ந ல ள ழ ர ய வ. stop = க ச ட த ப ற. A multi-mei coda is "stop" if any stop is in it. Grantha (ஷ ஸ ஜ ஹ) and ஃ = None |
| `weight` | heavy / light | heavy = nedil or any coda. light = open kuril |
| `romanized` | text | ISO-15919-style, letter by letter (no sandhi, க is always k) |

### C3.3 Hold rules (`holdable`, `hold_index`)

- **heavy_coda_hold** (config `tamil_prosody.HEAVY_CODA_HOLD = True`; CLI `--heavy-coda-hold` / `--no-heavy-coda-hold` in delivery.py and sing_world.py).
- A syllable is **holdable** if it is nedil, or (only when heavy_coda_hold is on) a kuril with a sonorant coda.
- A word's drag goes to: the last syllable if holdable; else, if the last syllable is a stop-coda kuril, the nearest earlier nedil; else (open kuril) the nearest earlier holdable syllable; none -> no hold, kept short. Same word only.
- Non-holdable Tamil syllables stay at speed level 2 or less and never get hold style, vibrato or swell.
- In sing_world, a held Tamil syllable's coda uses at most the last 15 % of the note (`TAMIL_HOLD_CODA = 0.15`). English is unchanged.
- The report explains moves, e.g. "Tamil: ணம் is kuril, no holdable syllable -> kept short".
- Template engine: `fit.wants_long` uses `holdable`, so a nedil (or kuril + sonorant coda when heavy_coda_hold is on) asks for a long slot (chapter C7).
- Expression `--gamaka`: only held nedil notes get the gamaka (chapter C5).

### C3.4 Examples (real output of the Tamil front-end, run 2026-12-07)

| Word | Split | Tags per syllable (length, coda_type, weight) | Romanized | Hold on / off |
|---|---|---|---|---|
| அம்மா | அம் \| மா | அம்: kuril, sonorant, heavy. மா: nedil, -, heavy | ammā | மா / மா |
| தமிழ் | த \| மிழ் | த: kuril, -, light. மிழ்: kuril, sonorant, heavy | tamiḻ | மிழ் / none |
| பாட்டு | பாட் \| டு | பாட்: nedil, stop, heavy. டு: kuril, -, light | pāṭṭu | பாட் / பாட் |
| கண் | கண் | கண்: kuril, sonorant, heavy | kaṇ | கண் / none |
| உள்ளம் | உள் \| ளம் | உள்: kuril, sonorant, heavy. ளம்: kuril, sonorant, heavy | uḷḷam | ளம் / none |

"Hold on / off" = which syllable `hold_index` picks with heavy_coda_hold on / off. In பாட்டு the final டு is an open kuril, so the hold moves back to the nedil பாட்.

### C3.5 Tamil end-to-end check (2026-12-07)

`tests/data/tamil_one.txt` (வாழ்க்கை ஒரு பயணம்) with `ta-IN-PallaviNeural --octave 0`: 7 notes, clip 6.06 s. Range warning printed: "sung range 285-403 Hz is outside 75-400 Hz; try --octave -1" (issue O4). With `--no-heavy-coda-hold` the report says ணம் "no holdable syllable -> kept short".

### C3.6 Writing Tamil lyrics files on Windows

Write and save Tamil lyrics files in **PyCharm** (UTF-8). Do not paste Tamil text into PowerShell 5 (for example with `echo` or `Set-Content`): PowerShell 5 breaks Tamil paste, and `Set-Content` uses the ANSI code page by default. Scripts read files as UTF-8 (BOM-safe). For ad-hoc `python -c` that prints Tamil, set `$env:PYTHONIOENCODING = "utf-8"` first.

## C4. Voice and audio

> In short: edge-tts line + WordBoundary times -> WORLD analysis -> vowel-core stretch -> new pitch -> vocal chain -> -14 LUFS / -1 dBTP master.

![Render, chain and master](img/audio.png)

All functions below are in `lyricsmith/vocal_renderer.py` and `lyricsmith/audio_mixer.py` (moved from `sing_world.py`; the old names still work through `sing_world.py`).

### C4.1 edge-tts word timing

`vocal_renderer.tts_line` sends one whole line (score words joined, markup removed) to edge-tts with `boundary="WordBoundary"`. The stream gives audio chunks and one event per word with offset and duration (100 ns units, divided by 1e7 = seconds). Audio is saved as `cache/<key>.mp3`, marks as `cache/<key>.json`, key = sha1("voice|text")[:16]. If edge-tts fails, Windows SAPI is used (no word times, warning). Default voice: `en-US-GuyNeural`.

Word borders: if the mark count equals the score word count, edge times are used (`align_words`); else words are spread by letter count (warning). Each word may run 30 ms into the next gap. Touching borders move to the quietest frame within +-30 ms (`snap_spans`).

### C4.2 WORLD resynthesis

- Analysis (`analyse`): `harvest` (f0 60-400 Hz, 5 ms frames) -> `stonemask` -> `cheaptrick` (spectral envelope sp) -> `d4c` (aperiodicity ap). Cached as `cache/<key>_world.npz`.
- **Kept** from speech: the spectral envelope (the vowel and consonant sounds = the words) and the aperiodicity (noise parts), and the real speed of consonants.
- **Replaced**: f0 (the speaking melody is thrown away), vowel length (time map), loudness, voicing inside vowel cores.
- Synthesis (`synth_line`): `pw.synthesize(f0, sp, ap, 44100, 5.0)`, one call per line, so a line is legato.

### C4.3 Vowel-core stretch

- Features per frame (`features`): low-band energy, vowel strength (300-3500 Hz minus a low-band penalty), spectral flux, flatness.
- Syllable split (`split_syllables`): find vowel peaks (`find_nuclei`), cut between them so consonants go to the syllable that spells them (`cut_between`); fallback cut in the lowest valley.
- Vowel core (`vowel_core`): grow from the peak while within 7 dB (`CORE_DROP_DB`), flux < 6, flatness < 0.5, min 15 ms.
- Time map (`map_syllable`): output frames = dur_s x gate x 200. Consonants keep speed x1.0 (may shrink to x0.3, never more than x1.3 = `CONS_CAP`). The core fills the rest. Long holds: 85 % of the time walks through the first 70 % of the core, the end plays the closing sound late. Small envelope drift keeps long vowels alive.
- With `--onset-fix on` (default) the onset consonant is **not** time-mapped at all: it is copied frame by frame (chapter C6). `map_syllable` then maps only the vowel part.

### C4.4 Pitch, vibrato, glide

- `note_midi`: note + 12 x octave + detune; scoop and fall bends.
- `transition`: pitch moves in the last 60 ms before the next vowel core (on the consonant), at least 40 ms. With `glide_from` (a jump of 3+ semitones): 80 ms slide, may go into the first third of the next vowel. Cosine shape (`bridge`).
- `add_vibrato`: only on cores with `vib_cents`; starts at `vib_delay` x duration, 0.2 s fade-in, depth grows 60 % -> 100 %, rate 5.5 Hz +- 0.3 random per note, 20 ms fade-out.
- Global drift: random, smoothed, about 1.5 cents.
- Extra: edge air (more breath at note edges), shimmer (+-0.35 dB at 3-6 Hz on notes >= 0.3 s), breath noise before lines after a gap >= 0.3 s (level -28 dB below the voice peak, whisper -22 dB).
- With `--expression on` (default) the old `add_vibrato` and the old +-1.5 cent global drift are **not** used: `pitch_curve_expr` + `expression.pitch_parts` replace them (chapter C5). Score `vib_cents` and `glide_from` at word starts are then ignored.

### C4.5 Vocal chain (`vocal_chain`), in order

| Step | Setting |
|---|---|
| High-pass | 80 Hz, 2nd-order Butterworth |
| Peaking EQ | +2 dB at 3 kHz, Q 1 |
| De-esser | 6-8 kHz band, threshold -30 dB, max cut 6 dB, attack 1 ms, release 40 ms |
| Compressor | threshold -18 dB, ratio 3:1, attack 5 ms, release 80 ms (1 ms blocks) |
| Normalize | peak 0.9 |
| Plate reverb | Freeverb style: pre-delay 20 ms, high-pass 200 Hz into reverb, 8 combs (feedback 0.84, damp 0.3), 4 all-passes, right channel +23 samples, about 1.2 s decay, 15 % wet |

### C4.6 Backing (only with `--backing`)

`audio_mixer.backing_audio`: one chord per bar (4 beats) chosen by `pick_chords` (triad that covers the most sung time, pop progression bonus, last bar = home chord). Pad (3 notes), bass on beats 1 and 3, drums: ballad = kick 1, snare 3, hat each beat; pop = kicks 1+3, snares 2+4, 8th hats; none = no drums.
With `--template` on a non-4/4 template (e.g. 12/8), main warns: "--backing plays straight 4/4 bars".

### C4.7 Mix and master (`master`)

1. Backing gain so backing loudness = voice loudness - 3 dB.
2. Gain to **-14.0 LUFS** (BS.1770-4: K-weighting, 400 ms blocks, 75 % overlap, -70 LUFS absolute gate, -10 LU relative gate).
3. `limit`: lookahead 5 ms limiter on the **true peak** (4x oversampled), ceiling **-1.0 dBTP**, up to 4 passes + final trim.
4. Loudness checked again and topped up (up to 3 passes, within 0.1 LU).
5. Output: 24-bit stereo 44.1 kHz WAV (`write_wav24`), MP3 320 kbit/s via ffmpeg (`write_mp3`), MIDI and LRC.

## C5. Expression rules

> In short: Expression phase A (expression.py + expression.json): scoop, drift, jitter, late vibrato, glides, release, breaths, dynamics, humanize, gamaka. On by default; off = old output byte for byte.

File: `expression.py` (303 lines) + `expression.json`. Used by `vocal_renderer.pitch_curve_expr`, `plan_line` / `plan_line_fix` and `render_world`. Committed in `c5428e8` (2026-12-07, "expression phase A").

- **Switch:** `--expression on` (default) / `off`. Off = none of this runs and the old random draws stay the same, so the WAV is **byte-identical** to the old output (checked: tamil_listen5 sha 5B00F8E0... before and after, PROJECT_SCAN section 10).
- **Settings:** `--expr-config PATH` (default `expression.json`); values in section C2.6.
- **Random numbers:** own stream `np.random.default_rng([seed, 0xE5])`, so the same `--seed` gives the same WAV.
- **Phrase:** a run of notes in a line. A new phrase starts after a time gap >= 0.1 s (`phrase_gap_s`; that is where `|` or `...` put a pause).
- **Where it lives:** scoop, release and gamaka go into the note before the bridges; drift, jitter and vibrato are added on top. With the onset fix on, all of them start at the **vowel onset** (not at the consonant).

| # | Rule | What it does | Values (default, allowed) | Flag / key |
|---|---|---|---|---|
| 1 | Scoop | Word-start notes start below the note and rise to it with a cosine. Not on a repeated note, not inside a word (the glide does that). | -30..-80 cents, over 60-120 ms (cents 0-80, ms 20-120) | `scoop` |
| 2 | Drift | Notes longer than 300 ms get a smoothed random walk, 0 at the note edges. | peak 5-15 cents (0-15) | `drift` |
| 3 | Jitter | Whole line: noise low-passed at 25 Hz. | peak 2-5 cents (0-5) | `jitter` |
| 4 | Late vibrato | Notes > 400 ms: starts at 40 % of the note, rate 5-6 Hz, depth 0 -> 30 cents over 35 % of the note, 20 ms tail fade. Replaces `add_vibrato`. | depth 0-30 c, rate 5-6 Hz, start 0.4-0.9 | `vibrato` |
| 5 | Glide | Inside a word: 40-80 ms cosine slide, ends up to half a glide inside the next vowel core. New word: pitch moves only on the consonant gap (max 60 ms), never in the core. Consonants and rests hold the previous note. | 40-80 ms | `glide` |
| 6 | Release | Phrase-end note falls over the last 150 ms of its core; the last 100 ms fade to -12 dB. | fall 20-40 c (0-40), fall 150 ms (50-300), fade 100 ms (20-100), -12 dB (-30..0) | `release` |
| 7 | Breath | Before each phrase inside a line after a gap >= 0.12 s: length gap - 40 ms (max 250 ms), -28 dB below the voice peak, ends 20 ms before the phrase. `breath.sample` wav if set, else noise. Line breaths (`add_breaths`) as before. | gap >= 0.12 s, max 0.25 s (0.05-0.4), -28 dB (-40..-15) | `breath` |
| 8 | Dynamics | Per phrase: -3 dB at the start -> +2 dB in the middle -> -1.5 dB at the end (sin^2 halves). | each -3..+3 dB | `dynamics` |
| 9 | Humanize | Each note start moves +-10..25 ms (random sign). Joined notes: the border moves; shift <= 30 % of the notes; line end kept; no overlap. Render only: score, MIDI and LRC keep the score times. | 10-25 ms (0-25) | `humanize` |
| 10 | Gamaka v0 | Held nedil notes (`style` hold + `length` nedil): one +2 semitone raised-cosine up-and-back, centred, 30 % of the core. | step 2 st (0.5-3), width 0.3 (0.1-0.6) | `--gamaka` flag + `gamaka` block |

`--gamaka` without `--expression on` prints "WARN --gamaka ignored: needs --expression on".

Measured A/B (PROJECT_SCAN section 10, out\ab_expr, tamil_listen5, PallaviNeural, `--octave -1`, bpm 80, seed 1): with expression on: scoops 13, drifts 33, vibratos 16, glides 18, releases 5, breaths 4, phrases 5, shifted notes 33; -14.0 LUFS, -1.0 dBTP; the same command twice gives the same sha. `--gamaka`: 2 held nedil notes got it. Judged by ear only (no metric yet).

## C6. Onset fix

> In short: Onset fix (default on): the onset consonant is copied 1:1 and led before the beat, only the vowel stretches, 10 ms crossfades at cuts.

![Onset fix](img/onset.png)

Code: `lyricsmith/vocal_renderer.py` (`onset_consonant` :374, `map_syllable_fix` :394, `consonant_leads` :403, `smooth_cuts` :423, `cons_glide` :443, `plan_line_fix` :648). Commit `89bf2ae` (2026-12-07). WORLD path only; the mix chain is untouched.

### C6.1 Why word starts sounded bad before

Diagnosis with `tools/debug_onsets.py` on `tests/data/tamil_listen5.txt` (5 words, 11 syllables, 80 bpm), from PROJECT_SCAN changelog:

- The onset consonant was played **on** the beat, so the vowel started **63 ms late** on average (up to **120 ms** on மா, மி). Real singers start the consonant before the beat (old issue O7).
- The scoop and the pitch move landed 30-60 ms after the beat, **inside the consonant**.
- The consonant time scale was 1.00 at 80 bpm (not squashed there).
- `edge_air` added +0.10 aperiodicity on consonants (more noise at the word start).

### C6.2 What the fix does (`--onset-fix on`, default)

| Step (function) | Rule | Number |
|---|---|---|
| Consonant protect (`onset_consonant`) | Find the onset consonant: frames from the syllable start that are unvoiced/noisy, or voiced murmur (m n l r y v zh) more than 7 dB below the vowel peak. A syllable whose romanized text starts with a vowel has none. | min 30 ms (`CONS_MIN` 6 frames), max 120 ms (`CONS_MAX` 24 frames), `MURMUR_DB` 7 |
| 1:1 copy (`map_syllable_fix`) | Consonant frames are copied unchanged: no time scale, no interpolation, own aperiodicity and voicing. Only the vowel part goes through `map_syllable`. | - |
| Pre-beat lead (`consonant_leads`) | The consonant is placed **before** the note start, so the vowel starts on the beat. The lead uses the rest before the note first, then at most half of the previous note (which gets shorter). A line never starts before 0 s. | lead <= consonant length, **<= 120 ms** |
| Voiced-consonant glide into the note (`cons_glide`) | On a voiced onset consonant the f0 is a cosine path from the previous note into the new one, arriving at the vowel onset (owner choice "glide into note"). | - |
| Vowel-start scoop (`plan_line_fix`) | Expression "cores" start at the vowel onset, so the scoop, vibrato, drift and bridges anchor there, not at the consonant. | - |
| Crossfades (`smooth_cuts`) | 10 ms crossfade of log-spectrum and aperiodicity at every cut where the source frame jumps. | `XF` = 2 frames each side (2 x 5 ms) |
| Edge air (`edge_air`) | Extra breathiness only from the vowel onset, not on the consonant. | - |

`--onset-fix off` (or `render_world(..., onset_fix=False)`) keeps the old path, byte-identical. The golden check runs with `--onset-fix off` and still prints SAME.

### C6.3 Result

A/B `out\ab_onset\on.wav` / `off.wav` (PROJECT_SCAN): voiced 99 % both, -14 LUFS; eval_voice pitch error median 7.6 cents (on) vs 6.3 cents (off). The number is a little worse because `eval_voice` measures from the beat and the scoop now starts there. Judge by ear. Tests: `tests/test_onset.py`, 11/11 pass (chapter B8).

Debug a word: `.venv311\Scripts\python.exe tools\debug_onsets.py --words மா,மி` -> table + `out\debug_onsets\WORD.png`.

## C7. Template engine

> In short: Template engine v0: analyze keeps only a song's abstract skeleton (never notes or lyrics); fit puts new lyrics into it and writes a new seeded melody.

![Template engine](img/template.png)

Package: `lyricsmith/template_engine/` (`analyze.py`, `fit.py`, `schema.py`). Commits `68152b7`, `84eb6c7`, `762e672` (2026-12-07). Schema: `docs/template_schema.md` and section C2.4.

### C7.1 Copyright rule: skeleton only

- A template keeps only the **skeleton**: tempo, meter, bar grid, sections, syllable slots (short / long / rest + stress), contour **shapes**, ranges in semitones, energy.
- It **never** stores note values, absolute pitch, lyrics or audio. `schema.validate()` refuses keys named `note notes midi pitch_hz f0 lyrics text words audio` anywhere in the file, and `fit` refuses an invalid template.
- Contours are relative to the phrase median (`analyze.contour`); `fit` writes a **new** melody from shape + range + scale + seed. There are no notes to copy (test `test_fit_has_no_reference_notes_path`).
- Reference songs live in `refs/` (**private**, git-ignored); Demucs stems live in `cache/stems/` (git-ignored). Never commit them.
- `templates/fa_fa_fa.template.json` is tracked in git (abstract, no notes / lyrics); its `.report.txt` is git-ignored.

**Copyright note for the whole project (also for PLAN v4):**

- Learn **statistics** from songs (how often a syllable is held, where pauses fall, slot lengths). Never copy a melody, and never store a song's notes or lyrics as a pattern.
- Use **legal audio only**: your own recordings, songs you own or have the right to analyse, or datasets whose licence allows it. Check and write down every dataset licence before use.
- **No voice cloning without permission.** A singer's voice is only used as a target voice with that person's written OK.
- No scraping of copyrighted lyrics or audio. Reference audio, stems and pattern files made from them stay private (git-ignored).

### C7.2 analyze: reference WAV -> template.json

Run in `.venv311` with `requirements-template.txt` installed (torch CPU, demucs, librosa, torchcrepe).

| Step | What happens | Function |
|---|---|---|
| 1. Vocal split | Demucs `htdemucs` on CPU -> vocals + accompaniment; stems cached in `cache/stems/<sha16>/` (first run about 3-5 min per 3-min song). `--no-demucs` = analyse the mix. | `split_vocals` |
| 2. Beat grid | librosa beat tracking (`--bpm-hint`), then 4 vs 3 beats per bar and the downbeat phase from low-band onset accents + chord change per beat. | `beats_and_bars` |
| 3. Grid | 2 / 3 / 4 cells per beat by quantize error vs chance (`--subdiv auto`). 4 beats on a triplet grid = **12/8**. | `pick_subdiv`, `cell_grid` |
| 4. Pitch | torchcrepe tiny (viterbi), fallback pyin (`--pitch`). | `pitch_track` |
| 5. Voice gate | A frame is sung when crepe confidence > 0.6 AND the stem is within 30 dB of its loud level. A bar is voiced when its sung share >= 0.5 x the median share AND its level >= loud bar level - 12 dB; 3-bar median. Unvoiced bars in sung sections become full-bar rests (removes Demucs bleed). | `bar_voicing` |
| 6. Sections | Chroma + MFCC per bar -> self-similarity -> novelty peaks + vocal on/off; split above 16 bars. Or `--sections-override FILE`. | `bar_features`, `ssm`, `novelty`, `segment`, `load_override` |
| 7. Repeat groups | Pair score = mean bar similarity at the best shift -2..+2 bars, best of both directions (symmetric); length ratio outside 0.6-1.67 = 0. Average-linkage merge while the mean >= threshold (`--repeat-threshold`, default max(0.85, 85th percentile)). The full matrix is printed. | `seg_similarity`, `sim_matrix`, `group_segments` |
| 8. Labels | Instrumental: intro / interlude / outro. Sung: pallavi = most repeated group; singletons <= 8 bars = bridge; others charanam. **Guesses** - check by ear. | `label_segments` |
| 9. Syllable slots | Vocal onsets quantized to cells; a note lasts until the next onset or until the gate closes; `long` = >= 1 beat; rests >= 1 beat; stress = top 35 % onset strength (or strong on beat 1). | `vocal_events`, `notes_on_grid`, `bar_rests` |
| 10. Lines | Cut at rests or after about 2 bars / 16 slots. | `split_lines` |
| 11. Contour shapes | Per line: `up down flat hold arch dip` + range in semitones (relative). | `contour` |
| 12. Canonical pattern | ONE slot pattern per repeat group (C7.3). | `canonical_pattern` |
| 13. Energy | Mean mix dB over voiced bars, scaled 5th..95th percentile; sung sections >= 0.1. | `analyze` |
| 14. Write | Validate, write template.json + report (tempo, meter, section table, similarity matrix, group patterns, notes). | `validate`, `make_report` |

Measured (PROJECT_SCAN): `refs\fa_fa_fa.wav` (176 s): tempo 129.2, 4 beats per bar, triplet grid -> **12/8**, 95 bars, 6.16 syllables per bar; with the voice gate 12 sections (bars 0, 39, 89-94 rest, new 6-bar outro). Analyze takes about 60 s with cached stems.

### C7.3 Canonical pattern per repeat group

Repeats of a group (e.g. every pallavi) should sing the **same** rhythm. `canonical_pattern()` aligns the repeats bar by bar (bar k of every repeat). Per bar:

- slot count = the **median** count of the repeats;
- positions = the most voted cells (votes on neighbour cells only break ties, then the earlier cell);
- len = median, cut at the next slot; stress = **majority**;
- line breaks = strict majority of the repeats; lines > 16 slots are cut at the best-voted break, lines < 3 slots join the line before;
- contour = the most common shape over the repeats, range = median.

Stored as `template.groups[]`; each sung section points to it with `uses_group`. `fit` sings the group lines, so every repeat is identical (fa_fa_fa with the override: pallavi x4 identical slots + notes). The report has a "GROUP PATTERNS" block and "uses group N canonical".

### C7.4 fit: template + lyrics -> score.json

| Rule | Detail |
|---|---|
| Blocks -> sections | `[pallavi] [charanam] [hook] [bridge]` blocks map to sections by label; a repeat group reuses its block; lyric line k -> template line k (looped when there are more lyric lines, with a warning). A missing label -> sung on charanam / pallavi sections (warning). |
| Syllables | From `delivery.build_score` per block (markup, auto rules, Tamil tags). |
| DP (syllables -> slots) | `align`: a syllables on b slots (one side is 1), max 4. A long syllable on a short slot costs 1.0, or **3.0** when the slot is shorter than **0.25 s** (`MIN_LONG_S`). |
| Nedil -> long slot | `wants_long` = Tamil `holdable` (nedil, or kuril + sonorant coda when heavy_coda_hold is on). |
| Merge | A long syllable on a slot < 0.25 s takes the next slot too; the kuril that loses its slot moves into the rest after the line (up to **2 cells**, `MAX_REST_SLOTS`, 0.6 cost each) or shares a slot when there is no rest. Otherwise the template rhythm is kept. |
| Warnings | "line N: 14 syllables, slot fits 10-12" (outside +-20 %, `TOL`); "N long syllable(s) still on short slots (...): no room to merge"; "section looped xN"; "not sung (no matching template section left)". A repeated block warns once. |
| Melody | NEW, from contour + range + scale + seed (`line_degrees`, `snap`); same group + line = same tune; long syllables and line ends on chord tones, last note home; then `squeeze_notes`. |
| Tempo | `round(tempo_bpm)` or `--bpm`. Volume from section energy + stress. |
| Layout | `--layout compact` (default): sung sections until every lyric block is used, instrumental = 1 bar rest. `full`: the whole template timeline. |

Measured (PROJECT_SCAN): fit + render of `tests\data\tamil_template.txt` (2 sections, expression on): 23 syllables, render 2.7 s, eval_voice pitch error median 4.2 cents, voiced 100 % (voice-only render).

### C7.5 Commands

**Run from:** `Project_LyricSmith` · **venv:** `.venv311` · **expect:** analyze and fit end with `wrote` + the output paths; sing_world ends with `render time ... s | sample peak ...` and `wrote ...`

```
.venv311\Scripts\python.exe -m lyricsmith.template_engine.analyze refs\fa_fa_fa.wav -o templates\fa_fa_fa.template.json --sections-override my_sections.json
.venv311\Scripts\python.exe -m lyricsmith.template_engine.fit --template templates\fa_fa_fa.template.json --lyrics songs\ta_amma.txt -o score_amma.json
.venv311\Scripts\python.exe sing_world.py --lyrics songs\ta_amma.txt --template templates\fa_fa_fa.template.json --voice ta-IN-PallaviNeural --octave 0 --tag _amma
```

`-m` needs the project folder as the current folder (or on PYTHONPATH).

## Glossary

> In short: every term used in this guide, one line each. The first block is the core list; the rest are Tamil, audio, SVC and template words.

| Word | Simple meaning |
|---|---|
| WORLD | A vocoder: splits a voice into pitch, spectral envelope (colour) and noise, and rebuilds it. LyricSmith uses it (`pyworld`) to put TTS speech onto notes and stretch vowels. |
| SVC | Singing voice conversion: turns a sung vocal into another voice, keeping melody and timing. Here Seed-VC (`--renderer svc`). |
| SVS | Singing voice synthesis: a model that sings straight from notes + lyrics (e.g. DiffSinger). `--renderer svs` is a placeholder. |
| Seed-VC | The open zero-shot voice conversion model we use (code GPL-3.0; weights licence not stated: test only). Its singing model follows our pitch (f0-conditioned). Runs in `.venv_svs`. |
| edge-tts | A free client for Microsoft's online neural text-to-speech voices (`en-US-GuyNeural`, `ta-IN-PallaviNeural` ...). Gives word timings. Unofficial; needs internet the first time. |
| WER | Word error rate: (wrong + missing + extra words) / words in the lyric line. 0 = perfect. English clarity. |
| CER | Character error rate: the same per letter (Tamil, no spaces). Capped at 1.0 per line in our means. |
| spk_sim | Speaker similarity: cosine of two CAMPPlus voice embeddings, 1.0 = same voice. Biased toward SVC (same encoder). |
| RTF | Real-time factor: seconds of work per second of audio. RTF 10 = a 4 s line takes 40 s. |
| VRAM | Memory on the graphics card (GTX 1650: 4 GB). SVC uses about 2.4 GB. |
| semitone (st) | One piano key step. 12 semitones = one octave. |
| octave | Double (up) or half (down) the frequency: the same note, higher or lower. `--octave -1` = one octave down. |
| cfg | Classifier-free guidance rate (`--svc-cfg`, 0..1): how strongly Seed-VC follows its conditioning (reference voice + content). Default 0.9. |
| steps | Diffusion steps (`--svc-steps`): how many refining passes Seed-VC makes. More = slower, often cleaner. Default 25. |
| chunk | A piece of the vocal converted in one go: 1 or 2 lyric lines (`--svc-chunk-lines`). Short chunks fit in 4 GB VRAM. |
| seed | The start value of the random numbers. Same seed = same result (`--svc-seed 1234`). |
| golden test | `tools/check_golden.py`: renders a saved reference song again and must print SAME (byte-identical), proving a code change did not change the old output. |
| clarity_loss | SVC error minus WORLD error on the same line with the same whisper model. Positive = SVC made the words worse. |
| fp16 / fp32 | Half / full precision numbers on the GPU. On the GTX 1650 fp32 was faster in our benchmark. |
| Tanglish | Tamil written in English letters ("nee en uyire"). |

| Word | Simple meaning |
|---|---|
| hold / drag | Singing one syllable for a long time. |
| melisma | Many notes on one syllable. |
| pause / rest | A short silence in the song. |
| phrase | A group of words sung in one breath. |
| scoop | Sliding up into a note from just below. |
| semitone | The smallest step between two piano keys. |
| tempo / bpm | How fast the song goes: beats per minute. |
| template / skeleton | The shape of a song (tempo, sections, rhythm), without its notes or words. |
| voice colour (timbre) | What makes two voices on the same note sound different. |
| voice conversion (SVC) | A model that re-creates a song in another person's voice colour. |
| fine-tune / train | Teaching a model one voice from more audio, so it copies it better. |
| singing model (SVS) | A model that sings straight from notes and lyrics. Planned. |
| voice match | How much our song sounds like the singer (0-1). |
| clear words | How many words a computer hears right (0-1). |
| melody kept | How much of the tune is still on the right note (0-1). |
| graphics card (GPU) | The part of the PC that runs AI models fast. Ours: GTX 1650, 4 GB. |
| clipping | Distortion when a recording is too loud. |
| licence | The rules for how you may use something. |
| akshara | One Tamil written syllable unit, e.g. அம், மா. LyricSmith sings one note per akshara. |
| uyir | A Tamil vowel letter (அ, ஆ ...). |
| mei | A Tamil consonant with pulli (ம், க்): no vowel. |
| uyirmei | A consonant + vowel letter, e.g. மா = ம் + ஆ. |
| kuril | Short Tamil vowel: அ இ உ எ ஒ. |
| nedil | Long Tamil vowel: ஆ ஈ ஊ ஏ ஐ ஓ ஔ. |
| coda | Consonant(s) after the vowel in a syllable (the ம் in அம்). |
| sonorant / stop | Coda that can ring (ம ன ண ...) / coda that closes the sound (க ட ப ...). |
| F0 | Fundamental frequency = the pitch of the voice in Hz. |
| cents | 1/100 of a semitone. Below about 5 cents is hard to hear. |
| LUFS | Loudness unit (BS.1770). Streaming services aim near -14 LUFS. |
| dBTP | Decibels true peak: the real peak between samples. -1 dBTP is a safe ceiling. |
| vibrato | A regular small pitch wobble on a long note (here 5.5 Hz, 35-45 cents). |
| glide | A smooth slide from one note to the next (portamento, `glide_from`). |
| MIDI | A file of notes (number, start, length, loudness), here with lyrics. |
| LRC | A lyric file with time stamps `[mm:ss.xx]` for karaoke-style display. |
| TTS | Text to speech. Here edge-tts (Microsoft online voices) or Windows SAPI. |
| RVC | Retrieval-based Voice Conversion: another SVC tool. Not used. |
| reference voice | A 10-30 s recording of the target voice. SVC makes the vocal sound like it. Made by `prepare_voice.py` (`voices/NAME_ref.wav`). |
| zero-shot | The model copies a voice from one short example, without training on it. Fast to try, but the match is not exact. |
| fine-tune | Train a model a bit more on one voice (10-30 min of audio) so it matches better. Planned. |
| timbre / spectral envelope | The colour of a voice (what makes two people on the same note sound different). WORLD keeps the TTS's timbre. |
| OOM | Out of memory: the model does not fit in VRAM. The worker then tries fewer steps, shorter chunks, then CPU. |
| CUDA | NVIDIA's GPU toolkit. torch "+cu121" = built for CUDA 12.1. |
| venv | A separate Python folder with its own packages. LyricSmith uses three (A12). |
| pause gate | Silences the SVC vocal where the WORLD vocal has a planned pause (>= 150 ms). |
| equal-power crossfade | A crossfade with sin/cos curves, so the loudness does not dip in the middle. Used to join SVC line chunks. |
| template | The abstract skeleton of a reference song (template.json): tempo, bars, sections, slots, contour shapes, energy. No notes, no lyrics. |
| slot | One place for a syllable in the template rhythm: position + length in cells, short / long, stress. |
| canonical pattern | The ONE slot pattern of a repeat group (median slot count, most voted positions, majority stress), so every repeat sings the same rhythm. |
| repeat group | Sections that sound alike (same music), e.g. every pallavi. Found by bar similarity or set by `--sections-override`. |
| contour | The shape of a phrase's pitch: up, down, flat, hold, arch, dip (+ range in semitones). Not the notes. |
| 12/8 | A meter with 4 beats per bar, each beat split in 3 (triplet feel): 12 cells per bar. |
| onset | The consonant(s) before the vowel in a syllable (the m in "ma"). The onset fix plays it before the beat. |
| crossfade | A short overlap where one sound fades out while the next fades in; here 10 ms at every WORLD cut. |
| Demucs | Meta's music source separation model (`htdemucs`): splits a song into vocals and accompaniment. Code MIT; weights licence not verified. |
| CREPE | A neural pitch tracker; `torchcrepe` is its PyTorch version (MIT, weights bundled). Used by analyze. |
| DiffSinger / ACE-Step | Open singing-voice models (sing from notes + lyrics). PLAN v4 phase 7; not in the repo; licence to be checked. |
| UltraStar / KAR | Karaoke file formats with notes + syllable timing (UltraStar `.txt`, `.kar` = MIDI with lyrics). PLAN v4 phase 1 reads them. |
| pYIN | A classic pitch tracker (librosa). `analyze --pitch pyin`. |
| forced alignment | Finding exactly when each known lyric syllable is sung in a recording. PLAN v4 phase 4; not in the code. |
| gamaka | A Carnatic pitch ornament; here v0: one up-and-back step on a held nedil note (`--gamaka`). |
| whisper-small | OpenAI's speech-to-text model (Apache-2.0), used by eval_svc to transcribe each line. Weak on Tamil and singing. |
| CAMPPlus | A speaker-embedding network (Apache-2.0). Seed-VC uses it to steer the voice; eval_svc uses it for `spk_sim`. |
| RMVPE | A robust pitch tracker (MIT) used by Seed-VC and by eval_svc for "pitch kept". |
| length adjust | Seed-VC time-stretch factor. Always 1.0 here, so our timing is kept. Job key `length_adjust`. |
| sweep | Running the same job with every setting of a grid and ranking the results (`tools/sweep_svc.py`). |
| ceiling (speaker) | `spk_sim` of another piece of the real singer vs the reference (0.939 for test2 candidate 2): the most an SVC output can be expected to reach. |
