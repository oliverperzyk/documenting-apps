# Licznik słów

Regulus i Mars porównują czas wykonania tego samego algorytmu liczenia słów w Pythonie i C++. Programy czytają plik ASCII. Słowa oddzielają wyłącznie spacja, tabulator i znak nowej linii LF. `kot,pies` to jedno słowo, a pusty plik daje wynik `0`.

> [!IMPORTANT]
> Pomiary w raporcie wykonano na macOS na komputerze z Apple M4 Pro (14 cores). Czasy mogą się różnić zależnie od sprzętu, systemu i wersji narzędzi. Liczba słów dla tych samych danych powinna się zgadzać.

## 1. Przygotuj środowisko

| System                      | Powłoka      | Python                                | Kompilator C++17                                |
| --------------------------- | ------------ | ------------------------------------- | ----------------------------------------------- |
| Linux, np. Ubuntu 24.04 LTS | Bash         | 3.10+ do benchmarku, 3.11+ do analizy | GCC (`c++`, pakiet `build-essential` na Ubuntu) |
| macOS                       | Zsh lub Bash | 3.10+ do benchmarku, 3.11+ do analizy | Apple Clang (`c++`, Command Line Tools)         |
| Windows 11 x64              | PowerShell 7 | 3.10+ do benchmarku, 3.11+ do analizy | MinGW-w64 (`g++`, MSYS2 UCRT64)                 |

Na Ubuntu 24.04 domyślny Python 3.12 wystarcza do analizy. Zainstaluj Git, kompilator i obsługę środowisk wirtualnych. [Informacje o Ubuntu 24.04](https://documentation.ubuntu.com/release-notes/24.04/)

```bash
sudo apt update
sudo apt install git build-essential python3 python3-venv
```

Na macOS, jeśli brakuje `c++`, uruchom `xcode-select --install`. Zainstaluj Pythona, jeśli `python3 --version` pokazuje wersję starszą od wymaganej. [Instalatory Pythona](https://www.python.org/downloads/)

Na Windows zainstaluj Git, PowerShell 7 i Pythona z poleceniem `py`. W terminalu MSYS2 UCRT64 zainstaluj kompilator poleceniem `pacman -S mingw-w64-ucrt-x86_64-gcc`. W PowerShell dodaj katalog `ucrt64\bin` z instalacji MSYS2 do `PATH` bieżącej sesji. Poniższy przykład używa domyślnego katalogu instalacji. [Środowiska MSYS2](https://www.msys2.org/docs/environments/) · [Pakiet GCC](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-gcc)

```powershell
$env:Path = "C:\msys64\ucrt64\bin;$env:Path"
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
py -3 --version
g++ --version
```

Jeżeli `py -3 --version` wskazuje niedostępny interpreter, użyj w dalszych poleceniach działającego `python` albo pełnej ścieżki do `python.exe`.

Pobierz repozytorium i przejdź do katalogu projektu. Jeśli masz już lokalną kopię, otwórz w niej `tasks/group/word-counter`. Wszystkie dalsze polecenia wykonuj z tego katalogu.

```sh
git clone https://github.com/oliverperzyk/documenting-apps.git
cd documenting-apps/tasks/group/word-counter
```

## 2. Uruchom oba liczniki

Na **macOS i Linuxie** sprawdź wersje, skompiluj C++ i uruchom oba programy na tym samym pliku.

```sh
python3 --version
c++ --version
mkdir -p out
c++ -std=c++17 -O2 -Wall -Wextra -Wpedantic source/cpp/main.cpp -o out/word-counter &&
  ./out/word-counter data/1000B_seed14/long_dense_mixed_1000.txt
python3 -B source/python/main.py data/1000B_seed14/long_dense_mixed_1000.txt
```

Na **Windows** wykonaj te kroki w PowerShell.

```powershell
New-Item -ItemType Directory -Force out | Out-Null
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -municode -finput-charset=UTF-8 -fexec-charset=UTF-8 .\source\cpp\main.cpp -o .\out\word-counter.exe
if ($LASTEXITCODE -ne 0) { throw "Kompilacja C++ nie powiodła się." }
& .\out\word-counter.exe .\data\1000B_seed14\long_dense_mixed_1000.txt
py -3 -B .\source\python\main.py .\data\1000B_seed14\long_dense_mixed_1000.txt
```

Oba programy powinny zwrócić **65 słów** oraz nieujemny czas w `ns`. Oczekiwaną liczbę słów znajdziesz w [manifeście zestawu 1000 B](data/1000B_seed14/manifest.json).

## 3. Wykonaj benchmark

Na **macOS i Linuxie** uruchom testy i krótki benchmark. Skrypt kompiluje C++, sprawdza rozmiary danych, ASCII i SHA-256 według manifestów, po czym oba liczniki czytają zweryfikowane kopie danych z katalogu przebiegu. Do uruchomienia licznika, benchmarku i testów podstawowych wystarcza standardowa biblioteka Pythona. Test wykresów wymaga Matplotlib.

```sh
python3 -B -m unittest discover -s tests -v
python3 -B Benchmark.py --repetitions 2 --data-dir data/1000B_seed14
```

Oczekuj `OK` po testach i statusu `complete` z **20/20 poprawnych prób** po benchmarku. Następnie uruchom pełny pomiar.

```sh
python3 -B Benchmark.py
```

Pełny przebieg obejmuje **900 prób** (15 plików o rozmiarach 1000, 100000 i 1000000 B × 2 języki × 30 powtórzeń). Mierzony czas obejmuje liczenie słów i uzyskanie wyniku. Odczyt pliku, start procesu, wypisywanie i sprawdzanie wyniku odbywają się poza pomiarem.

Na **Windows** uruchom te same etapy w PowerShell. Natywny benchmark wybiera `g++` i zapisuje `word-counter.exe`.

```powershell
py -3 -B -m unittest discover -s tests -v
py -3 -B .\Benchmark.py --repetitions 2 --data-dir .\data\1000B_seed14
py -3 -B .\Benchmark.py
```

Wyniki 20 i 900 prób dotyczą dołączonego `data/`. Generator zapisuje siedem wariantów na rozmiar i osiem osobnych przypadków kontrolnych. [Generowanie danych](CONTRIBUTING.md#4-generowanie-danych)

### Pomiar Pythona po rozgrzewce

> [!NOTE]
> Jeśli interpreter ma włączony JIT, przed pomiarem wykonaj kilka prób bez mierzenia czasu w tym samym procesie Pythona. `Benchmark.py` uruchamia każdą próbę w nowym procesie, więc osobny przebieg nie rozgrzeje JIT-a przed właściwym pomiarem.

Aby zmierzyć czas po rozgrzewce, uruchom [warmup.py](warmup.py) poleceniem `python3 -B warmup.py` na macOS lub Linuxie, a na Windows poleceniem `py -3 -B warmup.py`.

## 4. Sprawdź pomiary i odtwórz analizę

Benchmark wypisuje ścieżkę do nowego podkatalogu `results/`. W `summary.json` sprawdź, czy `status` to `complete`, pola `planned`, `executed` i `valid` mają wartość 20 lub 900 zgodnie z zakresem, a `rejected` wynosi `0`. W `measurements.csv` każda poprawna próba ma `status=valid`, zgodne `actual_words` i `expected_words` oraz `unit=ns`. Jeśli przebieg się nie powiedzie, zajrzyj do `compilation.log` lub do `errors.jsonl`, jeśli powstał. [Format plików i kody zakończenia](BENCHMARK.md)

Do statystyk i wykresów zainstaluj Matplotlib 3.11.2 z pliku zależności. Na **macOS i Linuxie** utwórz środowisko wirtualne.

```sh
python3 -m venv .venv-analysis
.venv-analysis/bin/python -m pip install -r requirements-analysis.txt
```

Aby przeanalizować własny pełny pomiar, zastąp `IDENTYFIKATOR` nazwą katalogu wypisaną przez `Benchmark.py`.

```sh
.venv-analysis/bin/python -B Analyze.py --run-dir 'results/IDENTYFIKATOR' --output-dir analysis-local
```

Aby odtworzyć analizę przebiegu z raportu na **macOS lub Linuxie**, wskaż zapisany katalog.

```sh
.venv-analysis/bin/python -B Analyze.py --run-dir results/20261026T184512Z_7d95f26993 --output-dir analysis-reproduced
```

Na **Windows** ten sam przebieg przeanalizujesz w PowerShell.

```powershell
py -3 -m venv .venv-analysis
& .\.venv-analysis\Scripts\python.exe -m pip install -r requirements-analysis.txt
& .\.venv-analysis\Scripts\python.exe -B .\Analyze.py --run-dir .\results\20261026T184512Z_7d95f26993 --output-dir .\analysis-reproduced
```

Po analizie pełnego przebiegu oczekuj **30 grup** i **0 odstępstw**. Sprawdź pliki w wybranym katalogu wyjściowym.

- `completeness.csv` pokazuje kompletność prób dla każdej pary język–plik. W pełnym przebiegu każda para powinna mieć 30 poprawnych prób. `issues.csv` powinien zawierać sam nagłówek.
- `statistics.csv` zawiera liczbę poprawnych prób, medianę, minimum, maksimum i rozstęp (`maksimum − minimum`) w nanosekundach. Przy odtwarzaniu raportu porównaj wartości z [zapisanymi statystykami](analysis/statistics.csv). Wykresy w `images/` pokazują czasy w mikrosekundach.
- `provenance.json` porównuje sumy SHA-256 źródeł i danych z metadanymi przebiegu. Dla historycznego przebiegu dane są zgodne, a bieżące sumy `source/cpp/main.cpp`, `source/python/main.py` i `Benchmark.py` różnią się od zapisanych. Nowe przebiegi zawierają własne kopie danych. Gdy analizujesz starszy przebieg bez kopii, podaj jego katalog danych przez `--data-dir`, jeśli różni się od dołączonego `data/`.

## Dokumentacja

- [Raport z eksperymentu](RAPORT.md)
- [Metodyka benchmarku](BENCHMARK.md)
- [Eksport raportu do PDF](CONTRIBUTING.md#7-eksport-raportu-przez-pandoc)
- [Audyt innego projektu](./REVIEW_OF_OTHER_PROJECT.md)
