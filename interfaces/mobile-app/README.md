# Mobile app

Flutter companion app (Android). Connects to the keychain over BLE (Nordic UART service, device name `MysteryChain`), and keeps the link with the app closed.

- **Pairing** through Android's companion device dialog, then two taps on the keychain (once). After that the phone connects by itself whenever the keychain is in range, app open or not. One phone at a time: a new one replaces the old, which is told so and stops trying ([how](../watch/README.md#pairing)).
- **App icon:** the chosen character. It changes when you leave the app; some launchers move or drop the shortcut on the home screen when it does.
- Sets the keychain's clock on every connect.
- **Find keychain:** the keychain buzzes and blinks until its button is pressed, Stop is tapped, or 60 s pass.
- **Quick reactions:** ♥ (hearts on the keychain), On my way, Where are you?, Good night, Miss you. The list is `reactions` in `lib/main.dart`.
- Sends text: it scrolls in the pet's speech bubble and the motor buzzes twice.
- **Calls and music, app open or not:** while a call rings, the caller's name shows on the keychain and it buzzes until the call is answered or ends; when the playing track changes (Spotify, YouTube Music, any player with a media notification), title and artist show in the bubble. Needs Notification access.
- **Weather:** on every connect and every hour while connected, the next 4 hours from [open-meteo](https://open-meteo.com) (free, no key) go to the keychain as one kind, the worst hour winning (storm, snow, rain, wind, cloudy, clear; rules and wind thresholds in `Weather.kt`). The pet acts it out and the clock shows its icon; the app shows its icon and place under the header. Where: the phone's coarse location when it's on (saved whenever the app is open, as Android gives the background link no location of its own), else a place chosen by name (tap the weather row; open-meteo geocoding), else the last saved location.
- Activity list: what was sent, what happened on the keychain (button, shakes, game results), connection changes.
- **Pet** (keychain running a pet scene): the character's name and head in the header, today's steps and mood (the 0–100 stats stay on the keychain); **Feed** next to Find; game results in the activity list. Tap the head to pick the character (Cat, Pavi, Nausicaa, Gandalf, Sauron; tick on the current one, pencil renames it: each keeps its own name). The gear opens the settings: character, screen, vibration and night (kept on the keychain), connection, high scores, and at the bottom **Developer options** with the shake threshold and the keychain's raw lines (`button N`, `shake N (x.xx g)`). Other scenes don't report stats, so these stay hidden.

- **Setup rows** under the header until each step is done: Nearby devices permission, Bluetooth on, pairing, Notification access, location (for the weather, unless a place is chosen), and on Xiaomi a link to Autostart and Battery saver.

Dark theme only for now. Design: [docs/mockups/app_screens.png](../../docs/mockups/app_screens.png), pet: [docs/mockups/app_pet_screens.png](../../docs/mockups/app_pet_screens.png).

Tested on a Xiaomi Redmi Note 12. iOS is not set up.

## How it works

```mermaid
flowchart LR
  UI["Flutter UI<br/>lib/pet_page.dart"] <--> K["Keychain<br/>lib/keychain.dart"]
  K <-- "mysterychain/link (methods)<br/>mysterychain/events" --> MA["MainActivity.kt"]
  MA <--> S["KeychainService.kt<br/>foreground service, the one GATT link"]
  B["Bridge.kt<br/>notification listener: calls, media session"] --> S
  P["Presence.kt<br/>board in range"] --> S
  W["Weather.kt<br/>open-meteo, next 4 h"] --> S
  S <-- "Nordic UART" --> Board((keychain))
```

- `KeychainService` holds the only Bluetooth connection to the board (the board takes one). It runs as a foreground service with a "Keychain connected" notification, reconnects in the background, introduces the phone (`#hello`), sends `#time` once it's welcome and keeps the last `stats`/`settings` for when the app opens.
- `Bridge` (a notification listener, needs Notification access) reads ringing calls and the playing track and hands them to the service, which replays them on connect.
- Pairing goes through `CompanionDeviceManager`: no scanning in the app, the right address type for the board, and Android lets a paired companion app start the service from the background and wakes it when the board is in range (`Presence`).
- `Weather` turns open-meteo's next 4 hours into the one kind the board takes (`#weather`). The service sends it on connect and hourly; the app saves the phone's location whenever it opens.
- The service starts from the app, from the listener and from presence; Android restarts it if it's killed.
- Flutter only draws and sends (`lib/keychain.dart` is the state; `lib/protocol.dart` parses the board's lines). No Bluetooth plugin.

## Build and install

```bash
flutter pub get
flutter analyze && flutter test
(cd android && ./gradlew :app:testDebugUnitTest)   # Weather.kt rules
flutter build apk --release       # build/app/outputs/flutter-apk/app-release.apk
adb install -r build/app/outputs/flutter-apk/app-release.apk
```

Version: `version:` in `pubspec.yaml` (name+code); raise the code for every APK you hand out.

Release builds are signed with the key named in `android/key.properties` (not in git):

```properties
storeFile=/home/<you>/.android/mysterychain-release.jks
storePassword=...
keyAlias=mysterychain
keyPassword=...
```

Keep the keystore and its password backed up: an update signed with another key doesn't install over the app (uninstall first, which drops pairing and Notification access). Without `key.properties` the release build falls back to the debug key.

### On GitHub

[`apk.yml`](../../.github/workflows/apk.yml) builds the same release APK when the app changes on `main`, or by hand (*Actions → APK → Run workflow*). Download it from the run's *Artifacts* (`mysterychain-apk`, a zip). It signs with your key once these two secrets are set, from this folder:

```bash
grep -v '^storeFile=' android/key.properties | gh secret set KEY_PROPERTIES -R elymsyr/mysterychain
base64 -w0 ~/.android/mysterychain-release.jks | gh secret set KEYSTORE_BASE64 -R elymsyr/mysterychain
```

Without them the APK gets a throwaway debug key, different in every run, and doesn't install over the app.

## First start

1. Allow **Nearby devices** (and notifications, for the link's notification; location, approximate is enough, for the weather).
2. **Pair**: a keychain that already has a phone must be in pairing mode (turn it off, then hold its button for 3 s). Pick it in the system dialog; it shows the phone's name, tap its button twice. If Android asks to pair, allow it.
3. **Allow** Notification access for calls and music.
4. **Xiaomi/MIUI**: in the app info page that opens, turn on **Autostart** and set **Battery saver** to **No restrictions**; also lock the app in recents. Otherwise MIUI stops the link when the app is swiped away. If calls and music stop after an update, opening the app once makes Android bind the listener again.

## Protocol

Plain UTF-8 text over Nordic UART, one message per write (MTU 247). The phone writes to RX `6E400002-…` and listens to TX `6E400003-…` (notify). Plain text goes to the bubble; messages starting with `#` are commands (`#hello`, `#time`, `#find`, `#heart`, `#call`, `#music`, and for the cat `#feed`, `#stats`, `#set`). A notification may carry several lines; the app splits them. Full list: [watch protocol](../watch/README.md#protocol).
