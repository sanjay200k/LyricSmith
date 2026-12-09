"""Leave-one-out speaker check of prepare_voice candidates. Runs in .venv_svs (CAMPPlus from the
Seed-VC checkpoints, same embedding as tools/eval_svc.py). Called by tools/prepare_voice.py.

   .venv_svs\\Scripts\\python.exe tools\\spk_pick.py voices\\NAME_candidates\\1.wav 2.wav 3.wav

Prints one JSON line: {"scores": [...], "pick": index} - each candidate's mean cosine similarity to
the OTHER candidates; the highest is the most typical sound of the singer.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)


def main(argv):
    paths = argv[1:]
    if len(paths) < 2:
        print(__doc__); return 2
    import eval_svc as ev
    M = ev.Models(device="cpu")                  # tiny model; CPU keeps the GPU free for a running server
    embs = [M.embed(ev.read16(p)[0]) for p in paths]
    sc = ev.loo_scores(embs)
    print(json.dumps({"scores": sc, "pick": max(range(len(sc)), key=lambda i: (sc[i], -i))}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
