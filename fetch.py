"""Download your games as PGN into games/.

    python3 fetch.py --lichess YOUR_LICHESS_NAME --chesscom YOUR_CHESSCOM_NAME --max 300

Both APIs are public and need no key. Games already downloaded are kept.
"""
import argparse
import json
import pathlib
import time
import urllib.request

GAMES = pathlib.Path(__file__).resolve().parent / "games"
UA = {"User-Agent": "chess-analysis (personal game analysis)"}


def get(url, accept=None):
    headers = dict(UA)
    if accept:
        headers["Accept"] = accept
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r:
        return r.read().decode("utf-8")


def lichess(user, max_games):
    url = (f"https://lichess.org/api/games/user/{user}?max={max_games}"
           "&clocks=true&opening=true&evals=false&rated=true")
    pgn = get(url, accept="application/x-chess-pgn")
    (GAMES / f"lichess_{user}.pgn").write_text(pgn)
    print(f"lichess: {pgn.count('[Event ')} games")


def chesscom(user, max_games):
    archives = json.loads(get(f"https://api.chess.com/pub/player/{user.lower()}/games/archives"))["archives"]
    chunks, n = [], 0
    for url in reversed(archives):  # newest month first
        month = get(url + "/pgn")
        chunks.append(month)
        n += month.count("[Event ")
        time.sleep(0.5)
        if n >= max_games:
            break
    (GAMES / f"chesscom_{user}.pgn").write_text("\n\n".join(chunks))
    print(f"chess.com: {n} games")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lichess")
    ap.add_argument("--chesscom")
    ap.add_argument("--max", type=int, default=300)
    a = ap.parse_args()
    GAMES.mkdir(exist_ok=True)
    if a.lichess:
        lichess(a.lichess, a.max)
    if a.chesscom:
        chesscom(a.chesscom, a.max)
