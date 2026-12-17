# Instrukcja pracy z projektem — macOS, Linux i Windows

Instrukcja dotyczy grupowego projektu licznika słów. Opiera się na [treści zadania](assets/TASK.md), [roadmapie](ROADMAP.md) i [raporcie końcowym](RAPORT.md). Szczegóły pomiarów i formatu CSV opisuje [BENCHMARK.md](BENCHMARK.md).

Wszystkie polecenia wykonuj z katalogu `word-counter`. Na macOS i Linuxie użyj zsh lub Bash. Na Windows użyj PowerShell 7 i natywnego kompilatora MinGW-w64 z MSYS2 UCRT64. Instrukcję instalacji kompilatora i ustawienia `PATH` zawiera [README](README.md#1-przygotuj-środowisko).

## 1. Narzędzia i środowisko analizy

**Po co:** sprawdzić dostępność narzędzi oraz zainstalować biblioteki wykresów w osobnym środowisku, bez zmieniania globalnego Pythona.

Wymagane są:

- Python 3.10 lub nowszy do licznika, generatora i benchmarku, Python 3.11 lub nowszy do analizy z wykresami;
- kompilator C++17: Apple Clang na macOS, GCC na Linuxie i MinGW-w64 z `g++` na Windows;
- do analizy: pakiety z `requirements-analysis.txt` (Matplotlib 3.11.2 i jego zależności);
- do eksportu: Pandoc i XeLaTeX z TeX Live, polskie wsparcie językowe, pakiety `fvextra`, `xurl`, `seqsplit`, `etoolbox`, `float` oraz fonty TeX Gyre Pagella, TeX Gyre Heros i Latin Modern Mono;
- opcjonalnie Poppler (`pdfinfo`, `pdftotext`, `pdftoppm`) do kontroli PDF.

Narzędzia systemowe należy wcześniej zainstalować i udostępnić w `PATH`. Poniższe polecenia instalują tylko zależności Pythona. Nie ma potrzeby aktywowania środowiska wirtualnego — dalsze kroki wskazują jego interpreter bezpośrednio.

**macOS i Linux:**

```sh
python3 --version
c++ --version
pandoc --version
xelatex --version
python3 -m venv .venv-analysis
.venv-analysis/bin/python -m pip install -r requirements-analysis.txt
```

**Windows (PowerShell 7):**

```powershell
$env:PYTHONUTF8 = "1"
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
py -3 --version
g++ --version
pandoc --version
xelatex --version
py -3 -m venv .venv-analysis
& .\.venv-analysis\Scripts\python.exe -m pip install -r requirements-analysis.txt
```

Ustawienia UTF-8 obowiązują w bieżącej sesji PowerShell. Pozwalają przekazywać polskie znaki między Pythonem, Pandokiem i konsolą. Do środowiska `.venv-analysis/` wybierz Pythona 3.11 lub nowszego. Jeśli `py -3` wskazuje niedostępny interpreter, użyj działającego `python` albo pełnej ścieżki do `python.exe`.

## 2. Kompilacja i uruchomienie licznika

**Po co:** policzyć słowa w tym samym pliku w obu językach i sprawdzić podstawowe uruchomienie. Przykładowe wejście powinno dać **65 słów**. Czas jest zależny od komputera; powinien być nieujemny i podany w `ns`.

**macOS i Linux:**

```sh
mkdir -p out
c++ -std=c++17 -O2 -Wall -Wextra -Wpedantic source/cpp/main.cpp -o out/cpp &&
  ./out/cpp data/1000B_seed14/long_dense_mixed_1000.txt
python3 -B source/python/main.py data/1000B_seed14/long_dense_mixed_1000.txt
```

**Windows (PowerShell 7):**

```powershell
New-Item -ItemType Directory -Force -Path .\out | Out-Null
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -municode -finput-charset=UTF-8 -fexec-charset=UTF-8 .\source\cpp\main.cpp -o .\out\cpp.exe
if ($LASTEXITCODE -ne 0) { throw "Kompilacja C++ nie powiodła się." }
& .\out\cpp.exe .\data\1000B_seed14\long_dense_mixed_1000.txt
py -3 -B .\source\python\main.py .\data\1000B_seed14\long_dense_mixed_1000.txt
```

Flaga `-std=c++17` jest wymagana m.in. przez `std::filesystem`, a `-O2` włącza optymalizację. Flagi `-W…` włączają ostrzeżenia. Na Windows `-municode` umożliwia użycie ścieżek Unicode, a flagi kodowania ustawiają UTF-8 dla kodu źródłowego i komunikatów programu.

Przykładowy format wyjścia: `Ilość znalezionych słów: 65; (czas: 1234 ns)`. Separatory to wyłącznie spacja, tabulator i LF; CR oraz interpunkcja pozostają częściami słów.

## 3. Testy automatyczne

Testy sprawdzają oba liczniki, integralność danych, poprawność benchmarku i analizę. Osobny moduł analizy nie wymaga kompilatora. Test wykresów uruchamia się po zainstalowaniu Matplotlib.

**macOS i Linux:**

```sh
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s tests -p 'test_analysis.py' -v
```

**Windows (PowerShell 7):**

```powershell
py -3 -B -m unittest discover -s tests -v
py -3 -B -m unittest discover -s tests -p "test_analysis.py" -v
```

Pierwsze polecenie uruchamia cały dostępny zestaw, drugie wyłącznie analizę — nie trzeba wykonywać obu, jeśli wystarcza pełny zestaw. Wynik jest wypisywany w konsoli; `OK` i kod `0` oznaczają powodzenie. Testy korzystają z katalogów tymczasowych.

Test integracyjny uruchamia osiem przypadków z `WordGenerator.FIXTURES` na obu licznikach. Sprawdza też CRLF, bajty kontrolne, granicę bufora C++ i nazwę pliku z Unicode. Macierz GitHub Actions uruchamia testy i krótki benchmark na Ubuntu, macOS i Windows. Pełny benchmark można włączyć parametrem `full_benchmark` przy ręcznym uruchomieniu workflow.

## 4. Generowanie danych

**Po co:** udokumentować odtworzenie parametrów danych: 1000 B z ziarnem 14, 100000 B z ziarnem 42 i 1000000 B z ziarnem 2026. Zapis zawsze kierujemy do nowego, osobnego katalogu.

Generator publikuje nowy katalog z kompletnym manifestem. Domyślna ścieżka to `generated-data/`. Przy kolejnych uruchomieniach podaj nową ścieżkę przez `--output-dir`.

**macOS i Linux:**

```sh
generated_dir=$(mktemp -d)
python3 -B WordGenerator.py --output-dir "$generated_dir/1000B_seed14" --sizes 1000 --seed 14
python3 -B WordGenerator.py --output-dir "$generated_dir/100000B_seed42" --sizes 100000 --seed 42
python3 -B WordGenerator.py --output-dir "$generated_dir/1000000B_seed2026" --sizes 1000000 --seed 2026
```

**Windows (PowerShell 7):**

```powershell
$generatedDir = Join-Path "regenerated" ([guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $generatedDir | Out-Null
py -3 -B .\WordGenerator.py --output-dir "$generatedDir/1000B_seed14" --sizes 1000 --seed 14
py -3 -B .\WordGenerator.py --output-dir "$generatedDir/100000B_seed42" --sizes 100000 --seed 42
py -3 -B .\WordGenerator.py --output-dir "$generatedDir/1000000B_seed2026" --sizes 1000000 --seed 2026
```

`manifest.json` zapisuje konfigurację, pochodzenie słownika, oczekiwane liczby słów i SHA-256. Dla jednego rozmiaru generator tworzy siedem plików pomiarowych i osiem przypadków kontrolnych. Testy porównują wygenerowane pliki z 15 plikami użytymi w raporcie. Aby powtórzyć zakres raportu, wybierz zachowane `data/` z pięcioma wariantami na rozmiar.

## 5. Mały i pełny benchmark

**Po co:** najpierw sprawdzić automat na małym zestawie, następnie zebrać wielokrotne pomiary obu języków. Automat sam kompiluje C++, sprawdza manifesty, rozmiary, ASCII i SHA-256, a wynik każdej próby porównuje z oczekiwaniem poza pomiarem.

**macOS i Linux:**

```sh
python3 -B Benchmark.py --repetitions 2 --data-dir data/1000B_seed14
python3 -B Benchmark.py
```

**Windows (PowerShell 7):**

```powershell
py -3 -B .\Benchmark.py --compiler g++ --repetitions 2 --data-dir .\data\1000B_seed14
py -3 -B .\Benchmark.py --compiler g++
```

Na Windows automat tworzy `word-counter.exe` i akceptuje zakończenie wiersza CRLF w wynikach liczników. Separatory w danych wejściowych pozostają zgodne z zadaniem.

Mały przebieg obejmuje 5 plików × 2 języki × 2 próby = **20 pomiarów**. Pełny obejmuje 15 plików × 2 języki × 30 prób = **900 pomiarów**, bez rozgrzewek. Programy działają sekwencyjnie: w próbach nieparzystych C++ przed Pythonem, w parzystych odwrotnie.

Czas algorytmu pochodzi z programów i jest zapisywany w nanosekundach. Nie obejmuje uruchomienia procesu, wczytywania, drukowania ani walidacji. Każdy przebieg tworzy osobny katalog `results/<czas-UTC>_<unikalny-sufiks>/` z `measurements.csv`, `metadata.json`, `summary.json`, logiem kompilacji oraz programem użytym w pomiarze. W razie odrzuceń pojawia się `errors.jsonl`. Nie ma potrzeby ręcznie czyścić wcześniejszych wyników.

Kod `0` oznacza kompletny przebieg bez odrzuceń; `1` — niepowodzenie lub odrzucenia, a `130` — przerwanie przez Ctrl+C. Odrzucone próby pozostają zapisane i nie są dopuszczane do statystyk. Nowe czasy nie muszą być identyczne z raportem i dotyczą bieżącego kodu.

## 6. Odtworzenie statystyk i wykresów

**Po co:** ponownie obliczyć wyniki konkretnego, zachowanego eksperymentu, bez uruchamiania nowego benchmarku. Korzystamy z przebiegu analizowanego w raporcie: `20261026T184512Z_7d95f26993`.

**macOS i Linux:**

```sh
.venv-analysis/bin/python -B Analyze.py \
  --run-dir results/20261026T184512Z_7d95f26993 \
  --output-dir analysis-reproduced
```

**Windows (PowerShell 7):**

```powershell
& .\.venv-analysis\Scripts\python.exe -B .\Analyze.py `
  --run-dir .\results\20261026T184512Z_7d95f26993 `
  --output-dir .\analysis-reproduced
```

W `analysis-reproduced/` powstają `statistics.csv`, `completeness.csv`, `issues.csv`, `provenance.json` i dwa wykresy PNG w `images/`. Domyślny katalog wyjściowy to `analysis-local/`. Ponowne użycie tej samej ścieżki zastępuje pliki odtworzonej analizy. Jeśli starszy przebieg bez kopii danych korzystał z podkatalogu lub innego zestawu, wskaż go przez `--data-dir`.

Kod `0` oznacza brak odstępstw kontroli CSV i podsumowania, `1` — wykryte odstępstwa, `2` — błąd wejścia, zależności lub zapisu. Kod `0` nie potwierdza identyczności aktualnych źródeł z historycznym kodem: ten aspekt opisuje osobno `provenance.json`. Zachowana kontrola w `analysis/` jest migawką sprzed późniejszego formatowania źródeł.

## 7. Eksport raportu przez Pandoc

**Po co:** otrzymać PDF zgodny z `RAPORT.md`, z polskimi znakami, tabelami i osadzonymi wykresami. Przed eksportem muszą istnieć oba PNG w `analysis/images/` i narzędzia wymienione w punkcie 1.

**macOS i Linux:**

```sh
mkdir -p output/pdf
pandoc RAPORT.md --from=markdown --pdf-engine=xelatex \
  --resource-path=. --filter=./PdfLinks.py \
  --include-in-header=assets/pdf-header.tex \
  -V lang=pl-PL -V papersize=a4 -V fontsize=10pt \
  -V geometry:margin=18mm -V mainfont=texgyrepagella-regular.otf \
  -V mainfontoptions='BoldFont=texgyrepagella-bold.otf,ItalicFont=texgyrepagella-italic.otf,BoldItalicFont=texgyrepagella-bolditalic.otf' \
  -V sansfont=texgyreheros-regular.otf -V monofont=lmmono10-regular.otf \
  -o output/pdf/RAPORT.pdf
```

**Windows (PowerShell 7):**

```powershell
New-Item -ItemType Directory -Force -Path .\output\pdf | Out-Null
$pdfArgs = @(
  "--from=json", "--pdf-engine=xelatex", "--resource-path=.",
  "--include-in-header=assets/pdf-header.tex",
  "-V", "lang=pl-PL", "-V", "papersize=a4", "-V", "fontsize=10pt",
  "-V", "geometry:margin=18mm", "-V", "mainfont=texgyrepagella-regular.otf",
  "-V", "mainfontoptions=BoldFont=texgyrepagella-bold.otf,ItalicFont=texgyrepagella-italic.otf,BoldItalicFont=texgyrepagella-bolditalic.otf",
  "-V", "sansfont=texgyreheros-regular.otf", "-V", "monofont=lmmono10-regular.otf",
  "-o", "output/pdf/RAPORT.pdf"
)
pandoc .\RAPORT.md --from=markdown --to=json |
  py -3 -B .\PdfLinks.py |
  pandoc @pdfArgs
if ($LASTEXITCODE -ne 0) { throw "Eksport PDF nie powiódł się." }
```

Wariant Windows jawnie przekazuje dokument JSON przez klasę `PdfLinks`, więc nie wymaga obsługi shebanga ani skojarzenia plików `.py`. Wariant macOS/Linux korzysta z tego samego filtra przez opcję `--filter`. Nagłówek TeX ustawia m.in. łamanie kodu i wygląd tabel.

Wynik to `output/pdf/RAPORT.pdf`; ponowny eksport zastępuje ten plik. Aby zachować starszą wersję, zmień argument `-o` na inną nazwę **w tym samym katalogu**. Filtr ustawia względne linki dla położenia `output/pdf/`, dlatego nie przenoś samego PDF w inne miejsce, jeśli chcesz korzystać z odnośników do plików projektu.

## 8. Podgląd i kontrola materiałów

**Po co:** sprawdzić każdą stronę, a nie tylko poprawny kod zakończenia eksportu. Skontroluj polskie znaki, tabele, wartości, wykresy, podpisy, kod, linki, numerację i brak uciętej treści. Porównaj liczby z CSV oraz treść z Markdownem.

**macOS — otwarcie PDF:**

```sh
open output/pdf/RAPORT.pdf
```

**Windows (PowerShell 7) — otwarcie PDF:**

```powershell
Start-Process .\output\pdf\RAPORT.pdf
```

**Opcjonalna kontrola Popplerem na macOS i Linuxie:**

```sh
mkdir -p output/pdf/review
pdfinfo output/pdf/RAPORT.pdf
pdftotext -layout output/pdf/RAPORT.pdf output/pdf/review/RAPORT.txt
pdftoppm -r 120 -png output/pdf/RAPORT.pdf output/pdf/review/page
```

**Opcjonalna kontrola Popplerem na Windows (PowerShell 7):**

```powershell
New-Item -ItemType Directory -Force -Path .\output\pdf\review | Out-Null
pdfinfo .\output\pdf\RAPORT.pdf
pdftotext -layout .\output\pdf\RAPORT.pdf .\output\pdf\review\RAPORT.txt
pdftoppm -r 120 -png .\output\pdf\RAPORT.pdf .\output\pdf\review\page
```
