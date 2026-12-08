"""Tiny .env loader (no extra library).

Reads KEY=value lines from .env next to this file and puts them in os.environ,
but only when the key is not already set. Never prints values.

    import config
    config.load_env()
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = ["GOOGLE_TTS_API_KEY", "ELEVENLABS_API_KEY", "EDGE_VOICE", "PIPER_MODEL",
        "SVS_PYTHON", "SEEDVC_DIR", "SOULX_DIR", "SVC_REF_WAV"]       # --renderer svc (lyricsmith/renderers)


def load_env(path=None):
    """Load .env into os.environ. Returns the key NAMES that were set."""
    path = path or os.path.join(HERE, ".env")
    if not os.path.isfile(path):
        return []
    loaded = []
    with open(path, encoding="utf-8-sig") as f:      # utf-8-sig drops a BOM
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export "):].strip()
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if key and value and key not in os.environ:
                os.environ[key] = value
                loaded.append(key)
    return loaded


if __name__ == "__main__":
    load_env()
    for k in KEYS:
        print(f"{k}: {'set' if os.environ.get(k) else 'empty'}")
