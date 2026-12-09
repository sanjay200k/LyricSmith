# LyricSmith - Guide

# PART A - LyricSmith in plain words

For the owner, friends and possible partners. No code needed. Short sentences, one idea per paragraph. Every number is explained. File names and commands appear only in Quick start, A9, A11, A12 and A14.

Guide version 3.1, 2026-12-09. Everything here comes from the real code and from real measurements made on this PC. Things that are not built yet are marked **planned**. Things we could not check are marked **unknown**.

Three words are used for the three measurements everywhere in Part A: **voice match**, **clear words** and **melody kept** (A5). Part B calls them `spk_sim`, `WER`/`CER` and `pitch`.

## Quick start

> In short: LyricSmith turns your lyrics into a sung song. Five commands, about five minutes, and the song appears as a sound file in the folder out\full.

**What it is, in 3 lines.** You write lyrics in a text file. LyricSmith plans how to sing them and writes a tune. A computer voice sings it, and voice conversion makes it sound like a real singer.

![From words to a song](img/story.png)

**The 5 commands** (PowerShell, in the `Project_LyricSmith` folder; meaning of each line in A9; copy them from `docs\LyricSmith_Guide.md`):

```
.venv311\Scripts\python.exe tools\check_golden.py
.venv311\Scripts\python.exe tools\prepare_voice.py --in input_voice_data\my_singing.wav --name me
New-Item -ItemType Directory -Force out\full; cd out\full
..\..\.venv311\Scripts\python.exe ..\..\sing_world.py --lyrics ..\..\songs\my_song.txt --voice en-US-GuyNeural --octave -1 --renderer svc --voice-name me --svc-server start --tag _my
start sing_world_my.wav
```

**Where the song appears:** `out\full\sing_world_my.wav` (and `.mp3`, plus `.lrc` lyrics with times and `.mid` notes). `my_singing.wav` and `my_song.txt` are your own files (A9 steps 2 and 3).

## A1. One-page summary

> In short: LyricSmith turns written lyrics into a sung song, on a normal Windows PC. It works today; the voice is good but not yet perfect.

**What it does.** You give it the words of a song. It gives you back a sound file where a voice sings those words to a new tune.

**Who it is for.** People who write lyrics but cannot sing or record. For now: the owner and a few friends who test it.

**Languages.** English and Tamil. Tamil words are split the way Tamil is really spoken, so long sounds get long notes.

**What works today:**

- Lyrics in, sung song out, with one command.
- The program decides which words are slow, fast or held, where to breathe and where to pause.
- It writes a new tune. It can also borrow only the shape (the skeleton) of a song you like, never its notes or words.
- Small human touches: sliding into notes, vibrato on long notes, breaths.
- A new step called voice conversion makes the voice sound like a real singer instead of a talking computer.
- Tools that measure the result with numbers, so we do not judge only by ear.

**What does not work yet:**

- The singer's voice is close but not 100 % the same as the real singer.
- After voice conversion, some words are less clear than before.
- Which word gets dragged is still chosen by fixed rules. Learning it from real songs is **planned**.
- No real singing model yet (one that sings straight from notes). **Planned.**
- Only for private tests: the test singer's voice may not be shared.

## A2. The idea as a story

> In short: four steps. Read the words, plan how to sing them, let a computer voice say them, then turn that voice into a singing voice. (The picture is in Quick start.)

**Step 1: read the words.** The program reads your lyrics line by line. It cuts every word into syllables ("soft-ly"). For Tamil it uses Tamil syllables.

**Step 2: plan how to sing.** For every syllable it decides: how long, how loud, which note, and whether to hold it. It also decides where to pause and breathe. This plan is like sheet music.

**Step 3: a computer voice says the words.** A free Microsoft voice reads each line out loud, like a newsreader. The program then bends that speech: it moves the pitch onto the notes and makes the vowels longer.

**Step 4: make it sound like a singer.** Voice conversion listens to the bent speech and re-creates it in the voice of a real singer from a short sample. The tune and timing stay the same.

**Step 5: polish.** The program makes the loudness even, adds a little room sound, and saves the song. It also saves the lyrics with times (for karaoke) and the notes.

## A3. How a singer sings, and LyricSmith

> In short: a singer does not say every syllable the same. Some are quick, some are stretched, some are louder. LyricSmith makes the same kinds of choices for each syllable.

Here is one real line from a test song, "Rain falls softly on the street", exactly as the program planned it.

| Syllable | rain | falls | soft | ly | on | the | street |
|---|---|---|---|---|---|---|---|
| Length | held | normal | slow | slow | fast | fast | held |
| Time | 0.56 s | 0.38 s | 0.56 s | 0.56 s | 0.19 s | 0.19 s | 0.56 s |
| Loudness | strong | strong | strong | a bit softer | soft | soft | strong |
| Vibrato | yes | - | - | - | - | - | yes |

**Slow, fast, hold.** Small words like "on the" go by quickly. Important words are slower. The first and last word of the line are held. Every syllable gets one of four lengths: fast, normal, slow or hold.

**Pauses.** After a line ends there is a short rest. Between verses the rest is longer. Before a new line the program can add a soft breath.

**Loud and soft.** Small words are about 6 dB softer, the way a singer does not press on "the". The end of a phrase can fade out.

**Vibrato.** A long held note gets a gentle wobble in pitch. It starts late in the note, like a trained singer.

**Other small touches.** The voice slides up into some notes ("scoop"). The pitch drifts a tiny bit, because no human sings a perfectly flat note. The start of each word is moved a little before the beat, so the vowel lands on the beat.

**Who decides?** Today fixed rules decide, for example "hold the last word of a line". Later the program should learn these choices from many real songs (**planned**).

## A4. Why the first voice was robotic

> In short: the first voice was a talking voice bent into a tune. It kept its talking colour. Voice conversion gives it a singer's colour.

![Before and after voice conversion](img/before_after.png)

**What makes a voice sound like a person.** Two people can sing the same note and still sound different. That difference is the "colour" of the voice.

**The problem.** The first version started from a talking computer voice. It changed the pitch and the length, but not the colour. So the result was a talking voice that happens to follow a tune. Your ear hears that as robotic.

**Effects did not help.** Echo, vibrato and slides change how the voice moves. They do not change its colour. So we stopped adding effects.

**The fix: voice conversion.** A trained model (Seed-VC) listens to our bent voice and to a short sample of a real singer (10-30 seconds). It then re-creates our song in the singer's voice colour. It keeps our tune and our timing.

**The price.** It needs a graphics card and it is slow: about 3 minutes for a 4-line song on this PC. If anything goes wrong, the program uses the old voice, so you always get a song.

## A5. What we measured

> In short: three numbers, each from 0 to 1. Voice match: does it sound like the singer? Clear words: can a computer understand the words? Melody kept: is the tune still right? We tried 24 settings and kept the best.

**Voice match.** A computer "voice fingerprint" compares our song with the singer's sample. 1 means the same voice.

**Clear words.** A speech-to-text program writes down what it hears; we count the mistakes. 1 means every word was heard right.

**Melody kept.** We measure the pitch before and after voice conversion. It is the share of moments still on the right note (within a quarter tone).

**The sweep.** Voice conversion has knobs. We tried 24 combinations of three knobs on the English test song (4 lines, 23 words): how many refining passes (15, 25 or 30), how strongly it follows the singer (four levels), and one or two lines at a time. That took 80 minutes on this PC.

![First setting vs best setting vs the real singer](img/scores.png)

**English test song, what each number means:**

- **0.40 voice match** (talking voice, before conversion) = clearly a different person.
- **0.72 voice match** (first setting) = sounds clearly like the singer, but not the same person.
- **0.76 voice match** (best setting) = a little closer to the singer.
- **0.94 voice match** (two recordings of the real singer compared with each other) = what "the same person" scores. We are at about 80 % of that.
- **0.87 clear words** (first setting) = 3 of the 23 words were heard wrong. The talking voice also scores 0.87.
- **0.91 clear words** (best setting) = 2 of the 23 words wrong. That is only one word better: with 23 words, one word is 0.04.
- **0.96 melody kept** (both settings) = 96 of every 100 moments are on the right note.
- **14 of 24 settings** passed our "close match" rule: clear words at least 0.82 and voice match at least 0.65.

**The same setting can score differently.** The first setting scored 0.70 clear words in an earlier run and 0.87 in the sweep. The model has some chance in it. So small differences (one word) are not proof.

**Tamil test song** (4 lines; only the best 3 settings plus the first one were tried):

- **0.53 voice match** (first setting) and **0.59-0.64** (the two best) = like the singer, but less than in English. The talking voice scores 0.36.
- **Clear words 0.31** (first setting) and **0.41-0.43** (the two best) = most letters heard wrong. Even the talking voice scores only 0.37, because the speech-to-text program is weak on Tamil and on singing. Compare these numbers only with each other.
- **Melody kept 0.98-0.99** = the tune is kept almost perfectly.
- One Tamil result was thrown out: the speech-to-text program got stuck and repeated itself on one line.

**Which setting becomes the default?** Not chosen yet (**pending**). Two settings are best in both languages; the owner listens to them and decides.

## A6. What is good, what is still weak

> In short: the tune, timing and Tamil handling are good, and the voice is much better. Word clarity after voice conversion and the exact voice match are still weak.

**Good:**

- The tune and timing are exact. Melody kept is 0.93-0.99 in every setting.
- Pauses stay clean: where the plan has a pause, the song is silent.
- Tamil long and short sounds are handled by real Tamil rules.
- By ear, the Tamil song with voice conversion sounds good: a big step up from the robotic voice.
- If voice conversion fails, you still get a song.

**Still weak, and why:**

- **The voice is not 100 % the singer.** The model has never trained on this singer. It copies the voice from one short sample ("zero-shot"). Training on 10-30 minutes of one voice should help (**planned**).
- **Words can get less clear.** The model sometimes blurs a word start: "Footsteps" was heard as "But steps" in every converted version. In one earlier run 7 of 23 words were wrong; in the sweep the best settings got 2-3 wrong.
- **The numbers wobble.** The same setting gave 0.70 and 0.87 clear words in two runs. With only 23 words, one word moves the score by 0.04. A longer test song would give steadier numbers.
- **The test sample has distortion.** About 2 % of the sample is clipped (too loud). The model copies that roughness.
- **Tamil clarity is hard to measure.** The word checker is weak on Tamil, so a native listener must judge.
- **Which word is dragged** is still decided by fixed rules, and they sometimes pick the wrong word.

## A7. Roadmap

> In short: the basic song maker, voice conversion and the settings sweep are done. Now the owner picks a default setting. Next comes your own voice. Later the program learns from real songs.

![Roadmap](img/roadmap.png)

**Done.** Lyrics to song, Tamil syllables, human touches, song skeletons, voice conversion, measuring tools, and the 24-setting sweep with a Tamil check of the best three.

**Now.** The owner listens to the best three settings and picks the default (**pending**). Find out why some word starts get blurred. A Tamil speaker should judge the Tamil words.

**Next.** Record your own voice as the singer. Train the voice conversion model on one voice. Ask real listeners to rate songs. (All **planned**.)

**Later.** Learn slow, fast and hold from patterns in real songs. Better Tamil and Tanglish. A real singing model that sings straight from notes. One command that a friend can use alone. (All **planned**.)

## A8. Rules we follow

> In short: we never copy songs, we never clone a voice without permission, and test material stays private.

**Copyright.** We never copy a song's notes or lyrics. From a song you like we keep only its skeleton: tempo, sections, rhythm slots and the up/down shape of phrases. The tune is always new.

**Your own lyrics.** The lyrics you feed in should be your own, or ones you may use.

**Voice permission.** Voice conversion copies a person's voice colour. For anything shared, use your own voice, or a singer who agreed in writing. No cloning of other singers.

**Test-only parts.** The current test voice ("test2") comes from a song file whose licence is unknown. Songs made with it are for private listening only. They are never published.

**Licences in plain words.** Most tools we use are free for any use. The voice conversion code is "GPL": free, but if we ever share our code that uses it, we must share it under the same terms. The voice conversion singing model does not say what data it learned from, so it stays test-only until checked. Whether LyricSmith songs may be sold is **not decided yet**.

**Keys and files.** Passwords and keys stay in a private settings file. Sound files, voices and models are never uploaded to the code history.

## A9. How to make a song in 5 steps

> In short: five copy-paste commands in PowerShell, from the project folder. Copy them from the .md file, not from the PDF, so long lines do not break.

These commands are real (checked against the code on 2026-12-09). Open PowerShell in the `Project_LyricSmith` folder.

**1. Check the program works.** Prints SAME if everything is fine.

```
.venv311\Scripts\python.exe tools\check_golden.py
```

**2. Make a reference voice from a recording** (10-30 s of clean singing; your own voice: name it `me`). Put the file in `input_voice_data\` first.

```
.venv311\Scripts\python.exe tools\prepare_voice.py --in input_voice_data\my_singing.wav --name me
```

**3. Write your lyrics** in a text file, for example `songs\my_song.txt`. One line per sung line, a blank line between verses. Use PyCharm for Tamil (PowerShell breaks Tamil text).

**4. Sing it with the singer's voice** (writes into `out\full`; the first run takes a few minutes).

```
New-Item -ItemType Directory -Force out\full; cd out\full
..\..\.venv311\Scripts\python.exe ..\..\sing_world.py --lyrics ..\..\songs\my_song.txt --voice en-US-GuyNeural --octave -1 --renderer svc --voice-name me --svc-server start --tag _my
```

For Tamil use `--voice ta-IN-PallaviNeural --octave 0`. Without a graphics card, leave out everything from `--renderer` to `start`: you get the older voice.

**5. Listen, then stop the background helper** (it frees the graphics card).

```
start sing_world_my.wav
cd ..\..
.venv_svs\Scripts\python.exe workers\svc_worker.py --stop
```

## A10. Glossary in plain words

> In short: the singer words and computer words used in this guide, one line each.

| Word | Meaning |
|---|---|
| syllable | One beat of a word: "soft-ly" has two. |
| akshara | A Tamil syllable as it is written, e.g. அம், மா. |
| hold / drag | Singing one syllable for a long time. |
| melisma | Many notes on one syllable. |
| pause / rest | A short silence in the song. |
| phrase | A group of words sung in one breath. |
| vibrato | A gentle, regular wobble in pitch on a long note. |
| scoop | Sliding up into a note from just below. |
| gamaka | A Carnatic ornament: a small pitch movement on a long Tamil vowel. |
| semitone | The smallest step between two piano keys. |
| tempo / bpm | How fast the song goes: beats per minute. |
| template / skeleton | The shape of a song (tempo, sections, rhythm), without its notes or words. |
| TTS | Text to speech: a computer voice that reads text aloud. |
| WORLD | The tool that bends the talking voice: changes pitch and length. |
| voice colour (timbre) | What makes two voices on the same note sound different. |
| voice conversion (SVC) | A model that re-creates a song in another person's voice colour. |
| Seed-VC | The voice conversion model we use. |
| reference voice | A 10-30 s sample of the singer, used by voice conversion. |
| zero-shot | Copying a voice from one short sample, without training on it. |
| fine-tune / train | Teaching a model one voice from more audio, so it copies it better. |
| singing model (SVS) | A model that sings straight from notes and lyrics. Planned. |
| voice match | How much our song sounds like the singer (0-1). |
| clear words | How many words a computer hears right (0-1). |
| melody kept | How much of the tune is still on the right note (0-1). |
| sweep | Trying many settings one after another and comparing the numbers. |
| graphics card (GPU) | The part of the PC that runs AI models fast. Ours: GTX 1650, 4 GB. |
| clipping | Distortion when a recording is too loud. |
| licence | The rules for how you may use something. |

## A11. Worked example: one real song

> In short: a real run from 2026-12-08/09. Four lines of English lyrics went in; a sung song came out. Here is every step with its real output.

**1. The lyrics** (file `mine.txt`, first verse, 4 lines, 23 words):

```
Rain falls softly on the street,
Footsteps dance to a gentle beat.

Lights glow warm in the evening air,
Love is waiting everywhere.
```

**2. The command** (run in `out\full`, with the test voice "test2"):

```
..\..\.venv311\Scripts\python.exe ..\..\sing_world.py --lyrics ..\..\mine.txt --voice en-US-GuyNeural --octave -1 --renderer svc --voice-name test2 --svc-server auto --tag _en_svc
```

**3. The plan for line 2** (from `out\full\score_en_svc.json` and the reasons in `out\full\delivery_en_svc.txt`):

| Syllable | foot | steps | dance | to | a | gen | tle | beat |
|---|---|---|---|---|---|---|---|---|
| Length | slow | slow | normal | fast | fast | normal | normal | hold (longest) |
| Time | 0.56 s | 0.56 s | 0.38 s | 0.19 s | 0.19 s | 0.38 s | 0.38 s | 0.94 s |
| Note (sung 1 octave lower) | F4 | F4 | G4 | F4 | G4 | G4 | F4 | E4 |
| Why | key word | key word | - | small word | small word | - | - | end of line, held twice as long |

The program wrote its reasons: "Footsteps: key word -> slow" and "beat: end of line -> drag x2". The whole song lasts 19.1 seconds.

**4. What the computer heard** (speech-to-text on line 2):

| Version | Heard as | Clear words (whole song) | Voice match |
|---|---|---|---|
| Talking voice (before conversion) | "Footsteps danced to a gentle beat" | 0.87 | 0.40 |
| Converted, first setting | "But steps dance to a gentle beat" | 0.87 | 0.72 |
| Converted, best setting | "But steps dance to a gentle beat" | 0.91 | 0.76 |

Line 2 is the hardest line in every version. Lines 3 and 4 were heard perfectly after conversion.

**5. The files** (in `out\full`): `sing_world_en_svc.wav` and `.mp3` (the song), `.lrc` (lyrics with times), `.mid` (notes), `score_en_svc.json` (the plan), `delivery_en_svc.txt` (the reasons). Test voice only: these files are never shared (A8).

## A12. Common problems and fixes

> In short: real problems from using LyricSmith on Windows, each with its fix.

| Problem you see | Why | Fix |
|---|---|---|
| "No such file" or "can't open file ... sing_world.py" | PowerShell is in the wrong folder | The prompt must end with `Project_LyricSmith>`. Go there with the `cd` command in the box below this table. In `out\full` use the `..\..\` paths of A9 |
| "can't open file" for your lyrics or voice | The file is not where the command looks | Put lyrics in `songs\` and voice files in `input_voice_data\`, and type the name exactly (with `.txt` / `.wav`) |
| `start out\full\*.wav` does nothing or fails | `start` needs one exact file name, no `*` | `start out\full\sing_world_my.wav` |
| "py is not recognized" / wrong packages | `py` is the Windows launcher; it does not use the project's packages | Inside the project always use `.venv311\Scripts\python.exe` (or `.venv_svs\Scripts\python.exe` where A9 says so). Use `py` only to make a new venv |
| Strange errors after pasting | Output lines (like `wrote ...` or `SAME`) were pasted back as commands | Paste only the command lines, one at a time |
| Tamil letters turn into `?` or boxes | PowerShell 5 breaks Tamil text when you type or paste it | Write Tamil lyrics in PyCharm (or Notepad), save as UTF-8, then pass the file name |
| "CUDA out of memory" warning, or very slow | Other programs use the graphics card memory | Close browsers, Discord and games, then run again |
| A long run stopped halfway | Windows went to sleep | Settings -> Power: never sleep while plugged in, during long runs |
| The old song still plays | The new run failed, so the old file is still there | Read the last lines of the output for an error; use a new `--tag` (e.g. `_my2`) so old and new never mix |
| A warning "--renderer svc: ...; using the WORLD vocal" | Voice conversion was not available or failed | You still get the older voice. Check that `.venv_svs` exists and that the voice name is right |

The `cd` command for the first row (one line; the folder path has spaces, so keep the quotes):

```
cd "F:\AI automation\LyricSmith\LyricSmith\MainFIle\LyricSmith\Project_LyricSmith"
```

## A13. FAQ

> In short: short answers to the questions people ask most.

**Why is it slow?** Voice conversion runs a big AI model 15-30 times per line on a small graphics card (GTX 1650). A 4-line song takes about 2.5 minutes with the first setting and about 5 minutes with the best setting, plus 1-2 minutes to load the model the first time.

**Why does it not sound 100 % like the singer?** The model learns the voice from one 10-30 second sample, without training ("zero-shot"). We reach about 80 % of the real singer's own score. Training on more of one voice is **planned**.

**Can I publish songs?** Not yet. Songs made with the test voice are private tests. For sharing you need your own voice (or a singer's written OK), and the licence of the singing model must be checked first. Selling songs is **not decided yet**.

**What do I need?** A Windows PC, Python 3.11, internet for the first run of each line, and free disk space for the models and tools (the voice models are 2.4 GB and the graphics-card Python setup about 3 GB; the exact total is **unknown**). For voice conversion: an NVIDIA graphics card with 4 GB or more. Without one you still get the older (robotic) voice.

**Why are the English numbers better than the Tamil ones?** The speech-to-text program we measure with is much better at English than at Tamil, and even the plain talking voice scores low in Tamil. So Tamil numbers are only for comparing versions with each other; a Tamil listener must judge the words.

**Does it copy songs?** No. It never stores another song's notes or words (A8).

## A14. Where is everything

> In short: the folders you will use, in plain words.

| Folder | What is in it |
|---|---|
| `Project_LyricSmith` | The main folder. Run every command from here (or from `out\full`, as in A9) |
| `songs` | Your lyrics files |
| `input_voice_data` | Raw voice recordings you drop in. Private, never shared |
| `voices` | Clean 10-30 s voice samples made from those recordings (`me_ref.wav` ...) |
| `out\full` | Finished songs: `.wav`, `.mp3`, `.lrc`, `.mid`, plus the plan and the reasons |
| `out\sweep` | The 24 settings of the sweep, one folder each |
| `out\eval` | The measurement results and the sweep report |
| `docs` | This guide (`.md` and `.pdf`) and its pictures |
| `.venv311`, `.venv_svs` | The two Python setups that run everything (do not edit) |

# PART B - Technical reference

For developers. Precise file and function names. Chapters keep the numbers 1-20 of guide v2.x, so old references ("chapter 11.6") still work. Every chapter starts with an "In short:" box. Commands: copy them from `docs\LyricSmith_Guide.md` (one line each), not from the PDF.

Source of Part B: the code and files in the working tree on 2026-12-09 (git HEAD `29dad8c`, branch `main`; the SVC, eval and sweep work is committed there; only the guide v3.1 changes are uncommitted), plus commands run on 2026-12-09 (all 10 test files in all three venvs and the golden check at HEAD `29dad8c`, the sweep, its evaluation and the Tamil check). If something could not be checked, it says **unknown**. Items only from the owner's plan (PLAN v4, milestones M1-M9) are marked **plan only** or **planned**. What changed in this version: chapter 20.

## 0. Architecture map

> In short: one package (`lyricsmith/`) plus old entry scripts, three venvs, and one file contract (job.json -> result.json) between the main side and the GPU worker. Chapter numbers in the right column.

**Data flow (best renderer, `sing_world.py` = `python -m lyricsmith.main`):**

```
lyrics.txt -> lyrics_parser -> tamil_prosody -> delivery.build_score | template_engine.fit -> score.json
  -> vocal_renderer.render_world (edge-tts line + WORLD, onset fix, expression)  = dry WORLD vocal
  -> [--renderer svc] renderers/svc.py -> job.json -> workers/svc_worker.py (.venv_svs, Seed-VC) -> result.json + svc_out.wav
     -> pause_gate -> back to 44.1 kHz
  -> audio_mixer.vocal_chain -> (backing) -> master -14 LUFS / -1 dBTP -> wav, mp3 + export .mid .lrc
measure: tools/eval_svc.py (.venv_svs) -> out/eval/eval_<tag>.json;  tune: tools/sweep_svc.py run|gate|report
```

| Block | Modules / files | Venv | Chapter |
|---|---|---|---|
| Text front-end | `lyricsmith/lyrics_parser.py`, `tamil_prosody.py`, `song_structure.py` | .venv311 or .venv | 4.1-4.3, 6 |
| Delivery + melody | `delivery.py` (`auto_decide`, `build_score`), `lyricsmith/melody_generator.py`, `fit_template.py` | .venv311 or .venv | 2, 4.4, 4.13, 4.15, 5 |
| Template engine | `lyricsmith/template_engine/` analyze, fit, schema | .venv311 (analyze needs torch CPU) | 10 |
| WORLD singer | `lyricsmith/vocal_renderer.py`, `expression.py` | .venv311 only (pyworld) | 7, 8, 9 |
| Renderer interface | `lyricsmith/renderers/` world, svc, svs, job | .venv311 | 4.23, 11.3 |
| SVC worker | `workers/svc_worker.py` + `external/seed-vc` | .venv_svs only (torch CUDA) | 4.24, 11 |
| Mix + export | `lyricsmith/audio_mixer.py`, `export.py` | any | 4.6, 4.16, 7.5 |
| CLI | `lyricsmith/main.py` (`sing_world.py` wrapper) | .venv311 | 4.7, 12.2, 22 |
| Measuring + tuning | `tools/eval_svc.py`, `tools/sweep_svc.py`, `eval_voice.py` | .venv_svs / .venv311 | 4.28, 4.29, 11.9 |
| Voice prep | `tools/prepare_voice.py` | .venv311 | 4.25, 11.5 |
| Guards | `tools/check_golden.py`, `tests/` | .venv311 (+ others) | 13 |

**File contracts:**

| File | Writer -> reader | Keys | Chapter |
|---|---|---|---|
| `score{tag}.json` | `build_score` / `fit` -> renderers, export, eval | one entry per syllable, schema 2 | 5.1 |
| `job.json` | `SvcRenderer.job` or `sweep_svc.make_job` -> `svc_worker.run_job`, `eval_svc` | in_wav, out_wav, ref_wav, steps, chunks, semitone, cfg_rate, length_adjust (+ setting, score_chunks, gated_wav in sweeps) | 11.4, 4.29 |
| `result.json` | `svc_worker.run_job` -> `SvcRenderer`, `sweep_svc report` | ok, error, chunks (time, RTF, VRAM), peak_vram_mb, load_s, convert_s, cfg_rate, length_adjust | 11.4 |
| `eval_<tag>.json` | `eval_svc` -> `sweep_svc report`, `build_guide.py` charts | rows: kind world/svc/svc_gated/extra, spk_sim, err, err_per_line, pitch | 4.28 |
| `template.json` | `analyze` -> `fit` | schema v1, no notes / lyrics | 5.4 |

**Three venvs** (11.4): `.venv` (Python 3.14, light scripts), `.venv311` (main), `.venv_svs` (torch CUDA + Seed-VC). They share no packages; they talk through the files above.

**How to read command blocks in Part B:** each block says **run from** (folder), **venv**, and the **expected** last line. Long lines: copy them from the .md.

## 1. What LyricSmith is

> In short: lyrics -> delivery plan -> sung audio. Rules decide the delivery today; edge-tts + WORLD sing it; Seed-VC SVC optionally gives it a singer's timbre.

**Purpose in one line:** lyrics -> delivery plan -> sung audio.

**Core rule:** which syllables are fast, normal, slow or hold must be decided by the code (later by a learned model), from patterns collected from real songs. It is **not** decided by hand. The manual markup (`love~~`, `fa*4` ...) is for **debugging only**. Today the decision is still made by hand-written rules (`delivery.auto_decide` and the old templates in `templates.json`). The learned version is PLAN v4 (chapter 17).

LyricSmith turns written lyrics into a sung voice. It is a Python project. It uses rules, templates and a text-to-speech (TTS) voice. Since 2026-12-08 there is also an **optional** AI step: Seed-VC singing voice conversion (SVC) turns the WORLD vocal into a singing voice (chapter 11). It is test only for now. There is no full AI singing model (SVS) yet.

**What goes in:** a plain text file with lyrics. English, Tamil script, or a mix. You can add small marks to the text, like `love~~` (hold this word) or `fa*4` (repeat fast). With the template engine, the lyrics file has blocks like `[pallavi]` and `[charanam]`.

**What comes out:** a sung vocal as a WAV file (24-bit stereo, 44.1 kHz), an MP3 (if ffmpeg is installed), a MIDI file with the melody and lyrics, an LRC lyric file, a `score.json` with every note, and a text report that explains every decision.

**How, in one breath:** the program reads the lyrics, cuts words into syllables, decides where to pause, slow down, hold or get louder, and writes a melody. Then a Microsoft neural voice (edge-tts) speaks each line. The WORLD vocoder takes that speech apart, throws away the speaking pitch, stretches only the vowels, and puts the new melody in. A vocal chain (EQ, de-esser, compressor, reverb) and a master stage (loudness -14 LUFS, peak limit -1 dBTP) finish the sound.

**New in the code on 2026-12-08 (SVC voice work, chapter 11):**

- **Renderers**: `--renderer world|svc|svs`. `world` is the old path and stays the default. `svc` sends the WORLD vocal through Seed-VC. `svs` is a placeholder.
- **Third venv** `.venv_svs`: torch with CUDA + Seed-VC live only there. The main code talks to it through files (`job.json` -> `result.json`).
- **Voice reference tool** `tools/prepare_voice.py`: turns a song or recording into a clean 10-30 s reference voice in `voices/`.
- **Background worker** (`--svc-server`): keeps the models loaded, so the next song starts faster.

**New in the code on 2026-12-07:**

- **Expression phase A** (`expression.py` + `expression.json`): small human details on the sung pitch, timing and volume - scoop into notes, slow drift, tiny jitter, late vibrato, glide inside a word, release at phrase ends, breaths, phrase dynamics, humanized note starts, and an optional gamaka on long Tamil vowels. On by default (`--expression on`).
- **Onset fix** (in `lyricsmith/vocal_renderer.py`): the first consonant of a syllable is copied unchanged and placed just **before** the beat, so the vowel lands on the beat. Pitch glides over voiced consonants, and cuts get 10 ms crossfades. On by default (`--onset-fix on`).
- **Template engine v0** (`lyricsmith/template_engine/`): `analyze` reads a reference song WAV and keeps only its abstract skeleton (tempo, bars, sections, syllable slots, contour shapes, energy). It never stores notes or lyrics. `fit` puts your own lyrics into that skeleton and writes a **new** melody (`--template`).
- **Refactor day 1**: the code moved into the package `lyricsmith/`. Old scripts still work; they re-export the moved names. A golden check (`tools/check_golden.py`) proves the output did not change.

**Why it exists:** to sing Tamil and English songs from text, with clear words, on a normal Windows PC, without a singing dataset. The WORLD voice needs no GPU. The optional SVC step uses a small GPU (GTX 1650, 4 GB) and falls back to CPU. Tamil support is version 0 (2026-12-06): Tamil words are split into aksharas (Tamil syllables) and only long or heavy syllables may hold a long note.

**Who it is for:** the owner, who is learning. Every step is a rule you can read in the code.

### 1.1 Current state (2026-12-09)

There are two ways to sing. Both are in the code and both work. The best path can add a third step: SVC.

| Part | What it does today | Where in the code |
|---|---|---|
| Best voice | `sing_world.py` (= `python -m lyricsmith.main`): WORLD resynthesis of a whole edge-tts line, vowels stretched, new melody, expression, onset fix. **Only in .venv311.** | `lyricsmith/vocal_renderer.py` `render_world` |
| Singing timbre (new) | `--renderer svc`: the WORLD vocal is converted by Seed-VC into the voice of a reference recording. Slow (about 40-60 s per line on a GTX 1650). Any problem = the plain WORLD vocal. Test only (licences, chapter 11.10). | `lyricsmith/renderers/svc.py`, `workers/svc_worker.py` |
| Reference voice (new) | `tools/prepare_voice.py` cuts the best 10-30 s of a voice file into `voices/NAME_ref.wav` | `tools/prepare_voice.py` `prepare` |
| SVC measuring (new 2026-12-09) | `tools/eval_svc.py`: speaker similarity, WER/CER, pitch kept, per job. `tools/sweep_svc.py`: 24 Seed-VC settings, gate, ranked report. Results in 11.9 | `tools/eval_svc.py`, `tools/sweep_svc.py` |
| Three venvs | `.venv` (3.14, light scripts), `.venv311` (main, WORLD, Demucs), `.venv_svs` (torch CUDA, Seed-VC) | chapter 11.4 |
| Delivery path (older voice) | `fit_template.py` -> `delivery.py` -> `sing_voice.py`: one voice per song, cut into word clips (section 2.1) | `sing_voice.render_sung` |
| One voice per song | edge-tts says each **whole line once**. The line is cut into words by the edge WordBoundary times. Every word clip is set to the same loudness (-20 dBFS RMS). Clips are joined with 15 ms crossfades. One pitch centre for the song. | `edge_line`, `word_spans`, `rms_norm`, `render_sung` |
| Voice choice | `--voice` > `EDGE_VOICE` in `.env` > `en-US-JennyNeural` (sing_voice). sing_world default: `en-US-GuyNeural`. | `sing_voice.pick_voice`; `lyricsmith/main.py` |
| 4 speed levels | Every syllable gets one length: fast 0.25, normal 0.5, slow 0.75, hold 1.25 beat (`LEVELS` 0.5 / 1 / 1.5 / 2.5 x `BEAT_UNIT` 0.5) | `lyricsmith/melody_generator.py` `LEVELS`, `BEAT_UNIT`, `speed_level` |
| Stretch cap | A clip is never stretched more than **3x** (`MAX_STRETCH`). A longer note loops the steady middle of the vowel. | `sing_voice.hold_vowel`, `shift_stretch` |
| Pitch cap | Total pitch shift per clip is at most **+-4 semitones** (`MAX_SHIFT`). The melody itself is squeezed to +-4 st. | `sing_voice.render_sung`; `melody_generator.squeeze_notes` |
| Shifter | `--shifter auto`: WORLD (keeps formants) if pyworld is installed = **.venv311**; phase vocoder fallback in **.venv** (3.14) | `world_shift_stretch`, `shift_stretch`, `pick_shifter` |
| Templates | **One template per song.** `--template auto` scores all 10 templates and picks the best, and prints the top 3 with a reason line. | `fit_template.song_features`, `score_template`, `choose`, `reason` |
| Template data | `templates.json` (10 templates + 8 mood word lists, editable). Broken file -> built-in list + WARN. | `fit_template.load_templates` |
| Folders | `out/` = renders (git-ignored). `voices/` = reference voices made by `prepare_voice.py` (git-ignored). `input_voice_data/` = raw voice files you drop in (git-ignored, test only). `reference_song/` and `patterns/` are **empty** and not used by the code yet: reserved for PLAN v4. | `.gitignore` |
| Keys | `.env` (git-ignored) holds keys and settings; `config.py` lists `GOOGLE_TTS_API_KEY`, `ELEVENLABS_API_KEY`, `EDGE_VOICE`, `PIPER_MODEL` and the SVC settings `SVS_PYTHON`, `SEEDVC_DIR`, `SOULX_DIR`, `SVC_REF_WAV`. `config.load_env()` is called by sing_voice and by the SVC renderer (through `renderers/job.load_env()`). | `config.py`, `lyricsmith/renderers/job.py` |
| Who decides speeds | Rules: `delivery.auto_decide` + template patterns (`fit_template.fit_line`). **Not learned yet.** | PLAN v4 phase 3 |

## 2. How it works - big picture

> In short: 21 stages from lyrics file to master wav (table + flowchart). The older delivery path (fit_template -> delivery -> sing_voice) is in 2.1.

![Full pipeline](img/pipeline.png)

| Stage | What happens | File and function |
|---|---|---|
| 1. Read lyrics | Open the text file (BOM-safe), stop cleanly if empty | `lyricsmith/lyrics_parser.py` `read_lyrics` |
| 2. Parse | Lines, stanzas (blank line), role labels (`Male:`), Tamil text normalized | `lyrics_parser.parse`; `song_structure.line_info`; `tamil_prosody.normalize` |
| 3. Markup | Read `~ *N ^ _ \| ... [slow] [fast] [soft] [loud] [whisper]` | `lyrics_parser.parse_line` |
| 4. Open / closed line | Does the line sound finished? | `song_structure.is_closed` |
| 5. Auto rules | Drag line ends, slow key words, repeat runs, loud on `!`, rise on `?` | `delivery.py` `auto_decide` |
| 6. Syllables | English: spelling rules. Tamil: aksharas + tags | `lyrics_parser.syllables`; `tamil_prosody.split_aksharas`, `tag` |
| 7. Tamil hold rules | Which syllable may hold a long note | `tamil_prosody.holdable`, `hold_index` (called in `delivery.build_score`) |
| 8a. Melody - rules (default) | Arch per phrase, landing note, wiggle, 4 speed levels, squeeze to +-4 semitones | `delivery.build_score`, `melody_generator.speed_level`, `squeeze_notes` |
| 8b. Melody - template (`--template`) | Lyric blocks -> template sections, syllables -> slots (DP), new seeded melody from contour shapes | `template_engine/fit.py` `fit`, `align`, `line_degrees` |
| 9. score.json | One entry per syllable (schema 2) | `lyricsmith/main.py` `main` writes `score{tag}.json` |
| 10. TTS | edge-tts says each whole line + word times (cached) | `vocal_renderer.tts_line`, `_edge` |
| 11. WORLD analysis | f0 + spectral envelope + aperiodicity | `vocal_renderer.analyse` |
| 12. Word and syllable split | Word borders, vowel peaks, vowel cores | `align_words`, `snap_spans`, `split_syllables`, `vowel_core` |
| 13. Onset protect (`--onset-fix on`) | Onset consonant copied 1:1 and led before the beat; vowel on the beat | `onset_consonant`, `map_syllable_fix`, `consonant_leads`, `plan_line_fix` |
| 14. Vowel stretch | Only vowel cores stretch to the note length | `map_syllable` |
| 15. New pitch + expression | Notes, glides; with `--expression on`: scoop, drift, jitter, late vibrato, release, gamaka | `pitch_curve`, `pitch_curve_expr`, `cons_glide`; `expression.pitch_parts` |
| 16. WORLD synthesis | One synthesis per line, 10 ms crossfades at cuts | `synth_line`, `smooth_cuts`, `render_line`, `render_world` |
| 17. Breaths | Before lines after a gap; with expression also before phrases inside a line | `add_breaths`, `add_phrase_breaths`; `expression.breath_marks` |
| 18. Vocal chain | HP, EQ, de-ess, compressor, plate reverb | `audio_mixer.vocal_chain` |
| 19. Backing (optional) | Pad chords, bass, drums | `audio_mixer.backing_audio`, `pick_chords` |
| 20. Master | Balance, -14 LUFS, true-peak limit -1 dBTP | `audio_mixer.master`, `limit`, `lufs` |
| 21. Write files | WAV, MP3, MIDI, LRC | `audio_mixer.write_wav24`, `write_mp3`; `export.py` `write_midi`, `write_lrc` |

There are also two older renderers. `make_song.py` makes a sine "robot" preview. `sing_voice.py` cuts TTS speech into words and bends them with a phase vocoder (or WORLD). `sing_world.py` / `python -m lyricsmith.main` is the best renderer.

With `--renderer svc`, one extra step comes after stage 17 (breaths): the dry WORLD vocal goes to Seed-VC, and the converted vocal goes into the vocal chain instead. Chapter 11 shows that path.

### 2.1 Delivery path: lyrics -> fit_template -> plan/marked -> delivery -> sing_voice -> wav

![Delivery path](img/delivery.png)

| Step | What happens | File and function | Output |
|---|---|---|---|
| 1. Read | Lyrics, stanzas (blank line) | `fit_template.py` main, `split_stanzas` | - |
| 2. Measure the song | Syllables per line, repeats, sound words, mood words, energy, `!` `?`, line ends | `fit_template.song_features` | printed |
| 3. Pick ONE template | Score every template (syl, pattern, mood, repeat, energy); best wins; top 3 + reason printed. `--template ID` forces one. | `score_template`, `choose`, `reason` | `template:`, `reason:` lines |
| 4. Fit each line | Match the line to a pattern (`x` slots, `X` favourite holds, `\|` pause). Spare slots become drags or a repeat; a pause may be added. | `fit_song`, `fit_line` | `marked{tag}.txt`, `plan{tag}.json`, `fit{tag}.txt` |
| 5. Delivery | Markup -> speeds, volume, pauses. For a marked file use `--auto off` so the auto rules do not add more. | `delivery.parse_line`, `auto_decide`, `build_score` | `score{tag}.json`, `delivery{tag}.txt/.json` |
| 6. Sing | One edge voice per song, whole line, cut by word times, equal loudness, stretch + pitch to the score, crossfades | `sing_voice.render_sung` (`edge_line`, `word_spans`, `rms_norm`, `world_shift_stretch` or `shift_stretch`) | `sing{tag}.wav` |
| 6b. Backing | Optional chords, bass, drums | `audio_mixer.backing_audio` (`--backing`) | mixed in |

Two ways to run it: `fit_template.py --sing` does steps 1-6 in one go (it calls `delivery.build_score` with auto rules off, then `sing_voice.render_sung`). Or run `fit_template.py`, edit `marked{tag}.txt` if you want, then `sing_voice.py --lyrics marked{tag}.txt --auto off` (the script prints this command).

Note: `plan{tag}.json` is written but **no renderer reads it** (open item O6). The marked text is what gets sung. The same marked file can also be sung by the best voice: `sing_world.py --lyrics marked{tag}.txt --auto off`.

## 3. Folder and file map

> In short: Folder tree and every file: purpose, who calls it, what it calls. Git root is the parent folder; out/, voices/, refs/, external/ are git-ignored.

### 3.1 Tree (no venvs, no `out/`, no `cache/` contents)

```
Project_LyricSmith/              (git root is the PARENT folder)
  lyricsmith/                    THE PIPELINE PACKAGE (refactor day 1, 2026-12-07)
    __init__.py
    lyrics_parser.py     read lyrics, labels, markup, words, syllables
    tamil_prosody.py     Tamil front-end v0 (aksharas, tags, hold rules)
    song_structure.py    stanzas, open/closed line ends, rests
    melody_generator.py  scales, notes, speed levels, squeeze to +-4 st
    vocal_renderer.py    WORLD renderer + onset fix
    audio_mixer.py       vocal chain, LUFS, limiter, master, writers, backing
    main.py              sing_world command line (main)
    renderers/           ONE INTERFACE FOR SINGING RENDERERS (2026-12-08)
      __init__.py        get_renderer("world" | "svc" | "svs")
      base.py            Renderer: render_array, render
      world.py           WorldRenderer = render_world, unchanged
      svc.py             SvcRenderer: WORLD vocal -> Seed-VC worker -> pause gate
      svs.py             placeholder: warns, returns the WORLD vocal
      job.py             job.json / result.json contract, wav helpers, server client
    template_engine/     TEMPLATE ENGINE v0
      __init__.py
      analyze.py         reference WAV -> template.json (+ report)
      fit.py             template.json + lyrics -> score.json
      schema.py          validator (forbids note / lyrics keys)
  make_song.py         OLD preview: annotate (15 tricks), sine "robot" voice, CLI; re-exports moved names
  delivery.py          auto rules + build_score + CLI; re-exports moved names
  sing_world.py        THIN WRAPPER: re-exports + lyricsmith.main.main()
  sing_voice.py        OLDER renderer (delivery path): one edge voice, word clips, vocoder / WORLD
  fit_template.py      delivery templates, auto pick + reason, marked text + plan JSON
  expression.py        expression phase A rules
  expression.json      expression settings (clamped to expression.LIMITS)
  export.py            score -> .mid + .lrc
  eval_voice.py        measure a wav against its score
  config.py            tiny .env loader
  text_frontend/
    __init__.py        package marker
    tamil.py           SHIM (old path): re-exports lyricsmith/tamil_prosody.py
  tools/
    check_golden.py    golden check: SAME / DIFFERENT
    debug_onsets.py    onset diagnosis table + PNGs (out/debug_onsets/)
    prepare_voice.py   voice file -> voices/NAME_ref.wav (+ candidates, info)
    eval_svc.py        SVC metrics (.venv_svs): speaker, WER/CER, pitch -> out/eval/
    sweep_svc.py       Seed-VC settings sweep: run / gate / report -> out/sweep/, out/eval/
  workers/
    svc_worker.py      runs ONLY in .venv_svs: Seed-VC conversion, --serve, --stop
  input_voice_data/    PRIVATE raw voice files (mp3/m4a/wav/flac). Git-ignored, test only
  voices/              reference voices made by prepare_voice.py (git-ignored)
  external/seed-vc/    Seed-VC clone + checkpoints/ (2.37 GB models, git-ignored)
  samples/             poc_en.txt, poc_ta.txt (short SVC test lyrics)
  golden/              score.json + hashes.json + README.md (reference run, no audio)
  templates/           fa_fa_fa.template.json (tracked) + fa_fa_fa.report.txt (git-ignored)
  songs/               my_song.txt, tamil_song.txt, ta_amma.txt (own lyrics)
  refs/                PRIVATE reference songs (fa_fa_fa.wav). Git-ignored. Never commit.
  my_sections.json     section map by ear for fa_fa_fa (same as the docs example)
  tests/
    test_basic.py      30 tests
    test_tamil.py      16 tests
    test_expression.py 18 tests
    test_template.py   21 tests
    test_onset.py      11 tests
    test_prepare_voice.py  9 tests (synthetic audio)
    test_renderers.py  13 tests (fakes only)
    test_svc_voice.py  14 tests (Seed-VC mocked)
    test_eval_svc.py   10 tests (pure eval helpers)
    test_sweep_svc.py   5 tests (grid, chunk grouping, job, ranking)
    expr_fixture.py    synthetic line + golden maker for test_expression
    data/              tamil_lines.txt, tamil_listen5.txt, tamil_one.txt,
                       tamil_template.txt, expr_off_golden.json
  templates.json       10 old delivery templates + 8 mood word lists (fit_template.py)
  sing.txt cat.txt hook.txt japan.txt lyrics.txt soft.txt angry.txt mine.txt   sample lyrics
  requirements.txt     pinned packages for .venv311
  requirements-template.txt   analyze-only extras (torch CPU, demucs, librosa, torchcrepe)
  requirements-svs.txt        .venv_svs only: torch 2.4.1+cu121 + Seed-VC needs (95 pinned)
  LICENSES_MODELS.md   licence of every model / voice used by SVC
  README.md  CLAUDE.md  PROJECT_SCAN.txt  TODO_TAMIL.md
  HOW_IT_WORKS.txt  VOICE_NOTES.txt  FIX_REPORT.txt
  .gitignore  .env.example  .claude/settings.json
  Documentation/       OLD PDFs (2026-12-05, no source): LyricSmith_Easy_Guide.pdf,
                       LyricSmith_Project_Scan.pdf. Out of date; replaced by THIS guide
  docs/                THIS guide (.md + .pdf + _prev.pdf = previous build), build_guide.py, img/,
                       template_schema.md, sections_override.example.json,
                       requirements-docs.txt, PROJECT_SCAN_2026-12-04_old.txt
  cache/               edge-tts mp3 + word times + WORLD npz, and stems/<sha16>/ from Demucs
                       (255 files, 394 MB on 2026-12-07, git-ignored)
  out/                 renders (git-ignored); out/svc_work/ = SVC job files, out/ab/ + out/full/ = SVC tests,
                       out/eval/ = eval json + sweep report, out/sweep/<song>/<setting>/ = sweep runs
  patterns/ reference_song/   EMPTY, not used by the code yet (reserved for PLAN v4)
  files/ files3/       OLD unpacked zips (git-ignored), not used
```

### 3.2 Every file: purpose, who calls it, what it calls

| File | Purpose | Called by | Calls / imports |
|---|---|---|---|
| `lyricsmith/lyrics_parser.py` (178 lines) | Read lyrics, labels, markup, syllables | make_song, delivery, song_structure, vocal_renderer, template_engine.fit, tests (through re-exports) | tamil_prosody |
| `lyricsmith/tamil_prosody.py` (158) | Tamil front-end v0 | lyrics_parser, delivery, vocal_renderer, template_engine.fit, tests | stdlib (re, unicodedata) |
| `lyricsmith/song_structure.py` (56) | Stanzas, open/closed line, rests | delivery, make_song, fit_template | lyrics_parser (LABEL) |
| `lyricsmith/melody_generator.py` (87) | Scales, notes, speed levels, squeeze | delivery, template_engine.fit, audio_mixer, vocal_renderer, make_song | numpy |
| `lyricsmith/vocal_renderer.py` (867) | WORLD renderer + onset fix | main, sing_world (re-export), sing_voice, eval_voice, tools/debug_onsets, tests | pyworld, scipy, edge-tts, soundfile, expression, audio_mixer, lyrics_parser, melody_generator, tamil_prosody |
| `lyricsmith/audio_mixer.py` (362) | Vocal chain, loudness, limiter, master, writers, backing | main, make_song, delivery, sing_voice, fit_template, eval_voice, tests | numpy, scipy, ffmpeg (MP3 only) |
| `lyricsmith/main.py` (181) | sing_world command line | sing_world.py, `python -m lyricsmith.main` | make_song, delivery, export, expression, audio_mixer, vocal_renderer, template_engine.fit (lazy), renderers (only for svc / svs) |
| `lyricsmith/renderers/` (base 33, world 29, svc 205, svs 22, job 206, `__init__` 26) | One interface for singing renderers; SVC client | main (`--renderer svc/svs`), tests | vocal_renderer, audio_mixer, numpy; starts `workers/svc_worker.py` in .venv_svs (subprocess) |
| `workers/svc_worker.py` (414) | Seed-VC conversion; one job or a background server | renderers/job.py (subprocess), user (`--stop`) | stdlib at the top; inside functions: torch, Seed-VC `inference.py` |
| `tools/prepare_voice.py` (479) | Voice file -> reference voice + report | user | numpy, soundfile, ffmpeg (decode), pyworld (if there), audio_mixer, renderers.job; Demucs via template_engine.analyze (`--demucs`) |
| `tools/eval_svc.py` (361) | SVC metrics: speaker similarity, WER/CER, pitch kept (4.28) | user (.venv_svs) | numpy; inside `Models`: torch, torchaudio, transformers (whisper-small), Seed-VC modules (CAMPPlus, RMVPE) |
| `tools/sweep_svc.py` (230) | Seed-VC settings sweep: run / gate / report (4.29) | user | run: `workers/svc_worker.run_job` (.venv_svs); gate: `lyricsmith.renderers.svc.pause_gate`, soundfile (.venv311); report: stdlib |
| `lyricsmith/template_engine/analyze.py` (905) | Reference WAV -> template.json | user (`python -m ...analyze`) | numpy, scipy, soundfile; inside functions: librosa, torch, demucs, torchcrepe |
| `lyricsmith/template_engine/fit.py` (404) | Template + lyrics -> score.json | main (`--template`), user (`python -m ...fit`), tests | delivery.build_score, lyrics_parser, tamil_prosody, melody_generator, schema |
| `lyricsmith/template_engine/schema.py` (128) | Template validator | analyze, fit, tests | stdlib |
| `expression.py` (303) | Expression phase A rules | vocal_renderer, main, tests, tools/debug_onsets | numpy, expression.json |
| `make_song.py` (315) | **Old preview** (sine voice). annotate + sine voice + CLI; **re-exports** parse, syllables, backing_audio, SR ... | delivery, main, fit_template, sing_voice, tests | lyricsmith.* |
| `delivery.py` (307) | auto_decide + build_score (main score builder) + CLI; **re-exports** parse_line, LEVELS, squeeze_notes ... | main, template_engine.fit, sing_voice, fit_template, tests | make_song, lyricsmith.* |
| `sing_world.py` (41) | **Thin wrapper**: imports + re-exports vocal_renderer / audio_mixer names, then `lyricsmith.main.main()` | user (CLI), tools/check_golden, tests | lyricsmith.main |
| `text_frontend/tamil.py` (4) | **Shim**: `from lyricsmith.tamil_prosody import *` (+ `_units`) | old imports | lyricsmith.tamil_prosody |
| `sing_voice.py` (543) | **Older renderer** (delivery path, section 2.1): one voice, edge line cut into words, phase vocoder or WORLD per clip | user (CLI), fit_template `--sing`, tests | make_song, delivery, config, sing_world (optional) |
| `fit_template.py` (490) | 10 old delivery templates, auto pick, marked lyrics + plan JSON | user (CLI), tests | make_song, delivery, sing_voice, templates.json |
| `export.py` (121) | Score -> MIDI (lyrics + notes) and LRC | main, user (CLI), tests | stdlib only |
| `eval_voice.py` (85) | Pitch error, voiced %, peak, true peak, LUFS of a WAV vs its score | user (CLI) | sing_world, pyworld, scipy |
| `config.py` | Loads `.env` into environment variables; lists the key names (incl. SVC settings) | sing_voice `pick_voice`, renderers/job `load_env` | stdlib |
| `tools/check_golden.py` (80) | Golden refactor guard | user | sing_world.py (subprocess) |
| `tools/debug_onsets.py` (174) | Onset diagnosis | user | make_song, delivery, vocal_renderer, expression, matplotlib |
| `expression.json` | Expression settings (data) | expression.load_config | - |
| `templates/*.template.json` | Abstract song skeletons (data, schema v1) | template_engine.fit, main `--template` | - |
| `golden/` | Reference score + hashes | tools/check_golden | - |
| `templates.json` | Old delivery templates + moods (data) | fit_template `load_templates` | - |
| `requirements.txt`, `requirements-template.txt`, `requirements-svs.txt` | Pinned packages + licence notes (svs = .venv_svs only) | pip | - |
| `LICENSES_MODELS.md` | Licence table of Seed-VC, its models and the test voices | people | - |
| `PROJECT_SCAN.txt` | Full reference ("single source of truth") | people | - |
| `TODO_TAMIL.md` | 14 Tamil cases not guessed in v0 | people | - |
| `.env.example`, `.env` | Key names / secrets. Not opened for this guide (deny rule). The key names config.py lists: `GOOGLE_TTS_API_KEY`, `ELEVENLABS_API_KEY`, `EDGE_VOICE`, `PIPER_MODEL`, `SVS_PYTHON`, `SEEDVC_DIR`, `SOULX_DIR`, `SVC_REF_WAV`. | config.py | - |
| `Documentation/*.pdf` | **Old** guides from 2026-12-05 (no source file). Out of date: use this guide. | people | - |
| `docs/PROJECT_SCAN_2026-12-04_old.txt` | **Old** scan, kept for history | people | - |

## 4. File-by-file deep dive

> In short: Every function per file with inputs, output and call sites (AST scan 2026-12-07), plus the SVC files listed by hand (4.23-4.25) and the new eval / sweep tools (4.28-4.29).

Every function found by a Python `ast` scan of each file on 2026-12-07: **236 definitions** in 20 code files (plus 6 test files with 96 tests). In those files there are **no classes** except `expression.Expr`. The SVC files of 2026-12-08 (renderers, worker, prepare_voice) are in 4.23-4.26, listed by hand. "Called from" lists real call sites as `file:line function` (AST scan; calls through the re-export wrappers count). "main" = the `if __name__ == "__main__"` block. "used as a value" = the function is passed or picked as a value (e.g. `plan = plan_line_fix if onset_fix else plan_line`). Line numbers are from the current files (the MODULE MAP in PROJECT_SCAN section 2 has the same numbers).

Thin wrappers (no functions of their own):

- `sing_world.py` (41 lines): docstring, `from lyricsmith.vocal_renderer import *`, audio_mixer names, `from lyricsmith.main import main`, then `main()`. Old commands and `import sing_world as sw; sw.render_world(...)` still work.
- `text_frontend/tamil.py` (4 lines): `from lyricsmith.tamil_prosody import *` and `_units`.
- `make_song.py` and `delivery.py` are **partly** wrappers: they keep their own functions (below) and re-export every moved name.

Not split yet (each does several jobs; to be split later with a golden check): `delivery.build_score`, `delivery.auto_decide`, `make_song.annotate`, `make_song.voice_audio`.

No caller found (checked by AST scan and grep):

- `lyricsmith/tamil_prosody.py:155 dump_word` - debug helper (delivery `dump_syllables` is used instead).
- `fit_template.py:121 to_json` - PROJECT_SCAN says it is a manual helper to regenerate templates.json.

### 4.1 `lyricsmith/lyrics_parser.py` (9 functions, 178 lines)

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

### 4.2 `lyricsmith/tamil_prosody.py` (10 functions, 158 lines)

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

### 4.3 `lyricsmith/song_structure.py` (4 functions, 56 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `is_closed` :13 | `punct, k, final=False` | True / False | Shared rule: does the line sound finished? Final line, . ! ? = closed; ... , ; = open; no punctuation alternates. | `delivery.py:108 build_score`, `fit_template.py:289 fit_song`, `fit_template.py:393 markup_to_plan`, `make_song.py:62 annotate` (+3 more) |
| `line_gap` :25 | `closed, stanza_end, beat` | seconds | Rest after a line: 0.9 beat if closed, 0.5 if open, +1 beat at a stanza end. | `delivery.py:236 build_score`, `make_song.py:77 annotate`, `make_song.py:227 annotate` |
| `line_info` :30 | `lines, i` | (role, text, stanza, k, last_in_stanza) | Reads one parsed line, also works with old 2-item lines. | `delivery.py:102 build_score`, `make_song.py:54 annotate` |
| `split_stanzas` :40 | `text` | list of stanzas | Splits lyrics at blank lines, drops role labels. | `fit_template.py:278 fit_song`, `fit_template.py:306 song_features`, `fit_template.py:370 choose`, `fit_template.py:385 markup_to_plan` |

### 4.4 `lyricsmith/melody_generator.py` (5 functions, 87 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `midi_hz` :18 | `m` | Hz | MIDI note number to frequency (A4 = 69 = 440 Hz). | `make_song.py:260 voice_audio`, `lyricsmith/audio_mixer.py:325 backing_audio`, `lyricsmith/audio_mixer.py:326 backing_audio`, `lyricsmith/vocal_renderer.py:740 synth_line` (+1 more) |
| `speed_level` :30 | `w, is_func, final_syl, tags` | 1..4 | Picks the speed level of a syllable: repeat/small word 1, normal 2, slow word 3, drag x2+ 4. [slow]/[fast] move one level. | `delivery.py:184 build_score` |
| `squeeze_notes` :45 | `score, scale` | centre note or None | Squeezes the melody into centre +-4 semitones and snaps to the scale (keeps the shape). | `delivery.py:242 build_score`, `lyricsmith/template_engine/fit.py:353 fit` |
| `note_name` :72 | `m` | text like 'D4' | MIDI number to note name. | `lyricsmith/melody_generator.py:86 level_summary` |
| `level_summary` :77 | `score` | text | Counts syllables per speed level and the pitch range, for printing. | `delivery.py:299 main`, `fit_template.py:482 main`, `sing_voice.py:535 main` |

### 4.5 `lyricsmith/vocal_renderer.py` (56 functions, 867 lines)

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

### 4.6 `lyricsmith/audio_mixer.py` (28 functions, 362 lines)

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

### 4.7 `lyricsmith/main.py` (1 functions, 181 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `main` :28 | `-` | files + printed summary | sing_world CLI: parse flags, build the score (build_score, or template fit with --template), render the vocal (`--renderer world` = render_world as before; `svc` / `svs` = `renderers.get_renderer`), vocal_chain, optional backing, master, write wav/mp3/mid/lrc/score/delivery. | `sing_world.py:41 main`, `lyricsmith/main.py:181 main` |

### 4.8 `lyricsmith/template_engine/schema.py` (3 functions, 128 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `_walk_keys` :18 | `x, path=''` | (path, key) pairs | Walks every key in nested dicts/lists (used to find forbidden keys anywhere). | `lyricsmith/template_engine/schema.py:22 _walk_keys`, `lyricsmith/template_engine/schema.py:25 _walk_keys`, `lyricsmith/template_engine/schema.py:67 validate` |
| `check_lines` :28 | `lines, w, bars, cpb, need, e` | nothing (adds errors to e) | Validate a list of line objects (section lines or group canonical lines). | `lyricsmith/template_engine/schema.py:105 validate`, `lyricsmith/template_engine/schema.py:120 validate` |
| `validate` :57 | `t` | list of error strings ([] = valid) | Checks a template against schema v1: name/version, tempo, meter, 12/8 rule, sections, groups, slots, contour shapes; refuses note/lyrics/audio keys anywhere. | `lyricsmith/template_engine/analyze.py:788 analyze`, `lyricsmith/template_engine/fit.py:224 fit`, `tests/test_template.py:58 test_schema_tiny_template_valid`, `tests/test_template.py:67 test_schema_rejects_bad_values` (+8 more) |

### 4.9 `lyricsmith/template_engine/analyze.py` (29 functions, 905 lines)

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

### 4.10 `lyricsmith/template_engine/fit.py` (14 functions, 404 lines)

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

### 4.11 `expression.py` (13 functions, 303 lines)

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

### 4.12 `make_song.py` (3 functions, 315 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `utf8_console` :33 | `-` | nothing | Sets the console to UTF-8 so Tamil text prints without a crash. | `delivery.py:279 main`, `fit_template.py:430 main`, `make_song.py:291 main`, `sing_voice.py:522 main` (+7 more) |
| `annotate` :43 | `lines, bpm, seed=1, scale='minor', off=frozenset()` | score list | v2 score builder for the sine preview: melody, rhythm and 15 singer tricks. Its score has no word ids, so WORLD cannot sing it. | `make_song.py:296 main`, `tests/test_basic.py:102 test_tamil_line_no_crash` |
| `voice_audio` :233 | `score, sr=SR` | mono audio array | Robot sine voice: plays each syllable as a tone with glide, scoop, fall, vibrato, swell/fade, breath noise. | `delivery.py:300 main`, `make_song.py:301 main`, `tests/test_basic.py:84 test_empty_score_no_crash`, `tests/test_basic.py:104 test_tamil_line_no_crash` (+1 more) |

### 4.13 `delivery.py` (4 functions, 307 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `auto_decide` :36 | `words, closed, final` | nothing (edits words) | Auto rules: repeat runs, sound words, key word slow, emotion drag, ! loud, line-end drag, ? rise. Manual markup wins. | `delivery.py:110 build_score` |
| `build_score` :85 | `lines, bpm, seed, scale, auto, song_speed=None, wiggle=0.2, heavy_coda_hold=None` | (score, report) | MAIN score builder: phrases, syllables, Tamil tags + hold rules, melody arch, speed levels, volume, tricks, start times. | `delivery.py:281 main`, `fit_template.py:478 main`, `sing_voice.py:526 main`, `lyricsmith/main.py:85 main` (+6 more) |
| `dump_syllables` :246 | `score` | text | One row per syllable: text \| length \| coda_type \| weight \| romanized \| level (+HOLD). | `delivery.py:285 main`, `lyricsmith/main.py:89 main`, `tests/test_tamil.py:176 test_dump_syllables_text` |
| `add_tamil_flags` :258 | `ap` | nothing | Adds --dump-syllables and --heavy-coda-hold / --no-heavy-coda-hold to a CLI parser. | `delivery.py:277 main`, `lyricsmith/main.py:58 main` |

### 4.14 `sing_voice.py` (25 functions, 543 lines)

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

### 4.15 `fit_template.py` (15 functions, 490 lines)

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

### 4.16 `export.py` (9 functions, 121 lines)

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

### 4.17 `eval_voice.py` (2 functions, 85 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_wav` :20 | `path` | (audio, sr) | Reads 8/16/24/32-bit WAV. | `eval_voice.py:35 evaluate` |
| `evaluate` :34 | `path, score_path, octave` | dict of numbers | Pitch error (cents), voiced %, peak, true peak, LUFS of a wav vs its score. | `eval_voice.py:75 main` |

### 4.18 `config.py` (1 functions, 43 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `load_env` :15 | `path=None` | list of key names | Loads .env into environment variables (never prints values). | `config.py:41 main`, `sing_voice.py:268 pick_voice` |

### 4.19 `tools/check_golden.py` (2 functions, 80 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `run` :20 | `workdir` | (score, hashes) | Runs sing_world.py with the golden args (tamil_one, Pallavi, octave 0, seed 1, --backing, --onset-fix off) in a temp folder; returns the score and SHA-256 of wav/mid/lrc/delivery.txt. | `tools/check_golden.py:60 main` |
| `diff` :36 | `a, b, path='', out=None` | list of 'path: golden -> new' | Field-by-field compare of two JSON values. | `tools/check_golden.py:46 diff`, `tools/check_golden.py:51 diff`, `tools/check_golden.py:72 main` |

### 4.20 `tools/debug_onsets.py` (3 functions, 174 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `plan_both` :25 | `line, octave` | {False: (P, midi), True: (P, midi)} with a fresh rng/expr pe | -> {False: (P, midi), True: (P, midi)} with a fresh rng/expr per run (same seed). | `tools/debug_onsets.py:68 main` |
| `scoop_start` :41 | `sc, c0, c1` | - | A scoop always starts at its note's c0 (expression.pitch_parts); None = no scoop. | `tools/debug_onsets.py:87 main`, `tools/debug_onsets.py:88 main`, `tools/debug_onsets.py:139 main` |
| `main` :46 | `-` | prints table + out/debug_onsets/*.png | Onset diagnosis CLI (--words, --lyrics, --out, --octave): per syllable consonant/core spans, OFF vowel delay after the beat + scoop, ON lead + scoop. | `tools/debug_onsets.py:174 main` |

### 4.21 `sing_world.py` (0 functions, 41 lines)

No functions of its own: a **thin re-export wrapper** (see the list at the top of this chapter).
### 4.22 `text_frontend/tamil.py` (0 functions, 4 lines)

No functions of its own: a **thin re-export wrapper** (see the list at the top of this chapter).

### 4.23 `lyricsmith/renderers/` (new 2026-12-08, 6 files, 521 lines)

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

### 4.24 `workers/svc_worker.py` (new, 414 lines, runs only in .venv_svs)

| Function (line) | What it does |
|---|---|
| `main` :392 | `svc_worker.py job.json` = one job; `--serve [--idle-min 30]` = background server; `--stop` = ask the server to stop |
| `run_job` :290 | Reads job.json, runs the engine, writes result.json (ok, error, seconds, device, chunks, peak VRAM, fp16, load_s, convert_s, cfg_rate, length_adjust) |
| `SeedVC.convert` :135 | One Seed-VC call; passes `cfg_rate` (inference_cfg_rate, default 0.7) and `length_adjust` (default 1.0) from the job |
| `run_seedvc_lib` :197 | Default mode: imports Seed-VC `inference.py`, converts **one chunk per line**, OOM fallbacks, then `assemble` |
| `SeedVC` :94, `get_engine` :154 | Loads the Seed-VC models once per process and keeps them (fp16 on GPU) |
| `assemble` :173 | Joins the line chunks: equal-power (sin/cos) crossfade over the overlap, 10 ms edges elsewhere |
| `serve` :336 | Server loop: alive.json heartbeat every 2 s, queue tickets, exits 30 min after the last job |
| `run_seedvc` :46, `seedvc_cmd` :31 | Old "cli" mode (runs Seed-VC's own command line) |
| `run_soulx` :281 | Not wired: always returns an error ("soulx engine not wired yet") |

### 4.25 `tools/prepare_voice.py` (new, 479 lines)

| Function (line) | What it does |
|---|---|
| `main` :458 | Flags `--in` `--name` `--out-dir` (voices) `--min-s` (10) `--max-s` (30) `--target-lufs` (-20) `--demucs` |
| `load_audio` :64 | Any format -> mono 44.1 kHz (soundfile, else ffmpeg) |
| `music_check` :148 | Mean of 5 indicators (active share, < 70 Hz, > 10 kHz, beat, unvoiced) -> score; >= 0.45 = music |
| `pick_segments` :231 | Best 10-30 s windows (voiced share, steady pitch, SNR, no clipping), top 3 with < 50 % overlap |
| `loud_gain` :271 | -20 LUFS, lowered so the true peak stays <= -1 dBTP |
| `demucs_vocal` :283 | With `--demucs` and music found: vocal split with the template engine's Demucs (CPU) |
| `prepare` :294 | The whole job; writes the 4 outputs + info json |
| `report` :421 | Prints the human report (chapter 11.5) |

### 4.26 Function count

The 2026-12-07 scan above counted 236 definitions. The 3 new parts add 89 more (functions, classes, methods and inner helpers: renderers 38, svc_worker 25, prepare_voice 26). The new code has classes (`Renderer`, `WorldRenderer`, `SvcRenderer`, `SvsRenderer`, `RenderError`, `SeedVC`). They were listed by hand from the code for v2.1, not with the AST call-site scan.

### 4.27 Tests

Each test file has a tiny runner at the bottom: it calls every function whose name starts with `test_`, prints PASS / FAIL / SKIP and "N/M passed". No pytest. Details in chapter 13.

### 4.28 `tools/eval_svc.py` (new 2026-12-09, 361 lines, models run only in .venv_svs)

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

### 4.29 `tools/sweep_svc.py` (new 2026-12-09, 230 lines)

Tries many Seed-VC settings on **one already rendered song** and ranks them by clarity, then speaker match, then time. Standard library at the top; each step imports what it needs, so each step runs in its own venv.

| Step | Venv | What it does | Function (line) |
|---|---|---|---|
| `run` | .venv_svs | Reads `out/svc_work/<song>/job.json` (its dry WORLD vocal + line chunks) and converts it once per setting with `svc_worker.run_job` (models load once). Skips settings that are already done (`done` :67 = result.json ok + svc_out.wav), so a stopped run resumes. Prints `[n/24] name: ok=... convert ... s peak VRAM ... MB | elapsed, ETA` | `cmd_run` :86, `make_job` :45, `group_chunks` :38 |
| `gate` | .venv311 | Applies the renderer's pause gate (`lyricsmith.renderers.svc.pause_gate`) to every finished `svc_out.wav` -> `svc_gated.wav`; writes `gated_wav` into that job.json | `cmd_gate` :113 |
| (eval) | .venv_svs | `eval_svc.py --sweep out\sweep\<song>` scores world + svc + svc_gated of every setting | 4.28 |
| `report` | any | Reads `out/eval/eval_<tag>.json` (default tag `sweep_<song>`), one row per setting (gated + raw numbers, convert time from result.json), ranks and writes `out/eval/sweep_<song>.md` | `cmd_report` :192, `collect` :138, `rank` :166, `table` :171 |

Grid (`grid` :34): `STEPS` (15, 25, 30) x `CFGS` (0.3, 0.5, 0.7, 0.9) x `CHUNK` (1, 2) = **24 settings**. `CHUNK` = lyric lines per Seed-VC chunk (2 = two line chunks merged into one, `group_chunks`). Names: `s<steps>_c<cfg>_k<lines>`, e.g. `s15_c0.7_k1` (= today's renderer default). `--only a,b` runs a list; names outside the grid are accepted (`pick` :72).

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

New job.json keys, read by `workers/svc_worker.py` (`SeedVC.convert` :135): `cfg_rate` -> Seed-VC `inference_cfg_rate` (default **0.7**) and `length_adjust` (default **1.0**). Missing keys = the old behaviour (test `test_worker_cfg_and_length_defaults_unchanged`). The sweep always writes `length_adjust` 1.0: any other value changes our timing. The renderer (`--renderer svc`) does not set either key yet, so it uses the defaults.

Rank rule (`rank`): gated WER/CER ascending, then speaker descending, then convert time. "Close match" (`MAX_ERR`, `MIN_SPK`): WER <= 0.18 **and** speaker >= 0.65 (English only; Tamil rows say "n/a (CER)").

**Run from:** `Project_LyricSmith` · **venv:** `.venv_svs` for run and eval, `.venv311` for gate and report · **expect:** `[24/24] s30_c0.9_k2: ok=True convert ... s peak VRAM ... MB`, then `<setting>: gated` per setting, `wrote ...eval_sweep_en_svc.json`, `wrote ...sweep_en_svc.md`

```
.venv_svs\Scripts\python.exe tools\sweep_svc.py run --song en_svc
.venv311\Scripts\python.exe tools\sweep_svc.py gate --song en_svc
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag sweep_en_svc --sweep out\sweep\en_svc --score out\full\score_en_svc.json --extra voices\test2_candidates\2.wav
.venv311\Scripts\python.exe tools\sweep_svc.py report --song en_svc
```

## 5. Data formats

> In short: score.json schema 2, the markup language (debug only), templates.json, plan JSON, template.json schema v1, sections override, expression.json, MIDI + LRC.

### 5.1 score.json (schema 2)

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

### 5.2 Lyrics markup language

**Debug only.** The project rule is that the code decides the delivery, not hand markup (chapter 1). Markup is for testing one effect, or for checking what `fit_template.py` decided (`marked{tag}.txt` is written in this language). Read by `delivery.parse_line`. Times at bpm 80 (1 beat = 0.75 s). Speed levels: 1 = 0.25 beat, 2 = 0.5, 3 = 0.75, 4 = 1.25 beat.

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

Tamil: a drag on a Tamil word goes to the syllable chosen by `tamil.hold_index` (section 6).

Template lyrics: blocks start with a tag line `[pallavi]`, `[charanam]`, `[hook]`, `[bridge]` (also `[chorus]` = pallavi, `[verse]` = charanam, with an optional number like `[charanam 2]`). The markup above still works inside the blocks.

### 5.3 templates.json (old delivery templates)

`{"_help", "moods": {group: "space separated words"}, "templates": [...]}`. 8 mood groups: calm, love, sad, happy, power, prayer, story, street. 10 templates: lullaby, ballad, sad_slow, pop_bounce, power_chorus, hook_chant, kuthu, rap_burst, folk_story, prayer.

Each template: `id`, `name`, `bpm`, `scale`, `patterns` (3 strings: `x` = syllable slot, `X` = favourite hold slot, `|` = pause), `dynamics` per stanza (soft / normal / loud), `extra_pref`, `end_drag`, `allow_repeat`, `mood` (words), `speed` (slow / normal / fast), `profile` {`syl` [lo, hi], `repeat`, `mood` group, `energy` 0..1}. A broken or missing file prints WARN and uses the built-in list in `fit_template.py`.

Note: these are the **old** delivery templates of `fit_template.py`. They are not the same as the template engine's `*.template.json` (5.4).

Auto pick (`--template auto`): each template gets a score = `-1.0 x syl miss - 0.3 x pattern cost + 2.0 x mood share + 1.0 x repeat match + 1.0 x energy match` (`fit_template.WEIGHTS`). The highest score wins. The printed reason line looks like: `lullaby: 7 syl/line fits 6-9 range, 3 calm words, no repeats, low energy (0.10 vs 0.1)`.

### 5.3b plan JSON (`plan{tag}.json`, `plan_from_markup{tag}.json`)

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

### 5.4 template.json (template engine, schema v1)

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

Group (canonical pattern): `{group, sections, bars, rhythm, lines}`. Built by `analyze.canonical_pattern()` - see chapter 10.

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

### 5.5 Sections override json (`analyze --sections-override FILE`)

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

### 5.6 expression.json (defaults)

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

### 5.7 MIDI lyric format (`export.write_midi`)

Format 0, one track, 480 ticks per beat, tempo from `--bpm`, track name "LyricSmith melody". For each syllable: a lyric meta event (type 0x05; skipped for `~`), note-on at `start_s`, note-off at `start_s + dur_s x gate`. Lyric text = `rom` for Tamil (romanized, e.g. `ṇam`), else `t`. Note = score note + 12 x octave, clamped 0-127. Velocity = 40 + 80 x (vol_db + 30) / 27, so -30 dB -> 40 and -3 dB -> 120.

### 5.8 LRC format (`export.write_lrc`)

```
[ti:tamil_one.txt]
[re:LyricSmith]
[00:00.00]வாழ்க்கை ஒரு பயணம்
```

One `[mm:ss.xx]` line per sung line, at its first syllable. Markup removed (`export.clean_text`). Tamil stays in Tamil script.

### 5.9 Other outputs

- `delivery{tag}.txt`: per line `LINE n`, `INPUT :`, `OUTPUT:` (markup after rules) and `- reason` lines.
- `delivery{tag}.json` (delivery.py only): per line and per word decisions.
- `plan{tag}.json`, `marked{tag}.txt`, `fit{tag}.txt` (fit_template). No renderer reads the plan JSON (PROJECT_SCAN O6).
- Template engine: `templates/NAME.template.json` + `NAME.report.txt` (analyze), `<out>.fit.txt` (fit CLI; with `sing_world --template` the fit report is printed).
- Golden check: nothing in the project (runs in a temp folder).
- `tools/debug_onsets.py`: `out/debug_onsets/WORD.png` + a printed table.

## 6. Tamil front-end

> In short: Tamil front-end v0 (lyricsmith/tamil_prosody.py): aksharas, kuril/nedil, coda type, weight, hold rules. 14 open grammar cases in TODO_TAMIL.md.

![Tamil front-end](img/tamil.png)

File: `lyricsmith/tamil_prosody.py` (stdlib only; moved from `text_frontend/tamil.py` on refactor day 1, the old path is a shim). Version 0, made on 2026-12-06 in 7 commits.

### 6.1 Splitting rules (`split_aksharas`)

- Text is normalized first: Unicode NFC, ZWJ/ZWNJ removed, one space (`normalize`).
- Letters are read as units (`_units`): **V** = a vowel-bearing unit (an independent vowel like அ, or a consonant with a vowel sign like மா, or a consonant with the inherent "a" like த), **C** = a mei (consonant with pulli, like ம்) or ஃ, **X** = anything else.
- Each V starts a new syllable.
- A C after a vowel joins the syllable before it as its **coda** (அம்மா -> அம் | மா).
- C units before the first vowel of a word join forward as onset (ஸ்ரீ stays one syllable).
- Other characters (digits, Latin) are glued to the current syllable (TODO_TAMIL #9).

### 6.2 Tags (`tag`)

| Tag | Values | Rule |
|---|---|---|
| `length` | kuril / nedil | kuril = அ இ உ எ ஒ (and the inherent a). nedil = ஆ ஈ ஊ ஏ ஐ ஓ ஔ |
| `coda` | text or None | The mei(s) after the vowel |
| `coda_type` | sonorant / stop / None | sonorant = ம ன ண ங ஞ ந ல ள ழ ர ய வ. stop = க ச ட த ப ற. A multi-mei coda is "stop" if any stop is in it. Grantha (ஷ ஸ ஜ ஹ) and ஃ = None |
| `weight` | heavy / light | heavy = nedil or any coda. light = open kuril |
| `romanized` | text | ISO-15919-style, letter by letter (no sandhi, க is always k) |

### 6.3 Hold rules (`holdable`, `hold_index`)

- **heavy_coda_hold** (config `tamil_prosody.HEAVY_CODA_HOLD = True`; CLI `--heavy-coda-hold` / `--no-heavy-coda-hold` in delivery.py and sing_world.py).
- A syllable is **holdable** if it is nedil, or (only when heavy_coda_hold is on) a kuril with a sonorant coda.
- A word's drag goes to: the last syllable if holdable; else, if the last syllable is a stop-coda kuril, the nearest earlier nedil; else (open kuril) the nearest earlier holdable syllable; none -> no hold, kept short. Same word only.
- Non-holdable Tamil syllables stay at speed level 2 or less and never get hold style, vibrato or swell.
- In sing_world, a held Tamil syllable's coda uses at most the last 15 % of the note (`TAMIL_HOLD_CODA = 0.15`). English is unchanged.
- The report explains moves, e.g. "Tamil: ணம் is kuril, no holdable syllable -> kept short".
- Template engine: `fit.wants_long` uses `holdable`, so a nedil (or kuril + sonorant coda when heavy_coda_hold is on) asks for a long slot (chapter 10).
- Expression `--gamaka`: only held nedil notes get the gamaka (chapter 8).

### 6.4 Examples (real output of the Tamil front-end, run 2026-12-07)

| Word | Split | Tags per syllable (length, coda_type, weight) | Romanized | Hold on / off |
|---|---|---|---|---|
| அம்மா | அம் \| மா | அம்: kuril, sonorant, heavy. மா: nedil, -, heavy | ammā | மா / மா |
| தமிழ் | த \| மிழ் | த: kuril, -, light. மிழ்: kuril, sonorant, heavy | tamiḻ | மிழ் / none |
| பாட்டு | பாட் \| டு | பாட்: nedil, stop, heavy. டு: kuril, -, light | pāṭṭu | பாட் / பாட் |
| கண் | கண் | கண்: kuril, sonorant, heavy | kaṇ | கண் / none |
| உள்ளம் | உள் \| ளம் | உள்: kuril, sonorant, heavy. ளம்: kuril, sonorant, heavy | uḷḷam | ளம் / none |

"Hold on / off" = which syllable `hold_index` picks with heavy_coda_hold on / off. In பாட்டு the final டு is an open kuril, so the hold moves back to the nedil பாட்.

### 6.5 Tamil end-to-end check (2026-12-07)

`tests/data/tamil_one.txt` (வாழ்க்கை ஒரு பயணம்) with `ta-IN-PallaviNeural --octave 0`: 7 notes, clip 6.06 s. Range warning printed: "sung range 285-403 Hz is outside 75-400 Hz; try --octave -1" (issue O4). With `--no-heavy-coda-hold` the report says ணம் "no holdable syllable -> kept short".

### 6.6 Writing Tamil lyrics files on Windows

Write and save Tamil lyrics files in **PyCharm** (UTF-8). Do not paste Tamil text into PowerShell 5 (for example with `echo` or `Set-Content`): PowerShell 5 breaks Tamil paste, and `Set-Content` uses the ANSI code page by default. Scripts read files as UTF-8 (BOM-safe). For ad-hoc `python -c` that prints Tamil, set `$env:PYTHONIOENCODING = "utf-8"` first.

## 7. Voice and audio

> In short: edge-tts line + WordBoundary times -> WORLD analysis -> vowel-core stretch -> new pitch -> vocal chain -> -14 LUFS / -1 dBTP master.

![Render, chain and master](img/audio.png)

All functions below are in `lyricsmith/vocal_renderer.py` and `lyricsmith/audio_mixer.py` (moved from `sing_world.py`; the old names still work through `sing_world.py`).

### 7.1 edge-tts word timing

`vocal_renderer.tts_line` sends one whole line (score words joined, markup removed) to edge-tts with `boundary="WordBoundary"`. The stream gives audio chunks and one event per word with offset and duration (100 ns units, divided by 1e7 = seconds). Audio is saved as `cache/<key>.mp3`, marks as `cache/<key>.json`, key = sha1("voice|text")[:16]. If edge-tts fails, Windows SAPI is used (no word times, warning). Default voice: `en-US-GuyNeural`.

Word borders: if the mark count equals the score word count, edge times are used (`align_words`); else words are spread by letter count (warning). Each word may run 30 ms into the next gap. Touching borders move to the quietest frame within +-30 ms (`snap_spans`).

### 7.2 WORLD resynthesis

- Analysis (`analyse`): `harvest` (f0 60-400 Hz, 5 ms frames) -> `stonemask` -> `cheaptrick` (spectral envelope sp) -> `d4c` (aperiodicity ap). Cached as `cache/<key>_world.npz`.
- **Kept** from speech: the spectral envelope (the vowel and consonant sounds = the words) and the aperiodicity (noise parts), and the real speed of consonants.
- **Replaced**: f0 (the speaking melody is thrown away), vowel length (time map), loudness, voicing inside vowel cores.
- Synthesis (`synth_line`): `pw.synthesize(f0, sp, ap, 44100, 5.0)`, one call per line, so a line is legato.

### 7.3 Vowel-core stretch

- Features per frame (`features`): low-band energy, vowel strength (300-3500 Hz minus a low-band penalty), spectral flux, flatness.
- Syllable split (`split_syllables`): find vowel peaks (`find_nuclei`), cut between them so consonants go to the syllable that spells them (`cut_between`); fallback cut in the lowest valley.
- Vowel core (`vowel_core`): grow from the peak while within 7 dB (`CORE_DROP_DB`), flux < 6, flatness < 0.5, min 15 ms.
- Time map (`map_syllable`): output frames = dur_s x gate x 200. Consonants keep speed x1.0 (may shrink to x0.3, never more than x1.3 = `CONS_CAP`). The core fills the rest. Long holds: 85 % of the time walks through the first 70 % of the core, the end plays the closing sound late. Small envelope drift keeps long vowels alive.
- With `--onset-fix on` (default) the onset consonant is **not** time-mapped at all: it is copied frame by frame (chapter 9). `map_syllable` then maps only the vowel part.

### 7.4 Pitch, vibrato, glide

- `note_midi`: note + 12 x octave + detune; scoop and fall bends.
- `transition`: pitch moves in the last 60 ms before the next vowel core (on the consonant), at least 40 ms. With `glide_from` (a jump of 3+ semitones): 80 ms slide, may go into the first third of the next vowel. Cosine shape (`bridge`).
- `add_vibrato`: only on cores with `vib_cents`; starts at `vib_delay` x duration, 0.2 s fade-in, depth grows 60 % -> 100 %, rate 5.5 Hz +- 0.3 random per note, 20 ms fade-out.
- Global drift: random, smoothed, about 1.5 cents.
- Extra: edge air (more breath at note edges), shimmer (+-0.35 dB at 3-6 Hz on notes >= 0.3 s), breath noise before lines after a gap >= 0.3 s (level -28 dB below the voice peak, whisper -22 dB).
- With `--expression on` (default) the old `add_vibrato` and the old +-1.5 cent global drift are **not** used: `pitch_curve_expr` + `expression.pitch_parts` replace them (chapter 8). Score `vib_cents` and `glide_from` at word starts are then ignored.

### 7.5 Vocal chain (`vocal_chain`), in order

| Step | Setting |
|---|---|
| High-pass | 80 Hz, 2nd-order Butterworth |
| Peaking EQ | +2 dB at 3 kHz, Q 1 |
| De-esser | 6-8 kHz band, threshold -30 dB, max cut 6 dB, attack 1 ms, release 40 ms |
| Compressor | threshold -18 dB, ratio 3:1, attack 5 ms, release 80 ms (1 ms blocks) |
| Normalize | peak 0.9 |
| Plate reverb | Freeverb style: pre-delay 20 ms, high-pass 200 Hz into reverb, 8 combs (feedback 0.84, damp 0.3), 4 all-passes, right channel +23 samples, about 1.2 s decay, 15 % wet |

### 7.6 Backing (only with `--backing`)

`audio_mixer.backing_audio`: one chord per bar (4 beats) chosen by `pick_chords` (triad that covers the most sung time, pop progression bonus, last bar = home chord). Pad (3 notes), bass on beats 1 and 3, drums: ballad = kick 1, snare 3, hat each beat; pop = kicks 1+3, snares 2+4, 8th hats; none = no drums.
With `--template` on a non-4/4 template (e.g. 12/8), main warns: "--backing plays straight 4/4 bars".

### 7.7 Mix and master (`master`)

1. Backing gain so backing loudness = voice loudness - 3 dB.
2. Gain to **-14.0 LUFS** (BS.1770-4: K-weighting, 400 ms blocks, 75 % overlap, -70 LUFS absolute gate, -10 LU relative gate).
3. `limit`: lookahead 5 ms limiter on the **true peak** (4x oversampled), ceiling **-1.0 dBTP**, up to 4 passes + final trim.
4. Loudness checked again and topped up (up to 3 passes, within 0.1 LU).
5. Output: 24-bit stereo 44.1 kHz WAV (`write_wav24`), MP3 320 kbit/s via ffmpeg (`write_mp3`), MIDI and LRC.

## 8. Expression rules

> In short: Expression phase A (expression.py + expression.json): scoop, drift, jitter, late vibrato, glides, release, breaths, dynamics, humanize, gamaka. On by default; off = old output byte for byte.

File: `expression.py` (303 lines) + `expression.json`. Used by `vocal_renderer.pitch_curve_expr`, `plan_line` / `plan_line_fix` and `render_world`. Committed in `c5428e8` (2026-12-07, "expression phase A").

- **Switch:** `--expression on` (default) / `off`. Off = none of this runs and the old random draws stay the same, so the WAV is **byte-identical** to the old output (checked: tamil_listen5 sha 5B00F8E0... before and after, PROJECT_SCAN section 10).
- **Settings:** `--expr-config PATH` (default `expression.json`); values in section 5.6.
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

## 9. Onset fix

> In short: Onset fix (default on): the onset consonant is copied 1:1 and led before the beat, only the vowel stretches, 10 ms crossfades at cuts.

![Onset fix](img/onset.png)

Code: `lyricsmith/vocal_renderer.py` (`onset_consonant` :374, `map_syllable_fix` :394, `consonant_leads` :403, `smooth_cuts` :423, `cons_glide` :443, `plan_line_fix` :648). Commit `89bf2ae` (2026-12-07). WORLD path only; the mix chain is untouched.

### 9.1 Why word starts sounded bad before

Diagnosis with `tools/debug_onsets.py` on `tests/data/tamil_listen5.txt` (5 words, 11 syllables, 80 bpm), from PROJECT_SCAN changelog:

- The onset consonant was played **on** the beat, so the vowel started **63 ms late** on average (up to **120 ms** on மா, மி). Real singers start the consonant before the beat (old issue O7).
- The scoop and the pitch move landed 30-60 ms after the beat, **inside the consonant**.
- The consonant time scale was 1.00 at 80 bpm (not squashed there).
- `edge_air` added +0.10 aperiodicity on consonants (more noise at the word start).

### 9.2 What the fix does (`--onset-fix on`, default)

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

### 9.3 Result

A/B `out\ab_onset\on.wav` / `off.wav` (PROJECT_SCAN): voiced 99 % both, -14 LUFS; eval_voice pitch error median 7.6 cents (on) vs 6.3 cents (off). The number is a little worse because `eval_voice` measures from the beat and the scoop now starts there. Judge by ear. Tests: `tests/test_onset.py`, 11/11 pass (chapter 13).

Debug a word: `.venv311\Scripts\python.exe tools\debug_onsets.py --words மா,மி` -> table + `out\debug_onsets\WORD.png`.

## 10. Template engine

> In short: Template engine v0: analyze keeps only a song's abstract skeleton (never notes or lyrics); fit puts new lyrics into it and writes a new seeded melody.

![Template engine](img/template.png)

Package: `lyricsmith/template_engine/` (`analyze.py`, `fit.py`, `schema.py`). Commits `68152b7`, `84eb6c7`, `762e672` (2026-12-07). Schema: `docs/template_schema.md` and section 5.4.

### 10.1 Copyright rule: skeleton only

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

### 10.2 analyze: reference WAV -> template.json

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
| 12. Canonical pattern | ONE slot pattern per repeat group (10.3). | `canonical_pattern` |
| 13. Energy | Mean mix dB over voiced bars, scaled 5th..95th percentile; sung sections >= 0.1. | `analyze` |
| 14. Write | Validate, write template.json + report (tempo, meter, section table, similarity matrix, group patterns, notes). | `validate`, `make_report` |

Measured (PROJECT_SCAN): `refs\fa_fa_fa.wav` (176 s): tempo 129.2, 4 beats per bar, triplet grid -> **12/8**, 95 bars, 6.16 syllables per bar; with the voice gate 12 sections (bars 0, 39, 89-94 rest, new 6-bar outro). Analyze takes about 60 s with cached stems.

### 10.3 Canonical pattern per repeat group

Repeats of a group (e.g. every pallavi) should sing the **same** rhythm. `canonical_pattern()` aligns the repeats bar by bar (bar k of every repeat). Per bar:

- slot count = the **median** count of the repeats;
- positions = the most voted cells (votes on neighbour cells only break ties, then the earlier cell);
- len = median, cut at the next slot; stress = **majority**;
- line breaks = strict majority of the repeats; lines > 16 slots are cut at the best-voted break, lines < 3 slots join the line before;
- contour = the most common shape over the repeats, range = median.

Stored as `template.groups[]`; each sung section points to it with `uses_group`. `fit` sings the group lines, so every repeat is identical (fa_fa_fa with the override: pallavi x4 identical slots + notes). The report has a "GROUP PATTERNS" block and "uses group N canonical".

### 10.4 fit: template + lyrics -> score.json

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

### 10.5 Commands

**Run from:** `Project_LyricSmith` · **venv:** `.venv311` · **expect:** analyze and fit end with `wrote` + the output paths; sing_world ends with `render time ... s | sample peak ...` and `wrote ...`

```
.venv311\Scripts\python.exe -m lyricsmith.template_engine.analyze refs\fa_fa_fa.wav -o templates\fa_fa_fa.template.json --sections-override my_sections.json
.venv311\Scripts\python.exe -m lyricsmith.template_engine.fit --template templates\fa_fa_fa.template.json --lyrics songs\ta_amma.txt -o score_amma.json
.venv311\Scripts\python.exe sing_world.py --lyrics songs\ta_amma.txt --template templates\fa_fa_fa.template.json --voice ta-IN-PallaviNeural --octave 0 --tag _amma
```

`-m` needs the project folder as the current folder (or on PYTHONPATH).

## 11. Singing voice conversion (SVC)

> In short: --renderer svc: the WORLD vocal goes through Seed-VC in .venv_svs (job.json -> result.json), one chunk per line, crossfade join, pause gate, WORLD fallback. Measured with tools/eval_svc.py, tuned with tools/sweep_svc.py (11.9). Test only.

New on 2026-12-08. **Test only** for now (licences: 11.10). The WORLD renderer stays the default and the fallback.

### 11.1 Root cause of the robotic voice

The WORLD vocal starts as **speech** from edge-tts. WORLD splits that speech into three parts: pitch (f0), spectral envelope (the colour of the voice) and noise. LyricSmith changes only the **pitch** (new melody) and the **length** (stretched vowels). The spectral envelope is copied from the speech (`vocal_renderer.synth_line`). So the voice keeps a **speaking timbre**: no singer's resonance, no singing breath. This is open item O1 in PROJECT_SCAN.

Expression, onset fix, EQ and reverb change the movement and the room. They do **not** change the timbre. So more effects are **not** the fix. The fix is a model that re-creates the sound with a singing timbre: SVC (now) or a full singing model, SVS (later).

### 11.2 The new pipeline

![SVC pipeline](img/svc.png)

| Stage | What happens | File and function |
|---|---|---|
| 1. Lyrics -> plan -> score | Same as before (chapter 2) | `delivery.build_score` or `template_engine.fit` |
| 2. WORLD vocal | Same dry vocal as `--renderer world`. It is also the **fallback** | `renderers/world.py` -> `render_world` |
| 3. Job files | `dry_world.wav` + `job.json` in `out\svc_work\<tag>\` | `SvcRenderer.render_array`, `job` |
| 4. Worker | `workers/svc_worker.py` runs in `.venv_svs`: in the background server or as a one-shot process | `renderers/job.py` `run_worker` |
| 5. Seed-VC | Converts the vocal into the voice of the reference recording. It keeps our melody (f0-conditioned) and timing | `svc_worker.run_seedvc_lib`, `SeedVC.convert` |
| 6. One chunk per line | Each lyric line is converted alone (0.25 s before, 0.35 s after). Short chunks fit in 4 GB of VRAM | `svc.line_chunks` |
| 7. Crossfade join | Line chunks overlap. The overlap gets an equal-power crossfade | `svc_worker.assemble` |
| 8. Pause gate | Where the WORLD vocal is silent (below -45 dB) for 150 ms or more, the SVC vocal is made silent too. This keeps the planned pauses clean | `svc.pause_gate` |
| 9. Back to the normal chain | Resample to 44.1 kHz, same length as the dry vocal, peak 0.9, then vocal chain + master + files | `SvcRenderer.render_array`; `lyricsmith/main.py` |

If anything fails (no `.venv_svs`, no reference voice, worker error, silent result), you get a **WARN** and the plain WORLD vocal. The song is always written. Warnings are printed at the end under "fallbacks/warnings:".

### 11.3 Renderers: `--renderer world|svc|svs`

| Renderer | What it does | Status |
|---|---|---|
| `world` (default) | edge-tts + WORLD, exactly as before. Golden check stays SAME | Works |
| `svc` | WORLD vocal + Seed-VC singing voice conversion to a reference voice | Works, test only. Slow on a GTX 1650 |
| `svs` | A real singing model that sings from notes + lyrics (DiffSinger planned) | **Placeholder**: warns "not built yet" and returns the WORLD vocal |

`--svc-engine soulx` is also accepted, but the worker answers "soulx engine not wired yet", so you get the WORLD vocal (**planned**).

### 11.4 Three environments (venvs)

| Venv | Python version | What is in it | What runs there |
|---|---|---|---|
| `.venv` | 3.14 | numpy, scipy (no pyworld) | Light scripts: make_song, delivery, fit_template, template fit, tests |
| `.venv311` | 3.11.9 | numpy, scipy, pyworld, edge-tts, soundfile (+ Demucs, librosa, torch CPU from `requirements-template.txt`) | **Main venv**: sing_world, WORLD, template analyze, prepare_voice, golden check, this guide |
| `.venv_svs` | 3.11.9 | torch 2.4.1+cu121, torchaudio, transformers, Seed-VC needs (`requirements-svs.txt`, 95 pinned) | Only `workers/svc_worker.py` |

**Why separate?** torch with CUDA is big (about 3 GB) and needs its own package versions. In `.venv311` it could break pyworld, Demucs or the golden output. So it lives alone. torch 2.4.0 did not work here (its `fbgemm.dll` needs `libomp140.x86_64.dll`, which Windows does not have), so 2.4.1 is pinned.

**Rule: never install heavy packages (CUDA torch, Seed-VC needs) into the main venvs** (`.venv311`, `.venv`).

The two sides talk only through files:

| File | Written by | Keys |
|---|---|---|
| `job.json` | main side (`SvcRenderer.job`) or `sweep_svc.make_job` | `task`, `engine`, `in_wav`, `out_wav`, `ref_wav`, `f0_condition` (true), `auto_f0_adjust` (false), `semitone`, `steps`, `sr_hint`, `chunks` (one [start, end] per line); optional `cfg_rate` (default 0.7) and `length_adjust` (default 1.0), sweep extras `setting`, `score_chunks`, `gated_wav` (4.29) |
| `result.json` | worker (`run_job`) | `ok`, `error`, `seconds`, `model`, `device`, `chunks` (time, RTF, peak VRAM per line), `warnings`, `peak_vram_mb`, `peak_vram_reserved_mb`, `fp16`, `load_s`, `convert_s`, `cfg_rate`, `length_adjust` |

Settings (flag first, then `.env`): `SVS_PYTHON` (default `.venv_svs\Scripts\python.exe`), `SEEDVC_DIR` (default `external\seed-vc`), `SVC_REF_WAV` (default reference voice). Models (2.37 GB) are in `external\seed-vc\checkpoints` and download on the first run.

### 11.5 Voice reference workflow

1. Drop a voice file into `input_voice_data\` (mp3, m4a, wav or flac). The folder is git-ignored. Test only.
2. Run `tools\prepare_voice.py --in FILE --name NAME` in `.venv311`. Add `--demucs` if the file has music: then the vocal is split out first (CPU, a few minutes).
3. It writes into `voices\`:

| File | What it is |
|---|---|
| `NAME_ref.wav` | The chosen 10-30 s piece: mono, 44.1 kHz, -20 LUFS. This is the reference voice |
| `NAME_candidates\1.wav`, `2.wav`, `3.wav` | The 3 best pieces (1 = same as `NAME_ref.wav`) |
| `NAME_full.wav` | The whole cleaned file (for listening) |
| `NAME_info.json` | The report, saved. Licence is set to "unknown - test only" |

The printed report, line by line:

| Field | Meaning | Good value |
|---|---|---|
| music detected / clean vocal (score, threshold 0.45) | Mean of 5 signs of music (beat, bass, high hiss, always busy, unvoiced share). 0.45 or more = music | clean vocal, score well below 0.45. If music: use `--demucs` |
| voiced | Share of the chosen piece where someone sings | 0.8 or more |
| pitch lo-hi Hz (notes), median | The voice's range and centre. SVC uses the median to warn about a pitch gap (11.6) | Near the song's range |
| loudness A -> B LUFS, true peak | Before / after the -20 LUFS normalize | true peak <= -1 dBTP |
| clipping (source `clipped_frames_pct`, WARN) | Frames where the source hits full scale. Clipping is distortion that SVC copies | 0 % |
| cand 1-3: score, voiced, jitter, snr | Why each candidate was picked | high voiced + snr, low jitter |
| confidence | high / medium / low. Low if the music check is close, the file is short, music was not split, or clipping was found | high |

**How to pick a candidate:** listen to `1.wav`, `2.wav`, `3.wav`. Take the one with the most steady, clear, dry singing. If it is not 1: copy it over `NAME_ref.wav`, or pass it with `--svc-ref voices\NAME_candidates\2.wav`. Note: `NAME_info.json` keeps the pitch numbers of candidate 1, and with `--svc-ref` the pitch check (11.6) only runs if a matching `_info.json` sits next to the file.

**Tips for a good reference:** a dry, clean vocal (no music, no reverb, no echo). 10-30 s of singing, not speech. Peaks around -6 dB when you record. No clipping. Same singer all the time. The voice's range should be near the song's range.

### 11.6 SVC flags (sing_world.py / python -m lyricsmith.main)

| Flag | Default | Meaning |
|---|---|---|
| `--renderer svc` | world | Turn SVC on |
| `--voice-name NAME` | - | Use `voices\NAME_ref.wav` (+ `NAME_info.json` for the pitch check). Missing = stop with a list of the voices you have |
| `--svc-ref PATH` | `SVC_REF_WAV` | Any 10-30 s wav as the reference. Wins over `--voice-name` |
| `--svc-steps N` | 15 | Diffusion steps. More = slower, maybe cleaner (30-50). 15 fits a 4 GB GPU |
| `--svc-semitone N` | 0 | Move the converted melody N semitones (whole numbers) |
| `--octave N` | -1 | Move the whole score N octaves (also for WORLD). -1 = male range, 0 = female range |
| `--svc-server auto/start/off` | auto | auto = use a running worker if there is one; start = start one if needed; off = one-shot process (loads the models every time) |
| `--svc-engine seed-vc/soulx` | seed-vc | soulx = not wired yet (**planned**) |

**Pitch gap advice.** Seed-VC keeps our melody. If the song sits far from the reference voice's own range, the voice sounds strained. The code compares the voice's median note (`NAME_info.json`) with the song's median note. If they are more than 5 semitones apart you get `WARN svc pitch: ... Suggest --svc-semitone N`. At 9 semitones or more it also suggests an `--octave`. Example from the A/B test: voice centre MIDI 56.2, Tamil song 65.0 -> hint -9 st. Prefer `--octave` for big gaps (the score moves, WORLD and SVC both follow), `--svc-semitone` for small ones.

**Background worker.** Loading the models takes about 80-120 s. With `--svc-server start` a worker starts in the background and keeps them loaded. The next render skips the load. It writes a heartbeat to `out\svc_work\server\alive.json` and exits by itself 30 minutes after the last job. Stop it now with `.venv_svs\Scripts\python.exe workers\svc_worker.py --stop`. If the server is gone or too slow, you get a WARN and the WORLD vocal.

### 11.7 Hardware notes (GTX 1650, 4 GB)

- Close browsers, Discord and games before a run. They take VRAM.
- Check free VRAM first: `nvidia-smi` (look at "Memory-Usage").
- Peak VRAM measured: about 2.35 GB allocated (2340-2353 MB), 2.4-2.6 GB reserved (15 steps, fp16).
- Speed: about **40-60 s per line** to convert (RTF 10-16 = 10-16 s of work per 1 s of audio). Model load about **78 s, once** with the server (about 120 s in a one-shot run).
- A 4-line song took about 3 minutes (183.7 s Tamil, 179.3 s English) after the load.
- **Sweep (2026-12-09, English song, 19.1 s of audio, 4 lines):** convert time per setting 102-305 s, i.e. **26-76 s per line**. It grows with the steps (15 / 25 / 30 steps: about 38 / 61 / 75 s per line with 1 line per chunk) and drops with 2 lines per chunk (15 / 25 / 30 steps: 26 / 40 / 48-55 s per line). Peak VRAM 2355-2402 MB allocated (2 lines per chunk uses about 40 MB more). All 24 settings: 4676 s of converting, **79.8 min** wall time including one model load (110 s). No OOM, no CPU fallback.
- **Eval** (`tools/eval_svc.py --sweep`: raw + gated file of 24 settings, the dry vocal once, the ceiling file): 394.7 s, peak VRAM 978 MB.
- **Out of memory (OOM) fallback order**, per line: 1) half the steps (minimum 5), 2) cut the chunk in two at its quietest point (only chunks longer than 4 s), 3) move to CPU (very slow) + WARN, 4) error -> WORLD vocal.

### 11.8 Commands (copy-paste)

Start in the project folder (`Project_LyricSmith`). sing_world writes its files into the **current folder**, so the renders `cd` into `out\ab` or `out\full` first and use `..\..\` paths. Each command is **one line**: the PDF wraps long lines, so copy from `docs\LyricSmith_Guide.md` if a paste breaks.

Prepare a reference voice (`.venv311`):

**Run from:** `Project_LyricSmith` · **venv:** `.venv311` · **expect:** the report, `confidence high/medium/low`, then `wrote    voices\test2_ref.wav, voices\test2_candidates\1..3.wav,`

```
.venv311\Scripts\python.exe tools\prepare_voice.py --in input_voice_data\song1.mp3 --name test2
.venv311\Scripts\python.exe tools\prepare_voice.py --in input_voice_data\song1.mp3 --name test2 --demucs
```

A/B render, WORLD vs SVC, one Tamil test line:

**Run from:** `Project_LyricSmith` (the block moves into `out\ab`) · **venv:** `.venv311` (+ `.venv_svs` started for you) · **expect:** `render time ... s | sample peak ... dBFS ...` and `wrote ...sing_world_ta_svc.wav ...`; a fallback prints `fallbacks/warnings:`

```
New-Item -ItemType Directory -Force out\ab; cd out\ab
..\..\.venv311\Scripts\python.exe ..\..\sing_world.py --lyrics ..\..\samples\poc_ta.txt --voice ta-IN-PallaviNeural --octave 0 --tag _ta_world
..\..\.venv311\Scripts\python.exe ..\..\sing_world.py --lyrics ..\..\samples\poc_ta.txt --voice ta-IN-PallaviNeural --octave 0 --renderer svc --voice-name test2 --svc-server start --tag _ta_svc
cd ..\..
```

Full song (Tamil, then English), with the background worker:

**Run from:** `Project_LyricSmith` (the block moves into `out\full`) · **venv:** `.venv311` · **expect:** as above, per song

```
New-Item -ItemType Directory -Force out\full; cd out\full
..\..\.venv311\Scripts\python.exe ..\..\sing_world.py --lyrics ..\..\songs\ta_amma.txt --voice ta-IN-PallaviNeural --octave 0 --renderer svc --voice-name test2 --svc-server start --tag _ta_svc
..\..\.venv311\Scripts\python.exe ..\..\sing_world.py --lyrics ..\..\mine.txt --voice en-US-GuyNeural --octave -1 --renderer svc --voice-name test2 --svc-server auto --tag _en_svc
cd ..\..
```

Listen (opens your default player):

**Run from:** `Project_LyricSmith` · **venv:** none · **expect:** your audio player opens

```
start out\ab\sing_world_ta_world.wav
start out\ab\sing_world_ta_svc.wav
```

Stop the background worker, check nothing else changed, run the tests:

**Run from:** `Project_LyricSmith` · **venv:** as written per line · **expect:** `stop requested` / `no server running`; nvidia-smi table; `SAME`; each test file ends `N/N passed`

```
.venv_svs\Scripts\python.exe workers\svc_worker.py --stop
nvidia-smi
.venv311\Scripts\python.exe tools\check_golden.py
.venv311\Scripts\python.exe tests\test_svc_voice.py
.venv311\Scripts\python.exe tests\test_renderers.py
.venv311\Scripts\python.exe tests\test_prepare_voice.py
.venv\Scripts\python.exe tests\test_svc_voice.py
.venv\Scripts\python.exe tests\test_renderers.py
.venv\Scripts\python.exe tests\test_prepare_voice.py
```

The other 7 test files run the same way (chapter 13). The SVC tests use a fake Seed-VC: no GPU and no torch needed. Measuring and the settings sweep: 4.28, 4.29 and 11.9.

### 11.9 Results (2026-12-09)

Names used: Part A "voice match" = `spk_sim`, "clear words" = 1 - `WER` (English) or 1 - `CER` (Tamil), "melody kept" = `pitch` within 0.5 st / 100. All files: TEST ONLY (voice test2, licence unknown).

**History: first tests (2026-12-08)**

| Test | Where | What | Result |
|---|---|---|---|
| A/B | `out\ab\` | 1 English line (mine.txt line 1, Guy, octave -1) + 1 Tamil line (poc_ta.txt, Pallavi, octave 0), WORLD vs SVC, voice test2, seed 1 | Melody kept: median pitch difference WORLD -> SVC -0.05 st (en), -0.02 st (ta). Peak VRAM 2340 MB. About 65 s per 4 s line (one-shot, before the server) |
| Full songs | `out\full\` | songs\ta_amma.txt (Pallavi, octave 0) + mine.txt (Guy, octave -1), 4 lines each, server | Melody (pitch tracker of 2026-12-08, PROJECT_SCAN; the RMVPE numbers below are a later, different measurement): median difference 0.00 st; **91 % / 95 %** of frames within half a semitone. Pauses kept: silent frames agree **99 % (en) / 97 % (ta)**. 41-59 s per line, model load 78 s once |

**Owner's verdict (by ear):** Tamil SVC sounds good. It is a big improvement over the WORLD voice. The voice match is not 100 %: Seed-VC is zero-shot (it never trained on this voice) and the reference test2 has clipping (1.79 % of frames).

Both folders hold a `README_TEST_ONLY.txt`: the SVC files use voice test2 (licence unknown). Never publish or share them.

**Before / after SVC, full songs** (`out/eval/eval_full.json`, 2026-12-09 18:06, raw Seed-VC output, 15 steps, cfg 0.7, 1 line per chunk). Run from `Project_LyricSmith`, venv `.venv_svs`, expect `wrote ...eval_full.json`:

```
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag full --job out\svc_work\ta_svc\job.json --score out\full\score_ta_svc.json --job out\svc_work\en_svc\job.json --score out\full\score_en_svc.json --extra voices\test2_candidates\2.wav
```

| File | spk_sim | WER / CER | pitch median | pitch in 0.5 st |
|---|---|---|---|---|
| Tamil WORLD (dry) | 0.356 | CER 0.627 | base | base |
| Tamil SVC (raw) | 0.557 | CER 0.863 | 0.00 st | 98.4 % |
| English WORLD (dry) | 0.402 | WER 0.130 | base | base |
| English SVC (raw) | 0.733 | WER 0.304 | 0.00 st | 94.2 % |
| Ceiling: test2 candidate 2 vs `test2_ref.wav` | 0.939 | - | - | - |
| Ceiling: test2 candidate 1 vs `test2_ref.wav` (`eval_ceiling.json`) | 0.845 | - | - | - |

**Speaker ceiling.** Candidate 2 is another 10 s piece of the same singer, from the same source file. Scored against the reference it gets 0.939: that is what "the same person" scores with this encoder and this reference. So an SVC score is best read as a share of 0.939: English SVC 0.72-0.76 = 77-81 % of the ceiling, the dry WORLD voice 0.40 = 43 %. Candidate 1 scores lower (0.845) because it is a different part of the song; the ceiling itself moves with the material. Both pieces come from the same recording as the reference, so the ceiling may be optimistic.

**Sweep, English song** (`out/eval/eval_sweep_en_svc.json` 2026-12-09 19:44, `out/eval/sweep_en_svc.md`, `out/sweep/en_svc/*/result.json`). 24 settings, 4 lines / 23 words, 19.1 s of audio. Ranked by gated WER, then speaker, then time. "s per line" = convert_s / 4. **PASS** = close match (WER <= 0.18 and speaker >= 0.65). Commands: 4.29.

| # | setting | steps | cfg | lines/chunk | WER gated | WER raw | speaker (spk_sim) | pitch in 0.5 st | s per line | peak VRAM MB | close match |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `s30_c0.9_k1` | 30 | 0.9 | 1 | 0.087 | 0.087 | 0.757 | 95.7 % | 74 | 2364 | PASS |
| 2 | `s30_c0.7_k1` | 30 | 0.7 | 1 | 0.130 | 0.130 | 0.754 | 95.9 % | 73 | 2364 | PASS |
| 3 | `s25_c0.9_k2` | 25 | 0.9 | 2 | 0.130 | 0.130 | 0.736 | 94.7 % | 40 | 2398 | PASS |
| 4 | `s15_c0.7_k1` | 15 | 0.7 | 1 | 0.130 | 0.130 | 0.720 | 96.0 % | 38 | 2355 | PASS |
| 5 | `s30_c0.9_k2` | 30 | 0.9 | 2 | 0.130 | 0.130 | 0.711 | 94.0 % | 55 | 2402 | PASS |
| 6 | `s25_c0.7_k1` | 25 | 0.7 | 1 | 0.174 | 0.174 | 0.763 | 96.0 % | 61 | 2361 | PASS |
| 7 | `s25_c0.9_k1` | 25 | 0.9 | 1 | 0.174 | 0.174 | 0.755 | 95.5 % | 62 | 2361 | PASS |
| 8 | `s15_c0.9_k2` | 15 | 0.9 | 2 | 0.174 | 0.174 | 0.735 | 95.4 % | 26 | 2390 | PASS |
| 9 | `s30_c0.5_k2` | 30 | 0.5 | 2 | 0.174 | 0.174 | 0.729 | 93.3 % | 48 | 2402 | PASS |
| 10 | `s30_c0.7_k2` | 30 | 0.7 | 2 | 0.174 | 0.174 | 0.728 | 94.7 % | 53 | 2402 | PASS |
| 11 | `s30_c0.5_k1` | 30 | 0.5 | 1 | 0.174 | 0.174 | 0.725 | 94.8 % | 76 | 2364 | PASS |
| 12 | `s15_c0.3_k2` | 15 | 0.3 | 2 | 0.174 | 0.174 | 0.709 | 94.7 % | 26 | 2390 | PASS |
| 13 | `s15_c0.5_k1` | 15 | 0.5 | 1 | 0.174 | 0.217 | 0.708 | 94.9 % | 38 | 2355 | PASS |
| 14 | `s25_c0.5_k2` | 25 | 0.5 | 2 | 0.174 | 0.174 | 0.693 | 94.2 % | 40 | 2398 | PASS |
| 15 | `s15_c0.5_k2` | 15 | 0.5 | 2 | 0.217 | 0.217 | 0.706 | 96.7 % | 26 | 2390 | no |
| 16 | `s15_c0.7_k2` | 15 | 0.7 | 2 | 0.217 | 0.217 | 0.695 | 95.0 % | 26 | 2390 | no |
| 17 | `s15_c0.3_k1` | 15 | 0.3 | 1 | 0.217 | 0.130 | 0.693 | 95.3 % | 43 | 2355 | no |
| 18 | `s25_c0.3_k1` | 25 | 0.3 | 1 | 0.261 | 0.217 | 0.728 | 94.0 % | 63 | 2361 | no |
| 19 | `s15_c0.9_k1` | 15 | 0.9 | 1 | 0.261 | 0.174 | 0.719 | 94.8 % | 38 | 2355 | no |
| 20 | `s25_c0.3_k2` | 25 | 0.3 | 2 | 0.261 | 0.174 | 0.713 | 94.6 % | 40 | 2398 | no |
| 21 | `s25_c0.5_k1` | 25 | 0.5 | 1 | 0.304 | 0.304 | 0.743 | 96.3 % | 61 | 2361 | no |
| 22 | `s25_c0.7_k2` | 25 | 0.7 | 2 | 0.348 | 0.348 | 0.722 | 94.4 % | 40 | 2398 | no |
| 23 | `s30_c0.3_k2` | 30 | 0.3 | 2 | 0.348 | 0.348 | 0.698 | 93.9 % | 48 | 2402 | no |
| 24 | `s30_c0.3_k1` | 30 | 0.3 | 1 | 0.391 | 0.391 | 0.735 | 95.4 % | 76 | 2364 | no |
| - | dry WORLD (base) | - | - | - | 0.130 | - | 0.402 | base | - | - | - |

![Sweep: every setting](img/sweep.png)

What the table says:

- **14 of 24 settings PASS.** All 24 keep the melody (93-97 % of frames within 0.5 st) and all reach speaker 0.69-0.76.
- **Best 3:** 1) `s30_c0.9_k1`: WER 0.087 (2 of 23 words wrong), speaker 0.757, 74 s per line. 2) `s30_c0.7_k1`: WER 0.130, speaker 0.754, 73 s per line. 3) `s25_c0.9_k2`: WER 0.130, speaker 0.736, 40 s per line.
- The renderer default today, `s15_c0.7_k1`, is 4th: WER 0.130, speaker 0.720, 38 s per line. Rank 1 is one word better and 2x slower.
- cfg 0.3 is the worst group (WER 0.17-0.39). Higher cfg (0.7-0.9) tends to be clearer.
- **Noise:** WER moves in steps of 1/23 = 0.043. The same setting `s15_c0.7_k1` scored WER 0.304 (7 words) in `eval_full` and 0.130 (3 words) here; Seed-VC sampling differs per run. Differences of one word are not significant. A longer test song (or several seeds) is needed before a firm choice.
- **Gated vs raw:** for 19 of 24 settings the pause gate changes nothing. For 5 settings it changes the WER (e.g. `s15_c0.3_k1`: raw 0.130 -> gated 0.217): with less audio, whisper words a line differently. The rank uses gated numbers, because that is closer to what the renderer writes.
- Every converted version hears line 2 "Footsteps dance" as "But steps dance".

**Tamil check of the best 3** (`out/eval/eval_sweep_ta_svc.json` 2026-12-09, `out/eval/sweep_ta_svc.md`, `out/sweep/ta_svc/*/result.json`). Song `songs\ta_amma.txt`, 4 lines, 14.6 s, the English best 3 plus the renderer default `s15_c0.7_k1` for comparison. Ranked by gated CER. The close-match rule is for WER only, so "n/a (CER)". Run from `Project_LyricSmith`; venv `.venv_svs` for run and eval, `.venv311` for gate and report; expect `[4/4] ... ok=True` and `wrote ...sweep_ta_svc.md`:

```
.venv_svs\Scripts\python.exe tools\sweep_svc.py run --song ta_svc --only s30_c0.9_k1,s30_c0.7_k1,s25_c0.9_k2,s15_c0.7_k1
.venv311\Scripts\python.exe tools\sweep_svc.py gate --song ta_svc
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag sweep_ta_svc --sweep out\sweep\ta_svc --score out\full\score_ta_svc.json --lang ta --extra voices\test2_candidates\2.wav
.venv311\Scripts\python.exe tools\sweep_svc.py report --song ta_svc
```

| # | setting | steps | cfg | lines/chunk | CER gated | CER raw | speaker (spk_sim) | pitch in 0.5 st | s per line | peak VRAM MB | close match |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `s25_c0.9_k2` | 25 | 0.9 | 2 | 0.569 | 0.569 | 0.588 | 99.0 % | 37 | 2384 | n/a (CER) |
| 2 | `s30_c0.9_k1` | 30 | 0.9 | 1 | 0.588 | 0.588 | 0.635 | 98.4 % | 72 | 2358 | n/a (CER) |
| 3 | `s15_c0.7_k1` | 15 | 0.7 | 1 | 0.686 | 0.686 | 0.529 | 98.3 % | 44 | 2350 | n/a (CER) |
| 4 | `s30_c0.7_k1` | 30 | 0.7 | 1 | 2.157 | 2.157 | 0.621 | 97.9 % | 74 | 2358 | n/a (CER) |
| - | dry WORLD (base) | - | - | - | 0.627 | - | 0.356 | base | - | - | - |

- **Both cfg 0.9 settings beat the default on Tamil too:** `s25_c0.9_k2` CER 0.569 and `s30_c0.9_k1` CER 0.588, against 0.686 for `s15_c0.7_k1` and 0.627 for the dry WORLD vocal. Speaker 0.59-0.64 (63-68 % of the ceiling), against 0.53 for the default.
- **`s30_c0.7_k1` CER 2.157 is a whisper failure, not a voice failure:** on line 2 whisper wrote 119 letters for a 12-letter line (a repeat loop), CER 7.5 on that line; its other lines (0.57-0.81) are like the others. Treat this row's CER as invalid.
- **No Tamil setting reaches speaker 0.65.** Tamil speaker numbers are lower than English for every setting (also the dry vocal: 0.356 vs 0.402).
- Melody kept 97.9-99.0 %. 37-74 s per line, peak VRAM 2350-2384 MB, 914 s of converting for the 4 settings.
- whisper-small is weak on Tamil: compare rows only; a Tamil listener must confirm (M6).

**Which settings pass, both songs:** English: 14 of 24 PASS, including all of the best 3. Tamil: no PASS rule (CER); on clarity the two cfg 0.9 settings are best and the default is worst of the valid rows. **Candidates for the default:** `s30_c0.9_k1` (best English, 2nd Tamil, about 73 s per line) and `s25_c0.9_k2` (3rd English, best Tamil, about 38 s per line, half the time).

**Chosen default: pending.** The owner chooses by ear from the best 3 (18). Until then the renderer keeps 15 steps / cfg 0.7 / 1 line per chunk, and `--renderer svc` has no flag for cfg yet (**planned**).

### 11.10 Licences and legal

| Item | Licence | What it means for us |
|---|---|---|
| Seed-VC code | GPL-3.0 | Private use OK. If `svc_worker.py` is ever shared, it must be GPL-3.0 too |
| Seed-VC singing model (DiT f0 44k) | GPL-3.0 tag; **training data licence not stated** | **Test only / non-commercial until checked** |
| whisper-small | Apache-2.0 | OK |
| BigVGAN 44 kHz | MIT | OK |
| RMVPE | MIT | OK |
| CAMPPlus | Apache-2.0 | OK |
| torch / torchaudio | BSD | OK |
| Reference voice test2 (`voices\test2_ref.wav`, from `input_voice_data\song1.mp3`) | **Unknown** | Local test only. Never publish anything made with it |

Rules:

- For anything published: use **your own voice** (`voices\me_ref.wav`) or a singer who agreed in writing. No cloning of other singers.
- Song use (commercial or not): **not decided yet**. Non-commercial parts are marked in `LICENSES_MODELS.md`.
- Never commit voice files, `input_voice_data\`, `voices\`, `external\` or renders (all git-ignored).

## 12. How to run

> In short: Setup of the three venvs, which venv runs what, every CLI flag of sing_world / lyricsmith.main, template and other scripts, copy-paste examples.

### 12.1 Setup from zero (Windows, PowerShell, no admin)

**Run from:** `Project_LyricSmith` · **venv:** none yet (the `py` launcher makes it) · **expect:** pip ends with `Successfully installed ...`; `ffmpeg -version` prints its version

```
py -3.11 -m venv .venv311
.venv311\Scripts\python.exe -m pip install -r requirements.txt
.venv311\Scripts\python.exe -m pip install -r requirements-template.txt   (only for template analyze)
winget install Gyan.FFmpeg          (optional, for MP3; open a NEW terminal after)
ffmpeg -version
```

Only for SVC (chapter 11), a third venv. Follow the header of `requirements-svs.txt` (install steps + Seed-VC clone into `external\seed-vc`); the models (about 2.4 GB) download on the first run:

**Run from:** `Project_LyricSmith` · **venv:** none yet · **expect:** `Successfully installed ...`; git prints `Cloning into 'external\seed-vc'...`

```
py -3.11 -m venv .venv_svs
.venv_svs\Scripts\python.exe -m pip install -r requirements-svs.txt
git clone --depth 1 https://github.com/Plachtaa/seed-vc external\seed-vc
```

Python 3.11 is needed because `pyworld` has no Python 3.14 Windows wheel. edge-tts needs internet the first time a line is sung; after that `cache/` is used. The old `.venv` (Python 3.14) runs the non-WORLD scripts (make_song, delivery, fit_template, template fit).

For this guide only (not used by the project): reportlab 5.1.3, matplotlib 3.11.2, uharfbuzz 0.57.0, pymupdf 2.2 (`docs/requirements-docs.txt`).

**Windows notes:** outputs go to the **current folder**: run from `out\` with `..\script.py` so the project root stays clean. Write Tamil lyrics files in **PyCharm** - PowerShell 5 breaks Tamil paste. PowerShell 5.1 has no `&&`: use `cmdA; if ($?) { cmdB }`.

### 12.1b Which venv runs what (checked 2026-12-08)

`.venv_svs` runs only `workers/svc_worker.py` (started for you by `--renderer svc`, or by hand for `--stop`). Everything else uses the two venvs below.

| Script | .venv311 (Python 3.11) | .venv (Python 3.14) |
|---|---|---|
| `sing_world.py`, `python -m lyricsmith.main` | **yes - BEST VOICE** (+ `--renderer svc`) | no (needs pyworld) |
| `tools/prepare_voice.py` | yes (WORLD pitch, `--demucs`) | not checked for this guide (its tests pass; pitch falls back to autocorrelation) |
| tests `test_renderers`, `test_svc_voice`, `test_prepare_voice` | yes | yes |
| `sing_voice.py` | yes, WORLD shifter (better) | yes, phase vocoder fallback |
| `fit_template.py` (+ `--sing`) | yes (WORLD shifter) | yes (vocoder) |
| `delivery.py`, `make_song.py`, `export.py` | yes | yes |
| `python -m lyricsmith.template_engine.fit` | yes | yes |
| `python -m lyricsmith.template_engine.analyze` | yes (needs `requirements-template.txt`) | no |
| `eval_voice.py`, `tools/check_golden.py`, `tools/debug_onsets.py` | yes | no |
| `docs/build_guide.py` (this PDF) | yes | no |

The delivery path in both venvs (run from `out\`):

**Run from:** `Project_LyricSmith\out` · **venv:** as written per line (`.venv311` or `.venv`) · **expect:** fit_template: `wrote plan_f1.json marked_f1.txt fit_f1.txt` + a `sing it:` line; sing_voice: `wrote sing_f1.wav`; sing_world: `wrote ...`

```
..\.venv311\Scripts\python.exe ..\fit_template.py --list
..\.venv311\Scripts\python.exe ..\fit_template.py --lyrics ..\sing.txt --template auto --tag _f1
..\.venv311\Scripts\python.exe ..\sing_voice.py --lyrics marked_f1.txt --auto off --bpm 66 --scale pentatonic --tag _f1
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics marked_f1.txt --auto off --bpm 66 --scale pentatonic --tag _f1
..\.venv311\Scripts\python.exe ..\fit_template.py --lyrics ..\sing.txt --sing --tag _f2
..\.venv311\Scripts\python.exe ..\fit_template.py --markup-to-plan marked_f1.txt
..\.venv\Scripts\python.exe ..\fit_template.py --lyrics ..\sing.txt --sing --shifter vocoder --tag _f3
..\.venv\Scripts\python.exe ..\delivery.py --lyrics ..\sing.txt --bpm 80 --tag _s1
..\.venv\Scripts\python.exe ..\make_song.py --lyrics ..\japan.txt --bpm 90 --tag _x
```

Use the `--bpm` and `--scale` that `fit_template.py` prints in its "sing it:" line (above: the `lullaby` template picked for sing.txt = 66 bpm, pentatonic). All lines above were run on 2026-12-08 and finished with exit code 0.

### 12.2 sing_world.py / python -m lyricsmith.main (best renderer, .venv311 only)

Both commands take the same flags (`lyricsmith/main.py:28`).

| Flag | Default | Meaning | Example |
|---|---|---|---|
| `--lyrics PATH` | sing.txt | Lyrics file | `--lyrics ..\sing.txt` |
| `--bpm N` | 80 (with `--template`: template tempo) | Tempo; with `--template` it overrides the template tempo | `--bpm 70` |
| `--scale` | minor | minor / major / pentatonic | `--scale major` |
| `--seed N` | 1 | Random seed (wiggle, detune, drift, vibrato, breath, expression) | `--seed 7` |
| `--tag STR` | "" | Output name suffix | `--tag _w1` |
| `--auto on/off` | on | Auto rules | `--auto off` |
| `--voice NAME` | en-US-GuyNeural | edge-tts voice; `list` or `list:en-US` prints voices | `--voice ta-IN-PallaviNeural` |
| `--backing` | off | Add chords, bass, drums | `--backing` |
| `--beat` | ballad | pop / ballad / none | `--beat pop` |
| `--formant X` | 0.0 | -0.15..0.15, darker / brighter (clipped) | `--formant 0.05` |
| `--octave N` | -1 | Octave shift of the score (-1 = male range) | `--octave 0` |
| `--wiggle X` | 0.2 | Chance a note moves one scale step (0 = off) | `--wiggle 0` |
| `--split-test "w1 w2"` | - | Print syllable splits, no song | `--split-test "moonlight little"` |
| `--dump-syllables` | - | Print syllable rows, no audio | `--dump-syllables` |
| `--heavy-coda-hold` / `--no-heavy-coda-hold` | on | Tamil kuril + sonorant coda may hold | `--no-heavy-coda-hold` |
| `--expression on/off` | on | Expression phase A rules (chapter 8); off = old output exactly | `--expression off` |
| `--gamaka` | off | Gamaka on held nedil notes (needs expression on) | `--gamaka` |
| `--expr-config PATH` | expression.json | Expression settings file | `--expr-config my_expr.json` |
| `--onset-fix on/off` | on | Onset fix (chapter 9); off = old output exactly | `--onset-fix off` |
| `--template PATH` | - | Fit the lyrics into a template.json (chapter 10) | `--template templates\fa_fa_fa.template.json` |
| `--layout` | compact | With `--template`: compact / full | `--layout full` |
| `--renderer` | world | world / svc / svs (chapter 11.3) | `--renderer svc` |
| `--voice-name NAME` | - | SVC: reference `voices\NAME_ref.wav` | `--voice-name test2` |
| `--svc-ref PATH` | `SVC_REF_WAV` | SVC: any reference wav (wins over `--voice-name`) | `--svc-ref voices\me_ref.wav` |
| `--svc-steps N` | 15 | SVC diffusion steps | `--svc-steps 30` |
| `--svc-semitone N` | 0 | SVC: move the converted melody N semitones | `--svc-semitone -2` |
| `--svc-server` | auto | SVC: auto / start / off (background worker, 11.6) | `--svc-server start` |
| `--svc-engine` | seed-vc | seed-vc / soulx (soulx not wired yet) | `--svc-engine seed-vc` |

Writes `sing_world{tag}.wav/.mp3/.mid/.lrc`, `score{tag}.json`, `delivery{tag}.txt`. Prints sung range, expression counts, render time, sample peak, true peak, LUFS, warnings.

### 12.3 Template engine commands

| Command | Flags |
|---|---|
| `python -m lyricsmith.template_engine.analyze WAV` | `-o/--out PATH` (required), `--report PATH`, `--bpm-hint F`, `--no-demucs`, `--pitch crepe/pyin`, `--subdiv auto/2/3/4`, `--repeat-threshold F`, `--sections-override FILE` |
| `python -m lyricsmith.template_engine.fit` | `--template PATH` (required), `--lyrics PATH` (required), `-o/--out` (score.json), `--seed 1`, `--scale`, `--layout compact/full`, `--auto on/off`, `--bpm N`, `--report PATH` (default `<out>.fit.txt`) |

### 12.4 Other scripts

| Script | Flags | Writes |
|---|---|---|
| `make_song.py` | `--lyrics` (lyrics.txt) `--bpm` (90) `--scale` `--seed` `--plain` (all tricks off) `--off a,b` (tricks off) `--tag` `--beat` (pop) `--no-backing` `--stems` | `score{tag}.json`, `preview{tag}.wav` (+ stems) |
| `delivery.py` | `--lyrics` `--bpm` `--scale` `--seed` `--tag` `--auto` `--backing` `--beat` `--wiggle` `--dump-syllables` `--heavy-coda-hold/--no-heavy-coda-hold` | `score`, `delivery.txt/.json`, `preview.wav` |
| `sing_voice.py` | `--lyrics` `--bpm` `--scale` `--seed` `--tag` `--auto` `--engine edge/sapi/espeak` `--voice` `--shift N` `--depth X` `--backing` `--beat` `--list-voices` `--shifter auto/vocoder/world` `--wiggle` | `sing{tag}.wav`, `score`, `delivery.txt` |
| `fit_template.py` | `--lyrics` `--template auto/<id>` `--list` `--markup-to-plan FILE` `--bpm` `--scale` `--seed` `--tag` `--sing` `--engine` `--voice` `--shift` `--depth` `--backing` `--beat` `--shifter` | `plan`, `marked`, `fit` (+ `sing` with `--sing`) |
| `export.py` | `score` (positional) `--bpm` (80) `--octave` (0) | `.mid` + `.lrc` next to the json |
| `eval_voice.py` | `wav score` (positional) `--octave` (-1) `--frames a,b` `--voice` | prints one result line |
| `config.py` | none | prints which keys are set (never values) |
| `tools/check_golden.py` | `--make` (rewrite golden; only on purpose) | prints SAME / DIFFERENT |
| `tools/debug_onsets.py` | `--words W1,W2` `--lyrics FILE` `--out DIR` (out\debug_onsets) `--octave N` (-1) | table + PNGs |
| `tools/prepare_voice.py` | `--in FILE` `--name NAME` (both required) `--out-dir` (voices) `--min-s` (10) `--max-s` (30) `--target-lufs` (-20) `--demucs` | `voices/NAME_ref.wav`, `NAME_candidates/`, `NAME_full.wav`, `NAME_info.json` |
| `workers/svc_worker.py` (.venv_svs) | `JOB.json` / `--serve [--idle-min N]` (30) / `--stop` | `result.json`; server files in `out\svc_work\server\` |

### 12.5 Examples

One English line:

**Run from:** `Project_LyricSmith` (then `out`) · **venv:** `.venv311` · **expect:** `wrote ...sing_world_w1.wav ...`, then eval_voice prints one result line

```
cd out
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\sing.txt --bpm 80 --tag _w1
..\.venv311\Scripts\python.exe ..\eval_voice.py sing_world_w1.wav score_w1.json
```

One Tamil line:

**Run from:** `Project_LyricSmith\out` · **venv:** `.venv311` · **expect:** `render time ...` and `wrote ...`

```
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_one.txt --voice ta-IN-PallaviNeural --octave 0 --tag _ta1
```

A/B test of the Tamil hold rule (on vs off):

**Run from:** `Project_LyricSmith\out` · **venv:** `.venv311` · **expect:** two renders, each ending `wrote ...`

```
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --heavy-coda-hold --tag _on
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --no-heavy-coda-hold --tag _off
```

See the syllables without audio: `... sing_world.py --lyrics ..\tests\data\tamil_one.txt --dump-syllables`.

Play: `(New-Object Media.SoundPlayer "$PWD\sing_world_w1.wav").PlaySync()` or `start sing_world_w1.wav`.

Expression and onset fix A/B (both are on by default):

**Run from:** `Project_LyricSmith\out` · **venv:** `.venv311` · **expect:** three renders; the summary line `expression: ...` shows the counts

```
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --tag _on
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --expression off --onset-fix off --tag _old
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --gamaka --tag _gam
```

Own lyrics into a template (see 10.5).

## 13. Tests

> In short: 10 test files, 147 tests, run in .venv311, .venv and .venv_svs on 2026-12-09: all pass (SKIPs only where pyworld is missing). Golden check: SAME.

Run each file with `.venv311\Scripts\python.exe tests\<file>.py` and the golden check with `.venv311\Scripts\python.exe tools\check_golden.py`.

**Result on 2026-12-09 at HEAD `29dad8c` (no code change in the working tree), run from a scratch folder while the GPU was busy with the Tamil check; the same numbers came out on the earlier run at 18:30:**

| File | Tests | .venv311 (3.11) | .venv (3.14): passed, SKIP | .venv_svs (3.11 + torch): passed, SKIP |
|---|---|---|---|---|
| `tests/test_basic.py` | 30 | 30/30 | 30/30, 4 SKIP | 30/30, 4 SKIP |
| `tests/test_tamil.py` | 16 | 16/16 | 16/16, 1 SKIP | 16/16, 1 SKIP |
| `tests/test_expression.py` | 18 | 18/18 | 18/18, 4 SKIP | 18/18, 4 SKIP |
| `tests/test_template.py` | 21 | 21/21 | 21/21, 2 SKIP | 21/21, 1 SKIP |
| `tests/test_onset.py` | 11 | 11/11 | 11/11, 11 SKIP | 11/11, 11 SKIP |
| `tests/test_prepare_voice.py` | 9 | 9/9 | 9/9 | 9/9 |
| `tests/test_renderers.py` | 13 | 13/13 | 13/13 | 13/13 |
| `tests/test_svc_voice.py` | 14 | 14/14 | 14/14 | 14/14 |
| `tests/test_eval_svc.py` | 10 | 10/10 | 10/10 | 10/10 |
| `tests/test_sweep_svc.py` | 5 | 5/5 | 5/5 | 5/5 |
| **Total** | **147** | **147/147, no SKIP** | **147/147, 22 SKIP** | **147/147, 21 SKIP** |
| `tools/check_golden.py` | - | **SAME** | not run (needs pyworld) | not run |

SKIPs are tests that need pyworld or the edge-tts cache with WORLD; `.venv` and `.venv_svs` have no pyworld. The SVC files never load torch or Seed-VC: `test_renderers` uses fake renderers, `test_svc_voice` mocks Seed-VC (OOM fallbacks, crossfade join, pause gate, server, `--voice-name`, pitch advice, cfg_rate / length_adjust pass-through and defaults), `test_eval_svc` and `test_sweep_svc` test the pure helpers only. `test_prepare_voice` uses synthetic audio (its mp3 test skips if ffmpeg is missing). Real SVC output is checked with `tools/eval_svc.py` (11.9) and by ear.

A SKIP counts as "passed" in the tiny runner. So in .venv, read the SKIP count too.

### 13.1 Golden check

`tools/check_golden.py` runs `sing_world.py` on `tests/data/tamil_one.txt` (ta-IN-PallaviNeural, `--octave 0`, `--seed 1`, `--backing`, `--onset-fix off`) in a temp folder. It compares `score.json` field by field with `golden/score.json` and the SHA-256 of the wav, mid, lrc and delivery.txt with `golden/hashes.json`. Output: **SAME** or **DIFFERENT** (+ the first 10 differences). `--make` rewrites `golden/` - only when a change of output is intended. It needs the edge-tts clip in `cache/`. Run it after every refactor step. Git tag `v1-working` = the pipeline before refactor day 1.

### 13.2 test_basic.py (30)

| Test | Checks |
|---|---|
| `test_parse_lines_and_stanzas` | Lines and stanza numbers from blank lines |
| `test_label_regex` | Role labels need `:` or `Part` |
| `test_syllables` | English syllable splits (moon\|light, lit\|tle ...) |
| `test_bom_file` | UTF-8 BOM file reads correctly |
| `test_closed_rule` | Open / closed line rule |
| `test_empty_lyrics_clean_exit` | Empty lyrics exit cleanly |
| `test_empty_score_no_crash` | Renderers return silence for an empty score |
| `test_tamil_line_no_crash` | Tamil line through make_song and the sine voice |
| `test_score_fields` | sing.txt: 12 lines, required keys, volume range, start times in order |
| `test_wiggle_flag` | wiggle 0 = no wiggled notes, wiggle 1 = some |
| `test_stanza_gap` | Extra rest between stanzas |
| `test_markup_underscore_and_soft` | `_` soft vs inner `_` kept |
| `test_rms_norm_equal_loudness` | Word clips get equal RMS |
| `test_split_by_silence_three_words` | Cut at quiet gaps |
| `test_word_spans_from_marks` | Word spans from edge marks |
| `test_pick_voice_single` | One voice per song, .env fallback |
| `test_templates_json_same_as_builtin` | templates.json equals built-in list |
| `test_templates_json_fallback` | Broken json -> built-in list + WARN |
| `test_song_features_hook` | Song features of hook.txt |
| `test_auto_pick_and_override` | Auto template pick and `--template` override |
| `test_midi_and_lrc` | MIDI notes/velocity and LRC lines |
| `test_speed_levels` | Only the 4 speed lengths are used |
| `test_pitch_window` | Melody within centre +-4 semitones |
| `test_hold_vowel_len` | Vowel loop makes the clip long enough |
| `test_stretch_cap` | Stretch never more than 3x |
| `test_world_shift` | WORLD pitch shift hits the target |
| `test_render_short_line_sine` | Sine render of one line |
| `test_lufs_ebu_sine` | 1 kHz -23 dBFS sine reads -23.0 LUFS |
| `test_true_peak_limiter` | Limiter keeps true peak at -1 dBTP |
| `test_render_short_line_world` | One real line through WORLD (needs cache) |

### 13.3 test_tamil.py (16)

| Test | Checks |
|---|---|
| `test_gold_splits_and_tags` | 15 hand-checked words: split + length + coda_type + weight + romanized |
| `test_vowel_and_coda_fields` | Vowel and coda fields of tags |
| `test_normalize_keeps_markup` | Normalize keeps `~ *N ^ _ \| [tags]` |
| `test_hold_index_rules` | Hold index for nedil / stop coda / open kuril / on-off |
| `test_dataset_has_20_lines` | tamil_lines.txt has 20 lyric lines |
| `test_no_open_kuril_stretched` | Open kuril never stretched |
| `test_stop_coda_kuril_never_holds` | Stop-coda kuril never holds |
| `test_sonorant_kuril_holds_only_when_on` | heavy_coda_hold on vs off |
| `test_thamizh_line_end` | தமிழ் at a line end |
| `test_paattu_hold_moves_to_nedil` | பாட்டு: hold moves to பாட் |
| `test_score_fields_schema` | schema 2 keys on Tamil notes |
| `test_mixed_and_english_lines` | Mixed line `love அம்மா`; English lines get no Tamil keys |
| `test_old_score_still_exports` | Old v1 score exports MIDI |
| `test_midi_romanized_lrc_tamil` | MIDI lyric = rom, LRC = Tamil script |
| `test_dump_syllables_text` | `--dump-syllables` text rows |
| `test_world_borders_match_aksharas` | WORLD gives one segment per akshara (needs cache) |

### 13.4 test_expression.py (18)

| Test | Checks |
|---|---|
| `test_config_defaults_when_missing` | Missing expression.json -> defaults |
| `test_config_clamps_out_of_range` | Values outside LIMITS are clamped |
| `test_repo_config_matches_defaults` | expression.json = built-in defaults |
| `test_scoop_limits` | Scoop depth and length inside limits |
| `test_drift_limits` | Drift inside limits |
| `test_jitter_limits` | Jitter inside limits |
| `test_vibrato_late_and_limited` | Vibrato starts late, depth limited |
| `test_release_only_phrase_end` | Release only on phrase-end notes |
| `test_gamaka_only_with_flag_on_held_nedil` | Gamaka only with `--gamaka`, only on held nedil |
| `test_glide_inside_word_not_at_word_start` | Glide inside a word, not at a word start |
| `test_dynamics_and_fade_limits` | Phrase dynamics and fade inside limits |
| `test_humanize_limits_and_order` | Shifts inside limits, notes stay in order |
| `test_breath_marks_and_fallback` | Breath marks; noise fallback without a sample |
| `test_breath_marks_from_markup_pause` | `\|` / `...` pause gives a phrase breath |
| `test_same_seed_same_curves` | Same seed = same curves |
| `test_expression_off_pitch_is_old` | Off = old pitch curve (golden json) |
| `test_expression_off_render_is_old` | Off = old render (sha) |
| `test_expression_on_render_differs_and_repeats` | On differs from off and repeats exactly |

### 13.5 test_template.py (21)

No audio, no network, no real song: a tiny **synthetic** template.

| Test | Checks |
|---|---|
| `test_schema_tiny_template_valid` | The synthetic template is valid |
| `test_schema_rejects_bad_values` | Bad values are reported |
| `test_schema_forbids_notes_and_lyrics` | note / lyrics keys are refused |
| `test_schema_wrong_version` | Wrong version is refused |
| `test_fit_two_sections_tamil` | Two Tamil sections fit |
| `test_fit_nedil_gets_long_kuril_short` | Nedil on long slots, kuril on short |
| `test_fit_deterministic_and_seeded` | Same seed = same score; new seed = new melody |
| `test_fit_too_long_line_warns` | Too many syllables -> warning |
| `test_fit_full_layout_reuses_pallavi_block` | `--layout full` reuses the pallavi block |
| `test_fit_has_no_reference_notes_path` | fit works from shapes only (no notes in the template) |
| `test_dp_merges_and_splits` | DP merges and splits slots |
| `test_nedil_merges_slot_and_kuril_moves_into_rest` | Nedil takes the next slot, kuril moves into the rest |
| `test_nedil_merges_even_without_rest` | Merge without a rest |
| `test_rhythm_kept_when_nothing_to_fix` | Equal counts, open kurils: one syllable per slot |
| `test_schema_12_8` | 12/8 rule (4 beats + subdiv 3) |
| `test_sections_override_loader` | Override file loader (adds intro) |
| `test_bar_voicing_marks_silent_bars_rest` | Silent bars become rests |
| `test_two_repeats_of_a_group_sing_identical_slots` | Repeats of a group sing identical slots |
| `test_schema_uses_group_must_exist` | `uses_group` must exist |
| `test_canonical_pattern_median_and_majority` | Median slot count, majority stress |
| `test_main_cli_template_flag_dump` | `sing_world.py --template ... --dump-syllables` (no TTS) |

### 13.6 test_onset.py (11)

| Test | Checks |
|---|---|
| `test_unvoiced_onset_found` | Unvoiced onset consonant found |
| `test_nasal_murmur_counted` | Nasal murmur counts as consonant |
| `test_short_consonant_gets_minimum_but_not_past_core` | Min 30 ms, never into the vowel core |
| `test_consonant_cap_120ms` | Max 120 ms |
| `test_vowel_start_has_no_consonant` | Vowel-initial syllable: no consonant |
| `test_consonant_frames_copied_exactly` | 1:1 copy of consonant frames |
| `test_leads_rules` | Lead rules (rest first, half of the previous note, >= 0 s) |
| `test_smooth_cuts_only_at_jumps` | Crossfade only at source jumps |
| `test_cons_glide_arrives_at_vowel` | Glide reaches the note at vowel onset |
| `test_onset_off_render_is_old` | Off = old render |
| `test_onset_on_render_differs_and_repeats` | On differs and repeats exactly |

### 13.7 SVC tests: test_renderers (13), test_svc_voice (14), test_prepare_voice (9), test_eval_svc (10), test_sweep_svc (5)

All five run in all three venvs. No torch, no GPU, no real Seed-VC.

| File | What the tests check |
|---|---|
| `test_renderers.py` | renderer names + unknown name error; world passes its arguments unchanged; 24-bit wav round trip; resample + fit length; svc without setup / with a failing worker falls back to WORLD; job.json contract and result reading; bad engine error; svs placeholder falls back; no SVC python found; worker command line; worker reports missing inputs; worker writes result.json |
| `test_svc_voice.py` | `--voice-name` found / missing; reference median MIDI from info.json; pitch advice far / near; one chunk per line; renderer sends chunks + semitone; worker per-line times + VRAM; OOM -> fewer steps -> CPU; OOM -> shorter chunks; crossfade keeps level and pauses; pause gate; server queue round trip + fallback; chunk planning; cfg_rate / length_adjust defaults unchanged (0.7 / 1.0); cfg_rate passed to Seed-VC |
| `test_eval_svc.py` | markup stripped (Tamil, English); language guess; edit distance; WER; Tamil CER; cosine; pitch stats; loud frames; rows_for adds svc_gated + sweep job list |
| `test_sweep_svc.py` | grid of 24 + names; chunk grouping (k = 2); make_job keeps line chunks (`score_chunks`) and timing (length_adjust 1.0); `--only` incl. a setting outside the grid; collect + rank + close-match rule |
| `test_prepare_voice.py` | fake voice -> segment + wav format; info json fields; 3 candidates + loudness; silence trimmed; music detected on a fake mix; clipping reported and avoided; short file -> low confidence; mp3 through ffmpeg (skips without it); Hz -> note name |

## 14. Numbers

> In short: Measured numbers: pitch error, loudness, render time, SVC speed / VRAM, SVC eval and sweep. Sources named per row.

### 14.1 Measured for the previous guide (2026-12-07, `eval_voice.py`, before expression / onset fix)

| Render | Notes | Pitch error (median) | Offset-removed | Voiced | Sample peak | True peak | Loudness | Render time | Length |
|---|---|---|---|---|---|---|---|---|---|
| English: "A little cat with eyes so bright," Guy, bpm 80, octave -1 | 7 | 3.8 cents | 3.4 cents | 96 % | -1.0 dBFS | -1.0 dBTP | -14.0 LUFS | 1.0 s (script), 3.4 s wall | 5.88 s |
| Tamil: tamil_one.txt, Pallavi, octave 0, hold on | 7 | 1.3 cents | 1.1 cents | 100 % | -4.1 dBFS | -4.1 dBTP | -14.0 LUFS | 1.1 s (script), 3.4 s wall | 6.06 s |
| Tamil, `--no-heavy-coda-hold` | 7 | 1.2 cents | 1.9 cents | 100 % | -4.0 dBFS | -4.0 dBTP | -14.0 LUFS | 3.3 s wall | unknown |

Render time printed by the script; both lines were already in `cache/` (so no download). "Wall" = whole command incl. Python start. MP3 files were written (ffmpeg works now).

### 14.2 From project files (not re-run)

| Number | Value | Source |
|---|---|---|
| sing.txt full song (99 notes) pitch error | 2.1 cents, voiced 99 %, -1.0 dBTP, -14.0 LUFS | PROJECT_SCAN section 10 (2026-12-05) |
| japan.txt | 1.5 cents / 99 % | FIX_REPORT / VOICE_NOTES |
| Old renderer sing_voice (edge) | 1735 cents error, 393 offset-removed, 87 % voiced | VOICE_NOTES (2026-12-04, old meter) |
| sing.txt render time from cache | 10.7 s for a 56 s song | PROJECT_SCAN (2026-12-05) |
| sing_voice note error after one-voice fix | median 1.76 -> 0.38 semitones | PROJECT_SCAN changelog (2026-12-06) |
| Tamil held ணம் coda share | 32 % -> 15 % after the cap | PROJECT_SCAN section 10 |
| Listener clarity (7 of 10 understand lyrics) | **unknown** - no listener results in the repo | - |
| Render time of a fresh (uncached) line | **unknown** - not measured | - |
| Expression on, tamil_listen5 | scoops 13, drifts 33, vibratos 16, glides 18, releases 5, breaths 4; -14.0 LUFS, -1.0 dBTP | PROJECT_SCAN section 10 |
| Onset fix A/B (on / off) | pitch error 7.6 / 6.3 cents, voiced 99 % / 99 %, -14 LUFS | PROJECT_SCAN changelog (89bf2ae) |
| Vowel delay after the beat before the onset fix | mean 63 ms, max 120 ms | PROJECT_SCAN changelog (debug_onsets) |
| Template analyze fa_fa_fa | 129.2 bpm, 12/8, 95 bars, 12 sections, 6.16 syl/bar, ~60 s with cached stems | PROJECT_SCAN changelog |
| Template fit + render tamil_template.txt | 23 syllables, 2.7 s render, 4.2 cents, voiced 100 % | PROJECT_SCAN changelog |
| Demucs CPU first run | about 3-5 min per 3-min song | requirements-template.txt |
| SVC model load (GTX 1650) | ~120 s one-shot, 78 s once with the server | PROJECT_SCAN changelog (2026-12-08) |
| SVC conversion speed | 41-59 s per line (RTF 10-16), 15 steps, fp16 | PROJECT_SCAN changelog (full songs) |
| SVC peak VRAM | 2340-2353 MB allocated, 2432-2560 MB reserved | PROJECT_SCAN changelog |
| SVC melody kept (WORLD -> SVC) | median 0.00 st; 91 % / 95 % of frames within 0.5 st (full songs); median -0.05 / -0.02 st (A/B) | PROJECT_SCAN changelog |
| SVC pauses kept | silent frames agree 99 % (en) / 97 % (ta) | PROJECT_SCAN changelog |
| SVC eval, full songs (RMVPE, whisper-small, CAMPPlus) | en: WER 0.130 -> 0.304, spk 0.402 -> 0.733, pitch 94.2 %; ta: CER 0.627 -> 0.863, spk 0.356 -> 0.557, pitch 98.4 % | `out/eval/eval_full.json` (11.9) |
| Speaker ceiling (test2 candidates) | 0.939 (cand. 2), 0.845 (cand. 1) | `out/eval/eval_ceiling.json`, `eval_full.json` |
| SVC sweep, English (24 settings) | 14 PASS; best `s30_c0.9_k1` WER 0.087, spk 0.757; default `s15_c0.7_k1` WER 0.130, spk 0.720; 26-76 s per line; VRAM 2355-2402 MB; 79.8 min total | `out/eval/eval_sweep_en_svc.json`, `out/sweep/en_svc/` (11.9) |
| prepare_voice music check calibration | fake voice 0.08, fake mix 0.74, a local song 0.74, its Demucs vocal 0.24 (threshold 0.45) | PROJECT_SCAN changelog |

Not re-measured for this guide: a fresh `eval_voice` run with expression + onset fix on the guide's two reference lines (**unknown**).

## 15. Git history

> In short: Branch main, HEAD 29dad8c (39 commits), tag v1-working. The SVC, eval and sweep work is committed; only guide v3.1 is not.

Branch: `main`. HEAD: `29dad8c` ("7:30_12/09/26"). 39 commits in total. Tag `v1-working` (on `8a5f981`). Git root is the parent folder. Working tree for guide v3.1: only `docs/LyricSmith_Guide.md`, `docs/build_guide.py`, the guide PDFs and `docs/img/*.png` differ from HEAD.

Last commits, grouped (newest group first):

**SVC eval + sweep (2026-12-09)**

- `29dad8c` "7:30_12/09/26": Seed-VC lib mode, `--voice-name`, `--svc-semitone`, `--svc-server` + background worker, crossfade join, pause gate; `tools/eval_svc.py`, `tools/sweep_svc.py`, worker job keys `cfg_rate` / `length_adjust`; `tests/test_svc_voice.py`, `test_eval_svc.py`, `test_sweep_svc.py`; CLAUDE.md, PROJECT_SCAN, LICENSES_MODELS.md, requirements-svs.txt; guide v3.0 draft (.md, .pdf, pictures)
- **Not committed yet:** guide v3.1 (this guide)

**SVC voice work (2026-12-08)**

- `32ff9e5` "12:33_12/08/26": guide v2.0, renderer interface (`lyricsmith/renderers/`, `--renderer`), first `svc_worker.py`, `tools/prepare_voice.py`, test_renderers + test_prepare_voice, LICENSES_MODELS.md, requirements-svs.txt

**Guide v1 (2026-12-07)**

- `528b9d8` "8:02_12/07/26": guide .md/.pdf, build_guide.py, flowcharts (docs only, no code change)

**Onset fix (2026-12-07)**

- `89bf2ae` onset fix: consonant protect, pre-beat lead, vowel-start scoop, crossfades

**Template engine v0 (2026-12-07)**

- `762e672` canonical pattern per repeat group, energy on voiced bars, similarity matrix
- `84eb6c7` fixes: voice gate, nedil merge, 12/8, sections override
- `68152b7` analyze reference WAV -> abstract template, fit lyrics into it
- `1c2c8f4` gitignore: refs, stems, template reports

**Refactor day 1 (2026-12-07)**

- `c2ab230` docs: refactor day 1 in PROJECT_SCAN + CLAUDE.md
- `d77aca2` lyricsmith/main.py runs the pipeline; sing_world.py is a thin wrapper
- `4302c4a` move WORLD vocal rendering to lyricsmith/vocal_renderer.py
- `72a924d` move backing, vocal chain, loudness and writers to lyricsmith/audio_mixer.py
- `040b113` move scale/note/speed-level helpers to lyricsmith/melody_generator.py
- `fcee28f` move stanza/line-end rules to lyricsmith/song_structure.py
- `5ae9aaa` move lyrics parsing to lyricsmith/lyrics_parser.py
- `58bb62e` move text_frontend/tamil.py -> lyricsmith/tamil_prosody.py (old path re-exports)
- `4ec4ace` lyricsmith package skeleton + template_engine stub
- `0d77557` golden reference run + tools/check_golden.py

**Expression phase A (2026-12-07)**

- `8a5f981` docs: CLAUDE.md file map, flags, test count (tag `v1-working`)
- `35a3f38` docs: expression phase A in PROJECT_SCAN + CLAUDE.md
- `c5428e8` expression.py + expression.json, --expression, --gamaka, --expr-config, test_expression (18)
- `8134ab6` baseline before expression phase A (guide docs, songs/, mine.txt)

**Tamil front-end v0 (2026-12-06)**

- `0f701a2` step 7: TODO_TAMIL.md, PROJECT_SCAN, CLAUDE.md (previous guide was built here)
- `7d6115a` step 6: held Tamil coda capped to last 15 %
- `2934aa6` step 5: tests/test_tamil.py + tests/data
- `815125a` step 4: `--dump-syllables`, `--heavy-coda-hold`
- `e831f22` step 3: hold rules, schema 2 keys, rom for MIDI + WORLD alignment
- `0c645ad` step 2: parser hook (Tamil words -> aksharas)
- `81686f9` step 1: text_frontend/tamil.py

**One voice + templates + speed levels (2026-12-06)**

- `9eeac1d` baseline: one-voice, templates, speed levels (pre-Tamil)

**Fix round 2026-12-05 (end)**

- `205a25e` "8:54_12/05/26"
- `4a4a2a1` final: fix report, voice notes, how-it-works, CLAUDE.md
- `3aa2266` phase 4: repo hygiene (untrack outputs/zips/.idea, pinned requirements, README, tests)

Older (not in the last 30): `a17db5f` phase 3, `e9007d5` phase 2, `3437714` phase 1, `554b605` phase 0, `4336c29`, `bce7c0d`. The "phase 0-4" in those messages is the fix-round plan, not the PLAN v4 phases of chapter 17.

## 16. Known issues and open items

> In short: Open issues: drag choice by rules, SVC clarity drop, zero-shot voice match, reference clipping, rough Tamil CER, gated vs raw scoring, plus TODO_TAMIL and PROJECT_SCAN open items.

### 16.1 Main issues now

| Issue | What we know | Source |
|---|---|---|
| **Drag choice feels wrong** | Which syllable is dragged, held or sung fast is still chosen by hand-written rules (`delivery.auto_decide`, `fit_template.fit_line` priorities: last word, emotion words, longest content word, favourite `X` slots). It often drags the wrong word. Fix = PLAN v4 phases 1-3 (learn it from song patterns). | owner report (2026-12-08) |
| **Voice not yet attractive** | With `--renderer svc` the sound is much better (Tamil good, by ear), but not yet 7/10 on 10 songs (M4). The default `world` voice is still the robotic one. | owner report (2026-12-08) |
| Robotic base voice (root cause found) | The WORLD voice keeps the TTS speech timbre (O1, chapter 11.1). Effects do not fix it. SVC fixes most of it; it is optional and test only. | PROJECT_SCAN 11 O1 |
| SVC is slow on the GTX 1650 | About 40-60 s per line + ~78 s model load (once per server). A 4-line song takes ~3 min. | PROJECT_SCAN changelog |
| **Clarity drop from SVC** | `eval_full` (15 steps, cfg 0.7, raw): English WER 0.130 (dry WORLD) -> 0.304. In the sweep the same setting scored 0.130 and the best setting 0.087, so the drop is partly run-to-run noise (one word = 0.043). One error stays in every converted version: "Footsteps" -> "But steps" (a blurred word start). | `out/eval/eval_full.json`, `eval_sweep_en_svc.json`, 11.9 |
| Small test song | 23 English words: one word changes WER by 0.043, so the ranking of close settings is not stable. A longer song or several seeds per setting are needed (**planned**). | 11.9 |
| Reference voice clipping | test2's source has 1.79 % clipped frames. SVC copies the distortion into the timbre. Use a clean, unclipped reference. | `voices/test2_info.json` |
| Tamil CER is rough | whisper-small is weak on Tamil and on singing: even the dry WORLD vocal scores CER 0.63. Tamil numbers are for comparing rows only; a native listener must judge clarity (M6). | `out/eval/eval_full.json` |
| Scoring before vs after the pause gate | `eval_full` scored the **raw** Seed-VC output (`out_wav`, before the pause gate and the chain). The sweep ranks the **gated** file (`svc_gated.wav`), which is closer to what the renderer writes. The two sets of numbers are not directly comparable; the sweep report shows both. Neither includes the vocal chain / master. | `tools/eval_svc.py` `rows_for`, `tools/sweep_svc.py` `collect` |
| Speaker number is biased | `spk_sim` uses CAMPPlus, the same encoder Seed-VC steers with, so SVC rows look better than an ear would say. Compare rows; the ceiling (two pieces of the real singer) is 0.939. | `tools/eval_svc.py` |
| Pitch gap reference vs song | A song far from the voice's range sounds strained. The code warns at > 5 st and suggests `--svc-semitone` / `--octave` (11.6). The right choice is by ear. | `renderers/svc.py` `pitch_advice` |
| Seed-VC "skipped keys" message | The owner saw a "skipped keys" message when the models load. **Unverified**: not in the repo's logs; it may be harmless (unused weights) or not. | owner report |
| Voice is not an exact clone | Seed-VC is zero-shot: it never trained on the target voice, so the match is close but not 100 %. Fine-tuning on 10-30 min of one voice is the next step (17). | owner report |
| `--svc-engine soulx` | Flag exists, engine not wired (returns an error -> WORLD vocal). `SOULX_DIR` is listed in config.py but read by no code. | `workers/svc_worker.py` `run_soulx` |
| Fast-tempo consonant spill | **Not measured in the repo.** The onset fix leads consonants before the beat using the rest, then up to half of the previous note; at 80 bpm the consonant time scale was 1.00. At fast tempos the consonant (max 120 ms) may take a large part of a short previous note. Owner-reported; check with `tools/debug_onsets.py` at a fast bpm. | owner report; `consonant_leads` |
| Auto section labels are guesses | pallavi = most repeated group, singletons <= 8 bars = bridge; downbeat phase, 4/4 vs 12/8 vs 6/8, voiced-bar thresholds tuned on one song. Fix with `--sections-override`. | PROJECT_SCAN 11 O16 |
| htdemucs weights licence | **Not verified** in the repo which licence covers the weights. Trained by Meta on MUSDB18-HQ (non-commercial research licence) + internal data. Treat as non-commercial until checked. Weights and stems are never shipped. | requirements-template.txt |
| 400 Hz range warning (female voice) | `check_range` warns when the sung range leaves 75-400 Hz (`F0_LO`, `F0_HI`). Fine for male voices; with a female voice at `--octave 0` it warns too early, e.g. "sung range 285-403 Hz is outside 75-400 Hz; try --octave -1" (Pallavi). Warning only. Fix idea: range per voice gender. | PROJECT_SCAN 11 O4 |

### 16.2 TODO_TAMIL.md (all 14 items, none decided yet)

| # | Case | Example | What v0 does today |
|---|---|---|---|
| 1 | ஐ / ஔ as diphthongs: one long vowel or a glide? | ஐந்து, ஔவை | nedil, one syllable, may hold |
| 2 | ai shortened when not word-initial | மாலை, கை | nedil (not shortened) |
| 3 | Word-final half-length u after a stop | பாட்டு, காற்று, அன்பு | normal open kuril: never stretched, hold moves back |
| 4 | Coda type of grantha meis and ஃ | புஷ்பம், எஃகு | coda_type None: heavy but never holds |
| 5 | Multi-mei coda type | வாழ்க், மலர்ந் | "stop" if any stop is in it |
| 6 | Open-kuril fallback: nearest earlier heavy vs stop-coda kuril | லக்ஷ்மி, விளக்கு | nearest earlier holdable (never a stop-coda kuril) |
| 7 | Moving the hold across words | தமிழ் என் மொழி | same word only: kept short |
| 8 | Other word-initial clusters | ப்ரியா, ஸ்டார் | every mei before the first vowel attaches forward |
| 9 | Digits / Latin / stray signs inside a Tamil word | 2கண், loveஅம்மா | glued to the current syllable |
| 10 | Tamil function / emotion / sound word lists | என், ஒரு, அன்பு | English lists only |
| 11 | Edge WordBoundary marks for Tamil | all | tamil_one.txt matched; other lines not checked |
| 12 | Short (not held) kuril + long coda | ணம் with hold off: 76 % of the note is coda | not capped. Should short notes get a cap too? |
| 13 | Romanizer: no sandhi / voicing | பயணம் -> payaṇam | letter by letter, MIDI + alignment only |
| 14 | Female voice range warning (O4) | ta-IN-PallaviNeural --octave 0 | warning only |

### 16.3 TODO / FIXME in code

A search for TODO, FIXME, XXX and HACK in the .py files found only template pattern strings ("xxxx") in `fit_template.py` and references to TODO_TAMIL.md in `lyricsmith/tamil_prosody.py`. No open code TODOs.

### 16.4 Other open problems (PROJECT_SCAN section 11)

| Id | Problem |
|---|---|
| O2 | Syllable cuts are acoustic + spelling, not phonemes |
| O3 | "Note life" (drift, shimmer, edge air, expression) not measurable; judged by ear |
| O5 | Word count mismatch TTS vs score -> words spread by letter count (numbers, abbreviations) |
| O6 | plan JSON of `fit_template.py` is never rendered; `fit_template --sing` uses the old sing_voice renderer |
| O7 | Onset consonants on the beat - **fixed** by the onset fix (chapter 9) |
| O8 | Roles stored but one voice sings all; "shout"/"chant" style unused |
| O9 | make_song.py scores cannot be sung by sing_world (no word ids) |
| O10 | edge-tts is an unofficial client and may stop working; SAPI fallback has no word times |
| O12 | No edit loop: cannot load an edited score.json into sing_world |
| O13 | Tanglish words read by an English voice; no Tamil word lists for auto rules |
| O14 | Old git commits still contain wav/zip (needs a history rewrite) |
| O15 | `.env.example` contents not verified (read blocked) - **unknown** |
| K11 | A last line with no words means no line gets the "final line" rules |
| P2 | `config.load_env()` is called by `sing_voice.pick_voice` and (since 2026-12-08) by the SVC renderer (`renderers/job.load_env`). sing_world still does not use `EDGE_VOICE` from `.env` |
| Template | Legato / melisma = one slot; a nedil stays on a short slot only when the line has no room to merge (warning); `--backing` plays straight 4/4 bars on 12/8 templates |
| Docs | README `[slow]`/`[fast]` text is out of date (section 5.2). PROJECT_SCAN O16 says templates are not committed; git now tracks `templates/fa_fa_fa.template.json` |

## 17. Roadmap: PLAN v4

> In short: PLAN v4 (owner's plan): phases 0-7 as checklists, ticked only with proof in the repo, and milestones M1-M9.

PLAN v4 is the owner's plan (**plan only** unless ticked). A box is ticked only when the repo has proof. Goal of the plan: the code learns from real song patterns which syllables are fast, normal, slow or hold (chapter 1, core rule).

### 17.1 Phases

**Phase 0 - Decisions**

- [x] Python version: 3.11 for heavy / ML work (`.venv311`, pyworld, torch CPU); 3.14 `.venv` only for light scripts. Proof: both venvs exist, `requirements.txt`.
- [x] GPU: GTX 1650 4 GB is used for SVC. CUDA torch 2.4.1+cu121 lives only in `.venv_svs` (2026-12-08). Proof: `requirements-svs.txt`.
- [ ] Data source for patterns (which songs / files, which licence): not decided in the repo.

**Phase 1 - UltraStar / KAR pattern extractor** (**planned**)

- [ ] Read UltraStar `.txt` and karaoke `.kar` (MIDI with lyrics) files that you may legally use.
- [ ] Turn each sung syllable into a row: length in beats, held or not, position in line, pause after.

**Phase 2 - SQLite pattern database** (**planned**)

- [ ] One SQLite file (Python's built-in `sqlite3`, no new library) in `patterns/` (folder exists, empty).
- [ ] Tables for songs (source + licence), lines and syllables. Statistics only, no melodies.

**Phase 3 - Features + learned speed model + nearest pattern match** (**planned**)

- [ ] Features per syllable: stress, vowel length, word type, position, punctuation, line length.
- [ ] A small learned model picks speed level 1-4, replacing `delivery.auto_decide` behind a new flag (old flags stay).
- [ ] Nearest-pattern match: find the stored line most like the new line and copy its speed shape.
- Today instead: hand rules (`auto_decide`) + 10 hand-made templates (`templates.json`).

**Phase 4 - mp3 analysis in .venv311**

- [x] Demucs vocal split (`template_engine/analyze.py`, CPU, `cache/stems/`).
- [x] pYIN pitch: `analyze --pitch pyin` (default is torchcrepe; pyin is also the fallback).
- [ ] Forced alignment with the **known lyrics** (which syllable is sung when): not in the code. analyze finds onsets only, without lyrics.
- [ ] mp3 input: analyze reads files with soundfile; only WAV is used and tested so far.

**Phase 5 - Optional LLM meaning features** (**planned**)

- [ ] Ask an LLM which words carry the meaning or emotion, as extra features for phase 3. Key only from an environment variable. Optional: the pipeline must work without it.

**Phase 6 - Tamil**

- [x] Tamil front-end v0: aksharas, kuril / nedil, coda, hold rules (`lyricsmith/tamil_prosody.py`, 16 tests).
- [x] ta-IN edge voices work (`--voice ta-IN-PallaviNeural`).
- [ ] 14 open grammar cases (TODO_TAMIL.md, 16.2).
- [ ] Tanglish helper, Tamil word lists for auto rules (O13).
- [ ] Native speaker approval (milestone M6).

**Phase 7 - Better singing voice** (started 2026-12-08)

Done:

- [x] SVC renderer: `--renderer svc`, Seed-VC in `.venv_svs`, job.json -> result.json, WORLD fallback.
- [x] `tools/prepare_voice.py`: voice file -> reference voice + report.
- [x] Persistent worker: `--svc-server`, models loaded once, `--stop`.
- [x] Full-song render: one chunk per line, crossfade join, pause gate (`out\full\`).
- [x] WORLD renderer kept as the default and the fallback.
- [x] Measuring: `tools/eval_svc.py` (speaker, WER/CER, pitch kept) + ceiling (2026-12-09).
- [x] Settings sweep: `tools/sweep_svc.py`, 24 settings on the English song + Tamil check of the best 3 (11.9).

Next:

- [ ] Choose and wire the sweep default (owner approval pending, 18).
- [ ] Better voice match: a clean, dry reference; your own voice or a consenting singer; Seed-VC fine-tune on 10-30 min of one voice.
- [ ] Speed: fp32 vs fp16 test; fewer than 15 steps not in the sweep grid yet.
- [ ] Full SVS (DiffSinger, `--renderer svs`) later. Check model + voicebank licences first.
- [ ] Wire or drop the `soulx` engine (**planned**).

**Still open from the other phases (summary)**

- [ ] PLAN v4 drag / speed pattern model: UltraStar / KAR reader, features, learned model (phases 1-3).
- [ ] Tamil improvements: 14 open cases, Tanglish helper, native speaker check (phase 6).

### 17.2 Milestones M1-M9

Status as given by the owner (2026-12-08), with a note where the repo says something different.

| # | Milestone | Status | Note from the repo |
|---|---|---|---|
| M1 | Runs on my PC | **Done** | 147/147 tests pass in .venv311, .venv and .venv_svs, golden SAME (chapter 13); SVC runs on the GTX 1650 |
| M2 | Words clear: 3 of 4 listeners understand every word | Open | No listener results in the repo yet |
| M3 | Delivery matches intent, speeds learned from patterns | Open | Speeds come from rules today (PLAN v4 phases 1-3) |
| M4 | Attractive sound: average rating 7/10 on 10 songs | Open - **improved, not yet 7/10** | SVC (Seed-VC) is a big step by ear (Tamil good). No ratings stored in the repo; voice match not 100 % |
| M5 | Learned speed model beats hand rules on my rating | Open | No learned model yet (phase 3) |
| M6 | Tamil and Tanglish sung right (native speaker approves) | Not started | Tamil v0 exists; no approval yet |
| M7 | Edit loop works (manual markup, debug only) | **Done** | Edit `marked_X.txt`, then sing it with `--auto off` (2.1). Loading an edited `score.json` (`--score`) is **not** in the code (O12) |
| M8 | Clean project: CLAUDE.md, README, requirements, tests pass, old outputs moved to `old/` | Partly done | Docs, requirements and tests exist; there is no `old/` folder yet and old `marked_*`, `fit_*`, `plan_*`, `delivery_*` outputs still sit in the project root (git-ignored) |
| M9 | One command: lyrics in, good mp3 out (a friend makes a song alone) | Far | `sing_world.py` already writes an mp3 in one command (also with `--renderer svc`), but the sound is not "good" yet (M4), SVC needs a 3-venv setup and a GPU, and its licences are test only |

## 18. Next steps

> In short: Next steps in order: approve a sweep default, own clean reference voice, clarity work, speed, fine-tune, then PLAN v4 phases 0-3 and listener tests.

SVC first (it gave the biggest gain), then PLAN v4 order. Step 1 uses results that exist (11.9); the rest is **planned** (not started in the repo).

1. **Approve a sweep default (owner, by ear):** listen to the best 3 of 11.9 (English and Tamil, `svc_gated.wav`), pick one. Then wire it in: the renderer does not pass `cfg_rate` yet, so a new flag (e.g. `--svc-cfg`) or a new default in `SvcRenderer.job` is needed (**planned**, small code change + test + golden SAME).
2. **Own reference voice:** record 10-30 s of your own dry, unclipped singing, run `prepare_voice.py --name me`, render with `--voice-name me`, re-run eval + the best 3 settings. This also removes the test2 licence problem.
3. **Clarity work:** find which lines lose words (`err_per_line` in the eval json), try a cleaner reference, and compare a Tamil listener's judgement with CER.
4. **Speed:** 15 steps is the lowest setting tested; 2 lines per chunk cut the time per line by about a third (11.7). 10 steps is not tested yet; fp32 vs fp16 needs a worker change (**planned**).
5. **Seed-VC fine-tune** on 10-30 min of one consenting voice (**planned**; check the licence first).
6. **Phase 0:** write down the decisions: pattern data source + its licence, commercial use or not.
7. **Phase 1:** a small UltraStar `.txt` reader first (plain text, easy), with a test on one legal file.
8. **Phase 2:** store the rows in `patterns/patterns.sqlite` (git-ignored if it holds data from other people's songs).
9. **Phase 3:** count how often each syllable type is held. Compare the counts with `auto_decide`, then try a learned model behind a new flag.
10. **Listener tests** for M2 and M4: write the scores into a file in the repo.
11. **M8 clean-up:** move old outputs into `old/` (outputs only, no code).

## 19. Glossary

> In short: Developer glossary: Tamil terms, signal processing, SVC / GPU words, template engine words.

| Word | Simple meaning |
|---|---|
| akshara | One Tamil written syllable unit, e.g. அம், மா. LyricSmith sings one note per akshara. |
| uyir | A Tamil vowel letter (அ, ஆ ...). |
| mei | A Tamil consonant with pulli (ம், க்): no vowel. |
| uyirmei | A consonant + vowel letter, e.g. மா = ம் + ஆ. |
| kuril | Short Tamil vowel: அ இ உ எ ஒ. |
| nedil | Long Tamil vowel: ஆ ஈ ஊ ஏ ஐ ஓ ஔ. |
| coda | Consonant(s) after the vowel in a syllable (the ம் in அம்). |
| sonorant / stop | Coda that can ring (ம ன ண ...) / coda that closes the sound (க ட ப ...). |
| WORLD vocoder | A tool that splits a voice into pitch (f0), spectral envelope (vowel colour) and aperiodicity (noise), and rebuilds it. `pyworld` is its Python version. |
| F0 | Fundamental frequency = the pitch of the voice in Hz. |
| cents | 1/100 of a semitone. Below about 5 cents is hard to hear. |
| LUFS | Loudness unit (BS.1770). Streaming services aim near -14 LUFS. |
| dBTP | Decibels true peak: the real peak between samples. -1 dBTP is a safe ceiling. |
| vibrato | A regular small pitch wobble on a long note (here 5.5 Hz, 35-45 cents). |
| glide | A smooth slide from one note to the next (portamento, `glide_from`). |
| MIDI | A file of notes (number, start, length, loudness), here with lyrics. |
| LRC | A lyric file with time stamps `[mm:ss.xx]` for karaoke-style display. |
| TTS | Text to speech. Here edge-tts (Microsoft online voices) or Windows SAPI. |
| SVS | Singing voice synthesis: a model that sings from notes + lyrics (e.g. DiffSinger). `--renderer svs` is only a placeholder so far. |
| SVC | Singing voice conversion: changes a sung vocal into another voice, keeping melody and timing. Here: Seed-VC on the WORLD vocal (`--renderer svc`). |
| Seed-VC | An open zero-shot voice conversion model (GPL-3.0 code). Its singing model is f0-conditioned: it follows our pitch. Runs in `.venv_svs`. |
| RVC | Retrieval-based Voice Conversion: another SVC tool. Not used. |
| reference voice | A 10-30 s recording of the target voice. SVC makes the vocal sound like it. Made by `prepare_voice.py` (`voices/NAME_ref.wav`). |
| zero-shot | The model copies a voice from one short example, without training on it. Fast to try, but the match is not exact. |
| fine-tune | Train a model a bit more on one voice (10-30 min of audio) so it matches better. Planned. |
| timbre / spectral envelope | The colour of a voice (what makes two people on the same note sound different). WORLD keeps the TTS's timbre. |
| diffusion steps | How many refining passes Seed-VC makes. More = slower, maybe cleaner (`--svc-steps`, default 15). |
| VRAM | Memory on the graphics card (GTX 1650: 4 GB). Check with `nvidia-smi`. |
| OOM | Out of memory: the model does not fit in VRAM. The worker then tries fewer steps, shorter chunks, then CPU. |
| fp16 | Half-precision numbers on the GPU: less VRAM, faster, tiny quality risk. Used on GPU. |
| RTF | Real-time factor: seconds of work per second of audio. RTF 15 = a 4 s line takes 60 s. |
| CUDA | NVIDIA's GPU toolkit. torch "+cu121" = built for CUDA 12.1. |
| venv | A separate Python folder with its own packages. LyricSmith uses three (11.4). |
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
| golden check | A saved reference run; after a code change the new output must be the SAME. |
| WER / CER | Word / character error rate: (substitutions + deletions + insertions) / reference length. 0 = perfect, can exceed 1. |
| whisper-small | OpenAI's speech-to-text model (Apache-2.0), used by eval_svc to transcribe each line. Weak on Tamil and singing. |
| CAMPPlus | A speaker-embedding network (Apache-2.0). Seed-VC uses it to steer the voice; eval_svc uses it for `spk_sim`. |
| RMVPE | A robust pitch tracker (MIT) used by Seed-VC and by eval_svc for "pitch kept". |
| cfg rate | Seed-VC `inference_cfg_rate` (classifier-free guidance): how strongly the diffusion follows its conditioning (reference voice + content). Default 0.7; job key `cfg_rate`. |
| length adjust | Seed-VC time-stretch factor. Always 1.0 here, so our timing is kept. Job key `length_adjust`. |
| sweep | Running the same job with every setting of a grid and ranking the results (`tools/sweep_svc.py`). |
| ceiling (speaker) | `spk_sim` of another piece of the real singer vs the reference (0.939 for test2 candidate 2): the most an SVC output can be expected to reach. |

## 20. Change log of this guide

> In short: What changed in each guide version, and what v3.0 and v3.1 removed as no longer true.

| Date | Version | Changes |
|---|---|---|
| 2026-12-09 | 3.1 | Gaps closed and clarity pass. Real sweep + Tamil results replace the A5_SWEEP placeholder (double square brackets) (A5, 11.9). New Part A pages: Quick start, A11 worked example (real `mine.txt` run), A12 common problems, A13 FAQ, A14 folders; A5 chart = first vs best setting vs ceiling with one sentence per number. Part B: new 0 architecture map, run-from / venv / expected line on every command block, 11.9 "Results (2026-12-09)" with all 24 settings (WER, speaker, pitch, s per line, VRAM), best 3, Tamil check, ceiling; 11.7 sweep timing; new 21 decision log, 22 CLI flag index; 4.24 line numbers; 15 git = `29dad8c`; tests re-run at `29dad8c`. Builder: placeholder check and chapter-title width check stop the build, clickable cross-links (chapter / section numbers), headings kept with their text, "copy from the .md" note under long commands, bold may contain code. |
| 2026-12-09 | 3.0 | Two readers. New **Part A** "LyricSmith in plain words" (A1-A10: summary, story, singer vs LyricSmith with a real line of `mine.txt`, why the voice was robotic, the three measures with real numbers, good / weak, roadmap, rules, 5 steps, plain glossary) with 5 new pictures (`img/story.png`, `before_after.png`, `scores.png`, `roadmap.png`; `sweep.png` in 11.9). The old chapters 1-20 are **Part B**, same numbers, each with an "In short:" box. New 4.28 `tools/eval_svc.py` and 4.29 `tools/sweep_svc.py`. 11.9 rewritten: before/after table, full sweep table (24 settings), best 3, Tamil check, ceiling, chosen default = pending. 11.7 sweep time. 13: 10 test files, 147 tests in three venvs, golden SAME. 16: clarity drop, Tamil CER, gated vs raw scoring, biased speaker number. 17 phase 7 + 18 next steps reordered. 19: eval words. Builder: `# PART` pages, `> In short:` boxes, 3-level contents, charts read `out/eval/*.json`. Cover title "LyricSmith - Guide". |
| 2026-12-08 | 2.1 | SVC voice work. New chapter 11 (root cause, SVC pipeline + flowchart `img/svc.png`, renderers, three venvs + job.json/result.json, voice reference workflow + report fields, SVC flags + background worker, hardware, commands, results, licences); old chapters 11-19 are now 12-20. Chapter 1 and 1.1 (SVC rows, folders, `.env` keys), 2 (SVC step), 3 (tree + file table: renderers, workers, prepare_voice, voices, external, venv, licences), 4.7 + new 4.23-4.26, 12 (setup `.venv_svs`, venv table, SVC flags, new tools), 13 (8 test files, 130 tests re-run in both venvs, golden SAME), 14 (SVC numbers), 15 (git `32ff9e5` + uncommitted work), 16 (SVC known issues), 17 (GPU decided, phase 7 checklist, M1/M4/M9), 18 (next steps), 19 (SVC glossary). Cover: version 2.1. |
| 2026-12-08 | 2.0 | Purpose + core rule (code decides speeds, markup = debug only). New 1.1 Current state. New 2.1 Delivery path + flowchart (`img/delivery.png`). File map marks old / unused files and the old `Documentation/` PDFs. New 5.3b plan JSON + auto-pick formula. Markup marked debug only. New 11.1b venv table + delivery-path commands. Tests re-run in both venvs (12). Copyright note for the whole project (10.1). Owner-reported problems added (15.1). Chapter 16 is now PLAN v4 (phases 0-7 as checklists) + milestones M1-M9; old Phase A-D table and Seed-VC next steps removed. Cover shows the guide version. Git info updated to `528b9d8`. |
| 2026-12-07 | 1.x | Guide at `89bf2ae`: expression, onset fix, template engine, refactor day 1. |

`LyricSmith_Guide_prev.pdf` = the build before the current one (for v3.1: the v3.0 PDF committed in `29dad8c`, 92 pages).

**Removed or changed in v3.1:**

- The raw placeholder A5_SWEEP (in double square brackets) in A5 (v3.0 PDF): replaced by the real sweep numbers.
- A5 "clear words went from 0.87 to 0.70" as the after-SVC result: that was one run (`eval_full`); the sweep run of the same setting gave 0.87. Both are now shown, with the noise explained.
- A5 bar chart "before vs after, English + Tamil": now one chart, first vs best setting vs ceiling (English); Tamil in text.
- Git: "HEAD `32ff9e5`, SVC / eval / sweep work not committed": now HEAD `29dad8c` with that work committed (15).
- Next step "Commit the SVC, eval and sweep work": done in `29dad8c`, removed (18).
- 4.24 `workers/svc_worker.py`: 409 -> 414 lines, every function line number +2 to +5.
- 11.9 title "Results so far (2026-12-08)" -> "Results (2026-12-09)"; the 2026-12-08 rows are kept as history, and their 91 % / 95 % melody numbers are marked as a different, earlier measurement.
- Chapter titles A3, A4, A6 shortened (they wrapped onto two lines).
- `_prev.pdf` now holds the v3.0 PDF (was v2.1).

**Removed in v3.0 as no longer true:**

- "8 test files, 130 tests, two venvs" (13, M1) and "test_svc_voice: 12 tests": now 10 files, 147 tests, three venvs; test_svc_voice has 14.
- The misplaced golden-check row that sat under a paragraph in chapter 13 (rendered as a stray table); now a row of the test table.
- "Current state (2026-12-08)" and the v2.1 working-tree file list (15).
- Next step "SVC speed test: `--svc-steps 10` vs 15" and phase 7 "fewer steps (test 10 vs 15)": the sweep tested 15 / 25 / 30 steps instead; 10 is not tested.
- 11.9 "Results so far (2026-12-08)" as the latest numbers: replaced by the eval + sweep of 2026-12-09 (the 2026-12-08 A/B rows are kept as history).
- "The other 5 test files" (11.8): now 7.
- Cover title "Complete Project Guide" (now "Guide", for two readers).

## 21. Decision log

> In short: the main design decisions, when they were made and why. Source: PROJECT_SCAN.txt changelog, LICENSES_MODELS.md and the owner's requests. A "why" that is not written down anywhere says so.

| Date | Decision | Why | Where |
|---|---|---|---|
| 2026-12-05 | WORLD vocoder renderer (`sing_world.py`) as the best voice | Keeps formants while changing pitch and length; no GPU, no dataset | PROJECT_SCAN changelog `554b605` |
| by 2026-12-05 (exact date unknown) | edge-tts (Microsoft neural voices) as the base voice | Free, good neural voices incl. Tamil (`ta-IN-PallaviNeural`), word timings (WordBoundary) for cutting syllables. Risk: unofficial client, needs internet (O10) | 7.1, PROJECT_SCAN 6 |
| 2026-12-06 | One voice per song | Per-word voices sounded like many people; one line said once and cut by word times keeps one timbre and one pitch centre (note error 1.76 -> 0.38 st) | PROJECT_SCAN changelog "ONE VOICE" |
| 2026-12-06 | 4 speed levels (fast 0.25, normal 0.5, slow 0.75, hold 1.25 beat) | A small fixed set is easy to learn later (PLAN v4 phase 3) and keeps the rhythm readable | `melody_generator.LEVELS`, PROJECT_SCAN changelog |
| by 2026-12-06 (exact date unknown) | Python 3.11 venv for WORLD / ML, 3.14 only for light scripts | pyworld has no 3.14 Windows wheel | 11.4 |
| 2026-12-07 | Templates keep only a song's skeleton, never notes or lyrics | Copyright: no copying of other people's melodies or words | 10.1 |
| 2026-12-07 | Golden check after every refactor step | Proves a code move changed no output | 13.1 |
| 2026-12-08 | Seed-VC (f0-conditioned SVC) for the singing timbre | Root cause of the robotic sound is the TTS timbre (O1); Seed-VC keeps our melody and timing and works zero-shot from 10-30 s | 11.1, 11.2 |
| 2026-12-08 | Separate `.venv_svs` for torch CUDA + Seed-VC | Heavy, pinned packages would risk pyworld / Demucs / golden output in `.venv311`; torch 2.4.1 because 2.4.0 needs a missing DLL | 11.4 |
| 2026-12-08 | WORLD stays the default and the fallback | A song is always written, even without GPU or `.venv_svs` | 11.2 |
| 2026-12-08 | Test voice test2 = local test only; commercial use undecided | Its licence is unknown; the Seed-VC singing model's training data licence is not stated | 11.10, LICENSES_MODELS.md |
| 2026-12-09 | Sweep rule: rank by gated WER/CER, then speaker, then time; close match = WER <= 0.18 and speaker >= 0.65; length_adjust fixed 1.0 | Clarity first (words must be understood), speaker second; 1.0 keeps our timing | `tools/sweep_svc.py`, 4.29 |
| 2026-12-09 | Sweep default setting | **Pending**: the owner chooses by ear from the best 3 (11.9) | 18 |
| 2026-12-09 | No Groq (no hosted LLM service in the pipeline) | Owner decision; the reason is not written down in the repo. There is no Groq code. PLAN v4 phase 5 keeps any LLM optional | owner request (guide v3.1) |
| 2026-12-09 | Guide in English only | Owner decision (guide v3.1 request) | this guide |

## 22. Index of CLI flags

> In short: every command-line flag -> the script(s) that accept it -> the chapter that explains it. Taken from the `add_argument` calls in the code (2026-12-09); `svc_worker.py` and `check_golden.py` read `sys.argv` directly.

| Flag | Script(s) | Chapter |
|---|---|---|
| `--auto on/off` | sing_world / lyricsmith.main, delivery, sing_voice, template_engine.fit | 12.2, 12.3 |
| `--backing` | sing_world, delivery, sing_voice, fit_template | 12.2, 7.6 |
| `--beat` | sing_world, make_song, delivery, sing_voice, fit_template | 12.2, 12.4 |
| `--bpm` | sing_world, make_song, delivery, sing_voice, fit_template, export, template_engine.fit | 12.2, 12.4 |
| `--bpm-hint` | template_engine.analyze | 12.3 |
| `--demucs` | tools/prepare_voice | 11.5 |
| `--depth` | sing_voice, fit_template | 12.4 |
| `--device auto/cuda/cpu` | tools/eval_svc | 4.28 |
| `--dump-syllables` | sing_world, delivery (`add_tamil_flags`) | 12.2, 6 |
| `--engine edge/sapi/espeak` | sing_voice, fit_template | 12.4 |
| `--expr-config` | sing_world | 12.2, 8 |
| `--expression on/off` | sing_world | 12.2, 8 |
| `--extra WAV` | tools/eval_svc | 4.28 |
| `--formant` | sing_world | 12.2 |
| `--frames` | eval_voice | 12.4 |
| `--gamaka` | sing_world | 12.2, 8 |
| `--heavy-coda-hold` / `--no-heavy-coda-hold` | sing_world, delivery | 12.2, 6.3 |
| `--idle-min N` | workers/svc_worker (`--serve`) | 11.6 |
| `--in FILE` | tools/prepare_voice | 11.5 |
| `--job` | tools/eval_svc | 4.28 |
| `--lang auto/en/ta` | tools/eval_svc | 4.28 |
| `--layout compact/full` | sing_world, template_engine.fit | 12.2, 12.3 |
| `--list` | fit_template | 12.4 |
| `--list-voices` | sing_voice | 12.4 |
| `--lyrics` | sing_world, make_song, delivery, sing_voice, fit_template, template_engine.fit, tools/debug_onsets | 12.2, 12.4 |
| `--make` | tools/check_golden | 13.1 |
| `--markup-to-plan FILE` | fit_template | 12.4, 5.3b |
| `--max-s`, `--min-s` | tools/prepare_voice | 12.4 |
| `--name NAME` | tools/prepare_voice | 11.5 |
| `--no-backing` | make_song | 12.4 |
| `--no-demucs` | template_engine.analyze | 12.3 |
| `-o` / `--out` | template_engine.analyze, template_engine.fit; `--out DIR` tools/debug_onsets | 12.3, 12.4 |
| `--octave` | sing_world, export, eval_voice, tools/debug_onsets | 12.2, 11.6 |
| `--off a,b` | make_song | 12.4 |
| `--only a,b` | tools/sweep_svc | 4.29 |
| `--onset-fix on/off` | sing_world | 12.2, 9 |
| `--out-dir` | tools/prepare_voice, tools/eval_svc | 12.4, 4.28 |
| `--pitch crepe/pyin` | template_engine.analyze | 12.3 |
| `--plain` | make_song | 12.4 |
| `--ref WAV` | tools/eval_svc | 4.28 |
| `--renderer world/svc/svs` | sing_world | 11.3, 12.2 |
| `--repeat-threshold` | template_engine.analyze | 12.3 |
| `--report` | template_engine.analyze, template_engine.fit | 12.3 |
| `--scale` | sing_world, make_song, delivery, sing_voice, fit_template, template_engine.fit | 12.2 |
| `--score` | tools/eval_svc | 4.28 |
| `--sections-override FILE` | template_engine.analyze | 5.5, 12.3 |
| `--seed` | sing_world, make_song, delivery, sing_voice, fit_template, template_engine.fit | 12.2 |
| `--serve`, `--stop` | workers/svc_worker | 11.6 |
| `--shift`, `--shifter` | sing_voice, fit_template | 12.4 |
| `--sing` | fit_template | 2.1, 12.4 |
| `--song` | tools/sweep_svc | 4.29 |
| `--split-test` | sing_world | 12.2 |
| `--stems` | make_song | 12.4 |
| `run` / `gate` / `report` (positional step) | tools/sweep_svc | 4.29 |
| `--subdiv` | template_engine.analyze | 12.3 |
| `--svc-engine`, `--svc-ref`, `--svc-semitone`, `--svc-server`, `--svc-steps` | sing_world | 11.6, 12.2 |
| `--sweep DIR` | tools/eval_svc | 4.28 |
| `--tag` | sing_world, make_song, delivery, sing_voice, fit_template, tools/eval_svc, tools/sweep_svc (report) | 12.2, 4.28, 4.29 |
| `--target-lufs` | tools/prepare_voice | 12.4 |
| `--template` | sing_world (template.json), fit_template (delivery template id), template_engine.fit | 10.5, 12.2, 12.4 |
| `--voice` | sing_world, sing_voice, fit_template, eval_voice | 12.2, 12.4 |
| `--voice-name NAME` | sing_world | 11.6 |
| `--wiggle` | sing_world, delivery, sing_voice | 12.2 |
| `--words` | tools/debug_onsets | 12.4 |
