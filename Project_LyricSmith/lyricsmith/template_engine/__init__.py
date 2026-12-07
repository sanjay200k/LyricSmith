"""Template engine v0 (replaces the day-1 stub lyricsmith/template_engine.py).

  analyze.py : reference song WAV -> abstract skeleton (template.json, schema v1)
  fit.py     : template + my lyrics -> normal score.json (new melody, seeded)
  schema.py  : schema names + validate()   (docs/template_schema.md)

Only the skeleton is copied (tempo, meter, sections, syllable rhythm, stress, energy,
contour SHAPE). Never note values, lyrics or audio of the reference.
The older word-template system (delivery templates) still lives in fit_template.py.
"""
