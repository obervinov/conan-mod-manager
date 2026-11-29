# Change Log
All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](http://keepachangelog.com/) and this project adheres to [Semantic Versioning](http://semver.org/).


## v0.10.1 - 2026-11-29
#### 🐛 Bug Fixes
* Taskbar showed a blank page instead of the app icon. The app now sets its own taskbar identity (AppUserModelID) before opening the window, so the taskbar takes the window's icon instead of a stale Explorer cache entry, and the window icon comes from the multi-size `.ico` on Windows.
* **📌 Shortcut** failed with `FileNotFoundException` when the Desktop folder has a non-Latin name (e.g. `OneDrive\Рабочий стол`): WScript.Shell converts the path to the ANSI code page. Shortcuts are now written through the Shell's own Unicode COM interfaces (IShellLinkW), without PowerShell, and carry the app's AppUserModelID so they group with the window on the taskbar. Each folder is tried on its own, and a failure names the folder and the real reason. CI creates a real shortcut, including one in a Cyrillic folder, on the Windows runner.
#### 🔧 Changes
* No more shortcut question on the first start: the **📌 Shortcut** button does it when you want.

## v0.10.0 - 2026-11-29
#### 🚀 Features
* **App icon**: a bronze double-bitted axe on a dark stone badge, on the exe, the window, the taskbar and every dialog. Drawn by `tools/make_icon.py`.
* **📌 Shortcut** button: creates shortcuts on the Desktop and in the Start menu, since the single exe has no installer. Offered once on the first start of the exe.
* **New themes**: dark stone and bronze (default) and light parchment, with a bronze accent on ▶ Play, checkboxes and focus, readable status colors, and Segoe UI instead of Tk's default font.
#### 🐛 Bug Fixes
* The window no longer opens too short to show the side buttons. It used a fixed 1200×620 while the side panel needs about 790 px; now it opens at the size its content needs, capped by the screen's work area. On small or scaled screens (1080p at 150%) the log shrinks and the side panel tightens first, and the window opens maximized if that is still not enough. The log now sits below the mod list, so a short window shrinks the list instead of hiding buttons.
#### 📦 Dependencies
* Dropped `sv-ttk`: the themes are now the app's own ttk styles, so the app has no runtime dependencies and also renders correctly on Tk 9.

## v0.9.1 - 2026-11-27
#### 🐛 Bug Fixes
* Dependency reading no longer gets the IP banned by Steam's CDN. v0.9.0 read Workshop pages in 8 parallel requests on every start and update check, and with a long mod list Steam answered HTTP 403 to every page for a while. Now pages are read one every 1.5 s, the first 403/429 stops the run instead of extending the ban, and the log says what happened instead of listing ids.
#### 🚀 Features
* **Check dependencies** checkbox in the side panel, **off by default**: no Workshop requests are made until it is enabled, and enabling it without a key warns that Steam may still rate-limit page reads.
* **🔑** next to it: an optional free Steam Web API key (steamcommunity.com/dev/apikey). With a key, dependencies come from `IPublishedFileService/GetDetails`, one request per 100 mods, and Workshop pages are not touched. The key is kept only in the app's settings file.

## v0.9.0 - 2026-11-27
#### 🚀 Features
* **Mod dependencies.** The Workshop Required items of every mod are read from its Workshop page (the Steam Web API does not return them without a key), followed through the whole chain, and cached in `conan-mod-manager.json`:
  - installing or updating a mod offers to install the requirements it is missing, the whole chain, requirements first so they load above
  - the **Status** column flags an enabled mod whose requirement is not installed, disabled, or loads below it
  - disabling or removing a mod that other enabled mods need asks first and names them; enabling a mod offers to enable its disabled requirements
  - **Conflicts & load order…** lists the dependency problems, and the suggested order always puts a requirement above the mod that needs it, over the conflict heuristics
  - right-click → **Install missing requirements**; **Check for updates** also re-reads the requirements
  - if a Workshop page cannot be read, the log says which mod, and nothing is blocked

## v0.8.0 - 2026-11-27
#### 🚀 Features
* **▶ Play** button starts the game from the app, and **⚙** next to it picks how: through Steam (`steam://rungameid/440900`), `ConanSandbox.exe` directly with extra arguments, or your own `.bat` / `.cmd` / `.exe` / shortcut with arguments, e.g. a batch file with debug flags. A `.bat` opens in its own console window and receives the arguments as `%*`. The choice is remembered.
* **Added** and **Updated** columns: when each mod first appeared in this install and when its current files arrived (install, update, or a Steam re-download). Click either heading to sort newest first and find what changed before the game started crashing; the load order stays in the **#** column, and clicking **#** (or moving a mod) goes back to it. The first-seen time is kept in `conan-mod-manager.json`, so an update does not reset it.
#### 📦 Dependencies
* `sv-ttk` 2.6.0 → 2.6.1.
* `obervinov/_templates` workflows v4.3.0 → v4.4.0.

## v0.7.2 - 2026-11-15
#### 🐛 Bug Fixes
* Game edition detection no longer flags every Enhanced mod as "this game version won't load it" after a game update. The edition was read from the first `.pak` in `ConanSandbox/Content/Paks` by name, which is a DLC pak (`DLC_*` sorts before `pakchunk*`) in an older pak format. Now IoStore containers (`*.utoc`) mean Enhanced; without them the newest pak format present decides.

## v0.7.1 - 2026-10-14
#### 📚 Documentation
* CI/CD moved to `obervinov/_templates`: `pr.yaml` (pull request from `CHANGELOG.md`, version and date checks), `release.yaml` (tag and release on merge, no manual `git tag` any more) and the new `python-windows-exe.yaml` (exe + `SHA256SUMS` attached to the release). Unit tests on `windows-latest` stay a local job. `ConanModManager.spec` now holds the build settings; the checksum ships as `SHA256SUMS` instead of `ConanModManager.exe.sha256`.
* Repository housekeeping: `CODEOWNERS`, pull request and issue templates (bug report asks for the app log and game edition), Dependabot for pip and GitHub Actions, labels `python`, `github_actions`, `dependencies`, `compatibility`.

## v0.7.0 - 2026-10-14
#### 🚀 Features
* **Auto-reset mod cache** (on by default, remembered): whenever the set of loaded mods changes (install, update, remove, enable/disable), the whole game mod cache in `ConanSandbox/Saved` is wiped, so no stale unpacked mod can survive regardless of how the game names its cache entries. Reordering does not trigger it. If the game is running, the reset is skipped with a note in the log. The next game start takes longer while the game unpacks the mods again.

## v0.6.0 - 2026-10-14
#### 🚀 Features
* Cleans the game's own mod cache in `ConanSandbox/Saved`, which the game rebuilds from the `.pak` files:
  - removing a mod also deletes its unpacked copy in `Saved/ExtractedMods` (matched by pak name: `Name`, `Name.*`, `Name-*`)
  - updating a mod deletes the unpacked copy of the old version, so the game unpacks the new one
  - **Clear game mod cache…** wipes `ExtractedMods`, `ModsCached`, `ModControllerCache.json` and `Modrestartdata.json` after a confirmation; `SaveGames` and `Config` are never touched
* Remove, install/update and cache clearing refuse to run while Conan Exiles (client or server) is running.
#### 🐛 Bug Fixes
* Neutral wording about Steam client support in docs and code comments.

## v0.5.0 - 2026-10-14
#### 🚀 Features
* English and Russian interface. The default follows the Windows UI language; the **Русский / English** button switches it on the fly (the window is rebuilt, the log is kept) and the choice is remembered.
* Releases now ship `ConanModManager.exe.sha256`, and the SHA256 is printed in the release notes.
#### 🔧 Internal
* Mod statuses and conflict kinds are codes in the logic layer; all user-facing text lives in `conan_mm/i18n.py`. A test checks that every key used in the code exists in both languages with matching placeholders.
#### 📝 Docs
* README: English button names, "works with or without the Steam client", a "not affiliated with Funcom or Valve" note, and how to verify the exe checksum.

## v0.4.0 - 2026-10-13
#### 🚀 Features
* Dark theme by default (Windows 11 "Sun Valley" look via `sv-ttk`), switchable to light with the ☀/☾ button; the choice is remembered.
* Native Windows title bar follows the theme (DWM immersive dark mode).
* Falls back to a hand-made dark/light palette on stock ttk when `sv-ttk` is missing or unsupported (Tk 9).

## v0.3.0 - 2026-10-13
#### 🚀 Features
* **Конфликты и порядок…**: reads the file index of every `.pak` (footer + index only, no data) and lists, among enabled mods:
  - two mods overriding the same base-game asset (the one lower in the load order wins)
  - a patch writing into another mod's `Mods/<Name>/` folder, flagged red when it sits above that mod
  - different copies of the same `ModsShared/<Lib>` library (SHA1 differs)
  - the same mod installed twice
* Suggested load order (stable topological sort): patches under the mod they patch, narrow tweaks under broad overhauls, everything else keeps its place. Preview side by side, applied with one click.
* Engine check: `Движок` column (UE4 = Legacy, UE5 = Enhanced) compared with the game's own content paks. A Legacy mod in Enhanced (or the reverse) is flagged, since the game silently skips it.
* `Конфл.` column with the conflict count per mod.
#### 🐛 Bug Fixes
* `modlist.txt` now lists mods from `ConanSandbox/Mods` as `*Name.pak` (the documented relative form), so moving the game folder does not break the list.
#### 📝 Notes
* Supports Conan's v4 pak index (with Funcom's 4 extra bytes per entry) and the UE5 v10–v12 directory index. Enhanced mods are containers of IoStore packages, so their assets are not compared, only the engine.

## v0.2.0 - 2026-10-13
#### 🚀 Features
* Copy from the mod table: `Ctrl+C` copies titles of the selected mods; the right-click menu also copies Workshop ID, Workshop link or `.pak` path.
* **Бэкап в zip…**: dumps every mod file (`Mods/…` and `Workshop/<id>/…`), `modlist.txt` and a self-describing `backup.json` (order, on/off, ids, titles) into one archive.

## v0.1.0 - 2026-10-13
#### 🚀 Features
* Windows GUI (Tkinter) for Conan Exiles mods: install, update, remove, enable/disable and reorder without starting the game.
* Workshop downloads through a bundled-on-demand anonymous `steamcmd`, works with or without the Steam client.
* Update check through Steam Web API `GetPublishedFileDetails`, with file-size validation of installed `.pak` files.
* Load order and on/off state written to `ConanSandbox/Mods/modlist.txt`, one-time backup of the original as `modlist.txt.bak`.
* Ownership manifest `conan-mod-manager.json`: removal deletes exactly the files a mod installed, and stale files after an update.
* Steam-subscribed mods and hand-dropped `.pak` files shown alongside; hand-dropped ones can be linked to a Workshop ID.
* GitHub Actions: tests on every push, single-file `ConanModManager.exe` attached to releases on `v*` tags.
