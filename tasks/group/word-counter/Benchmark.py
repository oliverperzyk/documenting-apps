"""Mierzy czas działania liczników słów w C++ i Pythonie oraz sprawdza ich wyniki."""

import argparse
import csv
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
DEFAULT_COMPILER = "g++" if WINDOWS else "c++"
BINARY_NAME = "word-counter.exe" if WINDOWS else "word-counter"
FLAGS = ["-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic"]
if WINDOWS:
    FLAGS += ["-municode", "-finput-charset=UTF-8", "-fexec-charset=UTF-8"]
TIMEOUT = 30
OUTPUT = re.compile(r"Ilość znalezionych słów: ([0-9]+); \(czas: ([0-9]+) ns\)\r?\n")
SHA256 = re.compile(r"[0-9a-f]{64}")
FIELDS = [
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
]


def timestamp():
    """Zwraca bieżący czas UTC jako napis w formacie ISO 8601."""
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    """Zapisuje obiekt jako JSON w UTF-8 i podmienia plik docelowy.

    Args:
        path: Obiekt Path wskazujący plik docelowy. Zapis najpierw trafia
            do pliku o tej samej nazwie z rozszerzeniem .tmp.
        value: Wartość, którą można zapisać w formacie JSON.

    Raises:
        TypeError: Gdy obiektu nie można zapisać w formacie JSON.
        ValueError: Gdy zapisywana struktura zawiera odwołanie cykliczne.
        OSError: Gdy nie można zapisać pliku tymczasowego lub przenieść go.
    """
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def sha256(data):
    """Zwraca sumę SHA-256 danych bajtowych jako napis szesnastkowy."""
    return hashlib.sha256(data).hexdigest()


def load_datasets(data_dir, snapshot_dir=None):
    """Wczytuje i weryfikuje pliki z manifestów w katalogu danych.

    Sprawdza unikalność identyfikatorów i poprawność metadanych, w tym
    oczekiwanej liczby słów. Sprawdza kodowanie ASCII, rozmiar i sumę
    SHA-256 bajtów plików benchmarkowych.

    Args:
        data_dir: Obiekt Path wskazujący katalog przeszukiwany rekurencyjnie
            w poszukiwaniu plików manifest.json.
        snapshot_dir: Opcjonalny katalog kopii bajtów użytych do pomiaru.

    Returns:
        Lista słowników z metadanymi i ścieżką każdego pliku, sortowana
        według rozmiaru, a następnie identyfikatora względem data_dir.

    Raises:
        OSError: Gdy nie można odczytać manifestu lub danych albo zapisać kopii.
        ValueError: Gdy brakuje manifestów lub wpisów, dane są niepoprawne
            albo ścieżka pliku prowadzi poza katalog danych.
    """
    datasets = []
    seen = set()
    data_dir = data_dir.resolve()
    manifests = sorted(data_dir.rglob("manifest.json"))
    if not manifests:
        raise ValueError("Nie znaleziono manifestow danych.")
    for manifest_path in manifests:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), list):
            raise ValueError(f"Niepoprawna lista plików w manifeście: {manifest_path}")
        for entry in manifest["files"]:
            if not isinstance(entry, dict) or not isinstance(entry.get("file"), str) or not entry["file"].strip():
                raise ValueError(f"Niepoprawna nazwa pliku w manifeście: {manifest_path}")
            relative = Path(entry["file"])
            if relative.anchor or relative == Path("."):
                raise ValueError(f"Oczekiwano względnej ścieżki danych: {relative}")
            path = (manifest_path.parent / relative).resolve()
            data_id = path.relative_to(data_dir).as_posix()
            if data_id in seen:
                raise ValueError(f"Powtorzony identyfikator danych: {data_id}")
            seen.add(data_id)
            kind = entry.get("kind", "benchmark")
            if kind not in ("benchmark", "test"):
                raise ValueError(f"Nieznany rodzaj danych: {data_id}")
            if not isinstance(entry.get("variant"), str) or not entry["variant"].strip():
                raise ValueError(f"Niepoprawny wariant: {data_id}")
            if type(entry.get("size_bytes")) is not int or entry["size_bytes"] < 0:
                raise ValueError(f"Niepoprawny rozmiar danych: {data_id}")
            if not isinstance(entry.get("sha256"), str) or not SHA256.fullmatch(entry["sha256"]):
                raise ValueError(f"Niepoprawny SHA-256: {data_id}")
            if type(entry.get("expected_words")) is not int or entry["expected_words"] < 0:
                raise ValueError(f"Niepoprawna oczekiwana liczba słów: {data_id}")
            if kind == "test":
                continue
            if not path.is_file():
                raise ValueError(f"Brak zwykłego pliku danych: {data_id}")
            data = path.read_bytes()
            data.decode("ascii")
            if len(data) != entry["size_bytes"] or sha256(data) != entry["sha256"]:
                raise ValueError(f"Niezgodny rozmiar lub SHA-256: {data_id}")
            if snapshot_dir is not None:
                path = snapshot_dir / data_id
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            datasets.append(
                {
                    "path": path,
                    "data_id": data_id,
                    "sha256": entry["sha256"],
                    "size_bytes": len(data),
                    "variant": entry["variant"],
                    "expected_words": entry["expected_words"],
                }
            )
    if not datasets:
        raise ValueError("Manifesty nie zawierają plików do benchmarku.")
    return sorted(datasets, key=lambda item: (item["size_bytes"], item["data_id"]))


def as_text(value):
    """Zwraca tekst diagnostyczny z wyjścia procesu.

    Args:
        value: Bajty, napis lub None.

    Returns:
        Napis w niezmienionej postaci, bajty zdekodowane jako UTF-8 ze
        znakami zastępczymi w razie błędów albo pusty napis dla None.
    """
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


def measure(command, expected, timeout=TIMEOUT):
    """Uruchamia jedną próbę i sprawdza wynik licznika.

    Status valid wymaga kodu wyjścia 0, dokładnego formatu stdout, pustego
    stderr i oczekiwanej liczby słów. Czas w nanosekundach odczytuje ze
    stdout także w próbie odrzuconej, jeśli format wyniku jest poprawny.

    Args:
        command: Sekwencja nazwy programu i argumentów, w tym ścieżki danych.
        expected: Oczekiwana liczba słów jako liczba całkowita.
        timeout: Limit czasu działania procesu w sekundach (int lub float).

    Returns:
        Krotka dwóch słowników. Pierwszy zawiera czas, liczbę słów, status
        i przyczynę odrzucenia. Drugi zawiera stdout, stderr i kod wyjścia,
        jeśli proces zakończył się w wyznaczonym czasie.
    """
    row = {"elapsed": "", "actual_words": "", "status": "runtime_error", "reason": ""}
    diagnostic = {"stdout": "", "stderr": ""}
    try:
        process = subprocess.run(
            command, capture_output=True, timeout=timeout, env={**os.environ, "PYTHONIOENCODING": "utf-8"}
        )
        diagnostic = {
            "stdout": as_text(process.stdout),
            "stderr": as_text(process.stderr),
            "returncode": process.returncode,
        }
        match = OUTPUT.fullmatch(diagnostic["stdout"])
        if match:
            row.update(actual_words=int(match[1]), elapsed=int(match[2]))
        if process.returncode != 0:
            row["reason"] = f"Kod zakonczenia: {process.returncode}"
        elif not match or diagnostic["stderr"]:
            row.update(status="invalid_output", reason="Niepoprawny format stdout lub niepusty stderr")
        elif row["actual_words"] != expected:
            row.update(
                status="wrong_result",
                reason=f"Oczekiwano {expected}, otrzymano {row['actual_words']}",
            )
        else:
            row.update(status="valid")
    except subprocess.TimeoutExpired as error:
        row.update(status="timeout", reason=f"Przekroczono limit {timeout} s")
        diagnostic = {"stdout": as_text(error.stdout), "stderr": as_text(error.stderr)}
    except OSError as error:
        row["reason"] = str(error)
    return row, diagnostic


def compile_command(compiler, binary):
    """Buduje polecenie kompilacji licznika C++ używane także w metadanych.

    Args:
        compiler: Nazwa lub ścieżka programu kompilatora.
        binary: Obiekt Path wskazujący docelowy plik wykonywalny.

    Returns:
        Lista argumentów z nazwą kompilatora, flagami, ścieżką źródła
        i bezwzględną ścieżką pliku wynikowego.
    """
    return [compiler, *FLAGS, "source/cpp/main.cpp", "-o", str(binary.absolute())]


def compile_cpp(compiler, binary, root, log):
    """Kompiluje licznik C++17 i zapisuje wyjście kompilatora.

    Usuwa wcześniejszy plik wykonywalny przed uruchomieniem kompilatora.

    Args:
        compiler: Nazwa lub ścieżka kompilatora jako napis.
        binary: Obiekt Path wskazujący docelowy plik wykonywalny.
        root: Obiekt Path wskazujący katalog projektu i pracy kompilatora.
        log: Obiekt Path wskazujący plik dziennika kompilacji.

    Returns:
        Lista argumentów polecenia kompilacji, razem z nazwą kompilatora.

    Raises:
        RuntimeError: Gdy kompilacja nie powiedzie się lub przekroczy
            limit czasu albo nie powstanie plik wykonywalny.
        OSError: Gdy nie można usunąć starego pliku lub zapisać dziennika.
    """
    command = compile_command(compiler, binary)
    # Never reuse an output, even if this helper is called outside a fresh run.
    binary.unlink(missing_ok=True)
    try:
        result = subprocess.run(command, cwd=root, capture_output=True, timeout=120)
        log.write_bytes(result.stdout + result.stderr)
        if result.returncode != 0 or not binary.is_file():
            raise RuntimeError("Kompilacja nie powiodla sie; zobacz compilation.log")
    except (OSError, subprocess.TimeoutExpired) as error:
        log.write_text(str(error) + "\n", encoding="utf-8")
        raise RuntimeError("Nie udalo sie uruchomic lub zakonczyc kompilacji") from error
    return command


def version(command):
    """Zwraca stdout pomyślnie wykonanego polecenia diagnostycznego.

    Args:
        command: Sekwencja nazwy programu i jego argumentów.

    Returns:
        Napis z stdout bez początkowych i końcowych białych znaków.

    Raises:
        OSError: Gdy nie można uruchomić programu.
        subprocess.CalledProcessError: Gdy program zwraca kod różny od zera.
        subprocess.TimeoutExpired: Gdy polecenie przekracza limit czasu.
    """
    result = subprocess.run(command, capture_output=True, timeout=TIMEOUT, check=True)
    return as_text(result.stdout).strip()


def cpu_info():
    """Zwraca nazwę procesora lub napis 'unavailable'."""
    if sys.platform == "darwin":
        try:
            return version(["sysctl", "-n", "machdep.cpu.brand_string"])
        except (OSError, subprocess.SubprocessError):
            pass
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                if line.startswith(("model name", "Hardware")):
                    return line.partition(":")[2].strip()
        except (OSError, UnicodeError):
            pass
    try:
        return platform.processor() or "unavailable"
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def summarize(datasets, repetitions, counts, status, error=""):
    """Zestawia plan i wykonanie prób dla całego przebiegu.

    Args:
        datasets: Lista słowników z metadanymi plików danych.
        repetitions: Planowana liczba prób (int) dla każdej pary język–plik.
        counts: Słownik liczników executed, valid i rejected indeksowany
            krotkami (data_id, language).
        status: Napis określający stan końcowy przebiegu.
        error: Komunikat błędu lub pusty napis.

    Returns:
        Słownik ze stanem, czasem zakończenia, sumami prób i licznikami
        dla każdej pary język–plik.
    """
    pairs = []
    for data in datasets:
        for language in ("cpp", "python"):
            totals = counts.get((data["data_id"], language), {"executed": 0, "valid": 0, "rejected": 0})
            pairs.append({"data_id": data["data_id"], "language": language, "planned": repetitions, **totals})
    return {
        "status": status,
        "error": error,
        "finished_at_utc": timestamp(),
        "planned": len(pairs) * repetitions,
        "executed": sum(pair["executed"] for pair in pairs),
        "valid": sum(pair["valid"] for pair in pairs),
        "rejected": sum(pair["rejected"] for pair in pairs),
        "pairs": pairs,
    }


def run(args, root=ROOT):
    """Przeprowadza benchmark w osobnym katalogu przebiegu.

    Dla każdego pliku liczniki działają kolejno w osobnych procesach. C++
    jest pierwszy w próbach nieparzystych, a Python w parzystych. Oba
    liczniki czytają zweryfikowane kopie danych z podkatalogu inputs.
    Przebieg zapisuje metadata.json, compilation.log, plik wykonywalny C++,
    measurements.csv i summary.json. Odrzucenia trafiają do errors.jsonl.

    Args:
        args: Obiekt argparse.Namespace z polami data_dir, output_dir,
            repetitions i compiler.
        root: Obiekt Path wskazujący katalog projektu ze źródłami liczników.

    Returns:
        Kod 0 po kompletnym przebiegu bez odrzuceń, 1 przy odrzuceniach lub
        obsłużonym błędzie albo 130 po obsłużonym przerwaniu.
    """
    run_dir = None
    metadata = {
        "started_at_utc": timestamp(),
        "status": "running",
        "repetitions": args.repetitions,
        "warmups": 0,
        "timeout_seconds": TIMEOUT,
        "unit": "ns",
        "order": "per file: odd trial cpp/python, even trial python/cpp; sequential fresh processes",
        "measurement": "algorithm and word-count result only; excludes process startup and IO",
        "logical_cpus": os.cpu_count(),
        "python_version": sys.version,
        "python_executable": sys.executable,
        "compiler_flags": FLAGS,
    }
    datasets, counts = [], {}
    status, error = "failed", ""
    exit_code = 1
    try:
        output_dir = args.output_dir.resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:10]
        candidate = output_dir / run_id
        candidate.mkdir(exist_ok=False)
        run_dir = candidate
        print(f"Katalog przebiegu: {run_dir}", flush=True)

        try:
            cpu = cpu_info()
        except (OSError, subprocess.SubprocessError):
            cpu = "unavailable"
        compiler = args.compiler
        if os.path.dirname(compiler):
            compiler = str(Path(compiler).absolute())
        metadata.update(system=platform.platform(), architecture=platform.machine(), cpu=cpu, compiler=compiler)
        write_json(run_dir / "metadata.json", metadata)
        datasets = load_datasets(args.data_dir, run_dir / "inputs")
        counts = {
            (data["data_id"], language): {"executed": 0, "valid": 0, "rejected": 0}
            for data in datasets
            for language in ("cpp", "python")
        }
        metadata["input_snapshot"] = "inputs"
        metadata["datasets"] = [{k: v for k, v in data.items() if k != "path"} for data in datasets]
        sources = ["source/cpp/main.cpp", "source/python/main.py", Path(__file__).name]
        metadata["source_sha256"] = {name: sha256((root / name).read_bytes()) for name in sources}
        binary = run_dir / BINARY_NAME
        metadata["compile_command"] = compile_command(compiler, binary)
        write_json(run_dir / "metadata.json", metadata)
        compile_cpp(compiler, binary, root, run_dir / "compilation.log")
        metadata["compiler_version"] = version([compiler, "--version"])
        cpp_clock = json.loads(version([str(binary), "--clock-info"]))
        python_clock = vars(time.get_clock_info("perf_counter"))
        if not cpp_clock["monotonic"] or not python_clock["monotonic"]:
            raise ValueError("Zegar nie jest monotoniczny")
        metadata["clocks"] = {"cpp": cpp_clock, "python": python_clock}
        metadata["clock_note"] = (
            "ns is output unit; C++ period is nominal, Python resolution is declared; neither guarantees accuracy"
        )
        write_json(run_dir / "metadata.json", metadata)
        commands = {
            "cpp": [str(binary)],
            "python": [sys.executable, "-B", str(root / "source/python/main.py")],
        }
        with (run_dir / "measurements.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            stream.flush()
            for data in datasets:
                for trial in range(1, args.repetitions + 1):
                    order = ("cpp", "python") if trial % 2 else ("python", "cpp")
                    for position, language in enumerate(order, 1):
                        result, diagnostic = measure([*commands[language], str(data["path"])], data["expected_words"])
                        row = {
                            key: data[key]
                            for key in (
                                "data_id",
                                "sha256",
                                "size_bytes",
                                "variant",
                                "expected_words",
                            )
                        }
                        row.update(language=language, trial=trial, position=position, unit="ns", **result)
                        writer.writerow(row)
                        stream.flush()
                        totals = counts[(data["data_id"], language)]
                        totals["executed"] += 1
                        totals["valid" if result["status"] == "valid" else "rejected"] += 1
                        if result["status"] != "valid":
                            with (run_dir / "errors.jsonl").open("a", encoding="utf-8") as errors:
                                errors.write(json.dumps({**row, **diagnostic}, ensure_ascii=False) + "\n")
                print(f"Zakonczono: {data['data_id']}", flush=True)
        if all(item["valid"] == args.repetitions for item in counts.values()):
            status, exit_code = "complete", 0
        else:
            status = "completed_with_rejections"
            error = "Nie wszystkie zaplanowane proby sa poprawne."
    except KeyboardInterrupt:
        status, error, exit_code = "interrupted", "Przerwano przebieg.", 130
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exception:
        error = str(exception)
        if run_dir is None:
            error = f"Nie udało się przygotować katalogu wyników {args.output_dir}: {error}"
    metadata.update(status=status, error=error, finished_at_utc=timestamp())
    summary = summarize(datasets, args.repetitions, counts, status, error)
    if run_dir is not None:
        try:
            write_json(run_dir / "metadata.json", metadata)
            write_json(run_dir / "summary.json", summary)
        except (OSError, KeyboardInterrupt) as exception:
            if isinstance(exception, KeyboardInterrupt):
                status, exit_code, detail = "interrupted", 130, "Przerwano przebieg."
            else:
                status, exit_code = ("interrupted", 130) if exit_code == 130 else ("failed", 1)
                detail = f"Nie udało się zapisać końcowych wyników: {exception}"
            error = f"{error}\n{detail}" if error else detail
            metadata.update(status=status, error=error)
            summary.update(status=status, error=error)
            for name, payload in (("metadata.json", metadata), ("summary.json", summary)):
                try:
                    write_json(run_dir / name, payload)
                except (OSError, KeyboardInterrupt):
                    pass
    if error:
        print(error, file=sys.stderr)
    print(f"Status: {status}; poprawne: {summary['valid']}/{summary['planned']}", flush=True)
    return exit_code


def positive_int(value):
    """Przekształca argument w dodatnią liczbę całkowitą.

    Args:
        value: Napis z liczbą powtórzeń benchmarku.

    Returns:
        Dodatnia liczba całkowita podana w argumencie.

    Raises:
        ValueError: Gdy napisu nie można przekształcić w liczbę całkowitą.
        argparse.ArgumentTypeError: Gdy wynik jest niedodatni.
    """
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("Liczba prob musi byc dodatnia.")
    return number


def main():
    """Odczytuje argumenty wiersza poleceń i uruchamia benchmark.

    Obsługuje --repetitions, --data-dir, --output-dir i --compiler.

    Returns:
        Kod zakończenia zwrócony przez run.

    Raises:
        SystemExit: Kod 0 po wyświetleniu pomocy lub 2 przy błędzie argumentów.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=positive_int, default=30)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results")
    parser.add_argument("--compiler", default=DEFAULT_COMPILER, help="Executable name or path, without flags")
    return run(parser.parse_args())


if __name__ == "__main__":
    sys.exit(main())
