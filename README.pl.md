# UniFi Doorbell

[Dodaj do HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) · [Skonfiguruj w Home Assistant](https://my.home-assistant.io/redirect/config_flow_start/?domain=unifi_doorbell) · [English](README.md)

Karta do rozmowy z gościem przy **G4 Doorbell Pro PoE**. W jednym widoku widzisz obraz z kamery, sprawdzasz, kto rozmawia, rozmawiasz z gościem i opcjonalnie otwierasz bramę. Możesz używać karty w Fully Kiosk Browser bez przełączania aplikacji.

**Aktualizacja do 0.2.3** — Pobierz aktualizację w HACS. Przy przejściu z wersji 0.2.x odśwież całą stronę HA na każdym urządzeniu. Jeśli aplikacja nadal pokazuje historię, skorzystaj z instrukcji poniżej. Najbliższy restart Core wczyta nowy kod Pythona. Do tego czasu moduł 0.2.0 lub 0.2.1 może nadal przechowywać w pamięci dziesięć ostatnich połączeń. Przy aktualizacji z 0.1.x restart jest potrzebny do uruchomienia wspólnego statusu.

**Późniejsze zmiany samej karty** — Gdy Core działa już z modułem 0.2.3, po pobraniu zgodnej aktualizacji interfejsu możesz przeładować samą integrację UniFi Doorbell w **Ustawienia → Urządzenia i usługi**, a następnie odświeżyć strony HA. Integracja przy przeładowaniu sprawdza zawartość pliku karty. Zrób to poza rozmową, ponieważ przeładowanie ją zakończy. Zmiany kodu Pythona wymagają restartu Core.

## Stan rozmowy na żywo

Otwórz tę samą kartę na każdym urządzeniu. HA udostępnia bieżący stan rozmowy użytkownikom z dostępem do dzwonka. Integracja nie przechowuje historii połączeń. Rozmowy odebrane w aplikacji Protect są dla niej niewidoczne.

- **Brak aktywnej rozmowy** — Karta nie pokazuje imienia. Po zakończeniu rozmowy wszystkie karty natychmiast wracają do tego stanu. Tak samo wygląda karta otwarta później.
- **Dzwonienie** — Włącz encję zdarzenia naciśnięcia dzwonka w UniFi Protect dla tego samego urządzenia. Karta pokazuje informację o dzwonieniu przez maksymalnie 45 sekund. Jeśli nikt nie odbierze, komunikat znika.
- **Łączenie** — Tylko jedna osoba może rozpocząć rozmowę w danym momencie. Podczas nawiązywania połączenia jej imię pozostaje ukryte.
- **Teraz rozmawia** — Gdy HA wyśle do dzwonka pierwsze pakiety dźwięku, na karcie pojawi się imię z konta HA użytego do odebrania rozmowy. Działa to tak samo na telefonie, tablecie i w przeglądarce. Podgląd, odsłuch i test mikrofonu nie oznaczają odebrania.

Każdy domownik powinien mieć osobne konto HA. Dla wspólnego tabletu możesz utworzyć użytkownika o nazwie **Tablet**, nadać mu dostęp do podglądu kamery i sterowania głośnikiem, a następnie zalogować się na to konto na tablecie. Jeśli używasz tam osobistego konta, podczas każdej rozmowy z tabletu pojawi się Twoje imię.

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
type: custom:unifi-doorbell-live
```

Dotychczasowy typ `custom:unifi-doorbell` nadal działa. Jeśli aplikacja zapamiętała starszą wersję karty, dodaj w zasobach dashboardu moduł JavaScript `/unifi_doorbell/unifi-doorbell-live.js?v=0.2.3` i zmień typ karty na `custom:unifi-doorbell-live`. Odśwież stronę HA na każdym urządzeniu. Gdy zacznie działać nowy moduł serwerowy, kartę załaduje automatycznie i dodatkowy zasób będzie można usunąć.

Przy instalacji ręcznej skopiuj katalog `custom_components/unifi_doorbell` do folderu `custom_components/` w konfiguracji HA i kontynuuj od restartu w kroku 2.

## Opcje karty

Wszystkie opcje są niezależne. Podstaw własne identyfikatory encji i adres widoku. Usuń niepotrzebne wiersze.

```yaml
type: custom:unifi-doorbell-live
gate: cover.example_gate
back_path: /lovelace/overview
```

- `gate` udostępnia przycisk dla zamkniętej bramy typu `cover`, która obsługuje otwieranie. Dopiero **Otwórz teraz** wysyła fizyczne polecenie w imieniu użytkownika HA. Potwierdzenie wygasa po 10 sekundach.
- `ring` działa tylko ze starszą wersją integracji bez statusu na żywo (0.1.x). W wersji 0.2.3 możesz pominąć wpis `ring: event.example_doorbell`.
- `back_path` dodaje przycisk **Wróć**. Kończy rozmowę i wraca do wskazanego widoku HA.
- `source` pozwala ręcznie ustawić typ urządzenia na `tablet`, `phone` lub `browser`. Karta użyje typu urządzenia jako podpisu odbierającego tylko wtedy, gdy imię z konta HA jest niedostępne. We wspólnym widoku pomiń tę opcję.

Odebranie rozmowy nie otwiera bramy. Integracja nie wysyła powiadomień na telefony i zachowuje dotychczasowe automatyzacje. Do wybudzania tabletu i otwierania widoku po naciśnięciu dzwonka potrzebujesz osobnej automatyzacji.

## Pierwsza rozmowa

1. Sprawdź liczbę klatek i napis **audio**. Włącz **Odsłuch**.
2. Wybierz **Test mikrofonu** i mów przez pięć sekund. Ten test pozostaje na urządzeniu.
3. Poproś kogoś o naciśnięcie dzwonka. Na jednym telefonie wybierz **Rozmawiaj** i zamień kilka słów z gościem. Na drugim telefonie i tablecie sprawdź, czy widać imię osoby, która odebrała. Licznik potwierdza wysłanie ramek przez HA. Słyszalność potwierdzi rozmówca.
4. Żeby sprawdzić sterowanie bez poruszania bramą, wybierz **Otwórz bramę → Anuluj**. Dotknij **Zakończ**. Sprawdź, czy na wszystkich urządzeniach widać **Brak aktywnej rozmowy** bez imienia, również po odświeżeniu widoku. Powtórz próbę na tablecie i podczas rozmowy sprawdź imię na obu telefonach.

## Prywatność i rozwiązywanie problemów

Głos dociera z przeglądarki do HA przez uwierzytelnione połączenie. HA używa istniejącego klienta Protect. Odcinek od HA do dzwonka wykorzystuje nieszyfrowany Opus/RTP w zaufanej sieci lokalnej na prywatny adres IPv4 i port UDP 7004. Nie wystawiaj portu do internetu. Integracja nie nagrywa dźwięku i nie zmienia ustawień nagrywania Protect.

Mikrofon uruchamiasz przyciskiem. Zakończenie rozmowy, ukrycie karty lub rozłączenie zatrzymuje nadawanie. Limit rozmowy wynosi dwie minuty. HA zamyka sesję po czterech sekundach bez ramek.

- **Brak WebRTC** — poczekaj na pełny start HA i wybierz **Ponów połączenie**. Jeżeli pozostał tylko HLS, w testach pomogło przeładowanie wpisu go2rtc. Może to na chwilę przerwać inne podglądy kamer. Wbudowana kamera może nadal zgłaszać `two_way_audio: false`, bo głos do dzwonka wysyła osobna integracja.
- **Nieaktywne Rozmawiaj** — sprawdź HTTPS, obsługę Opus, uprawnienia do mikrofonu, dostęp do encji i odbiór dźwięku z kamery.
- **Brak karty** — sprawdź konfigurację integracji i przeładuj całą stronę. Nie dodawaj drugiego zasobu JavaScript.
