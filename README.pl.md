# UniFi Doorbell

[Dodaj do HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) · [Skonfiguruj w Home Assistant](https://my.home-assistant.io/redirect/config_flow_start/?domain=unifi_doorbell) · [Instrukcja dla agenta](docs/AGENT_SETUP.md) · [English](README.md)

Zobacz, kto dzwoni, porozmawiaj z gościem i otwórz bramę z jednego panelu Home Assistanta. Gdy ktoś odbierze, na pozostałych ekranach zobaczysz, kto rozmawia. Integracja społecznościowa UniFi Doorbell obsługuje **jeden dzwonek UniFi Protect G4 Doorbell Pro PoE** i jedną rozmowę naraz.

![Połączenie przychodzące na tablecie z przyciskami Rozmawiaj, Odsłuch i opcjonalnym sterowaniem bramą](docs/images/tablet-pl.png)

*Karta 0.5.0 uruchomiona lokalnie z symulacją dzwonienia i fikcyjną bramą. Widok z kamery zastępuje wygenerowana ilustracja. [Zrzut po angielsku](docs/images/tablet-en.png).*

Zacznij od [podstawowej karty](#pierwsza-instalacja). Opcjonalnie włącz [powiadomienia i Live Activities na iPhonie](#powiadomienia-na-telefonach), [wybudzanie tabletu z Fully Kiosk i powrót do poprzedniego widoku](#tablet-z-fully-kiosk) lub [sterowanie bramą](#opcje-karty). Te funkcje działają bez importowania automatyzacji. Urządzenia i uprawnienia wybierasz we własnym HA.

**HACS instaluje integrację i kartę w języku polskim i angielskim.** Home Assistant (HA) automatycznie rejestruje kartę. Ty wybierasz, gdzie ją umieścić. Pakiet nie instaluje serwera transmisji, kontenera Docker ani dodatkowych pakietów Pythona.

W [pliku manifest.json](custom_components/unifi_doorbell/manifest.json) HA znajdzie listę wymaganych integracji, w tym UniFi Protect i WebRTC. Połączenie HA z konsolą Protect konfigurujesz samodzielnie. UniFi Doorbell używa tego połączenia. Nie potrzebujesz drugiego klucza API ani aplikacji Protect na telefonie.

**Język.** Karta korzysta z języka interfejsu HA na danym urządzeniu. Dla języka polskiego wyświetla polskie teksty, a dla pozostałych angielskie. Nazwa bramy pochodzi z encji HA. W ustawieniach **UniFi Doorbell → Konfiguruj** wybierz osobno **Język powiadomień**. Jest wspólny dla wszystkich wybranych telefonów i Live Activities.

## Konfiguracja z pomocą agenta AI

Przekaż agentowi [instrukcję konfiguracji](docs/AGENT_SETUP.md) i poniższą prośbę. Hasła i klucze wpisuj bezpośrednio w HA.

> Pomóż mi skonfigurować UniFi Doorbell zgodnie z instrukcją dla mojej wersji. Odpowiadaj po polsku. Zacznij od sprawdzenia zgodności w trybie tylko do odczytu. Pokaż, które urządzenia i ustawienia chcesz zmienić, jak to cofnąć i co wymaga mojej zgody. Podczas sprawdzania nie uruchamiaj bramy, mikrofonu ani powiadomień.

## Przed instalacją

| Wymaganie | Co sprawdzić |
| --- | --- |
| Home Assistant | Core **2026.12.0 lub nowszy**. Możesz skorzystać z HACS / Marketplace lub zainstalować integrację ręcznie. |
| [UniFi Protect](https://www.home-assistant.io/integrations/unifiprotect/) | Najpierw skonfiguruj oficjalną integrację HA z kluczem API Protect. Konto musi mieć uprawnienia do rozpoczęcia rozmowy. Włącz encje kamery głównej (`camera`) i głośnika (`media_player`) **tego samego dzwonka**. Kamera potrzebuje aktywnego strumienia RTSPS z dźwiękiem. |
| [WebRTC](https://www.home-assistant.io/integrations/web_rtc/) | HA musi dostarczać do karty **obraz i dźwięk na żywo**. Home Assistant OS i oficjalny Home Assistant Container z `default_config:` zwykle uruchamiają [go2rtc](https://www.home-assistant.io/integrations/go2rtc/) automatycznie. Przy innej konfiguracji sprawdź, czy HA udostępnia WebRTC dla tej kamery. Osobny dodatek WebRTC zwykle jest zbędny. |
| Sieć | HA przesyła Twój głos przez **UDP 7004** na prywatny adres IPv4 podany przez Protect. Używa nieszyfrowanego Opus/RTP, więc korzystaj z zaufanej sieci lokalnej. Jeśli masz osobne sieci VLAN, sprawdź trasę z HA do tego adresu. Nie przekierowuj portu z internetu. |
| Każdy telefon, tablet lub przeglądarka | Otwórz HA przez **HTTPS**. Przeglądarka musi obsługiwać kodowanie Opus przez WebCodecs. Zezwól na dostęp do mikrofonu. W Fully Kiosk sprawdź zgodę w Androidzie i w samej przeglądarce. Użytkownik HA musi mieć dostęp do podglądu kamery i sterowania głośnikiem. |

## Pierwsza instalacja

1. [Otwórz repozytorium w HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) lub wybierz **HACS → ⋮ → Niestandardowe repozytoria**. Dodaj `https://github.com/jarekgrzabel/unfii-doorbell` w kategorii **Integracja**. Zachowaj dokładną pisownię adresu.
2. Pobierz **UniFi Doorbell** i uruchom ponownie Home Assistant Core. Przy instalacji ręcznej skopiuj katalog `custom_components/unifi_doorbell` do folderu `custom_components/` w katalogu konfiguracji HA i uruchom ponownie Core.
3. Otwórz **Ustawienia → Urządzenia i usługi → Dodaj integrację → UniFi Doorbell**. Wybierz kamerę główną i głośnik jednego dzwonka. Konfigurator sprawdza integrację Protect, model, wybrane encje i API rozmowy. Później możesz zmienić wybór w ustawieniach integracji.
4. Jeśli HA zgłosi **brak WebRTC**, sprawdź strumień kamery i poczekaj na pełny start HA. Zatwierdź formularz z niezaznaczonym polem, żeby ponowić sprawdzanie. Zaznacz pole, jeśli chcesz na razie zapisać konfigurację z samym podglądem. Do rozmowy potrzebujesz WebRTC z dźwiękiem.
5. Odśwież stronę HA na każdym urządzeniu. W edycji dashboardu dodaj kartę ręczną, najlepiej w widoku typu **Panel**, i wklej poniższy kod. Przy nowej instalacji nie dodawaj osobnego zasobu JavaScript.

```yaml
type: custom:unifi-doorbell-live
```

## Diagnostyka i pierwsza rozmowa

Na każdym urządzeniu rozwiń sekcję **Diagnostyka**. Karta sprawdza połączenie WebRTC i możliwości przeglądarki na tym urządzeniu. Otwarcie panelu lub diagnostyki pozostawia mikrofon wyłączony.

1. Sprawdź, czy widzisz **WebRTC**, liczbę klatek i napis **audio**. Włącz **Odsłuch**, żeby usłyszeć gościa. Sam podgląd zapasowy lub strumień HLS nie wystarcza do uruchomienia rozmowy.
2. Dotknij **Test mikrofonu** i mów przez pięć sekund. Test pozostaje na urządzeniu.
3. Wybierz **Rozmawiaj** i zapytaj osobę przy dzwonku, czy Cię słyszy. Wiersz **API rozmowy** informuje, czy klient Protect obsługuje rozmowy. **Głos do dzwonka** pokazuje, czy HA wysłał pakiety. Słyszalność potwierdzi rozmówca.
4. Dotknij **Zakończ**. Otwarte karty powinny pokazać komunikat **Brak aktywnej rozmowy** bez imienia. Tablet, który automatycznie wyświetlił domofon, wróci do poprzedniego panelu.

| Objaw | Co zrobić |
| --- | --- |
| Brak kamery lub głośnika na liście | Sprawdź, czy oficjalna integracja Protect działa, model jest obsługiwany, a obie encje są włączone i dostępne. |
| Brak WebRTC lub dźwięku | Sprawdź strumień i ustawienia dźwięku w Protect. Poczekaj na pełny start HA i wybierz **Ponów połączenie**. Jeśli HA udostępnia tylko HLS, sprawdź konfigurację WebRTC. Przeładowanie go2rtc może przerwać inne podglądy kamer. |
| Przycisk **Rozmawiaj** jest nieaktywny lub gość Cię nie słyszy | Sprawdź HTTPS, dostęp do mikrofonu, obsługę Opus, uprawnienia użytkownika HA do encji, uprawnienia w Protect i trasę UDP. Kamera może zgłaszać `two_way_audio: false`, bo UniFi Doorbell przesyła Twój głos osobno. |
| Brak karty | Sprawdź, czy integracja UniFi Doorbell jest skonfigurowana, i odśwież całą stronę HA. Po aktualizacji sprawdź też instrukcję dotyczącą zasobów poniżej. |

## Stan rozmowy na żywo

W HA włącz encję **zdarzenia naciśnięcia dzwonka** z integracji UniFi Protect dla tego samego urządzenia. Komunikat o dzwonieniu będzie widoczny przez maksymalnie 45 sekund. Podczas łączenia imię pozostaje ukryte. Po wysłaniu przez HA pierwszych pakietów dźwięku obok **Teraz rozmawia** pojawi się imię z zalogowanego konta HA. Podgląd, odsłuch i test mikrofonu pozostawiają innym możliwość odebrania.

Korzystajcie z osobnych kont HA. Na wspólnym panelu możesz zalogować się jako osobny użytkownik **Tablet** z dostępem do podglądu kamery i sterowania głośnikiem. Rozmowy odebrane bezpośrednio w aplikacji Protect są dla integracji niewidoczne.

## Powiadomienia na telefonach

Powiadomienia są **domyślnie wyłączone**. Włącz encję dzwonienia w UniFi Protect i zezwól aplikacji Home Assistant na powiadomienia na każdym telefonie. Aby uniknąć duplikatów, wyłącz w dotychczasowych automatyzacjach akcje wysyłające te same alerty.

1. Otwórz **Ustawienia → Urządzenia i usługi → UniFi Doorbell → Konfiguruj**.
2. Wybierz jeden lub więcej zaufanych telefonów (`mobile_app_*`) z dostępem do karty. Wpisz lokalną ścieżkę widoku, np. `/lovelace/doorbell`. Pomiń adres serwera i parametry zapytania.
3. Wybierz język polski lub angielski. Zdjęcie z kamery jest domyślnie wyłączone. Aplikacja pobiera je po uwierzytelnieniu w HA. Integracja nie tworzy publicznej kopii zdjęcia. Zdjęcie może pojawić się na ekranie blokady.
4. Jeśli chcesz mieć osobną aktywność na ekranie blokady, w sekcji **Live Activities (iPhone)** zaznacz ponownie wybrane iPhone’y z kroku 2. Ta opcja jest domyślnie wyłączona.
5. Zapisz ustawienia. Zmiany działają bez przeładowania integracji. Aby wyłączyć powiadomienia, odznacz wszystkie telefony i zapisz.

Na telefonach bez Live Activities pozostają standardowe przyciski. **Podgląd** otwiera kartę bez dźwięku. **Odbierz** otwiera kartę i po załadowaniu strumienia wyróżnia przycisk **Rozmawiaj**. Dotknij go, żeby włączyć mikrofon. Wszystkie wybrane telefony dostają informację o odebraniu, zakończeniu lub nieodebraniu połączenia.

### iPhone i Apple Watch

Potrzebujesz iOS 17.2 lub nowszego. Zaktualizuj aplikację Home Assistant i w ustawieniach iPhone’a włącz dla niej [wydarzenia na żywo](https://companion.home-assistant.io/docs/notifications/live-activities/). Aplikacja wymaga stabilnego połączenia z HA. Żeby korzystać z tej funkcji poza domem, skonfiguruj dostęp zdalny.

Po włączeniu Live Activities naciśnięcie dzwonka wywołuje zwykłe powiadomienie **bez przycisków**, z opcjonalnym zdjęciem, oraz osobną aktywność na iPhonie. Apple Watch może [wyświetlać powiadomienia z telefonu](https://support.apple.com/pl-pl/108369). Przeczytanie powiadomienia na zegarku zamyka je też na iPhonie. Aktywność ma osobny identyfikator i pozostaje dostępna niezależnie od powiadomienia. Integracja nie obsługuje rozmów głosowych na Apple Watch. Do rozmowy użyj karty na telefonie lub tablecie.

1. **Naciśnij dzwonek.** Na ekranie blokady zobaczysz informację o dzwonieniu bez odliczania. Stuknij aktywność na iPhonie, aby przejść do panelu. Dotknij **Rozmawiaj**, żeby odebrać.
2. **Odbierz na dowolnym telefonie lub tablecie.** Gdy HA wyśle pierwsze pakiety dźwięku, aktywność pokaże czas trwania rozmowy i imię z konta HA osoby odbierającej, jeśli jest dostępne.
3. **Zakończ rozmowę** lub pozostaw dzwonek bez odpowiedzi przez 45 sekund. HA wyśle polecenie usunięcia aktywności i [zaktualizuje zwykłe powiadomienie](https://companion.home-assistant.io/docs/notifications/notifications-basic/#replacing). Zobaczysz w nim informację o zakończeniu rozmowy lub nieodebranym połączeniu.

Dostarczenie, aktualizacja i usunięcie powiadomień mogą się opóźnić lub nie powieść. Bieżący stan rozmowy sprawdzisz na karcie.

## Tablet z Fully Kiosk

Możesz podłączyć **jeden tablet z Androidem**, nawet jeśli nie korzystasz z powiadomień na telefonach. Włącz encję dzwonienia w UniFi Protect. Wyłącz inne automatyzacje, które otwierają domofon na tym tablecie.

1. W Fully Kiosk Browser włącz **Remote Admin** (wymaga Fully Plus). Dodaj w HA oficjalną integrację [Fully Kiosk Browser](https://www.home-assistant.io/integrations/fully_kiosk/). Zaloguj się do HA w Fully. Sprawdź, czy konto tabletu ma dostęp do panelu domofonu, podglądu kamery i sterowania głośnikiem.
2. Otwórz **Ustawienia → Urządzenia i usługi → UniFi Doorbell → Konfiguruj**. Wybierz **Tablet z Fully Kiosk** (`tablet_id`). W polu **Adres Home Assistanta na tablecie** (`tablet_origin`) podaj ten sam zaufany adres HTTPS, którego używasz w Fully, np. `https://ha.example.org:8123`. W razie potrzeby uwzględnij port. Pomiń dane logowania, ścieżkę i parametry.
3. W polu **Ścieżka do widoku domofonu** (`dashboard_path`) wpisz ścieżkę do karty, np. `/lovelace/doorbell`. Telefony i tablet korzystają z tej samej ścieżki. Zapisz ustawienia. Aby wyłączyć automatyczne przełączanie, usuń zaznaczenie tabletu.

### Próba z dzwonkiem

1. Otwórz w Fully inny panel HA i poczekaj, aż ekran zgaśnie. Naciśnij dzwonek. Tablet powinien się wybudzić, w razie potrzeby wyłączyć wygaszacz i wyświetlić Fully na pierwszym planie. Karta domofonu wypełni okno przeglądarki. Mikrofon pozostanie wyłączony, a brama w dotychczasowym położeniu.
2. Odbierz na tablecie lub telefonie i zakończ rozmowę. Tablet powinien wrócić do panelu widocznego przed dzwonieniem. Możesz też wybrać **Wróć** albo odczekać 45 sekund bez odbierania.
3. Podczas kolejnej próby przejdź ręcznie do innego widoku. Automatyczny powrót działa tylko wtedy, gdy tablet nadal pokazuje widok oznaczony przez integrację. Jeśli poprzednia ścieżka była nieobsługiwana, tablet wróci do strony głównej HA pod skonfigurowanym adresem. Fully zachowuje ustawienia detekcji ruchu i wygaszania ekranu. Integracja nie wymusza wyłączenia ekranu.

Administrator HA może uruchomić 25-sekundowy podgląd poleceniem WebSocket `unifi_doorbell/tablet_test`. Próba wybudza tablet bez wysyłania powiadomień na telefony i bez włączania mikrofonu. Naciśnięcie dzwonka ma pierwszeństwo przed testem.

## Opcje karty

Podstaw własne identyfikatory encji i adres widoku. Pomiń niepotrzebne opcje.

```yaml
type: custom:unifi-doorbell-live
gate: cover.example_gate
back_path: /lovelace/overview
```

- `gate` pokazuje **Otwórz bramę**, gdy brama jest zamknięta, a **Zamknij bramę**, gdy jest otwarta, o ile encja obsługuje dany kierunek. **Otwórz teraz** lub **Zamknij teraz** wysyła jedno rzeczywiste polecenie `cover.open_cover` lub `cover.close_cover` w imieniu zalogowanego użytkownika. Potwierdzaj tylko wtedy, gdy widzisz, że przejazd jest wolny. Wybierz **Anuluj**, żeby sprawdzić przycisk bez poruszania bramą.
- Jeśli HA podaje pozycję, karta wymaga 0% dla bramy zamkniętej lub 100% dla otwartej. Niektóre sterowniki zgłaszają stan „otwarta” również w trakcie ruchu. Karta blokuje sterowanie przy pozycji pośredniej, podczas ruchu oraz przy sprzecznych lub nieznanych wskazaniach. Zmiana kierunku lub utrata możliwości sterowania anuluje potwierdzenie. Potwierdzenie wygasa też po dziesięciu sekundach. Karta nie ponawia poleceń automatycznie.
- `back_path` wskazuje widok HA dla przycisku **Wróć** na ręcznie otwartej karcie. W widoku otwartym automatycznie tablet wraca do poprzedniego panelu.
- `source` pozwala wskazać typ urządzenia `tablet`, `phone` lub `browser`, gdy HA nie podaje imienia. We wspólnym widoku pomiń tę opcję.
- `ring` jest przydatne wyłącznie w wersjach 0.1.x. Nowsze wersje automatycznie rozpoznają włączoną encję dzwonienia.

## Aktualizacja do 0.5.1

- **Z wersji 0.5.0** — Pobierz 0.5.1 w HACS. Po zakończeniu rozmowy przeładuj samą integrację UniFi Doorbell i odśwież stronę HA na każdym urządzeniu. Nowy przycisk działa bez restartu Core. HACS może nadal sugerować restart, a działający moduł Pythona zgłaszać 0.5.0 do następnego uruchomienia Core.
- **Z wersji starszych niż 0.5.0** — Pobierz wersję 0.5.1 w HACS, raz uruchom ponownie Core i odśwież stronę HA na każdym urządzeniu, także w Fully. Integracja zachowa ustawienia telefonów. Aby włączyć obsługę tabletu, wybierz **Konfiguruj** i wykonaj opisane wyżej kroki.
- **Jeżeli aplikacja nadal wyświetla starą kartę** — Użyj typu `custom:unifi-doorbell-live`. Tylko w razie potrzeby ustaw adres modułu JavaScript w zasobach dashboardu na `/unifi_doorbell/unifi-doorbell-live.js?v=0.5.1`. Jeśli zasób dodano już ręcznie, zmień jego adres bez tworzenia duplikatu. Odśwież każdą aplikację. Kiedy nowy moduł serwerowy zacznie ładować kartę automatycznie, usuń dodatkowy ręczny wpis.
- **Zmiany samej karty zgodne z działającym modułem** — Od wersji 0.2.2 możesz przeładować samą integrację UniFi Doorbell w **Ustawienia → Urządzenia i usługi** i odświeżyć stronę HA. Poczekaj na zakończenie rozmowy. Zmiany w kodzie Pythona zaczną działać po restarcie Core.

## Prywatność i pomoc

Przeglądarka przesyła głos przez uwierzytelnione połączenie z HA. UniFi Doorbell 0.5.1 nie nagrywa dźwięku, nie przechowuje historii połączeń i nie zmienia ustawień nagrywania Protect. Urządzenie może zachować powiadomienia. Działający wciąż moduł 0.2.0 lub 0.2.1 może zachować w pamięci dziesięć ostatnich połączeń do restartu lub przeładowania integracji.

Rozłączenie, ukrycie karty lub utrata połączenia kończy nadawanie. Rozmowa trwa do dwóch minut. HA zamyka sesję po czterech sekundach bez ramek dźwięku.

W zgłoszeniu podaj wersje HA, Protect, przeglądarki i HACS oraz komunikat błędu po usunięciu prywatnych danych. Nie publikuj kopii zapasowych, eksportów konfiguracji, surowych dzienników, linków z tokenami ani obrazu z kamery. Jeśli chcesz wskazać element karty, możesz skorzystać ze zrzutu demonstracyjnego po [polsku](docs/images/tablet-pl.png) lub [angielsku](docs/images/tablet-en.png).
