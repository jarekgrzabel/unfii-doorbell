# UniFi Doorbell

[Dodaj do HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) · [Skonfiguruj w Home Assistant](https://my.home-assistant.io/redirect/config_flow_start/?domain=unifi_doorbell) · [English](README.md)

Karta do rozmowy z gościem przy **G4 Doorbell Pro PoE**. W jednym widoku widzisz obraz z kamery, sprawdzasz, kto odebrał, rozmawiasz z gościem i opcjonalnie otwierasz bramę. Możesz używać karty w Fully Kiosk Browser bez przełączania aplikacji.

**Aktualizacja do 0.2.1** — Pobierz aktualizację w HACS, uruchom ponownie Home Assistant Core i odśwież widok na każdym telefonie i tablecie. Zachowaj obecną konfigurację integracji i karty.

## Kto odebrał?

Otwórz tę samą kartę na każdym urządzeniu. Home Assistant przesyła status rozmowy na żywo przez uwierzytelnione połączenie WebSocket do użytkowników z dostępem do dzwonka. W sekcji **Ostatnie połączenia w HA** znajdziesz dziesięć ostatnich zakończonych lub nieodebranych połączeń. HA przechowuje historię w pamięci do przeładowania integracji lub restartu HA.

- **Konto HA** — Na telefonach, tabletach i w przeglądarkach integracja pokazuje imię zalogowanego użytkownika HA. Przed rozmową możesz sprawdzić je obok typu urządzenia, o ile HA udostępnia imię. Każdy domownik powinien mieć osobne konto. Urządzenia korzystające z tego samego konta pokażą to samo imię.
- **Wspólny tablet** — Jeśli chcesz widzieć podpis **Tablet**, utwórz w HA osobnego użytkownika o tej nazwie, nadaj mu dostęp do podglądu kamery i sterowania głośnikiem, a następnie zaloguj się na to konto na tablecie. Integracja nie tworzy kont. Jeśli używasz na tablecie osobistego konta, przy każdym odebraniu na tym urządzeniu pojawi się Twoje imię.
- **Odebrano** — HA uznaje rozmowę za odebraną po wysłaniu pierwszych pakietów dźwięku do dzwonka. Podgląd, odsłuch i test mikrofonu pozostawiają innym możliwość odebrania. Tylko jedna osoba może mówić naraz.
- **Nieodebrane w HA** — Włącz encję zdarzenia naciśnięcia dzwonka w UniFi Protect dla tego samego urządzenia. Integracja automatycznie wykryje dzwonienie. Po 45 sekundach bez odpowiedzi przez kartę oznaczy połączenie jako nieodebrane w HA. Odbieranie w aplikacji Protect pozostaje niewidoczne dla integracji.

## Przygotowanie

- Potrzebujesz HA Core od 2026.12, działającej integracji [UniFi Protect](https://www.home-assistant.io/integrations/unifiprotect/) z dostępem do publicznego API Protect oraz włączonych encji głównej kamery i głośnika tego samego dzwonka. Konto Protect musi móc rozpocząć rozmowę.
- W HA sprawdź, czy przez WebRTC docierają obraz i dźwięk. Możesz korzystać z wbudowanej integracji go2rtc.
- Otwórz HA przez HTTPS. Przeglądarka musi obsługiwać mikrofon i kodowanie Opus przez WebCodecs. Na tablecie sprawdź uprawnienia mikrofonu w Androidzie i w Fully. Użytkownik HA musi mieć dostęp do podglądu kamery i sterowania głośnikiem.
- Integracja obsługuje jeden dzwonek. Dwukierunkową rozmowę potwierdzono w prototypie na Galaxy Tab A8 z Fully Kiosk i HA 2026.12.2.

## Instalacja

1. W HACS otwórz menu **⋮ → Niestandardowe repozytoria**. Wklej `https://github.com/jarekgrzabel/unfii-doorbell` i wybierz kategorię **Integracja**. Zachowaj dokładną pisownię adresu.
2. Wyszukaj **UniFi Doorbell**, pobierz integrację i uruchom ponownie HA Core.
3. Otwórz **Ustawienia → Urządzenia i usługi → Dodaj integrację → UniFi Doorbell**. Wybierz kamerę główną i głośnik jednego dzwonka. Do zmiany urządzenia służy później ponowna konfiguracja integracji.
4. Odśwież przeglądarkę lub Fully. Karta ładuje się automatycznie. W edycji dashboardu wybierz kartę ręczną, najlepiej w widoku typu **Panel**, i wklej poniższy kod.

```yaml
type: custom:unifi-doorbell
```

Przy instalacji ręcznej skopiuj katalog `custom_components/unifi_doorbell` do folderu `custom_components/` w konfiguracji HA i kontynuuj od restartu w kroku 2.

## Opcje karty

Wszystkie opcje są niezależne. Podstaw własne identyfikatory encji i adres widoku. Usuń niepotrzebne wiersze.

```yaml
type: custom:unifi-doorbell
gate: cover.example_gate
ring: event.example_doorbell
back_path: /lovelace/overview
```

- `gate` udostępnia przycisk dla zamkniętej bramy typu `cover`, która obsługuje otwieranie. Dopiero **Otwórz teraz** wysyła fizyczne polecenie w imieniu użytkownika HA. Potwierdzenie wygasa po 10 sekundach.
- `ring` pozwala dodatkowo wyświetlić informację o naciśnięciu dzwonka przez maksymalnie 30 sekund. Wspólny status rozmowy ma pierwszeństwo. Wybierz encję zdarzenia przeznaczoną wyłącznie do dzwonienia.
- `back_path` dodaje przycisk **Wróć**. Kończy rozmowę i wraca do wskazanego widoku HA.
- `source` pozwala ręcznie ustawić typ urządzenia na `tablet`, `phone` lub `browser`. Karta użyje typu urządzenia jako podpisu odbierającego tylko wtedy, gdy imię z konta HA jest niedostępne. We wspólnym widoku pomiń tę opcję.

Odebranie rozmowy nie otwiera bramy. Integracja nie wysyła powiadomień na telefony i zachowuje dotychczasowe automatyzacje. Do wybudzania tabletu i otwierania widoku po naciśnięciu dzwonka potrzebujesz osobnej automatyzacji.

## Pierwsza rozmowa

1. Sprawdź liczbę klatek i napis **audio**. Włącz **Odsłuch**.
2. Wybierz **Test mikrofonu** i mów przez pięć sekund. Ten test pozostaje na urządzeniu.
3. Poproś kogoś o naciśnięcie dzwonka. Na jednym telefonie wybierz **Rozmawiaj** i zamień kilka słów z gościem. Na drugim telefonie i tablecie sprawdź, czy widać imię osoby, która odebrała. Licznik potwierdza wysłanie ramek przez HA. Słyszalność potwierdzi rozmówca.
4. Żeby sprawdzić sterowanie bez poruszania bramą, wybierz **Otwórz bramę → Anuluj**. Dotknij **Zakończ** i sprawdź historię na innym urządzeniu. Powtórz próbę, odbierając na tablecie. Sprawdź, czy oba telefony pokazują imię z konta zalogowanego na tablecie.

## Prywatność i rozwiązywanie problemów

Głos dociera z przeglądarki do HA przez uwierzytelnione połączenie. HA używa istniejącego klienta Protect. Odcinek od HA do dzwonka wykorzystuje nieszyfrowany Opus/RTP w zaufanej sieci lokalnej na prywatny adres IPv4 i port UDP 7004. Nie wystawiaj portu do internetu. Integracja nie nagrywa dźwięku i nie zmienia ustawień nagrywania Protect.

Mikrofon uruchamiasz przyciskiem. Zakończenie rozmowy, ukrycie karty lub rozłączenie zatrzymuje nadawanie. Limit rozmowy wynosi dwie minuty. HA zamyka sesję po czterech sekundach bez ramek.

- **Brak WebRTC** — poczekaj na pełny start HA i wybierz **Ponów połączenie**. Jeżeli pozostał tylko HLS, w testach pomogło przeładowanie wpisu go2rtc. Może to na chwilę przerwać inne podglądy kamer. Wbudowana kamera może nadal zgłaszać `two_way_audio: false`, bo głos do dzwonka wysyła osobna integracja.
- **Nieaktywne Rozmawiaj** — sprawdź HTTPS, obsługę Opus, uprawnienia do mikrofonu, dostęp do encji i odbiór dźwięku z kamery.
- **Brak karty** — sprawdź konfigurację integracji i przeładuj całą stronę. Nie dodawaj drugiego zasobu JavaScript.
