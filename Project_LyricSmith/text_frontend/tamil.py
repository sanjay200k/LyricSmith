"""Shim (refactor day 1): the Tamil front-end moved to lyricsmith/tamil_prosody.py.
Old imports (`from text_frontend import tamil`) keep working through this re-export."""
from lyricsmith.tamil_prosody import *                 # noqa: F401,F403
from lyricsmith.tamil_prosody import _units            # noqa: F401  (private, re-exported too)
