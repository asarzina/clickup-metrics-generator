from __future__ import annotations

import argparse
from pathlib import Path

from .config import DEFAULT_CONFIG_PATH, DEFAULT_ENV_PATH, MetricsConfig
from .dates import parse_month
from .metrics import generate_report


def main() -> int:
    parser = argparse.ArgumentParser(prog="clickup-metrics-generator")
    parser.add_argument(
        "--month",
        required=True,
        help="Month to report in YYYY-MM format, for example 2026-02.",
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_PATH)

    args = parser.parse_args()

    try:
        year, month = parse_month(args.month)
        config = MetricsConfig.load(config_path=args.config, env_path=args.env_file)
        output_path = generate_report(config, year, month)
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(f"[error] {exc}") from exc

    print(f"Generated {output_path}")
    return 0
