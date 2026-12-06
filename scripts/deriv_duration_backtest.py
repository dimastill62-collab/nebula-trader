#!/usr/bin/env python3
"""Run the Deriv Synthetic Rise/Fall multi-expiry backtest outside the web dyno."""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

# Make the repository root importable when this file is executed from scripts/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATA_PROVIDER"] = "deriv"
import main


def main_cli():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-assets", type=int, default=0,
                        help="0 means all available Deriv Synthetic assets")
    parser.add_argument("--tick-count", type=int, default=30000)
    args = parser.parse_args()

    if args.max_assets < 0 or args.tick_count < 1000 or args.tick_count > 30000:
        parser.error("--max-assets must be >= 0 and --tick-count must be between 1000 and 30000")

    output_dir = Path("backtest-results")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_json = output_dir / "deriv-duration-backtest.json"
    output_csv = output_dir / "deriv-duration-backtest.csv"

    try:
        main.run_mass_duration_backtest(max_assets=args.max_assets, tick_count=args.tick_count)
        state = main._duration_backtest_state
    except Exception as exc:
        state = {
            "status": "failed",
            "message": str(exc),
            "durations": [],
            "errors": 1,
        }

    # Persist the full raw result even when some symbols fail.
    output_json.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = [
        "seconds", "label", "assets_supported", "signals", "wins", "losses",
        "draws", "accuracy", "ci_lower", "ci_upper", "max_losing_streak",
        "buy_wins", "buy_losses", "sell_wins", "sell_losses",
        "train_signals", "train_wins", "train_losses", "train_accuracy",
        "test_signals", "test_wins", "test_losses", "test_accuracy",
        "test_ci_lower", "test_ci_upper"
    ]
    with output_csv.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in state.get("durations", []):
            directions = row.get("by_direction", {})
            buy, sell = directions.get("BUY", {}), directions.get("SELL", {})
            periods = row.get("by_period", {})
            train, test = periods.get("train", {}), periods.get("test", {})
            writer.writerow({
                **row,
                "buy_wins": buy.get("wins", 0), "buy_losses": buy.get("losses", 0),
                "sell_wins": sell.get("wins", 0), "sell_losses": sell.get("losses", 0),
                "train_signals": train.get("signals", 0),
                "train_wins": train.get("wins", 0), "train_losses": train.get("losses", 0),
                "train_accuracy": row.get("train_accuracy"),
                "test_signals": test.get("signals", 0),
                "test_wins": test.get("wins", 0), "test_losses": test.get("losses", 0),
                "test_accuracy": row.get("test_accuracy"),
                "test_ci_lower": row.get("test_ci_lower"),
                "test_ci_upper": row.get("test_ci_upper"),
            })

    asset_csv = output_dir / "deriv-asset-diagnostics.csv"
    asset_fields = ["symbol", "seconds", "wins", "losses", "draws", "accuracy",
                    "test_signals", "test_wins", "test_losses", "test_accuracy",
                    "buy_wins", "buy_losses", "sell_wins", "sell_losses",
                    "test_buy_wins", "test_buy_losses", "test_sell_wins", "test_sell_losses"]
    with asset_csv.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=asset_fields, extrasaction="ignore")
        writer.writeheader()
        for row in state.get("asset_results", []):
            directions = row.get("by_direction", {})
            buy, sell = directions.get("BUY", {}), directions.get("SELL", {})
            test_directions = row.get("test_by_direction", {})
            test_buy, test_sell = test_directions.get("BUY", {}), test_directions.get("SELL", {})
            writer.writerow({**row,
                "buy_wins": buy.get("wins", 0), "buy_losses": buy.get("losses", 0),
                "sell_wins": sell.get("wins", 0), "sell_losses": sell.get("losses", 0),
                "test_buy_wins": test_buy.get("wins", 0), "test_buy_losses": test_buy.get("losses", 0),
                "test_sell_wins": test_sell.get("wins", 0), "test_sell_losses": test_sell.get("losses", 0)})

    print("\n=== DERIV DURATION BACKTEST SUMMARY ===", flush=True)
    print("Status:", state.get("status"), flush=True)
    print("Assets:", f'{state.get("assets_done", 0)}/{state.get("assets_total", 0)}', flush=True)
    print("Unsupported expiries:", len(state.get("unsupported_assets", [])), flush=True)
    print("Data errors:", state.get("errors", 0), flush=True)
    print("Message:", state.get("message", ""), flush=True)
    for row in state.get("durations", []):
        print(
            f'{row.get("label")}: {row.get("wins", 0)}W / '
            f'{row.get("losses", 0)}L / {row.get("draws", 0)}D; '
            f'accuracy={row.get("accuracy")}; '
            f'95% CI=[{row.get("ci_lower")}, {row.get("ci_upper")}]; '
            f'OOS={row.get("test_accuracy")}% '
            f'({row.get("by_period", {}).get("test", {}).get("wins", 0)}W/'
            f'{row.get("by_period", {}).get("test", {}).get("losses", 0)}L, '
            f'n={row.get("by_period", {}).get("test", {}).get("signals", 0)}); '
            f'signals={row.get("signals", 0)}',
            flush=True,
        )
    print("Saved:", output_json, output_csv, "and", asset_csv, flush=True)

    if state.get("status") != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main_cli()
