# Wiedza: day-trader-skill + platformy i brokerzy

## Co jest w paczce day-trader-skill (11 skilli, MIT)
Strategia: **opening-range breakout (ORB)** na akcjach USA, tylko long, dane z darmowego Yahoo.
- Zakres otwarcia = pierwsze 15 minut (9:30–9:45 czasu nowojorskiego, 15:30–15:45 w Polsce).
- Wejście = pierwsza 5-minutowa świeca, która **zamknie się** nad szczytem zakresu (sam knot się nie liczy), między 9:45 a 15:30 ET.
- Stop = środek zakresu (domyślnie) albo jego dołek. Cel = 2R (README pokazuje 1R). Zamknięcie pozycji najpóźniej o 15:55 ET.
- Wielkość pozycji wynika z maksymalnej straty na transakcję (np. 50 USD / ryzyko na akcję).
- Bezpieczniki: limit dziennej straty, liczba transakcji dziennie, minimalny stosunek zysku do ryzyka. Każde zlecenie wymaga Twojego „tak”. Domyślnie handel papierowy.
- „Time Machine” to symulacja Monte Carlo z ostatnich 60 dni, a nie prognoza. Sam autor przyznaje, że jego przykład z TSLA wyszedł „blisko rzutu monetą”.
- Własne testy paczki: 314 z 315 przechodzi. Jeden pada tylko dlatego, że jego data wypadła poza 60-dniowe okno Yahoo.

## Platformy do analizy wykresów
- **TradingView**: standard rynkowy, Bar Replay do ćwiczeń. Darmowy plan ma 2 wskaźniki na wykres i 3 alerty.
- **Investing.com**: więcej darmowych wskaźników naraz, dobry kalendarz makro (ważny przy ORB: dane makro o 14:30 i 16:00 czasu polskiego ruszają otwarciem).
- **Finviz**: darmowy skaner akcji USA i mapa cieplna sektorów. Dobry do porannej listy kandydatów (to samo robi trader-scanner).

## Brokerzy
| Broker | Zalety | Dla kogo |
|---|---|---|
| XTB | 0% prowizji na akcje/ETF do 100 tys. EUR obrotu miesięcznie, xStation 5, IKE/IKZE, PIT-8C | początkujący/średni, rezydenci PL |
| Interactive Brokers | prawie wszystkie giełdy świata, najtańsze przewalutowanie, API do automatyzacji | większy kapitał, wiele walut, poza PL |
| DEGIRO | prosty, tani na ETF-y z listy podstawowej | pasywne inwestowanie w Europie |
| Trading 212 | brak prowizji, dobra aplikacja, oprocentowanie gotówki | mniejsze kwoty |

## Co to zmienia dla tego bota
1. **Przewalutowanie zabija day trading.** 0,5% za wymianę PLN→USD i drugie 0,5% z powrotem to ok. 1% na jednej transakcji. Typowe ryzyko ORB to 1–2% ceny, więc koszt zjada 0,5–1R na każdym trade'cie, a strategia o zerowej przewadze robi się wyraźnie stratna. Day trading ma sens tylko na **koncie w USD** (subkonto USD w XTB, albo IBKR).
2. **Tylko prawdziwe akcje, nie CFD.** Na CFD z dźwignią traci większość klientów detalicznych. Paczka domyślnie blokuje dźwignię, short i opcje.
3. **Podatki (PL):** 19% od zysku. XTB wystawia PIT-8C, a przy IBKR i DEGIRO rozliczasz się sam.
4. **Automatyczne zlecenia** paczka obsługuje przez Alpaca (USA). Z Polski realnie wchodzi w grę IBKR (ma API). XTB wyłączyło publiczne API, więc u nich bot może tylko **wysyłać sygnał, a zlecenie składasz ręcznie**. Dlatego bot wysyła sygnały na Telegram lub WhatsApp.
5. Godziny sygnałów w Polsce: 15:45–21:30 (sesja USA 15:30–22:00, w czasie przesunięcia zegarów różnica bywa godzinę inna).
