"""Sprawdza wyniki benchmarku oraz tworzy statystyki i wykresy PNG."""

import argparse
import csv
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
DEFAULT_RUN = ROOT / "results/20261026T184512Z_7d95f26993"
STAT_FIELDS = [
    "language",
    "data_id",
    "size_bytes",
    "variant",
    "count",
    "median_ns",
    "min_ns",
    "max_ns",
    "range_ns",
]
STATUSES = {"valid", "wrong_result", "invalid_output", "runtime_error", "timeout"}
RUN_STATUSES = {"complete", "completed_with_rejections", "failed", "interrupted"}
COUNT_FIELDS = ("planned", "executed", "valid", "rejected")
SHA256 = re.compile(r"[0-9a-f]{64}")


def relative_path(root, name):
    """Wyznacza bezwzględną ścieżkę na podstawie wpisu z metadanych.

    Args:
        root: Katalog, względem którego zapisana jest ścieżka.
        name: Względna ścieżka zapisana w metadanych.

    Returns:
        Obiekt Path po rozwiązaniu dowiązań symbolicznych.

    Raises:
        ValueError: Gdy ścieżka jest pusta, bezwzględna, zawiera segment
            „..”, wskazuje bieżący katalog („.”) lub prowadzi poza root.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"Niepoprawna ścieżka w metadanych: {name!r}")
    relative = Path(name)
    if relative.anchor or relative == Path(".") or ".." in relative.parts:
        raise ValueError(f"Niepoprawna ścieżka w metadanych: {name}")
    target = (root / relative).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError(f"Ścieżka prowadzi poza katalog {root}: {name}")
    return target


def validate_plan(metadata, summary):
    """Sprawdza strukturę planu i podsumowania przed analizą pomiarów.

    Args:
        metadata: Słownik z liczbą powtórzeń, jednostką czasu, opisami
            plików wejściowych i statusem przebiegu.
        summary: Słownik ze statusem, licznikami ogólnymi i licznikami
            dla poszczególnych par język–plik.

    Raises:
        ValueError: Gdy brakuje wymaganych pól lub ich wartości są niepoprawne.
    """
    if not isinstance(metadata, dict) or not isinstance(summary, dict):
        raise ValueError("Metadane i podsumowanie muszą być obiektami JSON")
    repetitions = metadata.get("repetitions")
    if type(repetitions) is not int or repetitions <= 0 or metadata.get("unit") != "ns":
        raise ValueError("Niepoprawna liczba powtórzeń lub jednostka metadanych")
    datasets = metadata.get("datasets")
    if not isinstance(datasets, list) or not datasets:
        raise ValueError("Metadane muszą zawierać co najmniej jeden zestaw danych")
    for dataset in datasets:
        if not isinstance(dataset, dict):
            raise ValueError("Niepoprawny opis danych w metadanych")
        for field in ("data_id", "variant"):
            if not isinstance(dataset.get(field), str) or not dataset[field].strip():
                raise ValueError(f"Niepoprawne pole {field} w metadanych")
        if not isinstance(dataset.get("sha256"), str) or not SHA256.fullmatch(dataset["sha256"]):
            raise ValueError("Niepoprawny SHA-256 w metadanych")
        for field in ("size_bytes", "expected_words"):
            if type(dataset.get(field)) is not int or dataset[field] < 0:
                raise ValueError(f"Niepoprawne pole {field} w metadanych")
    pairs = summary.get("pairs")
    if not isinstance(pairs, list):
        raise ValueError("Niepoprawna lista par w podsumowaniu")
    for pair in pairs:
        if not isinstance(pair, dict) or any(not isinstance(pair.get(field), str) for field in ("language", "data_id")):
            raise ValueError("Niepoprawna para język–plik w podsumowaniu")
    for item in (summary, *pairs):
        if any(type(item.get(field)) is not int or item[field] < 0 for field in COUNT_FIELDS):
            raise ValueError("Niepoprawne liczniki podsumowania")
    for item in (metadata, summary):
        if not isinstance(item.get("status"), str) or item["status"] not in RUN_STATUSES:
            raise ValueError("Nieznany status przebiegu")


def statistics(values):
    """Oblicza statystyki czasu bez odrzucania zer ani wartości skrajnych.

    Args:
        values: Sekwencja czasów prób w nanosekundach.

    Returns:
        Słownik z liczbą prób, medianą, minimum, maksimum i rozstępem.
        Dla pustej sekwencji liczba prób wynosi 0, a pozostałe pola są
        pustymi napisami. Mediana może mieć część ułamkową.
    """
    if not values:
        return dict(count=0, median_ns="", min_ns="", max_ns="", range_ns="")
    return dict(
        count=len(values),
        median_ns=median(values),
        min_ns=min(values),
        max_ns=max(values),
        range_ns=max(values) - min(values),
    )


def analyze(run_dir):
    """Sprawdza pomiary i oblicza statystyki dla par język–plik.

    Porównuje wiersze CSV z metadanymi i podsumowaniem przebiegu. Do
    statystyk włącza tylko poprawne próby o unikalnym numerze w danej parze.

    Args:
        run_dir: Obiekt Path wskazujący katalog z metadata.json,
            summary.json i measurements.csv.

    Returns:
        Krotka trzech list słowników ze statystykami, kompletnością prób
        dla poszczególnych par i wykrytymi odstępstwami.

    Raises:
        OSError: Gdy nie można odczytać plików przebiegu.
        ValueError: Gdy JSON jest niepoprawny, brakuje wymaganych kolumn CSV,
            kolumny się powtarzają, plan lub podsumowanie są błędne albo
            identyfikatory danych w metadanych się powtarzają.
        csv.Error: Gdy parser CSV nie może przetworzyć pliku pomiarów.
    """
    metadata = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    with (run_dir / "measurements.csv").open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        required = {
            "language",
            "data_id",
            "sha256",
            "size_bytes",
            "variant",
            "trial",
            "position",
            "elapsed",
            "unit",
            "expected_words",
            "actual_words",
            "status",
            "reason",
        }
        fields = reader.fieldnames or []
        if not required <= set(fields) or len(fields) != len(set(fields)):
            raise ValueError("Brakujące lub powielone kolumny CSV")
        rows = list(reader)
    validate_plan(metadata, summary)
    repetitions = metadata["repetitions"]
    datasets = {d["data_id"]: d for d in metadata["datasets"]}
    if len(datasets) != len(metadata["datasets"]):
        raise ValueError("Powielone identyfikatory danych w metadanych")
    expected = {(lang, data_id): d for data_id, d in datasets.items() for lang in ("cpp", "python")}
    grouped = defaultdict(list)
    issues = []

    def issue(message, language="", data_id="", row=""):
        """Dodaje odstępstwo do listy zgłoszeń bieżącego przebiegu.

        Args:
            message: Tekst opisujący odstępstwo.
            language: Identyfikator języka lub pusty napis.
            data_id: Identyfikator pliku lub pusty napis.
            row: Numer wiersza CSV (nagłówek to wiersz 1) lub pusty napis.
        """
        issues.append(dict(row=row, language=language, data_id=data_id, issue=message))

    for number, row in enumerate(rows, 2):
        key = row["language"], row["data_id"]
        if key not in expected:
            issue("Nieoczekiwana kombinacja język–plik", *key, number)
        else:
            grouped[key].append((number, row))
    pairs = {}
    for pair in summary["pairs"]:
        key = pair["language"], pair["data_id"]
        if key in pairs:
            issue("Powielona para w summary.json", *key)
        pairs[key] = pair
    if set(pairs) != set(expected):
        issue("Zestaw par summary.json nie odpowiada metadanym")
    stats, completeness = [], []
    for key, dataset in sorted(
        expected.items(), key=lambda item: (item[1]["size_bytes"], item[1]["variant"], item[0][0])
    ):
        entries = grouped[key]
        start_issues = len(issues)
        trials = Counter()
        parsed = []
        for number, row in entries:
            errors = []
            if None in row or None in row.values():
                errors.append("Niepoprawna liczba pól CSV")
            try:
                trial = int(row["trial"])
                trials[trial] += 1
                if not 1 <= trial <= repetitions:
                    errors.append("Numer próby poza planem")
                position = 1 if (key[0] == "cpp") == (trial % 2 == 1) else 2
                if int(row["position"]) != position:
                    errors.append("Niepoprawna kolejność języków")
            except (ValueError, TypeError):
                trial = None
                errors.append("Niepoprawny numer próby lub pozycja")
            for field in ("sha256", "size_bytes", "variant", "expected_words"):
                if str(row[field]) != str(dataset[field]):
                    errors.append(f"Niezgodność pola {field} z metadanymi")
            if row["unit"] != "ns":
                errors.append("Jednostka różna od ns")
            if row["status"] not in STATUSES:
                errors.append("Nieznany status")
            elapsed = None
            try:
                if row["elapsed"] != "":
                    elapsed = int(row["elapsed"])
                    if elapsed < 0:
                        raise ValueError()
            except (ValueError, TypeError):
                errors.append("Niepoprawny czas")
            if row["status"] == "valid":
                if elapsed is None:
                    errors.append("Brak czasu poprawnej próby")
                if row["actual_words"] != row["expected_words"]:
                    errors.append("Błędny wynik oznaczony jako valid")
                if row["reason"]:
                    errors.append("Powód odrzucenia przy statusie valid")
            else:
                issue(f"Próba odrzucona: {row['status']}; {row['reason']}", *key, number)
            for error in errors:
                issue(error, *key, number)
            parsed.append((trial, elapsed, not errors and row["status"] == "valid"))
        missing = sorted(set(range(1, repetitions + 1)) - set(trials))
        duplicates = sorted(t for t, count in trials.items() if count > 1)
        if missing:
            issue("Brak numerów prób: " + ", ".join(map(str, missing)), *key)
        if duplicates:
            issue("Powielone numery prób: " + ", ".join(map(str, duplicates)), *key)
        values = [elapsed for trial, elapsed, valid in parsed if valid and trials[trial] == 1]
        valid_status = sum(r["status"] == "valid" for _, r in entries)
        rejected = len(entries) - valid_status
        actual = dict(planned=repetitions, executed=len(entries), valid=valid_status, rejected=rejected)
        if any(pairs.get(key, {}).get(k) != v for k, v in actual.items()):
            issue("Liczniki summary.json nie odpowiadają CSV i planowi", *key)
        if len(values) != repetitions:
            issue(f"Poprawnych jednoznacznych prób {len(values)} zamiast {repetitions}", *key)
        stats.append(
            dict(
                language=key[0],
                data_id=key[1],
                size_bytes=dataset["size_bytes"],
                variant=dataset["variant"],
                **statistics(values),
            )
        )
        completeness.append(
            dict(
                language=key[0],
                data_id=key[1],
                **actual,
                usable=len(values),
                missing_trials=";".join(map(str, missing)),
                duplicate_trials=";".join(map(str, duplicates)),
                issues=len(issues) - start_issues,
            )
        )
    actual_totals = dict(
        planned=len(expected) * repetitions,
        executed=len(rows),
        valid=sum(r["status"] == "valid" for r in rows),
        rejected=sum(r["status"] != "valid" for r in rows),
    )
    if any(summary.get(k) != v for k, v in actual_totals.items()):
        issue("Globalne liczniki summary.json nie odpowiadają CSV i planowi")
    wanted_status = (
        "complete"
        if actual_totals["executed"] == actual_totals["planned"] and not actual_totals["rejected"]
        else "completed_with_rejections"
    )
    status = summary["status"]
    if metadata["status"] != status or (
        status in ("complete", "completed_with_rejections") and status != wanted_status
    ):
        issue("Status przebiegu nie odpowiada licznikom lub metadanym")
    if status in ("failed", "interrupted"):
        issue(f"Przebieg nieudany lub przerwany ({status}): {summary.get('error', '')}")
    return stats, completeness, issues


def write_csv(path, rows, fields):
    """Zapisuje raport CSV z nagłówkiem w kodowaniu UTF-8.

    Args:
        path: Obiekt Path wskazujący plik docelowy.
        rows: Iterowalna kolekcja słowników opisujących wiersze.
        fields: Sekwencja nazw kolumn w kolejności zapisu.

    Raises:
        OSError: Gdy nie można otworzyć lub zapisać pliku.
    """
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def provenance(run_dir, data_dir=None):
    """Porównuje aktualne sumy SHA-256 z metadanymi przebiegu.

    Szuka źródeł w katalogu projektu, a danych w kopii przebiegu lub katalogu wejściowym.
    Brak pliku oznacza brak zgodności z zapisaną sumą.

    Args:
        run_dir: Obiekt Path wskazujący katalog przebiegu.
        data_dir: Katalog danych dla starszych przebiegów bez kopii wejścia.
            Domyślnie używany jest katalog data w projekcie.

    Returns:
        Słownik z sumą SHA-256 pliku measurements.csv, porównaniem zapisanych
        i aktualnych sum źródeł oraz wynikami porównania dla plików danych.

    Raises:
        OSError: Gdy nie można odczytać metadanych, pomiarów lub plików.
        ValueError: Gdy metadane zawierają niepoprawny JSON, błędne sumy
            SHA-256 źródeł lub niedozwolone ścieżki.
        KeyError: Gdy w metadanych brakuje wymaganych pól.
    """
    meta = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
    source_hashes = meta["source_sha256"]
    if not isinstance(source_hashes, dict) or any(
        not isinstance(digest, str) or not SHA256.fullmatch(digest) for digest in source_hashes.values()
    ):
        raise ValueError("Niepoprawne sumy SHA-256 źródeł w metadanych")
    sources = []
    for name, expected in source_hashes.items():
        path = relative_path(ROOT, name)
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        sources.append(
            dict(
                file=name,
                recorded_sha256=expected,
                current_sha256=actual,
                matches=actual == expected,
            )
        )
    data = []
    dataset_root = (
        relative_path(run_dir, meta["input_snapshot"]) if "input_snapshot" in meta else (data_dir or ROOT / "data")
    )
    for item in meta["datasets"]:
        path = relative_path(dataset_root, item["data_id"])
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        data.append(dict(data_id=item["data_id"], matches=actual == item["sha256"]))
    return dict(
        measurements_sha256=hashlib.sha256((run_dir / "measurements.csv").read_bytes()).hexdigest(),
        sources=sources,
        datasets=data,
    )


def plot_source(run_dir):
    """Przygotowuje podpis źródła danych pod wykresami.

    Args:
        run_dir: Katalog przebiegu zawierający plik measurements.csv.

    Returns:
        Ścieżka do measurements.csv jako napis z ukośnikami „/”.
        Dla przebiegu na tym samym dysku jest względna wobec katalogu
        projektu. Dla przebiegu na innym dysku jest bezwzględna.
    """
    measurements = (run_dir / "measurements.csv").resolve()
    try:
        return Path(os.path.relpath(measurements, ROOT)).as_posix()
    except ValueError:
        return measurements.as_posix()


def plots(stats, run_dir, output):
    """Zapisuje dwa wykresy PNG w podkatalogu images.

    Pierwszy pokazuje mediany w zależności od rozmiaru dla wspólnych
    wariantów. Drugi pokazuje mediany i zakresy min–max dla poszczególnych
    wariantów. Czasy na wykresach są podane w mikrosekundach.

    Args:
        stats: Niepusta lista słowników statystyk zwrócona przez analyze.
        run_dir: Obiekt Path wskazujący przebieg cytowany na wykresach.
        output: Obiekt Path wskazujący istniejący katalog analizy.

    Raises:
        ImportError: Gdy nie można zaimportować wymaganych modułów Matplotlib.
        OSError: Gdy nie można utworzyć katalogu images lub zapisać wykresów.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import ScalarFormatter

    plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.22})
    image_dir = output / "images"
    image_dir.mkdir(exist_ok=True)
    source = plot_source(run_dir)
    sizes = sorted({s["size_bytes"] for s in stats})
    common = sorted(set.intersection(*({s["variant"] for s in stats if s["size_bytes"] == size} for size in sizes)))
    colors = ["#1864ab", "#d9480f", "#2b8a3e", "#7048a5"]
    extra_colors = max(0, len(common) - len(colors))
    palette = colors + [matplotlib.colormaps["turbo"]((i + 1) / (extra_colors + 1)) for i in range(extra_colors)]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    for ax, lang in zip(axes, ("cpp", "python")):
        for variant, color in zip(common, palette):
            series = sorted(
                (s for s in stats if s["language"] == lang and s["variant"] == variant and s["count"]),
                key=lambda s: (s["size_bytes"], s["data_id"]),
            )
            if not series:
                continue
            per_size = Counter(s["size_bytes"] for s in series)
            ax.plot(
                [s["size_bytes"] for s in series],
                [s["median_ns"] / 1000 for s in series],
                marker="o",
                linestyle="-" if len(series) > 1 and len(series) == len(per_size) else "none",
                color=color,
                label=variant,
            )
            offsets = Counter()
            for sample in series:
                size = sample["size_bytes"]
                if per_size[size] > 1:
                    ax.annotate(
                        sample["data_id"],
                        (size, sample["median_ns"] / 1000),
                        xytext=(4, 4 + 9 * offsets[size]),
                        textcoords="offset points",
                        fontsize=7,
                    )
                    offsets[size] += 1
        ax.set(
            title="C++" if lang == "cpp" else "Python",
            xlabel="Długość tekstu [B]",
            ylabel="Mediana czasu [µs]",
            ylim=(0, None),
        )
        ax.set_xticks(sizes, [f"{n:,}".replace(",", " ") for n in sizes])
        ax.tick_params(axis="x", labelsize=9)
        if ax.lines:
            ax.legend(fontsize=8)
        else:
            ax.text(0.5, 0.5, "Brak poprawnych prób dla wspólnych wariantów", ha="center", transform=ax.transAxes)
        ax.xaxis.set_major_formatter(ScalarFormatter(useOffset=False))
        ax.ticklabel_format(axis="x", style="plain")
    fig.suptitle(f"Mediany czasu a długość tekstu (wspólne warianty: {len(common)})")
    fig.text(
        0.02,
        0.02,
        f"Źródło: {source}\nPoprawne próby; ns / 1000 = µs. Osobne skale czasu dla języków.",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.10, 1, 0.94))
    fig.savefig(image_dir / "mediany_dlugosc.png", dpi=180)
    plt.close(fig)
    fig, axes = plt.subplots(len(sizes), 2, figsize=(13, 4 * len(sizes)), squeeze=False)
    for index, size in enumerate(sizes):
        for col, lang in enumerate(("cpp", "python")):
            ax = axes[index, col]
            series = [s for s in stats if s["language"] == lang and s["size_bytes"] == size and s["count"]]
            med = [s["median_ns"] / 1000 for s in series]
            if series:
                ax.errorbar(
                    med,
                    range(len(series)),
                    xerr=[
                        [(s["median_ns"] - s["min_ns"]) / 1000 for s in series],
                        [(s["max_ns"] - s["median_ns"]) / 1000 for s in series],
                    ],
                    fmt="o",
                    capsize=4,
                    color=colors[col],
                    label="Mediana i zakres min–max",
                )
                ax.legend(fontsize=8, loc="best")
            else:
                ax.text(0.5, 0.5, "Brak poprawnych prób", ha="center", transform=ax.transAxes)
            per_variant = Counter(s["variant"] for s in series)
            labels = [s["data_id"] if per_variant[s["variant"]] > 1 else s["variant"] for s in series]
            ax.set_yticks(range(len(series)), labels)
            ax.set(
                title=f"{'C++' if lang == 'cpp' else 'Python'} · {size:,} B".replace(",", " "),
                xlabel="Czas [µs]",
                ylabel="Wariant danych",
                xlim=(0, None),
            )
            ax.invert_yaxis()
    fig.suptitle("Mediany i rozrzut czasów wszystkich wariantów — bez usuwania skrajności")
    fig.text(
        0.02,
        0.01,
        f"Źródło: {source}\nOsie liniowe; każdy panel ma własną skalę czasu; zakres to minimum–maksimum, nie przedział ufności.",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.06, 1, 0.97))
    fig.savefig(image_dir / "rozrzut_warianty.png", dpi=180)
    plt.close(fig)


def main():
    """Uruchamia analizę na podstawie argumentów wiersza poleceń.

    Przyjmuje --run-dir, --output-dir i opcjonalnie --data-dir. Zapisuje statistics.csv,
    completeness.csv, issues.csv, provenance.json i dwa wykresy PNG.

    Returns:
        Kod 0, gdy kontrola nie wykryła odstępstw, lub 1, gdy je wykryła.

    Raises:
        SystemExit: Kod 0 po wyświetleniu pomocy, kod 2 przy błędzie
            argumentów, danych wejściowych, zależności lub zapisu.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "analysis-local")
    parser.add_argument("--data-dir", type=Path, help="Katalog danych starszego przebiegu bez kopii wejścia")
    args = parser.parse_args()
    try:
        output = args.output_dir.resolve()
        protected = (ROOT / "results", ROOT / "analysis", args.run_dir)
        if any(output.is_relative_to(path.resolve()) for path in protected):
            parser.error("Katalog wyjściowy musi znajdować się poza przebiegiem i zachowanymi wynikami")
        stats, completeness, issues = analyze(args.run_dir)
        record = provenance(args.run_dir, args.data_dir)
        output.mkdir(parents=True, exist_ok=True)
        write_csv(output / "statistics.csv", stats, STAT_FIELDS)
        write_csv(output / "completeness.csv", completeness, list(completeness[0]))
        write_csv(output / "issues.csv", issues, ["row", "language", "data_id", "issue"])
        (output / "provenance.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        if "MPLCONFIGDIR" in os.environ:
            plots(stats, args.run_dir, output)
        else:
            with TemporaryDirectory(prefix="word-counter-matplotlib-") as cache:
                os.environ["MPLCONFIGDIR"] = cache
                try:
                    plots(stats, args.run_dir, output)
                finally:
                    del os.environ["MPLCONFIGDIR"]
    except (OSError, ValueError, KeyError, TypeError, ImportError, csv.Error) as error:
        parser.exit(2, f"Analiza nie powiodła się: {error}\n")
    print(f"Przeanalizowano {len(stats)} grup; odstępstwa: {len(issues)}. Wyniki: {args.output_dir.name}/")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
