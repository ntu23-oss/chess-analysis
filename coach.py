"""Analyze your moves with Stockfish and find where you lose games.

    brew install stockfish
    python3 coach.py analyze --me YOUR_NAME [--me OTHER_NAME] --depth 14
    python3 coach.py report

analyze writes moves.csv (one row per move you played); report reads it and writes
REPORT.md plus puzzles.csv (your worst positions, to re-solve).

Move quality uses win probability, not raw centipawns, the way Lichess does: dropping
from +8 to +5 changes nothing, dropping from +1 to -2 loses the game.
    inaccuracy: you lost 10-20 points of win chance, mistake 20-30, blunder 30+
"""
from __future__ import annotations

import argparse
import csv
import math
import pathlib
import re
import sys

import chess
import chess.engine
import chess.pgn

HERE = pathlib.Path(__file__).resolve().parent
PIECE_VALUES = {chess.QUEEN: 9, chess.ROOK: 5, chess.BISHOP: 3, chess.KNIGHT: 3}
CLK = re.compile(r"\[%clk (\d+):(\d+):(\d+(?:\.\d+)?)\]")


# ---------------------------------------------------------------- pure helpers
def win_chance(cp: float) -> float:
    """Centipawns (side to move's view) -> win chance in [-1, 1], Lichess's curve."""
    return 2 / (1 + math.exp(-0.00368208 * cp)) - 1


def classify(drop: float) -> str:
    """drop = loss in win chance on the [-1, 1] scale, so 0.3 = 15 percentage points of win probability."""
    if drop >= 0.3:
        return "blunder"
    if drop >= 0.2:
        return "mistake"
    if drop >= 0.1:
        return "inaccuracy"
    return "ok"


def phase(board: chess.Board, fullmove: int) -> str:
    """Opening: first 12 moves. Endgame: 13 or fewer points of non-pawn material
    on the board for both sides together. Middlegame otherwise."""
    if fullmove <= 12:
        return "opening"
    material = sum(PIECE_VALUES.get(p.piece_type, 0) for p in board.piece_map().values())
    return "endgame" if material <= 13 else "middlegame"


def clock_seconds(comment: str) -> float | None:
    m = CLK.search(comment or "")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None


def game_id(h) -> str:
    """Chess.com sets Site to "Chess.com" on every game; its Link header is unique."""
    if h.get("Link"):
        return h["Link"]
    site = h.get("Site", "")
    if site.startswith("http"):
        return site
    return "|".join(h.get(k, "") for k in ("Date", "UTCTime", "White", "Black"))


def opening_family(h) -> str:
    """Lichess: 'Sicilian Defense: Bowdler Attack' -> 'Sicilian Defense'.
    Chess.com: '.../openings/Sicilian-Defense-Bowdler-Attack-2...Nc6' -> 'Sicilian Defense Bowdler Attack'."""
    name = h.get("Opening", "")
    if name:
        return name.split(":")[0].strip()
    url = h.get("ECOUrl", "")
    words = []
    for w in url.rsplit("/", 1)[-1].split("-"):
        if any(ch.isdigit() for ch in w) or "." in w:
            break
        words.append(w)
    return " ".join(words[:3]) or h.get("ECO", "")


def base_seconds(time_control: str) -> float | None:
    """'600+5' -> 600. Correspondence and unknown -> None."""
    m = re.match(r"(\d+)", time_control or "")
    return float(m[1]) if m else None


# ---------------------------------------------------------------- engine
class Evaluator:
    """Wraps Stockfish. evaluate(board) returns centipawns from the side to move's view."""

    def __init__(self, path="stockfish", depth=14):
        self.engine = chess.engine.SimpleEngine.popen_uci(path)
        self.limit = chess.engine.Limit(depth=depth)

    def evaluate(self, board):
        info = self.engine.analyse(board, self.limit)
        return info["score"].relative.score(mate_score=10000), info.get("pv", [None])[0]

    def close(self):
        self.engine.quit()


def analyze_game(game, me: set[str], ev, platform: str) -> list[dict]:
    h = game.headers
    white, black = h.get("White", ""), h.get("Black", "")
    if white.lower() in me:
        my_color = chess.WHITE
    elif black.lower() in me:
        my_color = chess.BLACK
    else:
        return []
    tc_base = base_seconds(h.get("TimeControl", ""))
    rows, board = [], game.board()
    before, best = ev.evaluate(board)
    for node in game.mainline():
        mover = board.turn
        fullmove = board.fullmove_number
        ph = phase(board, fullmove)
        fen = board.fen()
        san = board.san(node.move)
        best_san = board.san(best) if best is not None and best in board.legal_moves else ""
        board.push(node.move)
        after, next_best = ev.evaluate(board)
        if mover == my_color:
            drop = win_chance(before) - win_chance(-after)   # after is from the opponent's view
            clk = clock_seconds(node.comment)
            rows.append({
                "platform": platform, "game": game_id(h), "date": h.get("UTCDate", h.get("Date", "")),
                "time_control": h.get("TimeControl", ""), "color": "white" if my_color else "black",
                "result": h.get("Result", ""), "eco": h.get("ECO", ""),
                "opening": opening_family(h),
                "move_no": fullmove, "phase": ph, "move": san, "best": best_san,
                "eval_before": before, "win_drop": round(max(drop, 0.0), 4),
                "quality": classify(drop), "clock_s": clk,
                "clock_share": round(clk / tc_base, 3) if clk is not None and tc_base else None,
                "fen": fen,
            })
        before, best = after, next_best
    return rows


def cmd_analyze(a):
    me = {n.lower() for n in a.me}
    files = sorted((HERE / "games").glob("*.pgn"))
    if not files:
        sys.exit("No games/*.pgn yet: run fetch.py first")
    ev = Evaluator(a.stockfish, a.depth)
    out = HERE / "moves.csv"
    writer, n = None, 0
    with out.open("w", newline="") as f:
        for path in files:
            platform = path.stem.split("_")[0]
            with path.open() as pgn:
                while (game := chess.pgn.read_game(pgn)) is not None:
                    rows = analyze_game(game, me, ev, platform)
                    if not rows:
                        continue
                    if writer is None:
                        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                        writer.writeheader()
                    writer.writerows(rows)
                    n += 1
                    if n % 25 == 0:
                        print(f"  {n} games")
                    if a.limit and n >= a.limit:
                        break
    ev.close()
    print(f"analyzed {n} games -> {out.name}")


# ---------------------------------------------------------------- report
def cmd_report(a):
    import pandas as pd

    m = pd.read_csv(HERE / "moves.csv")
    bad = m["quality"].isin(["mistake", "blunder"])
    m["bad"] = bad
    lines = ["# Where I lose games", "",
             f"{m['game'].nunique()} games, {len(m):,} of my moves analyzed.", ""]

    def table(df):
        try:
            return df.to_markdown()
        except ImportError:  # tabulate not installed
            return "```\n" + df.to_string() + "\n```"

    def rate(g):
        return g.agg(moves=("bad", "size"), mistakes_per_100=("bad", lambda s: round(100 * s.mean(), 1)),
                     blunders_per_100=("quality", lambda s: round(100 * (s == "blunder").mean(), 1)),
                     avg_win_drop=("win_drop", lambda s: round(s.mean(), 3)))

    lines += ["## By phase", "", table(rate(m.groupby("phase"))), ""]
    lines += ["## By color", "", table(rate(m.groupby("color"))), ""]

    t = m.dropna(subset=["clock_share"]).copy()
    if len(t):
        t["clock"] = pd.cut(t["clock_share"], [-0.01, 0.1, 0.25, 0.5, 10],
                            labels=["under 10% left", "10-25%", "25-50%", "over 50%"])
        lines += ["## By time left on the clock", "", table(rate(t.groupby("clock", observed=True))), ""]

    by_open = m.groupby("opening").agg(games=("game", "nunique"), moves=("bad", "size"),
                                       mistakes_per_100=("bad", lambda s: round(100 * s.mean(), 1)))
    by_open = by_open[by_open["games"] >= a.min_games].sort_values("mistakes_per_100", ascending=False)
    lines += [f"## Openings (at least {a.min_games} games), worst first", "", table(by_open.head(15)), ""]

    first = (m[bad].sort_values("move_no").groupby("game").head(1))
    lines += ["## When the first real mistake happens", "",
              f"Median move of the first mistake or blunder: {first['move_no'].median():.0f}. "
              f"Share in the opening: {100 * (first['phase'] == 'opening').mean():.0f}%.", ""]

    worst = m.sort_values("win_drop", ascending=False).head(a.puzzles)
    worst[["fen", "move", "best", "win_drop", "phase", "opening", "game"]].to_csv(HERE / "puzzles.csv", index=False)
    lines += [f"## Study list", "",
              f"`puzzles.csv` holds your {a.puzzles} costliest positions with the move you played and the engine's choice. "
              "Paste a FEN into lichess.org/analysis and find the best move before looking.", ""]
    (HERE / "REPORT.md").write_text("\n".join(lines))
    print("wrote REPORT.md and puzzles.csv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    an = sub.add_parser("analyze")
    an.add_argument("--me", action="append", required=True, help="your username; repeat for each platform")
    an.add_argument("--depth", type=int, default=14)
    an.add_argument("--stockfish", default="stockfish")
    an.add_argument("--limit", type=int, help="stop after this many games")
    rp = sub.add_parser("report")
    rp.add_argument("--min-games", type=int, default=5)
    rp.add_argument("--puzzles", type=int, default=50)
    a = ap.parse_args()
    {"analyze": cmd_analyze, "report": cmd_report}[a.cmd](a)
