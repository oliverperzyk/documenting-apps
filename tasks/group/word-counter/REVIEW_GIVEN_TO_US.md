# Audyt projektu word-counter

**Audytowany katalog:** `tasks/group/word-counter`\
**Data:** 2026-12-17\
**Środowisko testowe:** Windows PowerShell, Python 3.14.10 z lokalnego środowiska `uv`; ustawiono `PYTHONUTF8=1` zgodnie z README. W repozytorium zmieniono wyłącznie ten raport.

## 1. Podsumowanie

`word-counter` to kompletny eksperyment porównujący licznik słów w Pythonie i C++, wraz z danymi, manifestami, testami, benchmarkiem, analizą i raportem. README jest szczegółowe i uczciwie opisuje znane ograniczenia generatora oraz natywnego benchmarku Windows.

Obie implementacje licznika, rozgrzewka, testy analizy i odtworzenie analizy historycznego pomiaru zostały uruchomione. Matplotlib 3.11.2 zainstalowano w środowisku tymczasowym. Instalacja MSYS2 przez winget zakończyła się komunikatem `Successfully installed`. Pakiet GCC zainstalowano przez pełną ścieżkę do `pacman.exe`; ręczna kompilacja i uruchomienie C++ zadziałały. Pełny zestaw testów Windows nadal nie przechodzi: dwa testy pokazują problem CRLF, a dwa kolejne ograniczenie nazwy pliku `.exe` w automatycznym benchmarku.

Projekt działa dla ręcznego uruchomienia liczników Python i C++ oraz potrafi odtworzyć analizę zapisanych danych. Generator zgodnie z opisem w README kończy się błędem przed utworzeniem manifestu. Krótki automatyczny benchmark nie przechodzi kontroli nazwy programu na Windows i nie wykonuje pomiarów.

## 2. Wyniki poleceń z README

| Polecenie lub procedura                                                                     | Wynik                                   | Szczegóły                                                                                                                                                                             |
| ------------------------------------------------------------------------------------------- | --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Licznik Python na przykładowym pliku                                                        | **ZALICZONE**                           | Po ustawieniu `PYTHONUTF8=1` program wypisał 65 słów, zgodnie z README i manifestem.                                                                                                  |
| Kompilacja przykładowego programu C++                                                       | **ZALICZONE**                           | GCC 16.2.0 skompilował źródło z flagami README do tymczasowego `word-counter.exe`.                                                                                                    |
| Uruchomienie C++ i Python na tym samym pliku                                                | **ZALICZONE**                           | Oba programy zwróciły 65 słów.                                                                                                                                                        |
| Osiem przypadków kontrolnych C++ z `WordGenerator.FIXTURES`                                 | **ZALICZONE**                           | 8/8 oczekiwanych wartości, w tym CR, LF, tabulator, spacje i interpunkcja.                                                                                                            |
| `python -B -m unittest discover -s tests -p test_analysis.py -v`                            | **ZALICZONE**                           | 7/7 testów.                                                                                                                                                                           |
| `python -B -m unittest discover -s tests -v`                                                | **NIEZALICZONE**                        | 18 testów: 14 zaliczonych, 4 niezaliczone. Dwa nie akceptują `\r\n`; dwa nie dochodzą do asercji, bo narzędzie kompiluje `word-counter.exe`, a benchmark szuka pliku `word-counter`.  |
| `python -B warmup.py`                                                                       | **ZALICZONE**                           | Oczekiwane 6498 słów; skrypt wykonał 30 pomiarów i wypisał medianę.                                                                                                                   |
| Instalacja z `requirements-analysis.txt`                                                    | **ZALICZONE**                           | Matplotlib 3.11.2 i zależności zainstalowano w odizolowanym środowisku tymczasowym poza repozytorium.                                                                                 |
| `Analyze.py` dla zapisanego przebiegu                                                       | **ZALICZONE**                           | Kod 0: 30 grup, 0 odstępstw. Powstały CSV oraz dwa wykresy PNG w katalogu tymczasowym.                                                                                                |
| Krótki benchmark `Benchmark.py --compiler g++ --repetitions 2 --data-dir data/1000B_seed14` | **NIEZALICZONE — OGRANICZENIE WINDOWS** | GCC skompilował program, ale utworzył `word-counter.exe`; benchmark przerwał przebieg przy kontroli istnienia pliku `word-counter`: status `failed`, 0/20 pomiarów, kod 1.            |
| Trzy polecenia `WordGenerator.py` z rozmiarami i ziarnami podanymi w README                 | **NIEZALICZONE — ZNANE OGRANICZENIE**   | Każde kończy się `KeyError: 'source'`. Każde pozostawiło 15 plików tekstowych, ale bez `manifest.json`; zapis następował w katalogach tymczasowych. README ostrzega o tym zachowaniu. |

Komendy `apt` i `xcode-select` dotyczą Linuxa/macOS. README dla Windows podaje `pacman -S mingw-w64-ucrt-x86_64-gcc` w środowisku MSYS2 UCRT64. Polecenie `winget install --id MSYS2.MSYS2 --exact --silent --accept-source-agreements --accept-package-agreements` zakończyło się komunikatem `Successfully installed`; instalacja MSYS2 znajduje się w `C:\msys64`.

Samo polecenie `pacman` nie jest dostępne w PATH PowerShell. Po zainstalowaniu MSYS2 pakiet GCC doinstalowano przez pełną ścieżkę: `C:\msys64\usr\bin\pacman.exe -S --noconfirm mingw-w64-ucrt-x86_64-gcc`. Operacja zakończyła się powodzeniem i zainstalowała 21 pakietów (471,99 MiB). `g++ --version` zwrócił GCC 16.2.0 po dodaniu `C:\msys64\ucrt64\bin` do PATH sesji PowerShell.

Kompilację i wygenerowane wyniki zapisano w `%TEMP%`, aby nie tworzyć plików projektu. W instrukcjach Linux/macOS polecenia pozostały nieweryfikowane.

## 3. Problemy i możliwości poprawy

### MEDIUM — benchmark odrzuca poprawny stdout na Windows

**Lokalizacja:** `Benchmark.py:20` (regex `OUTPUT`); testy sprawdzające: `tests/test_benchmark.py:21-27`.

Walidator dopasowuje stdout przez `fullmatch` i wymaga zakończenia `\n`. Proces potomny na Windows zwraca `\r\n`. Ten przypadek odtworzono bezpośrednim wywołaniem `Benchmark.measure()`: poprawny wynik z CRLF otrzymał status `invalid_output`. W pełnym zestawie nie przeszły z tego powodu `test_valid_and_zero_time` oraz `test_wrong_result_keeps_time`.

README uprzedza, że natywny benchmark Windows może zatrzymać się na nazwie pliku wykonywalnego `.exe`; problem z końcem linii jest odrębny. Jeśli benchmark ma działać natywnie w Windows, warto dopuścić oba zakończenia linii i przetestować ponownie oba programy.

### MEDIUM — automatyczny benchmark Windows szuka pliku bez rozszerzenia `.exe`

**Lokalizacja:** `Benchmark.py:181-206` (kompilacja i kontrola pliku wynikowego).

Przy krótkim benchmarku GCC poprawnie wygenerował `word-counter.exe`, lecz skrypt sprawdzał istnienie ścieżki `word-counter` i zakończył przebieg przed pomiarami. Wynik to status `failed` i 0/20 prób. README wprost ostrzega o tej niezgodności. Dwa testy pełnego zestawu, które uruchamiają kompilację, również zatrzymały się na tym etapie.

### Generator — nieudana procedura jest opisana w README

`WordGenerator.py` odczytuje `VOCABULARY["source"]`, którego nie ma w `assets/english_words.json`. Błąd wystąpił dla wszystkich trzech zestawów parametrów podanych w README. W każdym przypadku zapisanych zostało 15 plików tekstowych przed błędem, bez manifestu. README jawnie opisuje to znane ograniczenie, więc nie należy traktować generowania jako działającej procedury odtwarzania danych. Można poprawić metadane źródła i zadbać, aby przerwana generacja nie pozostawiała mylącego, częściowego zestawu.

## 4. Ocena dokumentacji

README opisuje kontrakt liczenia precyzyjnie: separatorami są spacja, tabulator i LF; CR i interpunkcja pozostają częścią słowa. Oczekiwany wynik przykładowego pliku zgadza się z manifestem oraz uruchomieniami obu programów.

Instrukcje podają osobne kroki dla Linuxa/macOS i PowerShell, wymagane wersje narzędzi, oczekiwane wyniki, liczbę testów, rozmiary benchmarku, formaty artefaktów i analizę historycznego pomiaru. Ostrzeżenie o generatorze zgadza się z wykonaniem. Ograniczenie Windows dotyczące `.exe` także jest jawnie opisane; README nie wspomina o dodatkowej niezgodności CRLF walidatora z wyjściem Windows.

README każe ustawić `PYTHONUTF8=1` na Windows. Po zastosowaniu tego ustawienia konsolowe polecenie licznika działa poprawnie. README mówi, że Matplotlib jest wymagany do wykresów; po instalacji z podanego pliku zależności procedura analizy zadziałała.

## 5. Bezpieczeństwo

W przeglądanych plikach projektu nie stwierdzono jawnych haseł, tokenów ani kluczy API. Programy przetwarzają lokalne pliki ASCII i nie realizują operacji bazodanowych ani renderowania HTML. Benchmark ma timeout procesów oraz sprawdza kodowanie, rozmiar i sumy SHA-256 danych. Nie wykonano skanowania CVE zależności ani testów dynamicznych bezpieczeństwa.

## 6. Mocne strony

- Zgodny i jasno opisany kontrakt wejścia dla obu implementacji.
- Zapisane manifesty określają oczekiwane wyniki, rozmiary danych i sumy kontrolne.
- Testy obejmują analizę brakujących i zduplikowanych pomiarów, błędne wyjścia, timeouty i awarie procesu.
- Oba liczniki poprawnie zwróciły 65 dla przykładowych danych, a C++ przeszedł osiem przypadków kontrolnych.
- Zachowany przebieg analizy daje 30 grup i 0 odstępstw; pełna procedura analizy z wykresami zadziałała po instalacji zadeklarowanej zależności.
- README szczerze opisuje niegotowy generator oraz ograniczenie natywnego benchmarku Windows.

## 7. Rekomendacje

1. Jeśli Windows ma być wspierany dla benchmarku, dostosować walidację końca linii i obsługę pliku `.exe`, a następnie ponowić testy i krótki benchmark.
2. Naprawić generator przed użyciem go do odtwarzania danych; do czasu poprawki korzystać z dołączonego `data/`, zgodnie z instrukcją.
3. Pełny zestaw testów na macOS/Linux uruchomić osobno, ponieważ ten audyt przeprowadzono na Windows.

## 8. Ocena końcowa

Projekt word-counter jest dobrze udokumentowany i zawiera użyteczne, sprawdzalne artefakty eksperymentu. Liczniki Python i C++ poprawnie zwróciły 65 dla przykładowych danych, a C++ przeszedł osiem przypadków kontrolnych. Testy analizy, rozgrzewka i odtworzenie historycznej analizy przeszły. Generator nie działa, zgodnie z ograniczeniem opisanym w README. Pełny benchmark i cztery testy Windows nie przechodzą z powodu ograniczeń obsługi `.exe` i CRLF. Ocena gotowości: **częściowo gotowy; rdzeń obu liczników działa, lecz benchmark Windows wymaga dopracowania; działania na macOS/Linux nie weryfikowano**.

## 9. Ograniczenia audytu

- Testy przeprowadzono na Windows, więc nie uruchomiono poleceń instalacyjnych ani kompilacyjnych specyficznych dla Ubuntu/macOS.
- Instalacja MSYS2 przez winget zakończyła się komunikatem `Successfully installed`; GCC zainstalowano przez pełną ścieżkę do `pacman.exe` i kompilację C++ udało się wykonać.
- Pełny 900-próbkowy benchmark nie został wykonany. Krótki benchmark skompilował program, ale zatrzymał się przed pomiarami na kontroli rozszerzenia `.exe`.
- Python z README był dostępny, lecz launcher `py -3` miał błędną ścieżkę do interpretera; polecenia uruchomiono lokalnym Pythonem 3.14.10 z `uv`.
- Wyników historycznego pomiaru nie weryfikowano przez ponowne zebranie czasu; odtworzono walidację, statystyki i wykresy zapisanych danych.
