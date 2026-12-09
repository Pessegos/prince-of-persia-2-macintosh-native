Prince of Persia 2 Macintosh Native - Linux / macOS development build

Linux and Steam Deck
  Extract the ENTIRE archive to a folder where you can write files (for
  example ~/Games), then run PoP2Mac inside the PoP2Mac folder. Keep the
  _internal folder beside it. No Python installation is needed.
  Steam Deck: in Desktop Mode, extract it with Dolphin, then in Steam choose
  Games > Add a Non-Steam Game to My Library > Browse and pick PoP2Mac.
  Return to Gaming Mode and start it from your library. Choose the
  "Gamepad with Joystick Trackpad" (or any Xbox-style) controller layout if
  Steam does not pick one. Put the disk image somewhere easy to find in
  Desktop Mode (for example ~/Downloads) for the first-launch import.

macOS
  Needs macOS 13.3 or newer; pick the arm64 (Apple silicon) or x86_64 (Intel) ZIP.
  Unzip and move PoP2Mac.app to Applications. This build is not signed or
  notarized by Apple, so macOS blocks the first launch. Either right-click
  (Control-click) PoP2Mac.app > Open > Open, or allow it in System Settings >
  Privacy & Security > Open Anyway. If macOS says the app is damaged, run in
  Terminal:  xattr -dr com.apple.quarantine /Applications/PoP2Mac.app
  Imported files and diagnostics are kept in
  ~/Library/Application Support/PoP2Mac, not inside the app. Saves and
  settings are in ~/Saved Games/PoP2 Macintosh Native on every system.

RecompLauncher
  The game can also be installed from RecompLauncher (recomplauncher.com) on
  Windows, Linux, Steam Deck and macOS: pick your disk image there and the
  launcher imports it before the first Play. recomplauncher.json describes
  the game to the launcher; keep it beside the program. Under the launcher
  the macOS app keeps its imported files in the launcher's game folder
  (recompdata) instead of Application Support.

On first launch, select your original Macintosh Prince of Persia 2 disk image.
Original game resources, music and disk images are not included.
Import may take a minute or longer. Later launches use the prepared files.

This is an unfinished development build; see the project's README for the
current playable scope and known limitations:
https://github.com/Pessegos/prince-of-persia-2-macintosh-native

Diagnostics: rendered/setup.log (import) and rendered/game.log (launch, when
started without a terminal), in
the game folder (Linux) or ~/Library/Application Support/PoP2Mac (macOS).
BUILD-INFO.json identifies this build.

This port's license is in LICENSE. Third-party library notices are in licenses
and in _internal (macOS: inside the app under Contents/Resources and
Contents/Frameworks). The MIDI renderer is resource_dasm's smssynth, built
from upstream source (licenses/smssynth). The original game is separate.
