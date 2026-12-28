Prince of Persia 2 Macintosh Native - Windows development build

Extract the ENTIRE ZIP to a folder where you can write files, then open
PoP2Mac.exe. Keep the entire _internal folder beside both executables.
You do not need to install Python or the dependencies separately.

First launch
  Select your Macintosh Prince of Persia 2 disk image (such as pop2.hfs)
  or PRINCECD.ISO from the Prince of Persia CD Collection. You can open
  either image directly without mounting it. A DOS-only copy won't work
  on its own. Game files and Roland ROMs are not included.

  Choose Stop to cancel the import. If it gets interrupted, reopen the
  game to restore your previous files. Once the files are ready, choose
  Play Game.

Starting the game
  PoP2Mac.exe starts the game directly after the first import.
  PoP2 Launcher.exe always opens the launcher. Use it to replace game
  files, change themes or open your saves and screenshots folders.
  If you start a game from the launcher, quitting returns you to it.
  Both programs use the same installation.

Display filters
  Press Alt+P and open External shader to try CRT Aperture or CRT Royale.
  Both are included. Keep the shaders folder beside PoP2Mac.exe.
  These effects need a compatible OpenGL driver. Original is the default.
  Alt+Shift+F cycles the four built-in filters and up to two applied presets.
  Add Ctrl to cycle backwards. See licenses/Slang for credits and source.

Soundtracks
  Open F1 > Options > Sound settings > Soundtrack. Macintosh is the default.
  The CD Collection automatically adds Sound Blaster and PC Speaker.

  To add DOS music later, select a soundtrack marked "Choose DOS game...".
  Use "Choose folder..." for your DOS game folder or "Choose file..." for
  a ZIP of the game, PRINCECD.ISO or a file in that folder, like PRINCE.EXE.

  Roland MT-32 also needs the control and PCM ROMs. The game checks the
  usual DOSBox folders. You can also create a folder called mt32-roms
  next to PoP2Mac.exe and put both files there before importing the CD.

  If you add the ROMs later, select Roland MT-32 when it shows "Find ROMs...".
  Choose the folder if prompted. You don't need to import the CD again.

Saves and updates
  To find your saves and game settings, paste this path into File Explorer.
  %USERPROFILE%\Saved Games\PoP2 Macintosh Native
  Screenshots go to rendered\screenshots in the game folder by default.
  You can change that folder with F2.

  To update, close the game and extract the new ZIP to a separate folder.
  Keep your old folder as a backup, including any screenshots and ROMs.
  If the new build asks for a disk image, select it again.

Portable mode
  To keep your saves and settings with the game instead, create a folder
  called portable next to PoP2Mac.exe. The game then keeps its saves,
  settings, Hall of Fame and screenshots there, so you can move the whole
  game folder to another drive or PC. To bring your existing saves, close
  the game and copy everything in the Saved Games folder above into
  portable. When you update, copy the portable folder into the new game
  folder too. Without a portable folder the game uses Saved Games again.
  F1 > Options shows "Portable mode" beside Misc while it is active.

All levels are playable from start to finish. This is a development build.
For current limitations and more detailed setup instructions, see
https://github.com/Pessegos/prince-of-persia-2-macintosh-native

Diagnostics: rendered/setup.log (import), rendered/game.log (launch),
rendered/error.log (window callbacks). BUILD-INFO.json identifies this build.
The import/cache helpers use the official Python Software Foundation-signed
interpreter inside _internal/python. Do not move or remove its files.
You can leave your antivirus and security settings unchanged.

This port's license is in LICENSE. Third-party library notices are in licenses,
_internal/*.dist-info, _internal/python and _internal/vendor/smssynth.
The original game is separate.
