from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


DEFAULT_CONFIG_PATH = Path("config.json")
DEFAULT_ENV_PATH = Path(".env")


@dataclass(frozen=True)
class MetricsConfig:
    timesheet_output_dir: Path
    output_dir: Path = Path("output")

    @classmethod
    def load(
        cls,
        *,
        config_path: Path = DEFAULT_CONFIG_PATH,
        env_path: Path = DEFAULT_ENV_PATH,
    ) -> "MetricsConfig":
        values: dict[str, str] = {}
        if env_path.exists():
            values.update(read_env_file(env_path))
        values.update(read_process_env())

        if config_path.exists():
            payload = json.loads(config_path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError(f"{config_path} must contain a JSON object.")
            for key, value in payload.items():
                if value is not None:
                    values[key] = str(value)

        timesheet_output_dir = values.get("timesheet_output_dir") or values.get(
            "CLICKUP_TIMESHEET_OUTPUT_DIR"
        )
        if not timesheet_output_dir:
            raise ValueError(
                "Configure timesheet_output_dir in config.json or "
                "CLICKUP_TIMESHEET_OUTPUT_DIR in .env."
            )

        output_dir = (
            values.get("output_dir")
            or values.get("CLICKUP_METRICS_OUTPUT_DIR")
            or "output"
        )
        base_dir = config_path.parent if config_path.exists() else Path.cwd()
        env_base_dir = env_path.parent if env_path.exists() else Path.cwd()

        return cls(
            timesheet_output_dir=resolve_config_path(
                Path(timesheet_output_dir),
                base_dir if config_path.exists() else env_base_dir,
            ),
            output_dir=resolve_config_path(Path(output_dir), base_dir),
        )


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def read_process_env() -> dict[str, str]:
    return {
        key: value
        for key, value in os.environ.items()
        if key in {"CLICKUP_TIMESHEET_OUTPUT_DIR", "CLICKUP_METRICS_OUTPUT_DIR"}
    }


def resolve_config_path(path: Path, base_dir: Path) -> Path:
    if path.is_absolute():
        return path
    return (base_dir / path).resolve()
