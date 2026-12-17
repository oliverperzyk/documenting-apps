import argparse
import contextlib
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import Analyze
import Benchmark as benchmark
from WordGenerator import WordGenerator


class BenchmarkTests(unittest.TestCase):
    def execute(self, code, expected=1, **kwargs):
        return benchmark.measure([sys.executable, "-c", code], expected, **kwargs)

    def test_valid_and_zero_time(self):
        row, _ = self.execute("print('Ilość znalezionych słów: 1; (czas: 0 ns)')")
        self.assertEqual((row["status"], row["elapsed"]), ("valid", 0))

    def test_wrong_result_keeps_time(self):
        row, _ = self.execute("print('Ilość znalezionych słów: 2; (czas: 42 ns)')")
        self.assertEqual((row["status"], row["actual_words"], row["elapsed"]), ("wrong_result", 2, 42))

    def test_line_terminators_and_stderr(self):
        line = "Ilość znalezionych słów: 1; (czas: 7 ns)".encode("utf-8")
        for ending, status in (
            (b"\n", "valid"),
            (b"\r\n", "valid"),
            (b"\r", "invalid_output"),
            (b"", "invalid_output"),
            (b"\r\n\r\n", "invalid_output"),
        ):
            with self.subTest(ending=ending):
                row, _ = self.execute(f"import sys; sys.stdout.buffer.write({line + ending!r})")
                self.assertEqual(row["status"], status)
        row, _ = self.execute(
            f"import sys; sys.stdout.buffer.write({line + bytes([10])!r}); print('warning', file=sys.stderr)"
        )
        self.assertEqual(row["status"], "invalid_output")

    def test_capture_uses_utf8_under_legacy_environment(self):
        with patch.dict(os.environ, PYTHONIOENCODING="ascii"):
            row, _ = self.execute("print('Ilość znalezionych słów: 1; (czas: 7 ns)')")
        self.assertEqual(row["status"], "valid")

    def test_invalid_output(self):
        for output in (
            "hello",
            "Ilość znalezionych słów: 1; (czas: -1 ns)",
            "Ilość znalezionych słów: 1; (czas: 1 ns) extra",
        ):
            with self.subTest(output=output):
                row, _ = self.execute(f"print({output!r})")
                self.assertEqual(row["status"], "invalid_output")
                self.assertEqual(row["elapsed"], "")

    def test_runtime_error(self):
        row, diagnostic = self.execute("import sys; print('failure', file=sys.stderr); sys.exit(2)")
        self.assertEqual(row["status"], "runtime_error")
        self.assertIn("failure", diagnostic["stderr"])

    def test_missing_executable(self):
        row, _ = benchmark.measure(["/nonexistent-word-counter-executable"], 1)
        self.assertEqual(row["status"], "runtime_error")

    def test_timeout(self):
        row, _ = self.execute("import time; time.sleep(2)", timeout=0.05)
        self.assertEqual(row["status"], "timeout")

    def test_failed_compilation_removes_old_binary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / benchmark.BINARY_NAME
            binary.write_text("old executable")
            with patch.object(
                benchmark.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 1, b"", b"compile failed"),
            ):
                with self.assertRaises(RuntimeError):
                    benchmark.compile_cpp(benchmark.DEFAULT_COMPILER, binary, root, root / "compilation.log")
            self.assertFalse(binary.exists())
            self.assertIn("compile failed", (root / "compilation.log").read_text())

    def make_data(self, root, expected=1):
        data_dir = root / "data"
        data_dir.mkdir()
        (data_dir / "sample.txt").write_bytes(b"Ala\rma")
        manifest = {
            "files": [
                {
                    "file": "sample.txt",
                    "size_bytes": 6,
                    "sha256": hashlib.sha256(b"Ala\rma").hexdigest(),
                    "variant": "cr",
                    "expected_words": expected,
                }
            ]
        }
        (data_dir / "manifest.json").write_text(json.dumps(manifest))
        return data_dir

    def test_integrity_check(self):
        with tempfile.TemporaryDirectory() as directory:
            data_dir = self.make_data(Path(directory))
            self.assertEqual(len(benchmark.load_datasets(data_dir)), 1)
            (data_dir / "sample.txt").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                benchmark.load_datasets(data_dir)

    def test_invalid_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            data_dir = self.make_data(Path(directory))
            manifest_path = data_dir / "manifest.json"
            original = json.loads(manifest_path.read_text(encoding="utf-8"))
            for field, value in (("file", "../outside.txt"), ("sha256", True), ("variant", 1), ("size_bytes", True)):
                with self.subTest(field=field):
                    entry = dict(original["files"][0], **{field: value})
                    manifest_path.write_text(json.dumps({"files": [entry]}), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        benchmark.load_datasets(data_dir)
            entry = dict(original["files"][0], kind="test")
            manifest_path.write_text(json.dumps({"files": [entry]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "benchmarku"):
                benchmark.load_datasets(data_dir)

    def test_cli_parity_and_input_errors(self):
        with tempfile.TemporaryDirectory(prefix="word counter ") as directory:
            root = Path(directory)
            binary = root / benchmark.BINARY_NAME
            benchmark.compile_cpp(benchmark.DEFAULT_COMPILER, binary, benchmark.ROOT, root / "compilation.log")
            sample = root / "漢😀 sample.txt"
            commands = ([str(binary)], [sys.executable, "-B", str(benchmark.ROOT / "source/python/main.py")])
            cases = (
                *WordGenerator.FIXTURES,
                ("crlf", b"cat\r\n\r\ndog", 3),
                ("controls", b"\x00\x0b\x0c\x1a\x7f", 1),
                ("read_boundary", b"z" * 8192 + b"\tcat", 2),
            )
            for name, data, expected in cases:
                self.assertEqual(len(re.findall(rb"[^ \t\n]+", data)), expected)
                sample.write_bytes(data)
                for command in commands:
                    with self.subTest(case=name, executable=command[0]):
                        row, diagnostic = benchmark.measure([*command, str(sample)], expected)
                        self.assertEqual(row["status"], "valid", diagnostic)
            sample.write_bytes(b"z" * 8192 + b"\xff")
            for command in commands:
                for arguments in ([], [str(root)], [str(root / "missing")], [str(sample)], [str(sample), "extra"]):
                    with self.subTest(arguments=arguments, executable=command[0]):
                        row, diagnostic = benchmark.measure([*command, *arguments], 0)
                        self.assertEqual((row["status"], diagnostic["returncode"]), ("runtime_error", 1))
                        self.assertEqual(diagnostic["stdout"], "")
                        self.assertTrue(diagnostic["stderr"])

    def test_benchmark_reads_snapshot_and_analysis_verifies_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = argparse.Namespace(
                data_dir=self.make_data(root),
                output_dir=root / "results",
                repetitions=1,
                compiler=benchmark.DEFAULT_COMPILER,
            )
            original = args.data_dir / "sample.txt"
            compile_cpp = benchmark.compile_cpp

            def edit_original(*values):
                original.write_bytes(b"Abc\rde")  # Same length and word count.
                return compile_cpp(*values)

            with (
                patch.object(benchmark, "compile_cpp", side_effect=edit_original),
                patch.object(benchmark, "measure", wraps=benchmark.measure) as measure,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(benchmark.run(args), 0)
            (run_dir,) = args.output_dir.iterdir()
            snapshot = run_dir / "inputs" / "sample.txt"
            self.assertEqual(snapshot.read_bytes(), b"Ala\rma")
            self.assertEqual([call.args[0][-1] for call in measure.call_args_list], [str(snapshot.resolve())] * 2)
            self.assertEqual(Analyze.provenance(run_dir)["datasets"], [{"data_id": "sample.txt", "matches": True}])
            metadata = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(metadata["compile_command"][-1], str((run_dir / benchmark.BINARY_NAME).resolve()))
            metadata_path = run_dir / "metadata.json"
            del metadata["input_snapshot"]
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            self.assertEqual(
                Analyze.provenance(run_dir, snapshot.parent)["datasets"], [{"data_id": "sample.txt", "matches": True}]
            )

    def test_rejected_trials_are_saved_and_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            # Deliberately wrong expected value: both real programs must return 1.
            args = argparse.Namespace(
                data_dir=self.make_data(root, expected=2),
                output_dir=root / "results",
                repetitions=2,
                compiler=benchmark.DEFAULT_COMPILER,
            )
            with (
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                code = benchmark.run(args)
            self.assertEqual(code, 1)
            (run_dir,) = args.output_dir.iterdir()
            summary = json.loads((run_dir / "summary.json").read_text())
            self.assertEqual((summary["executed"], summary["valid"], summary["rejected"]), (4, 0, 4))
            self.assertEqual(summary["status"], "completed_with_rejections")
            with (run_dir / "measurements.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([row["language"] for row in rows], ["cpp", "python", "python", "cpp"])
            self.assertTrue(all(row["status"] == "wrong_result" and row["elapsed"] for row in rows))
            self.assertEqual(len((run_dir / "errors.jsonl").read_text().splitlines()), 4)

    def test_build_failure_never_starts_measurements(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = argparse.Namespace(
                data_dir=self.make_data(root),
                output_dir=root / "results",
                repetitions=1,
                compiler=benchmark.DEFAULT_COMPILER,
            )
            with (
                patch.object(benchmark, "compile_cpp", side_effect=RuntimeError("build failed")),
                patch.object(benchmark, "measure") as measure,
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(benchmark.run(args), 1)
            measure.assert_not_called()
            (run_dir,) = args.output_dir.iterdir()
            self.assertEqual(json.loads((run_dir / "summary.json").read_text())["executed"], 0)

    def test_interrupt_preserves_incomplete_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = argparse.Namespace(
                data_dir=self.make_data(root),
                output_dir=root / "results",
                repetitions=1,
                compiler=benchmark.DEFAULT_COMPILER,
            )
            with (
                patch.object(benchmark, "measure", side_effect=KeyboardInterrupt),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(benchmark.run(args), 130)
            (run_dir,) = args.output_dir.iterdir()
            summary = json.loads((run_dir / "summary.json").read_text())
            self.assertEqual((summary["status"], summary["executed"], summary["planned"]), ("interrupted", 0, 2))

    def test_output_path_failure_has_diagnostic(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "existing"
            path.write_bytes(b"keep")
            args = argparse.Namespace(output_dir=path, repetitions=1, compiler=benchmark.DEFAULT_COMPILER)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(benchmark.run(args), 1)
            self.assertIn(str(path), stderr.getvalue())
            self.assertEqual(path.read_bytes(), b"keep")

    def test_output_path_failure_reports_supplied_alias(self):
        with tempfile.TemporaryDirectory() as directory:
            requested = Path(directory) / "alias" / "existing"
            resolved = Path(directory) / "expanded" / "existing"
            resolved.parent.mkdir()
            resolved.write_bytes(b"keep")
            args = argparse.Namespace(output_dir=requested, repetitions=1, compiler=benchmark.DEFAULT_COMPILER)
            with (
                patch.object(Path, "resolve", return_value=resolved),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()) as stderr,
            ):
                self.assertEqual(benchmark.run(args), 1)
            self.assertIn(str(requested), stderr.getvalue())
            self.assertIn(resolved.parent.name, stderr.getvalue())
            self.assertEqual(resolved.read_bytes(), b"keep")

    def test_optional_cpu_probe_and_finalization_preserve_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = argparse.Namespace(
                data_dir=self.make_data(root),
                output_dir=root / "results",
                repetitions=1,
                compiler=benchmark.DEFAULT_COMPILER,
            )
            write_json = benchmark.write_json

            def fail_summary(path, value):
                if path.name == "summary.json":
                    raise OSError("summary unavailable")
                write_json(path, value)

            with (
                patch.object(benchmark, "cpu_info", side_effect=OSError("cpu unavailable")),
                patch.object(benchmark, "compile_cpp", side_effect=RuntimeError("compile failed")),
                patch.object(benchmark, "write_json", side_effect=fail_summary),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()) as stderr,
            ):
                self.assertEqual(benchmark.run(args), 1)
            self.assertIn("compile failed", stderr.getvalue())
            self.assertIn("summary unavailable", stderr.getvalue())
            (run_dir,) = args.output_dir.iterdir()
            metadata = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
            self.assertEqual((metadata["status"], metadata["cpu"]), ("failed", "unavailable"))


if __name__ == "__main__":
    unittest.main()
