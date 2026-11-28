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

From 421 games and 12,939 of my moves, the middlegame is where I lose: 15.3 mistakes per 100 moves, against 8.8 in the opening and 3.1 in the endgame. Time pressure isn't the problem. With under 10% of my clock left I make 9.3 mistakes per 100, slightly fewer than the 11.9 I make with more than half my time left, and my rates as White and Black are nearly identical. The first real mistake still tends to come early, at a median of move 10, and two thirds of the time it falls inside the opening, so the middlegame trouble often starts with a position I've already damaged. Among openings with enough games to matter, the Caro-Kann (26 games, 12.0 per 100) and the Sicilian lines are my most played and run close to my overall rate; the Pirc looks worst at 21.3, but on only 5 games.

## Tests

`python3 -m pytest tests -q` runs without Stockfish: a one-move material search stands in for the engine.
