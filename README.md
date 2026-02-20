# Early Payout Soccer Analysis

Analysis of soccer match data to identify **early payout** scenarios and **comebacks**. Designed for leagues where bookmakers offer early-payout promotions (e.g., a bet pays out if your team leads by 2+ goals at any point, regardless of the final result).

## Definitions

- **Early payout** — A team was **at least 2 goals ahead** at some point in the match. A 1-goal lead does not count.

- **Comeback** — Among early payout matches: the team that led by 2+ goals **did not win** the match (drew or lost). Example: 2–0 at 60′, final score 2–2.

## How It Works

1. **Goal timing parsing** — The script reads `home_team_goal_timings` and `away_team_goal_timings` (comma-separated strings like `"34,80"` or `"45'3,52,72,80"`). It converts values such as `45'3` (first-half stoppage) and `90+2` (second-half stoppage) into sortable match minutes so chronology is correct.

2. **Score reconstruction** — Goals are sorted by minute, then the script steps through them in order, updating home and away scores and checking if either side ever leads by 2 or more goals.

3. **Early payout detection** — If either team reaches a 2-goal lead at any moment, the match is marked as an early payout. The first team to do so is stored as `leader_team` (`home` or `away`).

4. **Comeback detection** — For each early payout match, the script checks whether `leader_team` won at full time. If not (draw or loss), it is marked as a comeback.

5. **Streaks** — Using the match date/timestamp, it computes:
   - **Max early payouts without comeback** — Longest run of consecutive early payout matches where the leader won.
   - **Max games without comeback** — Longest run of consecutive matches (all matches) with no comeback.

## Setup

Create the conda environment:

```bash
conda env create -f environment.yml
conda activate early_payout_soccer
```

## Usage

```bash
python scripts/early_payout_analysis.py <league>
```

**Supported leagues:**

| League | Argument |
|--------|----------|
| MLS | `mls` |
| Liga MX | `liga-mx` or `liga_mx` |
| Spain Segunda Division | `segunda` or `spain-segunda` |

**Options:**

- `--data-dir` — Directory with CSV files (default: `data/`)
- `--output-dir` — Directory for output tables (default: `results/tables/`)

**Example:**

```bash
python scripts/early_payout_analysis.py segunda
```

## Output

### Console

- Total matches analyzed
- Count and share of early payouts
- Count and share of comebacks (among early payouts)
- Max early payouts without comeback
- Max games without comeback

### Saved Tables

All outputs go to `results/tables/` (or `--output-dir`):

- `{league}_early_payout_matches.csv` — Matches with an early payout (2+ goal lead)
- `{league}_comeback_matches.csv` — Subset of early payouts where the leader did not win

Each table adds:

- `early_payout` (bool) — Whether the match had an early payout
- `comeback` (bool) — Whether it was a comeback
- `leader_team` — `home` or `away` (team that first led by 2+)

## Data Format

CSV files in `data/` should:

- Match the pattern `*{league-pattern}*-stats.csv` (see `LEAGUE_PATTERNS` in the script)
- Include at least:
  - `home_team_goal_timings` — Comma-separated goal minutes (e.g. `"34,80"`, `"45'3,52"`)
  - `away_team_goal_timings`
  - `home_team_goal_count`, `away_team_goal_count` — Full-time scores
  - `status` — Use `complete` for finished matches
  - `timestamp` or `date_GMT` — For chronological ordering

**Goal timing format:**

- Plain minutes: `23`, `46`, `90`
- Stoppage: `45'3` (45+3), `90+2` (90+2)
