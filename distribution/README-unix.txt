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
  Requires macOS 13.3 or later. Choose the arm64 ZIP for Apple silicon or
  the x86_64 ZIP for Intel.
  Move PoP2Mac.app and PoP2 Launcher.app together into Applications,
  or use a dedicated game folder for portable mode (see below).
  Keep both apps in the same folder when updating. They are ad-hoc signed
  and have no Apple notarization. If macOS blocks an app you trust, see
  https://support.apple.com/en-us/102445 for Apple's first-open guidance.
  By default, imported files and diagnostics are kept in
  ~/Library/Application Support/PoP2Mac.

First launch
  Select your Macintosh Prince of Persia 2 disk image (such as pop2.hfs)
  or PRINCECD.ISO from the Prince of Persia CD Collection. You can open
  either image directly without mounting it. A DOS-only copy won't work
  on its own. Game files and Roland ROMs are not included.

  You can safely cancel the import. If it gets interrupted, reopen the
  game so it can restore your previous files.

After setup
  Open PoP2Mac to go straight into the game. Open PoP2 Launcher to start
  at the menu and return to it when you quit the game. Both use the same
  imported files, saves and settings. On Steam Deck you can also add
  --launcher to the launch options for PoP2Mac.

Display filters
  In Display settings > External shader, try CRT Aperture or CRT Royale.
  Choose file... opens a compatible local .slangp preset. Keep its related
  files together. Press Enter to apply the preview or Esc to cancel.
  Both included presets work offline with a compatible OpenGL driver.

  On Linux, keep the shaders folder beside PoP2Mac. On macOS, both
  presets are inside PoP2Mac.app. Keep your own files outside the app.

Soundtracks
  Open F1 > Options > Sound settings > Soundtrack. Macintosh is the default.
  The CD Collection automatically adds Sound Blaster and PC Speaker.

  To add DOS music later, select a soundtrack marked "Choose DOS game...".
  Use "Choose folder..." for your DOS game folder or "Choose file..." for
  a ZIP of the game, PRINCECD.ISO or a file in that folder, like PRINCE.EXE.

  Roland MT-32 also needs the control and PCM ROMs. The game checks the
  usual DOSBox folders. You can also put both files in a folder called
  mt32-roms before importing the CD.

  On Linux and Steam Deck, create mt32-roms next to the PoP2Mac executable.
  On macOS, use ~/Library/Application Support/PoP2Mac/mt32-roms or
  put mt32-roms next to the two apps in portable mode.
  If you use RecompLauncher on macOS, create mt32-roms in the game's
  RecompLauncher data folder.

  If you add the ROMs later, select Roland MT-32 when it shows "Find ROMs...".
  Choose the folder if prompted. You don't need to import the CD again.

Saves and screenshots
  Saves and game settings are in ~/Saved Games/PoP2 Macintosh Native.
  Screenshots go to rendered/screenshots by default. You can change the
  folder with F2. The rendered folder is next to the executable on Linux
  and in the game's data folder on macOS.

Portable mode
  Keep the game in its own writable folder. Before starting it, create
  a folder called portable beside PoP2Mac on Linux and Steam Deck, or
  beside both .app files on macOS. Leave the app bundles intact.
  Saves, settings, Hall of Fame, replays and new screenshots go in portable.
  The imported game files and diagnostics go in assets and rendered beside
  it. Move the entire game folder together. On Mac, the first portable
  launch may ask for your disk image again.
  To bring your existing saves, close the game and copy everything in
  ~/Saved Games/PoP2 Macintosh Native into portable.
  F1 > Options shows "Portable mode" beside Misc while it is active.

RecompLauncher
  The game can also be installed from RecompLauncher (recomplauncher.com) on
  Windows, Linux, Steam Deck and macOS: pick your disk image there and the
  launcher imports it before the first Play. recomplauncher.json describes
  the game to the launcher; keep it beside the program. Under the launcher
  the macOS app keeps its imported files in the launcher's game folder
  (recompdata) instead of Application Support.

All levels are playable from start to finish. This is a development build.
For current limitations and more detailed setup instructions, see
https://github.com/Pessegos/prince-of-persia-2-macintosh-native

Diagnostics: rendered/setup.log (import) and rendered/game.log (launch, when
started without a terminal), in
the game folder (Linux) or ~/Library/Application Support/PoP2Mac (macOS).
BUILD-INFO.json identifies this build.

This port's license is in LICENSE. Third-party library notices are in licenses
and in _internal (macOS: inside the app under Contents/Resources and
Contents/Frameworks). The MIDI renderer is resource_dasm's smssynth, built
from upstream source (licenses/smssynth). The original game is separate.
