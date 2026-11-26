"""Run: python3 -m pytest tests -q   (no Stockfish needed: a material-count engine stands in)"""
import io
import pathlib
import sys

import chess
import chess.pgn
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import coach  # noqa: E402

VALUES = {chess.PAWN: 100, chess.KNIGHT: 300, chess.BISHOP: 300, chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


def material(board):
    return sum(VALUES[p.piece_type] * (1 if p.color == board.turn else -1) for p in board.piece_map().values())


class MaterialEngine:
    """Stand-in for Stockfish: a one-move search on material, from the side to move's view."""

    def evaluate(self, board):
        best, best_move = material(board), None
        for mv in board.legal_moves:
            board.push(mv)
            score = -material(board)
            board.pop()
            if best_move is None or score > best:
                best, best_move = score, mv
        return best, best_move


PGN = """[Event "Rated Blitz game"]
[Site "https://lichess.org/abc123"]
[White "nathan"]
[Black "opponent"]
[Result "0-1"]
[TimeControl "300+0"]
[ECO "C20"]
[Opening "King's Pawn Game"]

1. e4 { [%clk 0:05:00] } e5 { [%clk 0:05:00] } 2. Qh5 { [%clk 0:04:55] } Nc6 { [%clk 0:04:58] }
3. Qxe5+ { [%clk 0:00:20] } Nxe5 { [%clk 0:04:50] } 0-1
"""


def game():
    return chess.pgn.read_game(io.StringIO(PGN))


def test_win_chance_is_symmetric_and_bounded():
    assert coach.win_chance(0) == 0
    assert coach.win_chance(300) == pytest.approx(-coach.win_chance(-300))
    assert -1 <= coach.win_chance(-10000) < coach.win_chance(10000) <= 1


@pytest.mark.parametrize("drop,label", [(0.05, "ok"), (0.12, "inaccuracy"), (0.25, "mistake"), (0.5, "blunder")])
def test_classify(drop, label):
    assert coach.classify(drop) == label


def test_clock_and_time_control_parsing():
    assert coach.clock_seconds("[%clk 0:04:55]") == 295
    assert coach.clock_seconds("no clock") is None
    assert coach.base_seconds("300+0") == 300
    assert coach.base_seconds("-") is None


def test_phase():
    assert coach.phase(chess.Board(), 1) == "opening"
    assert coach.phase(chess.Board(), 20) == "middlegame"
    assert coach.phase(chess.Board("8/5k2/8/8/8/3R4/5K2/8 w - - 0 40"), 40) == "endgame"


def test_only_my_moves_and_the_queen_blunder_is_caught():
    rows = coach.analyze_game(game(), {"nathan"}, MaterialEngine(), "lichess")
    assert [r["move"] for r in rows] == ["e4", "Qh5", "Qxe5+"]
    assert all(r["color"] == "white" for r in rows)
    blunder = rows[-1]
    assert blunder["quality"] == "blunder"
    assert blunder["clock_s"] == 20 and blunder["clock_share"] == pytest.approx(0.067, abs=1e-3)
    assert rows[0]["quality"] == "ok"


def test_games_without_me_are_skipped():
    assert coach.analyze_game(game(), {"someone_else"}, MaterialEngine(), "lichess") == []


def test_report_runs_end_to_end(tmp_path, monkeypatch):
    import csv
    rows = coach.analyze_game(game(), {"nathan"}, MaterialEngine(), "lichess") * 6
    for i, r in enumerate(rows):
        r["game"] = f"g{i // 3}"
    monkeypatch.setattr(coach, "HERE", tmp_path)
    with (tmp_path / "moves.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    coach.cmd_report(type("A", (), {"min_games": 1, "puzzles": 5})())
    report = (tmp_path / "REPORT.md").read_text()
    assert "By phase" in report and "Openings" in report
    assert (tmp_path / "puzzles.csv").exists()


def test_game_id_and_opening_family():
    cc = {"Site": "Chess.com", "Link": "https://www.chess.com/game/live/123",
          "ECOUrl": "https://www.chess.com/openings/Sicilian-Defense-Bowdler-Attack-2...Nc6"}
    assert coach.game_id(cc) == "https://www.chess.com/game/live/123"
    assert coach.opening_family(cc) == "Sicilian Defense Bowdler"
    li = {"Site": "https://lichess.org/abc", "Opening": "Sicilian Defense: Bowdler Attack"}
    assert coach.game_id(li) == "https://lichess.org/abc"
    assert coach.opening_family(li) == "Sicilian Defense"
