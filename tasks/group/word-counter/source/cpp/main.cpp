/// \file
/// \brief Licznik słów z pomiarem czasu zliczania i informacją o zegarze.

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>

/// \brief Wynik pojedynczego pomiaru licznika.
struct BenchmarkResult {
    /// \brief Liczba znalezionych słów.
    std::size_t count;
    /// \brief Czas zliczania w nanosekundach.
    std::chrono::nanoseconds elapsed;
};

/// \brief Zlicza słowa, mierzy czas i obsługuje wiersz poleceń.
class Solution {
  public:
    /// \brief Zlicza ciągi bajtów oddzielone spacją, tabulatorem lub LF.
    ///
    /// CR, interpunkcja i pozostałe bajty mogą należeć do słowa.
    ///
    /// \param text Bajty wejściowe do przeszukania.
    /// \return Liczba niepustych ciągów rozdzielonych separatorami.
    static std::size_t countWords(const std::string &text) {
        std::size_t count = 0;
        bool inWord = false;

        for (char character : text) {
            if (character == ' ' || character == '\t' || character == '\n') {
                inWord = false;
            } else if (!inWord) {
                ++count;
                inWord = true;
            }
        }

        return count;
    }

    /// \brief Mierzy czas zliczania za pomocą std::chrono::steady_clock.
    ///
    /// \param text Bajty wczytane przed pomiarem.
    /// \return Liczba słów i czas samego zliczania w nanosekundach.
    static BenchmarkResult benchmark(const std::string &text) {
        const auto start = std::chrono::steady_clock::now();
        const std::size_t count = countWords(text);
        const auto stop = std::chrono::steady_clock::now();

        return { count, std::chrono::duration_cast<std::chrono::nanoseconds>(stop - start) };
    }

    /// \brief Wypisuje liczbę słów i czas zliczania na stdout.
    ///
    /// Wiersz ma postać „Ilość znalezionych słów: N; (czas: T ns)”.
    ///
    /// \param result Wynik zawierający liczbę słów i czas w nanosekundach.
    static void printResults(const BenchmarkResult &result) {
        std::cout << "Ilość znalezionych słów: " << result.count << "; (czas: " << result.elapsed.count() << " ns)\n";
    }

    /// \brief Obsługuje pomiar dla wskazanego pliku lub tryb --clock-info.
    ///
    /// Odczytuje plik binarnie przed pomiarem i wypisuje wynik na stdout.
    /// Tryb --clock-info wypisuje JSON z nazwą zegara, informacją o jego
    /// monotoniczności oraz licznikiem i mianownikiem nominalnego okresu.
    ///
    /// \param argc Liczba argumentów łącznie z nazwą programu.
    /// \param program Nazwa programu.
    /// \param input Ścieżka do pliku lub opcja --clock-info.
    /// \retval 0 Wypisano wynik pomiaru lub informację o zegarze.
    /// \retval 1 Wypisano błąd argumentów, otwarcia, odczytu lub kodowania na stderr.
    static int init(int argc, const std::filesystem::path &program, const std::filesystem::path &input) {
        if (argc == 2 && input == "--clock-info") {
            using Clock = std::chrono::steady_clock;
            std::cout << "{\"name\":\"std::chrono::steady_clock\",\"monotonic\":"
                      << (Clock::is_steady ? "true" : "false") << ",\"period_num\":" << Clock::period::num
                      << ",\"period_den\":" << Clock::period::den << "}\n";
            return 0;
        }
        if (argc != 2) {
            std::cerr << "Uzycie: " << program.u8string() << " <sciezka-do-pliku>\n";
            return 1;
        }

        std::error_code pathError;
        const bool isDirectory = std::filesystem::is_directory(input, pathError);
        std::ifstream file;
        if (!isDirectory) {
            file.open(input, std::ios::binary);
        }
        if (!file.is_open()) {
            std::cerr << "Nie mozna otworzyc pliku: " << input.u8string() << '\n';
            return 1;
        }

        std::string text;
        char buffer[8192];
        while (file) {
            file.read(buffer, sizeof(buffer));
            const auto bytesRead = file.gcount();
            if (std::any_of(buffer, buffer + bytesRead, [](unsigned char byte) { return byte > 0x7f; })) {
                std::cerr << "Plik zawiera znaki spoza ASCII: " << input.u8string() << '\n';
                return 1;
            }
            text.append(buffer, static_cast<std::size_t>(bytesRead));
        }

        if (file.bad() || !file.eof()) {
            std::cerr << "Blad odczytu pliku: " << input.u8string() << '\n';
            return 1;
        }

        const BenchmarkResult result = benchmark(text);
        printResults(result);
        return 0;
    }
};

/// \brief Przekazuje argumenty wiersza poleceń do Solution::init.
///
/// \param argc Liczba argumentów łącznie z nazwą programu.
/// \param argv Tablica argumentów wiersza poleceń.
/// \return Kod zakończenia zwrócony przez Solution::init.
#ifdef _WIN32
int wmain(int argc, wchar_t *argv[])
#else
int main(int argc, char *argv[])
#endif
{
    const std::filesystem::path program = argc > 0 ? std::filesystem::path(argv[0]) : std::filesystem::path{};
    const std::filesystem::path input = argc == 2 ? std::filesystem::path(argv[1]) : std::filesystem::path{};
    return Solution::init(argc, program, input);
}
