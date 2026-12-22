# UniFi Doorbell

[Dodaj do HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) · [Skonfiguruj w Home Assistant](https://my.home-assistant.io/redirect/config_flow_start/?domain=unifi_doorbell) · [English](README.md)

Karta do rozmowy z gościem przy **G4 Doorbell Pro PoE**. W jednym widoku masz obraz na żywo, odsłuch, mikrofon i opcjonalne otwieranie bramy. Możesz używać jej w Fully Kiosk Browser bez przełączania aplikacji.

## Przygotowanie

- Potrzebujesz HA Core od 2026.12, działającej integracji [UniFi Protect](https://www.home-assistant.io/integrations/unifiprotect/) z dostępem do publicznego API Protect oraz włączonych encji głównej kamery i głośnika tego samego dzwonka. Konto Protect musi móc rozpocząć rozmowę.
- W HA sprawdź, czy przez WebRTC docierają obraz i dźwięk. Możesz korzystać z wbudowanej integracji go2rtc.
- Otwórz HA przez HTTPS. Przeglądarka musi obsługiwać mikrofon i kodowanie Opus przez WebCodecs. Na tablecie sprawdź uprawnienia mikrofonu w Androidzie i w Fully. Użytkownik HA musi mieć dostęp do podglądu kamery i sterowania głośnikiem.
- Pierwsza wersja obsługuje jeden dzwonek i jedną rozmowę naraz. Dwukierunkową rozmowę potwierdzono w prototypie na Galaxy Tab A8 z Fully Kiosk i HA 2026.12.2. Wersja HACS ma nowy sposób konfiguracji i ładowania karty.

## Instalacja

1. W HACS otwórz menu **⋮ → Niestandardowe repozytoria**. Wklej `https://github.com/jarekgrzabel/unfii-doorbell` i wybierz kategorię **Integracja**. Zachowaj dokładną pisownię adresu.
2. Wyszukaj **UniFi Doorbell**, pobierz integrację i uruchom ponownie HA Core.
3. Otwórz **Ustawienia → Urządzenia i usługi → Dodaj integrację → UniFi Doorbell**. Wybierz kamerę główną i głośnik jednego dzwonka. Do zmiany urządzenia służy później ponowna konfiguracja integracji.
4. Odśwież przeglądarkę lub Fully. Karta ładuje się automatycznie. W edycji dashboardu wybierz kartę ręczną, najlepiej w widoku typu **Panel**, i wklej poniższy kod.

```yaml
type: custom:unifi-doorbell
```

Przy instalacji ręcznej skopiuj katalog `custom_components/unifi_doorbell` do folderu `custom_components/` w konfiguracji HA i kontynuuj od restartu w kroku 2.

## Brama, dzwonek i powrót

Wszystkie trzy opcje są niezależne. Podstaw własne identyfikatory encji i adres widoku. Usuń niepotrzebne wiersze.

```yaml
type: custom:unifi-doorbell
gate: cover.example_gate
ring: event.example_doorbell
back_path: /lovelace/overview
```

- `gate` udostępnia przycisk dla zamkniętej bramy typu `cover`, która obsługuje otwieranie. Dopiero **Otwórz teraz** wysyła fizyczne polecenie w imieniu użytkownika HA. Potwierdzenie wygasa po 10 sekundach.
- `ring` wyświetla przez 30 sekund informację o naciśnięciu dzwonka. Wybierz encję zdarzenia przeznaczoną wyłącznie do dzwonienia.
- `back_path` dodaje przycisk **Wróć**. Kończy rozmowę i wraca do wskazanego widoku HA.

Ta wersja zachowuje dotychczasowe powiadomienia i ustawienia tabletu. Automatyczne wybudzenie i otwieranie widoku po dzwonku wymaga osobnej automatyzacji. Karta nie pokazuje jeszcze, kto odebrał na innym urządzeniu lub w Protect.

## Pierwsza rozmowa

1. Sprawdź liczbę klatek i napis **audio**. Włącz **Odsłuch**.
2. Wybierz **Test mikrofonu** i mów przez pięć sekund. Ten test pozostaje na tablecie.
3. Wybierz **Rozmawiaj** i zamień kilka słów z osobą przy dzwonku. Licznik potwierdza wysłanie ramek przez HA. Słyszalność potwierdzi rozmówca.
4. Żeby sprawdzić sterowanie bez poruszania bramą, wybierz **Otwórz bramę → Anuluj**. Po rozmowie dotknij **Zakończ**.

## Prywatność i rozwiązywanie problemów

Głos dociera z przeglądarki do HA przez uwierzytelnione połączenie. HA używa istniejącego klienta Protect. Odcinek od HA do dzwonka wykorzystuje nieszyfrowany Opus/RTP w zaufanej sieci lokalnej na prywatny adres IPv4 i port UDP 7004. Nie wystawiaj portu do internetu. Integracja nie nagrywa dźwięku i nie zmienia ustawień nagrywania Protect.

Mikrofon uruchamiasz przyciskiem. Zakończenie rozmowy, ukrycie karty lub rozłączenie zatrzymuje nadawanie. Limit rozmowy wynosi dwie minuty. HA zamyka sesję po czterech sekundach bez ramek.

- **Brak WebRTC** — poczekaj na pełny start HA i wybierz **Ponów połączenie**. Jeżeli pozostał tylko HLS, w testach pomogło przeładowanie wpisu go2rtc. Może to na chwilę przerwać inne podglądy kamer. Wbudowana kamera może nadal zgłaszać `two_way_audio: false`, bo głos do dzwonka wysyła osobna integracja.
- **Nieaktywne Rozmawiaj** — sprawdź HTTPS, obsługę Opus, uprawnienia do mikrofonu, dostęp do encji i odbiór dźwięku z kamery.
- **Brak karty** — sprawdź konfigurację integracji i przeładuj całą stronę. Nie dodawaj drugiego zasobu JavaScript.
