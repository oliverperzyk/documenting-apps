# Roadmap — licznik słów

Checklista realizacji [zadania grupowego](assets/TASK.md). Etapy wykonujemy w podanej kolejności: najpierw poprawność, potem pomiary i opracowanie wyników. Punkt oznaczamy jako ukończony dopiero po sprawdzeniu jego rezultatu.

## 1. Ustalenie zasad i podział pracy

- [x] Zapisać definicję słowa: niepusty ciąg znaków rozdzielany wyłącznie spacją, tabulatorem lub LF. Interpunkcja pozostaje częścią słowa.
- [x] Ustalić przed pomiarami co najmniej trzy długości tekstu, warianty danych, liczbę powtórzeń, jednostkę czasu i kolejność uruchamiania implementacji.
- [x] Zapisać pytanie badawcze oraz hipotezę bez zakładania z góry, która implementacja będzie szybsza. Zapis w `RAPORT.md` powstał po pomiarach, co jawnie zaznaczono.

## 2. Dane i oczekiwane wyniki

- [x] Przygotować pliki ASCII lub deterministyczny generator z zapisaną konfiguracją, ziarnem losowania, jeśli jest używane, i instrukcją odtworzenia danych.
- [x] Przygotować warianty obejmujące krótkie i długie słowa oraz mały i duży udział separatorów dla każdej wybranej długości tekstu.
- [x] Przygotować wspólny zestaw danych wejściowych; zapisać rozmiar w bajtach i identyfikator lub sumę kontrolną każdego pliku.
- [x] Podłączyć wspólny zestaw danych do obu implementacji, zapewniając im dokładnie te same dane wejściowe.
- [x] Wyznaczyć oczekiwane liczby słów niezależnie od porównania wyników obu programów.
- [x] Przygotować testy: pusty tekst → `0`, same spacje/tabulatory/LF → `0`, jedno słowo bez separatora na końcu → `1`.
- [x] Przygotować testy: `Ala  ma` → `2`, `Ala\tma\nkota` → `3`, `kot,pies` → `1`.
- [x] Sprawdzić separatory na początku i końcu tekstu, wielokrotne separatory oraz ich mieszanki.
- [x] Sprawdzić, że inne znaki ASCII, np. CR (`\r`), nie są traktowane jako separatory: `Ala\rma` → `1`.

Przygotowano `WordGenerator.py`, słownik 250 słów i 15 plików benchmarkowych. Po uzupełnieniu pochodzenia słownika generator publikuje pełny zestaw z manifestem w nowym katalogu. Testy porównują bajty plików historycznych z wynikami generowania dla ziaren 14, 42 i 2026. Obie implementacje przechodzą przypadki z `WordGenerator.FIXTURES` w teście integracyjnym.

## 3. Implementacje i kontrola poprawności

- [x] Napisać w C++ pętlę przeglądającą tekst znak po znaku, z licznikiem ustawionym na `0` i stanem `inWord` ustawionym na fałsz.
- [x] Napisać w Pythonie ten sam algorytm i te same przejścia stanu.
- [x] Zwiększać licznik wyłącznie przy wejściu w nowe słowo; nie doliczać osobno słowa po końcu tekstu.
- [x] Nie używać `split`, gotowego licznika słów ani ogólnego rozpoznawania białych znaków rozszerzającego listę separatorów.
- [x] Oddzielić funkcję liczącą od wczytywania plików, pomiaru, walidacji i wypisywania wyników; przy odczycie zachować rozróżnienie LF i CR.
- [x] Uruchomić wszystkie testy w obu językach i porównać wyniki z oczekiwaniami.
- [x] Sprawdzić poprawność także na wszystkich plikach przeznaczonych do benchmarku.

## 4. Automatyczny benchmark

- [x] Przygotować kompilację C++ z optymalizacją i zapisać dokładne flagi; pomiary wykonywać bez debuggera.
- [x] Wczytywać dane przed rozpoczęciem pomiaru. Mierzyć wyłącznie algorytm wraz z utworzeniem wyniku, bez odczytu, zapisu, drukowania i kontroli poprawności.
- [x] Użyć zegarów monotonicznych i opisać ich jednostkę oraz rozdzielczość.
- [x] Przygotować skrypt uruchamiający wielokrotne próby dla obu języków, wszystkich długości i wariantów danych.
- [x] Uruchamiać porównywane programy sekwencyjnie i zmieniać kolejność języków między próbami. Jeśli stosowane są rozgrzewki, ustalić ich liczbę wcześniej i oddzielić je od właściwych pomiarów.
- [x] Poza pomiarem porównywać wynik każdej próby z oczekiwaną liczbą słów; błędne próby wykluczać ze statystyk, zachowując informację o odrzuceniu i jego przyczynie.
- [x] Obsłużyć błędy kompilacji i uruchomienia; nie uruchamiać starego pliku wykonywalnego po nieudanej kompilacji.
- [x] Zapisywać surowe czasy do CSV wraz z językiem, identyfikatorem danych, długością tekstu, wariantem, numerem próby, jednostką i statusem poprawności.
- [x] Sprawdzić automat na małym zestawie i celowo błędnym wyniku, aby potwierdzić odrzucanie niepoprawnych prób.
- [x] Wykonać pełny benchmark i zachować wszystkie pomiary w osobnym katalogu przebiegu, bez nadpisywania wcześniejszych wyników.

Historyczne przebiegi dały 20/20 poprawnych prób w `results/20261026T184237Z_ec1201df18/` i 900/900 w `results/20261026T184323Z_8894299b2b/`. Obecny automat zachowuje zweryfikowane kopie danych, a macierz CI obejmuje macOS, Linux i Windows. Do statystyk dopuszczamy wyłącznie poprawne, jednoznaczne próby. [Metoda pomiaru](BENCHMARK.md)

## 5. Analiza i raport Markdown

- [x] Sprawdzić kompletność CSV: dla każdej kombinacji języka, długości i wariantu musi być zaplanowana liczba poprawnych prób; braki opisać i wyjaśnić.
- [x] Obliczyć medianę, minimum, maksimum i rozstęp osobno dla każdej kombinacji. Dla parzystej liczby prób medianę liczyć jako średnią dwóch środkowych wartości po sortowaniu.
- [x] Zachować czasy równe `0` i obserwacje skrajne; wyjaśnić ograniczenia rozdzielczości zegara zamiast usuwać niewygodne pomiary.
- [x] Przygotować wykresy porównujące mediany i rozrzut czasów dla długości i wariantów danych; dodać tytuły, jednostki, legendy i odwołania do źródłowego CSV.
- [x] Umieścić obrazy w podkatalogu i podłączyć je w raporcie ścieżkami względnymi.
- [x] Napisać `RAPORT.md`: cel i hipoteza, definicja słowa, algorytm, dane, oczekiwane wyniki testów, metoda pomiaru oraz liczba powtórzeń.
- [x] Opisać faktyczny sprzęt, system, wersje kompilatora i Pythona, flagi kompilacji, zegary oraz polecenia uruchomienia.
- [x] Dodać wyniki, wykresy, omówienie odrzuconych prób, ograniczenia i wnioski odnoszące się do zebranych danych. Oddzielić obserwacje od przypuszczeń o ich przyczynach.
- [ ] Udokumentować podział pracy oraz wykorzystanie AI i sposób weryfikacji jej wyników. Sprawdzić, czy materiały nie ujawniają danych osobowych ani prywatnych ścieżek.

Raport korzysta z przebiegu `20261026T184512Z_7d95f26993` (900/900 poprawnych prób). Test porównuje ponownie obliczone statystyki z plikami w `analysis/`. Bieżące SHA-256 źródeł obu liczników i automatu różnią się od historycznych metadanych. Raport opisuje zakres pomocy AI w tej sesji. Nadal otwarte są potwierdzenie podziału pracy i historia wcześniejszego użycia AI. [Raport](RAPORT.md)

## 6. Eksport PDF i odbiór końcowy

- [x] Przygotować krótką instrukcję kompilacji, uruchomienia testów, wygenerowania danych i wykonania benchmarku.
- [x] Wyeksportować profesjonalnie złożony PDF przez Pandoc i zapisać dokładne polecenie eksportu oraz wymagane narzędzia.
- [x] Otworzyć PDF i sprawdzić każdą stronę: polskie znaki, tabele, wykresy, podpisy, kod, odnośniki, podział stron oraz brak uciętej treści i artefaktów wydruku z przeglądarki.
- [x] Porównać PDF z Markdownem i potwierdzić zgodność treści, liczb i wykresów.
- [x] Ręcznie przeliczyć wybrane wyniki z CSV i porównać je z tabelami oraz wykresami.
- [x] Sprawdzić komplet oddawanych materiałów: oba programy, automat benchmarku, instrukcja, dane lub generator, testy z oczekiwaniami, surowy CSV, raport MD, obrazy i PDF.
- [x] Przejść instrukcję na czystym zestawie plików i potwierdzić, że wyniki można odtworzyć, a każdy członek zespołu potrafi wyjaśnić swoją część. (wystarczy przejrzeć na spokojnie materiały dzień przed zajęciami)

Pandoc zapisuje PDF w `output/pdf/RAPORT.pdf`. Instrukcja obejmuje eksport, kontrolę wszystkich stron i porównanie materiałów z Markdownem i wynikami. Końcowe potwierdzenie wiedzy członków zespołu pozostaje otwarte. [Eksport i kontrola PDF](CONTRIBUTING.md#7-eksport-raportu-przez-pandoc)
