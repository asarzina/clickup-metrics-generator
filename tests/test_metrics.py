from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from clickup_metrics_generator.config import MetricsConfig
from clickup_metrics_generator.metrics import generate_report, read_tasks, summarize


CSV_HEADER = (
    "Username,Time Entry ID,Start,Start Text,Stop,Stop Text,Time Tracked,Space Name,Folder Name,"
    "Task ID,Parent Task ID,Task Name,Task Status,Due Date,Due Date Text,Start Date,Start Date Text,"
    "Task Time Estimated,Task Time Spent,Date Created,Close Date,Close Date Text\n"
)


def row(
    username: str,
    entry_id: str,
    stop: int,
    tracked: int,
    project: str,
    task_id: str,
    status: str,
    due: int,
    start: int,
    estimate: int,
    spent: int,
    created: int,
    parent: str = "",
    entry_start: int | str = 0,
    close: int | str = "",
) -> str:
    return (
        f"{username},{entry_id},{entry_start},,{stop},,{tracked},Space,{project},{task_id},{parent},"
        f"Task {task_id},{status},{due},,{start},,{estimate},{spent},{created},{close},\n"
    )


class MetricsTests(TestCase):
    def test_generate_report_raises_when_input_is_missing(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = MetricsConfig(root / "timesheets", root / "metrics")

            with self.assertRaises(FileNotFoundError):
                generate_report(config, 2026, 2)

    def test_summarizes_completed_and_wip_tasks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_dir = root / "timesheets"
            output_dir = root / "output"
            source_dir.mkdir()
            source_path = source_dir / "2026-02.csv"
            source_path.write_text(
                CSV_HEADER
                + row("alice", "e1", 1_760_000_000_000, 7_200_000, "Project A", "t1", "complete", 1_760_086_400_000, 1_759_740_800_000, 7_200_000, 7_200_000, 1_759_654_400_000, entry_start=1_759_900_000_000, close=1_760_000_000_000)
                + row("bob", "e2", 1_760_100_000_000, 3_600_000, "Project A", "t2", "in progress", 1_760_200_000_000, 1_760_000_000_000, 3_600_000, 3_600_000, 1_759_900_000_000, entry_start=1_760_050_000_000),
                encoding="utf-8",
            )

            output_path = generate_report(MetricsConfig(source_dir, output_dir), 2026, 2)

            report = output_path.read_text(encoding="utf-8")
            self.assertIn("# ClickUp Metrics - 2026-02", report)
            self.assertIn("| Tasks completed until due date | 1 |", report)
            self.assertIn("| Tasks completed (total) | 1 |", report)
            self.assertIn("| On-time delivery rate | 100.0% (1 tasks) |", report)
            self.assertIn("| Estimation accuracy (time tracked / estimate) | 1.00 - Good estimate (1 tasks) |", report)
            self.assertIn("| Tasks in progress (WIP) | 1 |", report)
            self.assertIn("| bob | 1 |", report)

    def test_project_uses_space_when_folder_is_missing(self):
        with TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "2026-02.csv"
            source_path.write_text(
                CSV_HEADER
                + "alice,e1,1759900000000,,1760000000000,,7200000,Space A,,t1,,Task,complete,"
                "1760086400000,,1759740800000,,7200000,7200000,1759654400000,1760000000000,\n",
                encoding="utf-8",
            )

            summaries = summarize(read_tasks(source_path))

            self.assertEqual(summaries[1].project_name, "Space A")

    def test_subtasks_are_excluded(self):
        with TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "2026-02.csv"
            source_path.write_text(
                CSV_HEADER
                + row("alice", "e1", 1_760_000_000_000, 7_200_000, "P", "t1", "complete", 1_760_086_400_000, 1_759_740_800_000, 7_200_000, 7_200_000, 1_759_654_400_000, close=1_760_000_000_000)
                + row("alice", "e2", 1_760_000_000_000, 3_600_000, "P", "sub1", "complete", 1_760_086_400_000, 1_759_740_800_000, 3_600_000, 3_600_000, 1_759_654_400_000, parent="t1", close=1_760_000_000_000),
                encoding="utf-8",
            )

            tasks = read_tasks(source_path)

            self.assertEqual([t.task_id for t in tasks], ["t1"])

    def test_done_and_closed_counted_separately(self):
        with TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "2026-02.csv"
            source_path.write_text(
                CSV_HEADER
                + row("alice", "e1", 1_760_000_000_000, 1_000, "P", "t1", "Done - Deployed", 1_760_086_400_000, 1_759_740_800_000, 1_000, 1_000, 1_759_654_400_000, close=1_760_000_000_000)
                + row("alice", "e2", 1_760_000_000_000, 1_000, "P", "t2", "closed", 1_760_086_400_000, 1_759_740_800_000, 1_000, 1_000, 1_759_654_400_000, close=1_760_000_000_000)
                + row("alice", "e3", 1_760_000_000_000, 1_000, "P", "t3", "in progress", 1_760_086_400_000, 1_759_740_800_000, 1_000, 1_000, 1_759_654_400_000)
                + row("alice", "e4", 1_760_000_000_000, 1_000, "P", "t4", "review", 1_760_086_400_000, 1_759_740_800_000, 1_000, 1_000, 1_759_654_400_000),
                encoding="utf-8",
            )

            summaries = summarize(read_tasks(source_path))
            general = summaries[0]

            self.assertEqual(general.tasks_done_count, 1)
            self.assertEqual(general.tasks_closed_count, 1)
            self.assertEqual(general.tasks_completed_total, 2)
            self.assertEqual(general.tasks_wip_count, 1)
