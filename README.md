# ClickUp Metrics Generator

Generate monthly Markdown delivery metrics from the CSV files produced by
`clickup-timesheet-exporter`.

This repository is implemented in Python because the existing ClickUp exporter
tools in this workspace are Python packages and the generator only needs robust
CSV/date processing with no frontend or Node-specific runtime.

## Requirements

- Python 3.10 or newer
- A CSV export from `clickup-timesheet-exporter`

The generator does not call ClickUp and does not need AI or an API key.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Configuration

Create either `config.json`:

```bash
cp config.example.json config.json
```

```json
{
  "timesheet_output_dir": "../clickup-timesheet-exporter/output",
  "output_dir": "output"
}
```

Or create `.env`:

```bash
cp .env.example .env
```

```text
CLICKUP_TIMESHEET_OUTPUT_DIR=../clickup-timesheet-exporter/output
CLICKUP_METRICS_OUTPUT_DIR=output
```

`timesheet_output_dir` must point to the directory containing files named like
`2026-02.csv`. If the requested file does not exist, the command returns an
error and does not create a report.

## Usage

```bash
clickup-metrics-generator --month 2026-02
```

The `--month` parameter is required and must use `YYYY-MM`.

The report is written to:

```text
output/2026-02 ClickUp metrics.md
```

## Markdown Report Template

```md
# ClickUp Metrics - yyyy-mm

Source: `yyyy-mm.csv`

## Assumptions

- Completed date is inferred from the latest time-entry stop date for tasks with a completed status.
- Cycle time uses ClickUp start date as the start developing date.
- Estimation accuracy uses summed tracked time from the source CSV.

## General Metrics

| Metric | Value |
| --- | ---: |
| Tasks completed until due date | n |
| Tasks completed (total) | n |
| Tasks done | n |
| Tasks closed | n |
| Tasks in progress (WIP) | n |
| On-time delivery rate | n% |
| Lead time (mean) | n days |
| Cycle time | n days |
| Estimation accuracy (time tracked / estimate) | ratio - Label |

### Work in Progress per Developer

| Developer | Tasks in progress |
| --- | ---: |
| Name | n |

## Project Name

...same metrics repeated for each folder or space...
```

## Metrics

- Subtasks (rows with `Parent Task ID`) are excluded from all metrics.
- `tasks completed until due date`: distinct completed tasks with `Stop` date on or before the `Due Date`.
- `tasks completed (total)`: Done + Closed tasks (status starting with `done`, or in {`closed`, `complete`, `completed`}).
- `Tasks done`: status starting with `done` (case-insensitive).
- `Tasks closed`: status in {`closed`, `complete`, `completed`}.
- `Tasks in progress (WIP)`: status in {`in progress`, `doing`, `progress`}.
- `On-time delivery rate`: completed on time divided by completed total.
- `Lead time (mean)`: `Stop` minus `Date Created`.
- `Cycle time`: `Stop` minus `Start Date`.
- `Estimation accuracy`: time tracked divided by `Task Time Estimated`.
- `Work in progress per developer/team`: distinct in-progress tasks grouped by the time-entry user.

Estimation accuracy labels:

| Value | Label |
| --- | --- |
| < 0.5 | Overestimated |
| 0.8 - 1.2 | Good estimate |
| 1.2 - 1.5 | Warning |
| > 1.5 | Significant underestimation |

## Tests

```bash
PYTHONPATH=src python -m unittest discover
```
