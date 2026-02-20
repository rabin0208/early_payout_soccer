#!/usr/bin/env python3
"""
Early payout analysis for soccer matches.

Early payout: a team was at least 2 goals ahead at any point in the match.
Comeback: of those matches, the team that led by 2+ goals did not win (drew or lost).
"""

import argparse
import re
from pathlib import Path
from typing import List, Optional, Tuple

import pandas as pd


# League name -> filename pattern (substring to match)
LEAGUE_PATTERNS = {
    "mls": "usa-mls-matches",
    "liga-mx": "mexico-liga-mx-matches",
    "liga_mx": "mexico-liga-mx-matches",
    "segunda": "spain-segunda-division-matches",
    "spain-segunda": "spain-segunda-division-matches",
}


def to_sortable_minute(s: str) -> Optional[int]:
    """
    Convert goal timing strings (e.g. '45'3', '90+2', '46') to a sortable integer.

    Uses the convention: add 100 to second-half minutes so they sort after
    first-half stoppage time (45'N). E.g. 45'3=48 stays as 48, 46 becomes 146.
    """
    if pd.isna(s) or s == "":
        return None
    s = str(s).strip()
    if not s:
        return None

    # Stoppage time: 45'3, 90+2, etc.
    m = re.match(r"^(\d+)\s*['+]\s*(\d+)\s*$", s)
    if m:
        base, add = int(m.group(1)), int(m.group(2))
        val = base + add
        add_100 = base == 90  # Only second-half stoppage
        return val + 100 if add_100 else val

    # Plain minute
    try:
        val = int(re.sub(r"\D", "", s))
        return val + 100 if val >= 46 else val
    except ValueError:
        return None


def parse_goal_timings(timings_str: str) -> List[int]:
    """Parse a comma-separated string of goal timings into sortable minutes."""
    if pd.isna(timings_str) or timings_str == "":
        return []
    parts = [p.strip() for p in str(timings_str).split(",") if p.strip()]
    result = []
    for p in parts:
        m = to_sortable_minute(p)
        if m is not None:
            result.append(m)
    return sorted(result)


def load_league_data(data_dir: Path, league: str) -> pd.DataFrame:
    """Load all CSV files for the given league and return a combined DataFrame."""
    pattern = LEAGUE_PATTERNS.get(league.lower())
    if not pattern:
        available = ", ".join(LEAGUE_PATTERNS.keys())
        raise ValueError(
            f"Unknown league: {league}. Available: {available}"
        )

    files = sorted(data_dir.glob(f"*{pattern}*-stats.csv"))
    if not files:
        raise FileNotFoundError(
            f"No data files found for league '{league}' (pattern: *{pattern}*-stats.csv)"
        )

    dfs = [pd.read_csv(f) for f in files]
    return pd.concat(dfs, ignore_index=True)


def _check_match_early_payout_and_comeback(
    home_timings_str: str,
    away_timings_str: str,
    home_ft: int,
    away_ft: int,
) -> Tuple[bool, bool, Optional[str]]:
    """
    Check if a match had an early payout (2+ goal lead at any point) and a comeback.
    Returns (early_payout_occurred, was_comeback, leader_team).
    leader_team is 'home' or 'away' (team that first had 2+ goal lead), or None.
    """
    home_timings = parse_goal_timings(home_timings_str)
    away_timings = parse_goal_timings(away_timings_str)

    events: List[Tuple[int, str]] = (
        [(m, "home") for m in home_timings] + [(m, "away") for m in away_timings]
    )
    events.sort(key=lambda x: (x[0], x[1] == "away"))

    home_score, away_score = 0, 0
    early_payout = False
    leader_team: Optional[str] = None

    for _minute, side in events:
        if side == "home":
            home_score += 1
        else:
            away_score += 1

        if home_score >= away_score + 2 and not early_payout:
            early_payout = True
            leader_team = "home"
        elif away_score >= home_score + 2 and not early_payout:
            early_payout = True
            leader_team = "away"

    if not early_payout or leader_team is None:
        return early_payout, False, leader_team

    if leader_team == "home":
        comeback = home_ft <= away_ft
    else:
        comeback = away_ft <= home_ft

    return early_payout, comeback, leader_team


def run_analysis(df: pd.DataFrame) -> Tuple[dict, pd.DataFrame, pd.DataFrame]:
    """Compute early payout and comeback statistics. Returns (stats, early_payout_matches, comeback_matches)."""
    df = df.copy()

    if "status" in df.columns:
        df = df[df["status"].str.lower().eq("complete")].copy()

    df["home_team_goal_count"] = pd.to_numeric(df["home_team_goal_count"], errors="coerce").fillna(0).astype(int)
    df["away_team_goal_count"] = pd.to_numeric(df["away_team_goal_count"], errors="coerce").fillna(0).astype(int)

    total_matches = len(df)

    results = df.apply(
        lambda row: _check_match_early_payout_and_comeback(
            row["home_team_goal_timings"],
            row["away_team_goal_timings"],
            int(row["home_team_goal_count"]),
            int(row["away_team_goal_count"]),
        ),
        axis=1,
        result_type="expand",
    )
    results.columns = ["early_payout", "comeback", "leader_team"]

    df = pd.concat([df, results], axis=1)
    early_payout_matches = df[df["early_payout"]].copy()
    comeback_matches = df[df["comeback"]].copy()

    num_early_payout = results["early_payout"].sum()
    num_comebacks = results["comeback"].sum()

    early_payout_pct = 100 * num_early_payout / total_matches if total_matches else 0
    comeback_pct = 100 * num_comebacks / num_early_payout if num_early_payout else 0

    # Max consecutive early payout games without a comeback (chronological order)
    ep_ordered = df[df["early_payout"]].copy()
    if "timestamp" in ep_ordered.columns:
        ep_ordered = ep_ordered.sort_values("timestamp")
    elif "date_GMT" in ep_ordered.columns:
        ep_ordered = ep_ordered.sort_values("date_GMT")

    max_ep_streak = 0
    current_streak = 0
    for is_comeback in ep_ordered["comeback"]:
        if is_comeback:
            current_streak = 0
        else:
            current_streak += 1
            max_ep_streak = max(max_ep_streak, current_streak)

    # Max consecutive games without a comeback (all matches, chronological order)
    all_ordered = df.copy()
    if "timestamp" in all_ordered.columns:
        all_ordered = all_ordered.sort_values("timestamp")
    elif "date_GMT" in all_ordered.columns:
        all_ordered = all_ordered.sort_values("date_GMT")

    max_no_comeback_streak = 0
    current_streak = 0
    for is_comeback in all_ordered["comeback"]:
        if is_comeback:
            current_streak = 0
        else:
            current_streak += 1
            max_no_comeback_streak = max(max_no_comeback_streak, current_streak)

    stats = {
        "total_matches": total_matches,
        "early_payout": int(num_early_payout),
        "comebacks": int(num_comebacks),
        "early_payout_pct": early_payout_pct,
        "comeback_pct_of_early_payout": comeback_pct,
        "max_early_payout_without_comeback": max_ep_streak,
        "max_games_without_comeback": max_no_comeback_streak,
    }
    return stats, early_payout_matches, comeback_matches


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Early payout analysis: matches with 2+ goal lead and comebacks"
    )
    parser.add_argument(
        "league",
        choices=["mls", "liga-mx", "liga_mx", "segunda", "spain-segunda"],
        help="League to analyze (mls, liga-mx, or segunda)",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data",
        help="Directory containing CSV data files",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "results" / "tables",
        help="Directory to save early_payout and comeback tables",
    )
    args = parser.parse_args()

    df = load_league_data(args.data_dir, args.league)
    stats, early_payout_matches, comeback_matches = run_analysis(df)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    league_slug = args.league.replace("-", "_").replace(" ", "_")
    early_payout_matches.to_csv(args.output_dir / f"{league_slug}_early_payout_matches.csv", index=False)
    comeback_matches.to_csv(args.output_dir / f"{league_slug}_comeback_matches.csv", index=False)

    league_display = {
        "mls": "MLS",
        "liga-mx": "Liga MX",
        "liga_mx": "Liga MX",
        "segunda": "Spain Segunda Division",
        "spain-segunda": "Spain Segunda Division",
    }
    name = league_display.get(args.league, args.league)

    print(f"\n{'='*50}")
    print(f"Early Payout Analysis: {name}")
    print(f"{'='*50}")
    print(f"Total matches analyzed:    {stats['total_matches']}")
    print(f"Early payouts (2+ goal lead): {stats['early_payout']} ({stats['early_payout_pct']:.1f}%)")
    print(
        f"Comebacks (2+ goal leader didn't win): {stats['comebacks']} "
        f"({stats['comeback_pct_of_early_payout']:.1f}% of early payouts)"
    )
    print(f"Max early payouts without comeback:   {stats['max_early_payout_without_comeback']}")
    print(f"Max games without comeback:           {stats['max_games_without_comeback']}")
    print(f"\nSaved to {args.output_dir}:")
    print(f"  - {league_slug}_early_payout_matches.csv")
    print(f"  - {league_slug}_comeback_matches.csv")
    print(f"{'='*50}\n")


if __name__ == "__main__":
    main()
