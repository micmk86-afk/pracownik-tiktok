# Wyniki testów (stan na 20.12.2026)

## 1. Day trading: opening-range breakout (reguła z day-trader-skill)
Dane: 233 duże spółki z USA, świece 5-minutowe, 25.09–18.12.2026, 13 489 sesji. Skrypt: `backtest.py`.

| Wariant | Transakcji | Trafione | Średnio | Wniosek |
|---|---|---|---|---|
| domyślny (zakres 15 min, stop w środku zakresu, cel 2R), koszt 0,02% | 7 436 | 40,7% | −0,059R | strata pewna statystycznie |
| to samo bez kosztów | 7 436 | 41,6% | −0,013R | brak przewagi |
| koszty XTB z konta w PLN (0,5% w każdą stronę) | 7 437 | 18,1% | −0,70R | szybka utrata kapitału |
| najlepszy z 24 wariantów | 6 319 | 47,5% | −0,010R | nadal na minusie |

Wariant najlepszy na pierwszej połowie danych tracił na drugiej (−0,12R).

## 2. Strategie na dłuższy horyzont
Dane: 10 lat świec dziennych, 28 ETF-ów i 233 spółki. Koszt 0,1% za stronę. Okres testowy do końca 2021, sprawdzian od 2022. Skrypt: `strategies.py`.

| Strategia | Do 2021 | Od 2022 | Wniosek |
|---|---|---|---|
| SPY kup i trzymaj | 17,9%/rok, obsunięcie −34% | 10,5%/rok, −25% | punkt odniesienia |
| SPY tylko nad średnią 200-dniową | 13,3%/rok, −18% | 5,4%/rok, −24% | mniejsze obsunięcia do 2021, potem gorzej. Wygrała z „kup i trzymaj” w 5 z 24 ETF-ów |
| rotacja: 3 ETF-y z najlepszym momentum, co miesiąc | 11,4%/rok, −32% | 15,9%/rok, −32% | od 2022 lepsza od SPY, do 2021 dużo gorsza. Niestabilna |
| RSI(2) na ETF-ach (4 289 transakcji) | przewaga −0,1% | przewaga +0,2% (t=2,2) | słaby sygnał, tylko w jednej połowie |
| RSI(2) na spółkach (32 320 transakcji) | brak przewagi | −0,1% | brak przewagi |
| kupno po spadku 5% w 3 dni, na spółkach (8 454 transakcji) | przewaga +0,5% (t=2,2) | 0,0% | przewaga zniknęła |

„Przewaga” to zysk z transakcji minus zysk z losowego wejścia o tej samej długości w tę samą spółkę.

Uwaga: lista spółek to dzisiejsi giganci, więc wyniki na spółkach są zawyżone. To błąd przeżywalności. ETF-ów on nie dotyczy.

## Wniosek
Łącznie ponad 50 tysięcy testowych transakcji i 26 wariantów portfelowych. Żadna strategia nie pokonała w sposób powtarzalny zwykłego trzymania szerokiego ETF-u (SPY / S&P 500). Najbliżej była miesięczna rotacja ETF-ów, ale tylko od 2022.

Dlatego sygnały idą jako **PAPIER** (`paper.py`): ORB w ciągu dnia i rotacja ETF raz w miesiącu. Dziennik `paper/ledger.json` pozwoli po kilku miesiącach porównać wyniki na żywo z backtestem.
