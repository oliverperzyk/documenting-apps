"""Sprawdza walidację, statystyki i wykresy wyników benchmarku."""

import copy
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import Analyze


class AnalysisTests(unittest.TestCase):
    """Testuje analizę przykładowych i archiwalnych przebiegów."""

    def test_statistics(self):
        """Sprawdza statystyki dla zer, wartości skrajnych i pustej listy czasów."""
        self.assertEqual(
            Analyze.statistics([10, 0, 4, 2]),
            dict(count=4, median_ns=3, min_ns=0, max_ns=10, range_ns=10),
        )
        self.assertEqual(Analyze.statistics([0, 1, 1000000])["median_ns"], 1)
        self.assertEqual(Analyze.statistics([0, 1])["median_ns"], 0.5)
        self.assertEqual(Analyze.statistics([])["median_ns"], "")

    def fixture(self):
        """Buduje poprawny przebieg z dwiema próbami dla każdego licznika.

        Returns:
            Krotka z metadanymi, listą wierszy pomiarów i podsumowaniem.
        """
        dataset = dict(data_id="漢-a.txt", sha256="a" * 64, size_bytes=100, variant="short", expected_words=2)
        meta = dict(datasets=[dataset], repetitions=2, unit="ns", status="complete")
        rows = []
        for trial in (1, 2):
            for lang in ("cpp", "python"):
                rows.append(
                    dict(
                        dataset,
                        language=lang,
                        trial=str(trial),
                        position=str(1 if (lang == "cpp") == (trial % 2 == 1) else 2),
                        elapsed=str(0 if trial == 1 else 1000000),
                        unit="ns",
                        actual_words=2,
                        status="valid",
                        reason="",
                    )
                )
        pairs = [
            dict(language=lang, data_id=dataset["data_id"], planned=2, executed=2, valid=2, rejected=0)
            for lang in ("cpp", "python")
        ]
        summary = dict(status="complete", planned=4, executed=4, valid=4, rejected=0, pairs=pairs)
        return meta, rows, summary

    def execute(self, mutate=lambda m, r, s: None):
        """Zapisuje próbny przebieg w katalogu tymczasowym i analizuje go.

        Args:
            mutate: Funkcja, która może zmienić metadane, wiersze pomiarów
                i podsumowanie przed zapisem. Domyślnie pozostawia je bez zmian.

        Returns:
            Statystyki, kompletność prób i odstępstwa z Analyze.analyze.
        """
        meta, rows, summary = copy.deepcopy(self.fixture())
        fields = rows[0].keys()
        mutate(meta, rows, summary)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            (root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
            with (root / "measurements.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            return Analyze.analyze(root)

    def test_complete_preserves_zero_and_extreme(self):
        """Sprawdza, czy kompletna analiza uwzględnia zero i wartość skrajną."""
        stats, complete, issues = self.execute()
        self.assertEqual(issues, [])
        self.assertTrue(all(s["median_ns"] == 500000 and s["min_ns"] == 0 and s["max_ns"] == 1000000 for s in stats))
        self.assertTrue(all(s["usable"] == 2 for s in complete))

    def test_missing(self):
        """Sprawdza zgłoszenie numeru brakującej próby."""
        _, complete, issues = self.execute(lambda m, r, s: r.pop())
        self.assertTrue(any(s["missing_trials"] == "2" for s in complete))
        self.assertTrue(any("Brak numerów" in i["issue"] for i in issues))

    def test_duplicate_excludes_ambiguous_trial(self):
        """Sprawdza wykluczenie powielonej próby ze statystyk i zgłoszenie jej numeru."""
        stats, complete, issues = self.execute(lambda m, r, s: r.append(dict(r[0])))
        self.assertEqual(next(s for s in stats if s["language"] == "cpp")["count"], 1)
        self.assertTrue(any(s["duplicate_trials"] == "1" for s in complete))
        self.assertTrue(any("Powielone" in i["issue"] for i in issues))

    def test_rejected_excluded(self):
        """Sprawdza zgłoszenie i wykluczenie próby z błędną liczbą słów."""

        def mutate(m, r, s):
            """Oznacza pierwszy pomiar jako odrzucony z powodu błędnego wyniku."""
            r[0].update(status="wrong_result", actual_words=3, reason="wrong")

        stats, _, issues = self.execute(mutate)
        self.assertEqual(next(s for s in stats if s["language"] == "cpp")["count"], 1)
        self.assertTrue(any("odrzucona" in i["issue"] for i in issues))

    def test_corrupt_valid_row_is_excluded(self):
        """Sprawdza wykluczenie wiersza z błędnymi danymi z obliczeń."""
        for field, value in [
            ("unit", "ms"),
            ("sha256", "bad"),
            ("actual_words", 3),
            ("elapsed", ""),
            ("elapsed", "-1"),
            ("position", "2"),
            ("status", "unknown"),
        ]:
            with self.subTest(field=field, value=value):
                stats, _, issues = self.execute(lambda m, r, s: r[0].update({field: value}))
                self.assertTrue(issues)
                self.assertEqual(next(s for s in stats if s["language"] == "cpp")["count"], 1)

    def test_unknown_pair_and_summary_mismatch(self):
        """Sprawdza zgłoszenia nieznanej pary język–plik i błędnego licznika ogólnego."""
        _, _, issues = self.execute(lambda m, r, s: r[0].update(language="other"))
        self.assertTrue(any("Nieoczekiwana" in i["issue"] for i in issues))
        _, _, issues = self.execute(lambda m, r, s: s.update(valid=0))
        self.assertTrue(any("Globalne" in i["issue"] for i in issues))

    def test_invalid_plans(self):
        """Sprawdza odrzucanie przebiegów z niepoprawnymi metadanymi lub podsumowaniem."""
        for mutate in (
            lambda m, r, s: (m.update(datasets=[]), r.clear()),
            lambda m, r, s: m["datasets"][0].update(size_bytes=True),
            lambda m, r, s: s.update(pairs=None),
        ):
            with self.assertRaises(ValueError):
                self.execute(mutate)

    def test_incomplete_status_preserves_usable_trials(self):
        """Sprawdza, czy analiza zachowuje poprawne próby po błędzie lub przerwaniu."""
        for status in ("interrupted", "failed"):

            def partial(meta, rows, summary):
                """Usuwa ostatnią próbę i dostosowuje liczniki oraz status przebiegu."""
                rows.pop()
                meta["status"] = status
                summary.update(status=status, executed=3, valid=3, error="partial run")
                summary["pairs"][1].update(executed=1, valid=1)

            with self.subTest(status=status):
                stats, _, issues = self.execute(partial)
                self.assertEqual(sum(stat["count"] for stat in stats), 3)
                self.assertTrue(any(status in issue["issue"] for issue in issues))
                self.assertFalse(any("Status przebiegu nie odpowiada" in issue["issue"] for issue in issues))

    def test_cli_handles_missing_measurements_and_protects_archived_analysis(self):
        """Sprawdza komunikaty o braku pomiarów i chronionym katalogu wyjściowym."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "run"
            root.mkdir()
            (root / "metadata.json").write_text('{"status": "failed"}', encoding="utf-8")
            (root / "summary.json").write_text('{"status": "failed"}', encoding="utf-8")
            command = [sys.executable, "-B", str(Analyze.ROOT / "Analyze.py"), "--run-dir", str(root)]
            for output, diagnostic in (
                (root.parent / "output", "measurements.csv"),
                (Analyze.ROOT / "analysis", "wyj"),
            ):
                with self.subTest(output=output):
                    result = subprocess.run([*command, "--output-dir", str(output)], capture_output=True, check=False)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(diagnostic.encode(), result.stderr)
                    self.assertNotIn(b"Traceback", result.stderr)

    def test_plot_caption_handles_another_drive(self):
        """Sprawdza użycie ścieżki bezwzględnej w podpisie wykresu dla innego dysku."""
        path = Analyze.ROOT / "runs"
        with patch.object(Analyze.os.path, "relpath", side_effect=ValueError("different drive")):
            self.assertEqual(Analyze.plot_source(path), (path / "measurements.csv").resolve().as_posix())

    def test_archived_analysis_and_provenance(self):
        """Porównuje statystyki i sumę pomiarów z archiwum oraz sprawdza sumy danych."""
        stats, completeness, issues = Analyze.analyze(Analyze.DEFAULT_RUN)
        self.assertEqual((len(stats), len(completeness), issues), (30, 30, []))
        record = Analyze.provenance(Analyze.DEFAULT_RUN)
        archived = json.loads((Analyze.ROOT / "analysis" / "provenance.json").read_text(encoding="utf-8"))
        self.assertEqual(record["measurements_sha256"], archived["measurements_sha256"])
        self.assertEqual(len(record["datasets"]), 15)
        self.assertTrue(all(entry["matches"] for entry in record["datasets"]))
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "statistics.csv"
            Analyze.write_csv(output, stats, Analyze.STAT_FIELDS)
            self.assertEqual(output.read_bytes(), (Analyze.ROOT / "analysis" / "statistics.csv").read_bytes())

    @unittest.skipUnless(find_spec("matplotlib"), "requires the analysis dependencies")
    def test_plots_show_every_variant_and_duplicate_input(self):
        """Sprawdza wykresy wszystkich wariantów i osobny wpis dla dodatkowego pliku."""
        import matplotlib

        matplotlib.use("Agg")
        # Pyplot podczas importu odczytuje docstring oryginalnej metody Figure.savefig.
        from matplotlib import pyplot

        def capture(fig, path, **_kwargs):
            """Zachowuje osie obu wykresów do sprawdzenia bez zapisu PNG."""
            if Path(path).name == "mediany_dlugosc.png":
                trends[:] = fig.axes
            else:
                spread[:] = fig.axes

        for variants in (1, 4, 7):
            stats = [
                dict(
                    language=lang,
                    data_id=f"{size}/sample-{variant}",
                    variant=f"v{variant}",
                    size_bytes=size,
                    count=2,
                    median_ns=3,
                    min_ns=1,
                    max_ns=5,
                )
                for lang in ("cpp", "python")
                for size in (10, 20, 30)
                for variant in range(variants)
            ]
            stats.append(dict(stats[0], data_id="10/second"))
            trends, spread = [], []
            with (
                self.subTest(variants=variants),
                tempfile.TemporaryDirectory() as directory,
                patch.object(pyplot.Figure, "savefig", capture),
            ):
                Analyze.plots(stats, Analyze.DEFAULT_RUN, Path(directory))
                self.assertEqual([len(ax.lines) for ax in trends], [variants, variants])
                self.assertEqual(trends[0].lines[0].get_linestyle(), "None")
                self.assertIn("10/second", [tick.get_text() for tick in spread[0].get_yticklabels()])


if __name__ == "__main__":
    unittest.main()
