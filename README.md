# chess-analysis

Finds where I actually lose chess games. It pulls my games from Chess.com and Lichess, has Stockfish grade every move I played, and reports where mistakes cluster: by game phase, color, opening and time left on the clock. Then it turns my costliest positions into a personal puzzle set.

Engines tell you the best move in one position. This answers a different question: across hundreds of games, what pattern keeps costing me points?

## Run it

```bash
brew install stockfish
pip install -r requirements.txt
python3 fetch.py --lichess LICHESS_NAME --chesscom CHESSCOM_NAME --max 300
python3 coach.py analyze --me LICHESS_NAME --me CHESSCOM_NAME --depth 14
python3 coach.py report
```

`analyze` takes a few seconds per game at depth 14. Use `--limit 50` for a quick first pass.

## How moves are graded

Raw centipawns overstate errors in won or lost positions, so moves are graded by lost win probability, using the same curve Lichess uses (win chance = 2 / (1 + e^(-0.00368 cp)) - 1). A drop of 0.1 on that scale is an inaccuracy, 0.2 a mistake and 0.3 a blunder.

Phase: the first 12 moves are the opening; the endgame starts when 13 or fewer points of non-pawn material remain; everything else is middlegame. Time pressure comes from the clock comments both sites embed in their PGNs.

## Output

- `REPORT.md`: mistake and blunder rates by phase, color, clock and opening, plus when the first real mistake tends to happen
- `puzzles.csv`: the positions where I lost the most, with my move and the engine's

## My findings

*Fill in after the first run: the phase and opening that cost the most, and whether time pressure matters.*

## Tests

`python3 -m pytest tests -q` runs without Stockfish: a one-move material search stands in for the engine.
