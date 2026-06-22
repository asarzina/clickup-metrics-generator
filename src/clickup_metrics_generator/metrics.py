from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from .config import MetricsConfig

DATETIME_TEXT_FORMAT = "%Y-%m-%d %H:%M:%S"


CLOSED_STATUSES = {"closed", "complete", "completed"}
IN_PROGRESS_STATUSES = {"in progress", "doing", "progress"}


@dataclass
class TaskRecord:
    task_id: str
    task_name: str
    project_name: str
    status: str
    due_ms: int | None
    start_ms: int | None
    created_ms: int | None
    estimate_ms: int | None
    task_spent_ms: int | None
    close_ms: int | None = None
    tracked_ms: int = 0
    earliest_start_ms: int | None = None
    developers: set[str] = field(default_factory=set)

    @property
    def completion_ms(self) -> int | None:
        if is_completed_status(self.status):
            return self.close_ms
        return None

    @property
    def tracked_for_accuracy_ms(self) -> int:
        return self.tracked_ms


@dataclass(frozen=True)
class MetricSummary:
    project_name: str
    tasks_completed_on_time: int
    tasks_completed_total: int
    tasks_done_count: int
    tasks_closed_count: int
    tasks_wip_count: int
    on_time_delivery_rate: float | None
    on_time_delivery_sample: int
    lead_time_mean_ms: float | None
    lead_time_sample: int
    cycle_time_mean_ms: float | None
    cycle_time_sample: int
    estimation_accuracy_ratio: float | None
    estimation_accuracy_label: str
    estimation_accuracy_sample: int
    wip_by_developer: dict[str, int]


def generate_report(config: MetricsConfig, year: int, month: int) -> Path:
    input_path = config.timesheet_output_dir / f"{year:04d}-{month:02d}.csv"
    if not input_path.exists():
        raise FileNotFoundError(
            f"Timesheet output not found: {input_path}. "
            "Run clickup-timesheet-exporter first or update the configured output path."
        )

    tasks = read_tasks(input_path)
    summaries = summarize(tasks)

    report = render_report(year, month, input_path, summaries)

    config.output_dir.mkdir(parents=True, exist_ok=True)
    output_path = config.output_dir / f"{year:04d}-{month:02d} ClickUp metrics.md"
    output_path.write_text(report, encoding="utf-8")
    return output_path


def read_tasks(input_path: Path) -> list[TaskRecord]:
    tasks: dict[str, TaskRecord] = {}
    with input_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for index, row in enumerate(reader, start=1):
            if clean(row.get("Parent Task ID")):
                continue
            task_id = clean(row.get("Task ID")) or f"_missing_task_{index}"
            project_name = clean(row.get("Folder Name")) or clean(row.get("Space Name")) or "Unassigned"
            task = tasks.get(task_id)
            if task is None:
                task = TaskRecord(
                    task_id=task_id,
                    task_name=clean(row.get("Task Name")) or task_id,
                    project_name=project_name,
                    status=clean(row.get("Task Status")),
                    due_ms=parse_ms_or_text(row.get("Due Date"), row.get("Due Date Text")),
                    start_ms=parse_ms_or_text(row.get("Start Date"), row.get("Start Date Text")),
                    created_ms=parse_int(row.get("Date Created")),
                    estimate_ms=parse_int(row.get("Task Time Estimated")),
                    task_spent_ms=parse_int(row.get("Task Time Spent")),
                    close_ms=parse_ms_or_text(row.get("Close Date"), row.get("Close Date Text")),
                )
                tasks[task_id] = task

            task.tracked_ms += parse_int(row.get("Time Tracked")) or 0

            entry_start_ms = parse_ms_or_text(row.get("Start"), row.get("Start Text"))
            if entry_start_ms is not None and (task.earliest_start_ms is None or entry_start_ms < task.earliest_start_ms):
                task.earliest_start_ms = entry_start_ms

            username = clean(row.get("Username")) or clean(row.get("User ID"))
            if username:
                task.developers.add(username)

    return list(tasks.values())


def summarize(tasks: list[TaskRecord]) -> list[MetricSummary]:
    projects = {"All projects": tasks}
    for task in tasks:
        projects.setdefault(task.project_name, []).append(task)

    summaries = [summarize_project(name, project_tasks) for name, project_tasks in projects.items()]
    return [summaries[0], *sorted(summaries[1:], key=lambda item: item.project_name.lower())]


def summarize_project(project_name: str, tasks: list[TaskRecord]) -> MetricSummary:
    completed = [task for task in tasks if task.completion_ms is not None]
    completed_on_time = [
        task
        for task in completed
        if task.due_ms is not None and task.completion_ms is not None and same_or_before_day(task.completion_ms, task.due_ms)
    ]

    lead_times = [
        task.completion_ms - task.created_ms
        for task in completed
        if task.completion_ms is not None and task.created_ms is not None and task.completion_ms >= task.created_ms
    ]
    cycle_times = [
        task.completion_ms - start
        for task in completed
        if task.completion_ms is not None
        and (start := task.earliest_start_ms or task.start_ms) is not None
        and task.completion_ms >= start
    ]

    completed_with_estimate = [task for task in completed if (task.estimate_ms or 0) > 0]
    estimate_total = sum(task.estimate_ms or 0 for task in completed_with_estimate)
    tracked_total = sum(task.tracked_for_accuracy_ms for task in completed_with_estimate)
    ratio = tracked_total / estimate_total if estimate_total > 0 else None

    wip_tasks = [task for task in tasks if is_in_progress_status(task.status)]
    done_tasks = [task for task in tasks if is_done_status(task.status)]
    closed_tasks = [task for task in tasks if is_closed_status(task.status)]
    wip_by_developer: dict[str, int] = {}
    for task in wip_tasks:
        developers = task.developers or {"Unassigned"}
        for developer in developers:
            wip_by_developer[developer] = wip_by_developer.get(developer, 0) + 1

    completed_with_due = sum(1 for t in completed if t.due_ms is not None)
    return MetricSummary(
        project_name=project_name,
        tasks_completed_on_time=len(completed_on_time),
        tasks_completed_total=len(completed),
        tasks_done_count=len(done_tasks),
        tasks_closed_count=len(closed_tasks),
        tasks_wip_count=len(wip_tasks),
        on_time_delivery_rate=(
            len(completed_on_time) / completed_with_due if completed_with_due else None
        ),
        on_time_delivery_sample=completed_with_due,
        lead_time_mean_ms=mean(lead_times) if lead_times else None,
        lead_time_sample=len(lead_times),
        cycle_time_mean_ms=mean(cycle_times) if cycle_times else None,
        cycle_time_sample=len(cycle_times),
        estimation_accuracy_ratio=ratio,
        estimation_accuracy_label=estimation_accuracy_label(ratio),
        estimation_accuracy_sample=len(completed_with_estimate),
        wip_by_developer=dict(sorted(wip_by_developer.items())),
    )


def render_report(
    year: int,
    month: int,
    input_path: Path,
    summaries: list[MetricSummary],
) -> str:
    lines = [
        f"# ClickUp Metrics - {year:04d}-{month:02d}",
        "",
        f"Source: `{input_path}`",
        "",
        "## Assumptions",
        "",
        "- Subtasks (rows with `Parent Task ID`) are excluded.",
        "- Completed = status starting with `done` or in {closed, complete, completed}.",
        "- Completed date = `Close Date` field from the source CSV.",
        "- On-time delivery: `Close Date` <= `Due Date` (UTC day). Tasks without `Close Date` or `Due Date` are excluded.",
        "- Lead time = Close Date - Date Created. Cycle time = Close Date - earliest time-entry Start (falls back to task Start Date).",
        "- Estimation accuracy uses summed tracked time from the source CSV; estimate uses `Task Time Estimated`.",
        "- Work in progress = status in {in progress, doing, progress}.",
        "",
    ]

    for index, summary in enumerate(summaries):
        heading = "## General Metrics" if index == 0 else f"## {summary.project_name}"
        lines.extend(render_summary(heading, summary))

    return "\n".join(lines).rstrip() + "\n"


def render_summary(heading: str, summary: MetricSummary) -> list[str]:
    lines = [
        heading,
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Tasks completed until due date | {summary.tasks_completed_on_time} |",
        f"| Tasks completed (total) | {summary.tasks_completed_total} |",
        f"| Tasks done | {summary.tasks_done_count} |",
        f"| Tasks closed | {summary.tasks_closed_count} |",
        f"| Tasks in progress (WIP) | {summary.tasks_wip_count} |",
        f"| On-time delivery rate | {format_percent(summary.on_time_delivery_rate)} ({summary.on_time_delivery_sample} tasks) |",
        f"| Lead time (mean) | {format_duration_days(summary.lead_time_mean_ms)} ({summary.lead_time_sample} tasks) |",
        f"| Cycle time | {format_duration_days(summary.cycle_time_mean_ms)} ({summary.cycle_time_sample} tasks) |",
        (
            "| Estimation accuracy (time tracked / estimate) | "
            f"{format_ratio(summary.estimation_accuracy_ratio)} - {summary.estimation_accuracy_label}"
            f" ({summary.estimation_accuracy_sample} tasks) |"
        ),
        "",
        "### Work in Progress per Developer",
        "",
    ]

    if summary.wip_by_developer:
        lines.extend(["| Developer | Tasks in progress |", "| --- | ---: |"])
        lines.extend(
            f"| {developer} | {count} |"
            for developer, count in summary.wip_by_developer.items()
        )
        lines.append("")
    else:
        lines.extend(["No tasks in progress found.", ""])

    return lines


def estimation_accuracy_label(ratio: float | None) -> str:
    if ratio is None:
        return "N/A"
    if ratio < 0.5:
        return "Overestimated"
    if 0.8 <= ratio <= 1.2:
        return "Good estimate"
    if 1.2 < ratio <= 1.5:
        return "Warning"
    if ratio > 1.5:
        return "Significant underestimation"
    return "Out of range"


def is_closed_status(status: str) -> bool:
    return status.strip().lower() in CLOSED_STATUSES


def is_done_status(status: str) -> bool:
    return status.strip().lower().startswith("done")


def is_completed_status(status: str) -> bool:
    return is_closed_status(status) or is_done_status(status)


def is_in_progress_status(status: str) -> bool:
    return status.strip().lower() in IN_PROGRESS_STATUSES


def same_or_before_day(left_ms: int, right_ms: int) -> bool:
    left = datetime.fromtimestamp(left_ms / 1000, tz=timezone.utc).date()
    right = datetime.fromtimestamp(right_ms / 1000, tz=timezone.utc).date()
    return left <= right


def format_percent(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value * 100:.1f}%"


def format_ratio(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value:.2f}"


def format_duration_days(value_ms: float | None) -> str:
    if value_ms is None:
        return "N/A"
    return f"{value_ms / 86_400_000:.1f} days"


def parse_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(str(value).replace(",", ".")))
        except (TypeError, ValueError):
            return None


def parse_datetime_text(value: object) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        dt = datetime.strptime(str(value).strip(), DATETIME_TEXT_FORMAT).replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def parse_ms_or_text(ms_value: object, text_value: object = None) -> int | None:
    result = parse_int(ms_value)
    if result is not None:
        return result
    return parse_datetime_text(text_value)


def clean(value: object) -> str:
    return "" if value is None else str(value).strip()
