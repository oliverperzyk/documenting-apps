"""Sprawdza powtarzalność generatora i zapis gotowych zestawów danych."""

import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import Benchmark
from WordGenerator import WordGenerator


class GeneratorTests(unittest.TestCase):
    """Testuje odtwarzanie dołączonych danych i obsługę błędów zapisu."""

    def test_published_seeds_reproduce_archived_bytes(self):
        """Sprawdza powtarzalność manifestów i zgodność danych z dołączonymi plikami."""
        project = Path(__file__).resolve().parents[1]
        for size, seed in ((1000, 14), (100000, 42), (1000000, 2026)):
            name = f"{size}B_seed{seed}"
            bundled = project / "data" / name
            archived = json.loads((bundled / "manifest.json").read_text(encoding="utf-8"))
            with self.subTest(dataset=name), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                first, second = root / "first", root / "second"
                manifest = WordGenerator.generate(first, [size], seed)
                WordGenerator.generate(second, [size], seed)
                manifest_bytes = (first / "manifest.json").read_bytes()
                self.assertEqual(manifest_bytes, (second / "manifest.json").read_bytes())
                self.assertNotIn(b"\r", manifest_bytes)
                self.assertEqual(manifest["vocabulary_source"], archived["vocabulary_source"])
                self.assertEqual(len(manifest["files"]), 15)
                self.assertEqual(len(Benchmark.load_datasets(first)), 7)
                for entry in manifest["files"]:
                    data = (first / entry["file"]).read_bytes()
                    self.assertTrue(data.isascii())
                    self.assertEqual(data, (second / entry["file"]).read_bytes())
                    self.assertEqual(len(data), entry["size_bytes"])
                    self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
                    self.assertEqual(len(re.findall(rb"[^ \t\n]+", data)), entry["expected_words"])
                for entry in archived["files"]:
                    self.assertEqual((first / entry["file"]).read_bytes(), (bundled / entry["file"]).read_bytes())

    def test_failed_generation_does_not_publish(self):
        """Sprawdza, czy po błędzie generowania zestaw nie pojawia się na dysku."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "dataset"
            with patch.dict(WordGenerator.VOCABULARY, source=None):
                with self.assertRaisesRegex(ValueError, "metadanych"):
                    WordGenerator.generate(output, [10], 14)
            with patch.object(Path, "write_text", side_effect=OSError("manifest write failed")):
                with self.assertRaisesRegex(OSError, "manifest write failed"):
                    WordGenerator.generate(output, [10], 14)
            self.assertEqual(list(root.iterdir()), [])

    def test_existing_destination_is_unchanged(self):
        """Sprawdza, czy generator odrzuca zajętą ścieżkę i zachowuje istniejący plik."""
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            marker = output / "keep.txt"
            marker.write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                WordGenerator.generate(output, [10], 14)
            self.assertEqual(list(output.iterdir()), [marker])
            self.assertEqual(marker.read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()
