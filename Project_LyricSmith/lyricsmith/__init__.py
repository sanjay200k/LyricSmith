"""LyricSmith package (refactor day 1): the working pipeline split into modules.

lyrics_parser -> tamil_prosody -> song_structure -> melody_generator -> vocal_renderer
-> audio_mixer, orchestrated by main.py. The old top-level scripts (make_song.py,
delivery.py, sing_world.py, text_frontend/tamil.py) re-export the moved names, so old
imports and commands keep working.
"""
