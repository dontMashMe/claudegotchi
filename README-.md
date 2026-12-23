# Claudegotchi

For the **offline simulator**, double-click [index.html](index.html) in Finder or File Explorer. Keep the `preview` folder next to it. The page runs offline in a modern browser. It needs no server, packages, Claude account, or hardware.

![Short mock sequence with a calico typing, waving, celebrating and sleeping in the snow](preview/demo.gif)

The time in the interactive preview is your PC's local time. Everything else is simulated. The winter scene and scarf-wearing cat are a first draft. The enclosure is illustrative.

## Try Claude Desktop on your own PC

Use **[Start-Windows.cmd](Start-Windows.cmd)** for the local helper. It needs native Windows Python 3.10+ and a recent Claude Desktop with access to the [Code tab](https://code.claude.com/docs/en/desktop). The helper uses only the Python standard library. It does not sign in to Claude or use a separate API key. Real prompts use your normal Claude account.

1. Double-click `Start-Windows.cmd` from File Explorer. Run it on Windows itself for a native Windows Code session. Keep its console open. If the browser does not open, use the local URL printed there. The page shows Claude Code and SmallTV together.
2. For all local projects, click **Enable Claude integration** once. For a project-only trial, skip the button and use the Playground folder printed by the helper, normally `%USERPROFILE%\Claudegotchi-Test\Playground`.
3. Start a **new local** Code session in Claude Desktop. With integration enabled you can use any trusted project. Try “Write a 200-word story about a cat learning to code. Don't use tools.” Watch for **Working**, then **All done!** for three seconds, then **Napping**. A permission prompt can trigger **Needs input**. The helper never answers it.
4. Check the usage bars under **Claude Code** after Claude replies. **Sample GIF** previews a simulated 37% and 64% in the browser only. With real readings, the link becomes **Usage GIF**. See [TV setup](#control-the-tv-from-claudegotchi) to send usage to a SmallTV.
5. Stop the helper with Ctrl+C. The installed hooks continue recording events and usage locally until removed. Use **Disable Claude integration** before removing the helper to turn off user-wide collection.

### On a Mac

On an authorized Mac, double-click **[Start-Mac.command](Start-Mac.command)** in Finder, then follow steps 2 to 5 above. The launcher needs Python 3.10+ from [python.org](https://www.python.org/downloads/) or Homebrew. The version included with Apple’s developer tools may be older. The optional test folder is `~/Claudegotchi-Test/Playground`. Follow workplace policy before enabling plugins.

`Find-TV.command`, `Check-TV.command` and `Upload-TV.command` match the Windows `.cmd` files. If macOS blocks a downloaded launcher or says you lack access privileges, open Terminal in this folder and run `sh Start-Mac.command`. This also works on Linux and in WSL. Add `--no-browser` there if no browser opens, and use the printed URL.

A helper running in WSL sees only Claude Code sessions inside WSL. It uses the WSL home folder, separate from the Windows setup.

Local Code sessions in Desktop and the CLI are supported. Chat, Cowork, cloud and SSH sessions are outside this setup.

### Enable or remove the user plugin

**Enable Claude integration** installs one [user-level plugin](https://code.claude.com/docs/en/plugins/loading) under `~/.claude/skills/claudegotchi-usage/` (Windows `%USERPROFILE%\.claude\skills\claudegotchi-usage\`). The helper respects `CLAUDE_CONFIG_DIR` if set. It bundles [command hooks and the usage module](https://code.claude.com/docs/en/plugins/mods/reference) in the same plugin. It leaves `settings.json` and your repositories alone. Only click Enable if you want activity and plan usage collected across local projects. The helper does not start automatically at login.

**Disable Claude integration** removes the matching user plugin. Restart existing Code sessions to pick up either change. When updating Claudegotchi, click Disable before restarting the helper, then Enable again afterwards. A changed helper treats the older plugin as a conflict. Existing or edited plugins that differ are preserved. If the helper reports a conflict, review the plugin folder and the original helper location, Python, `--home` and `--interrupt` options. Managed settings can block or disable a plugin even when its files are installed.

Playground keeps its independent trial setup. To remove it too, close any test session and review the generated files before removing `Playground/.claude/skills/claudegotchi-usage/`, `Playground/.claude/settings.local.json` and the two files `last-event` and `claudegotchi-usage.json` next to Playground.

### What the helper sees

The launcher creates Playground with two project-local components. The optional user plugin uses the same events and output files.

- **Activity.** `Playground/.claude/settings.local.json` maps each [Claude Code hook](https://code.claude.com/docs/en/hooks) to a command. Claude runs Python with the absolute path to [signal_pet.py](desktop/signal_pet.py), the output file and the fixed event name as arguments. The script drains stdin without parsing it and atomically replaces `Claudegotchi-Test/last-event` with that name. Keep the repo in place.
- **Plan limits.** The helper adds [a small mod](desktop/usage-mod/hooks/register.js) in `Playground/.claude/skills/claudegotchi-usage/` on launch. Claude Code [loads project plugins](https://code.claude.com/docs/en/plugins/loading#plugins-shared-through-a-repository) in a trusted directory when policy permits. The mod observes [session.measure](https://github.com/anthropics/claude-code/blob/main/mods/types/claude-code.d.ts) and passes the event through unchanged. It writes only the five-hour and seven-day percentages and optional reset times to `Claudegotchi-Test/claudegotchi-usage.json`. It does not read tokens, call a usage endpoint, or derive plan limits from context size or cost.

The browser requests `/activity` twice per second from a server bound to 127.0.0.1 on a random port. The helper sends the latest pose, event name, stale flag and validated plan readings. Other processes on the computer can read these values if they know the port. No raw Claude payloads, prompts, responses or session IDs are saved or forwarded.

### Reading live usage

[Claude Code mods](https://code.claude.com/docs/en/plugins/mods/overview) run in local Desktop Code sessions. A reading comes from Claude Code when it measures a session, so no additional requests are sent to Anthropic. A dash means the window is unavailable. Zero is a real reading. Each window stays on the browser card until its own reset time, including after a quiet spell or a closed session. The card shows when Claude Code last reported it, since usage elsewhere only appears after the next local reply. A window without a reset time expires after ten minutes. An empty measurement leaves the last reading in place. Readings from before the helper started are hidden, as are all readings if the browser loses the helper. The Offline pose on the pet screen and TV shows no usage. The card shows fractional percentages and local reset times. The 240 × 240 browser preview rounds down to avoid reporting 100% early.

If the card keeps waiting after a reply, check `/plugin` for `claudegotchi-usage@skills-dir` and `/status` for the Code tab version and managed settings. **No active usage windows** means the last reading has no window that is still current. Activity continues independently. If a custom plugin already occupies that directory the helper leaves it alone. Use a fresh `--home` to test without replacing it.

Use **one local session** for now. Latest event wins and rapid changes may fall between half-second polls. [Hook meanings](https://code.claude.com/docs/en/hooks) guide the following display rules.

| Event | Pose |
| --- | --- |
| SessionStart | Idle |
| UserPromptSubmit, PostToolUse, PostToolUseFailure | Working |
| PermissionRequest | Waiting until the next event |
| Stop | Celebrate the end of the response, then idle. A tool finishing does not trigger this. |
| StopFailure, optional Interrupt | Idle with an error or interruption note in the browser |
| SessionEnd, helper unreachable, or ten minutes without a fresh event | Offline |

Silence is a heuristic. A long response or idle session can look offline. The next hook refreshes the display. Restarting the helper uses a new URL and waits for fresh events.

### Troubleshooting

- If the launcher closes, check `python --version` in Windows PowerShell. Run `python -I desktop/companion.py --check` from this repository to run all nine commands with synthetic input in a temporary directory. This does not open a port, contact Claude or require a subscription. If you have the Python launcher, `py -3` also works.
- No activity? Confirm the folder, the latest event under **Activity details** and the local Code environment. Start a new session. Check the [Code tab version](https://code.claude.com/docs/en/desktop#claude-code-version-in-the-code-tab) with `/status`. Use a current client supporting command-hook `args` and `onFailure`. Organization policy can disable hooks.
- [Interrupt](https://code.claude.com/docs/en/hooks#interrupt) requires Claude Code 2.1.335+. It is off by default. To test it on a supported build, run `python -I desktop/companion.py --interrupt --home ~/Claudegotchi-Interrupt` and use the new folder shown. Without that hook, a cancelled turn may still show Working until another event or the stale timeout.
- If Python or the repo moved, choose a fresh folder with `--home ~/Claudegotchi-New`. The helper refuses to replace conflicting settings. Use `--no-browser` to print the URL without opening it.

## Offline controls

- The preview uses the white case. Pause freezes the animation and clock for inspection.
- **Play demo** loops through boot, sleep, work, waiting for input, completion, and connection loss. Select any activity to take over. Boot and Done return to Idle after 2.5 and 3 seconds.
- **Usage** turns both mock readings on or off. Offline hides them even when the sliders hold values. Move either slider to 80% to see a sweat drop. Try 100% in Idle, then select Waiting to see how an input request takes priority.
- **1×** targets 240 CSS pixels at 100% browser zoom. **2×** enlarges the same pixels and fits smaller windows. Neither simulates physical panel size or colour. Pause freezes the clock and animation for inspection. Reduced-motion mode starts paused.
- Edit [pet.js](preview/pet.js) for poses and colours, [display.js](preview/display.js) for the scene, bitmap lettering and status rules, or [simulator.js](preview/simulator.js) for timing and mock controls. Refresh the page to see changes. The GIF above is a recorded sample.

## Remaining gift checks

1. Settle the character and layout. The renderer draws at 240 × 240 and advances every 125 ms. The pet uses integer coordinates, up to eight frames per pose and a small shared palette. The page doubles each sprite pixel. A firmware port will need to choose a sprite scale and background strategy that fit the actual display and memory budget.
2. The recipient primarily uses Claude Desktop’s Code tab on macOS. Check whether local hooks are permitted on the work Mac before testing there. On Windows, check permission waits, completion, cancellation and reconnection individually.
3. Check **Usage on the TV** on the real device in all five states after a real reply. Note how long the first set of uploads takes.
4. Compare both reported plan windows with the account usage screen after a real reply. Check reset times and missing windows independently.

## Firmware shortlist

The device reports SmallTV-Ultra running Ultra-V9.0.55. Try the stock photo album first. The exact chip and flash layout remain unverified. The following is a review of public documentation on 15 December 2026. No upstream firmware, tray code, or art is bundled.

| Candidate | Fit and caveats |
| --- | --- |
| [cc-monitor](https://github.com/toffysoft/cc-monitor) · MIT | First firmware choice for a matching ESP-12F SmallTV with 4 MB flash and 240 × 240 ST7789. [Release 1.0.1](https://github.com/toffysoft/cc-monitor/releases/tag/v1.0.1) documents usage-driven poses. Evaluate the sprite packer and offline screen preview separately from the Windows tray. The documented API takes usage figures. Explicit activity needs a change. The stock routes, including updates, are unauthenticated. |
| [claude-smalltv-pets](https://github.com/kkarkos/claude-smalltv-pets) · MIT | First choice to inspect for a confirmed classic ESP32 SmallTV Pro with 8 MB and touch button. Already activity-aware. [Changelog](https://github.com/kkarkos/claude-smalltv-pets/blob/main/CHANGELOG.md) covers the pet and plugin. Disable device approvals and review the data sent before use. |
| [smalltv-mod](https://github.com/giovi321/smalltv-mod) · WTFPL | Strong board identification reference, including C2 variants and differing Ultra update limits. Broader than this gift needs. Check bundled asset terms separately. |
| [smalltv-claude-monitor](https://github.com/tasocuk/smalltv-claude-monitor) · MIT | ESP8266 Ultra dashboard with a Python agent. Its optional usage path depends on an undocumented endpoint. |
| [claude-desktop-buddy](https://github.com/anthropics/claude-desktop-buddy) · [MIT with art exclusions](https://github.com/anthropics/claude-desktop-buddy/blob/main/LICENSE) | Bluetooth reference for M5StickCPlus. Needs other drivers on a SmallTV. |

Retain copyright and permission notices when reusing MIT code. Verify licenses, bundled assets, source and current commits at the pinned revision before importing. GitHub did not expose all commit histories or source files to this environment.

## SmallTV-Ultra setup

The owner confirmed `SmallTV-Ultra` with `Ultra-V9.0.55` on 22 December 2026. The stock browser uploader listed [kitty.gif](preview/kitty.gif) at 0 KB. The owner confirmed that the same animation played after a direct upload as `purr.gif`.

1. While connected to the TV hotspot, open [Network](http://192.168.4.1/network.html), choose **Scan**, select a trusted 2.4 GHz network and save its password on the device. For gift testing, use a temporary private network if the device should leave without your home credentials.
2. Watch for the new local IP on the TV after it restarts. Reconnect your PC to the same LAN. Open `http://<new-IP>/v.json` and check for the same model and firmware. Guest network isolation can prevent access.
3. On the TV web console choose **Photo Album** in Settings, disable automatic theme switching and turn off automatic picture rotation in Pictures. Keep the existing firmware.

These steps follow the [GeekMagic Ultra V9.0.30 manual](https://ae01.alicdn.com/kf/S6be95391524e45e283949813b461bdafH.pdf). Labels may differ on V9.0.55. The [manufacturer's Ultra repository](https://github.com/GeekMagicClock/smalltv-ultra) links to stock photo album integrations.

### Control the TV from Claudegotchi

Restart the helper with [Start-Windows.cmd](Start-Windows.cmd) or [Start-Mac.command](Start-Mac.command). Use **SmallTV Ultra** below the Claude usage bars. Opening `index.html` directly runs the simulator only.

On a trusted network, click **Find my TV**. The helper looks for an Ultra on the computer’s current private IPv4 range (the same first three numbers, or `/24`). It checks the last known address first if it’s in range, skips this computer and connects to the first device that reports `SmallTV-Ultra` at `/v.json`. You can cancel during the search. If a VPN selects a different network or you have several TVs, enter the address manually. Guest Wi-Fi isolation can prevent either method from working.

For a standalone check on the original guest Wi-Fi, double-click [Find-TV.cmd](Find-TV.cmd) on Windows or [Find-TV.command](Find-TV.command) on Mac. It checks the last known address first, then looks for a SmallTV-Ultra on `192.168.20.x` and prints its settings URL. It only reads `/v.json`.

If the TV boots straight to the cat and the finder fails, a saved GIF can play offline. [GeekMagic’s Ultra firmware notes](https://github.com/GeekMagicClock/smalltv-ultra/blob/main/Ultra-V9.0.50/update_history.txt) describe a one-minute hotspot window for Photo Album. With your phone’s Wi-Fi list open, power-cycle the TV and watch for **GIFTV**. If it appears, join it promptly, stay connected without internet and open [Network](http://192.168.4.1/network.html). Check the saved Wi-Fi and reconnect if needed. If the hotspot never appears, check the router’s guest client list for an active TV lease. Avoid a factory reset.

1. Click **Find my TV** or enter the TV’s current local IP or settings URL and choose **Connect**. Both methods read the model, settings, album and free space. Connecting leaves **Follow Claude** off. The IP lasts for this helper run. Click the IP to open the stock settings. Use **Refresh** after making changes there.
2. Select **Switch to Photo Album** if offered. Leave automatic theme switching and picture rotation off in the stock controls. Under **Device controls**, use the album menu and **Show** to select an existing GIF or JPEG with a simple filename. The brightness slider sends a change only on **Apply**. The minimum is 11% because [some Ultra versions behave erratically near zero](https://github.com/GeekMagicClock/smalltv-ultra/issues/198).
3. Choose **Usage on the TV**: **In every state**, **Only while napping** or **Off**. Click **Follow Claude**. On the first use after connecting, the helper adds missing GIFs (up to 195 KB) and verifies all five against their originals. It leaves existing files alone. If a name conflicts, check that file in the stock Pictures tab.
4. Send a prompt. Watch the cat type, celebrate and fall asleep. Open **Activity details** to inspect the last hook.
5. To return to the Christmas greeting, click **Stop following**, then open **Device controls**, choose `purr.gif` and click **Show**. Disconnecting or stopping the helper leaves the last loop playing.

The Python helper follows the latest activity even if you close the browser. It sends a filename when the pose changes, retries a failed switch after ten seconds, and never uploads during a hook. Working, waiting, done and offline use the preloaded loops. The live clock and usage-based expressions stay in the browser. The helper cannot detect a reboot while a pose stays unchanged. Stop and restart following to resend it.

#### Network and device controls

Use **Network** on the helper page to change the TV’s Wi-Fi. For first-time setup, join the TV’s **GIFTV** hotspot in your computer’s Wi-Fi settings first, then choose **Connect to GIFTV at 192.168.4.1**. The helper connects to the TV at that address. It cannot change your computer’s Wi-Fi.

1. Click **Scan Wi-Fi**. The TV reports nearby networks, strongest first. Select a 2.4 GHz network or type its name.
2. Enter its password or explicitly choose an open network. Click **Connect to Wi-Fi** and confirm **Save and restart**. The TV receives the password over unencrypted local HTTP as required by its stock firmware. Use a trusted network. Claudegotchi never retrieves the saved password, stores it or logs the request URL.
3. Join the new network on the computer, then click **Find my TV** again. If your router starts slowly, **Startup delay** sets how long the TV waits before connecting after power-on.

**Device controls** includes **Reboot TV** and **Factory reset**. Check the address in the confirmation dialog. Reset requires typing `RESET` and may erase Wi-Fi, settings and pictures. If the TV goes offline before acknowledging a command, check its screen and network before trying again. The helper stops following on a restart request and never retries it automatically.

#### Usage on the physical display

**Usage on the TV** starts as **In every state** and applies while following Claude. The TV plays a version of each animation with **5H** and **7D** bars. **Only while napping** keeps the regular animations for the other states and stores just the two nap snapshots. **Off** stores nothing new. The choice lasts until the helper restarts. The Offline version always shows dashes. Figures round down to whole percentages.

The TV plays stored files, so its numbers can trail the browser. The helper prepares a new set on a change of five-point band, a decrease, or a change in which windows are available, at most every two minutes. It switches animation first, then uploads one file at a time, starting with the current activity. An older snapshot stays up while its replacement waits if usage rose by less than ten points. Otherwise the regular animation with the heart plays, as it does with no current reading. A failed upload is retried after two minutes.

The stock TV stores up to nine snapshots of about 44 KB each, or 390 KB together: `cguse`, `cguwk`, `cguwt` and `cgudn` with `1.gif` and `2.gif`, and `cguof1.gif`. The helper checks the full bytes before reusing or replacing a snapshot, never overwrites the one playing, and reads back each upload before selecting it. These files can remain visible to anyone with access to the TV’s Pictures page. To clear them, turn off usage, display a regular album file and remove only those snapshots in Pictures. Stopping the helper or disconnecting does not erase the album or clear the screen.

Device commands use same-origin JSON requests to the loopback helper. The helper accepts private IPv4 addresses, checks the Ultra model and uses fixed stock routes. The TV itself uses local HTTP, so use a trusted network. The helper has no firmware update function.

Developers can regenerate the bundled loops and the compressed scene templates with `python3 tools/build_album.py` using Node and ImageMagick 6. The build compares decoded pixels with the source frames. Running the helper only needs Python.

### Test a direct GIF upload

From the PC that can open the TV settings, double-click [Upload-TV.cmd](Upload-TV.cmd) and enter the TV IP. On a Mac, use [Upload-TV.command](Upload-TV.command). The script uses the [stock Ultra album endpoints](https://github.com/adrienbrault/geekmagic-hacs/blob/main/docs/devices/README.md) to send `preview/kitty.gif` directly as `purr.gif`. If that name appears in the album, the script checks the existing file without uploading again. It requests display only after an exact byte comparison. [Check-TV.cmd](Check-TV.cmd) and [Check-TV.command](Check-TV.command) remain read-only.

- If you see **Verified purr.gif** (42,144 bytes), check that the cat animates. If the screen stays unchanged, use **Pictures > RELOAD**, then **SET** beside `purr.gif`. Confirm Photo Album is active.
- If verification fails, check the size of `purr.gif` in **Pictures > RELOAD**. Keep the console output, including free space, upload status and download byte count. A failed download alone cannot establish what the TV stored.

To regenerate the larger `cat.gif` with Node and ImageMagick 6 in Bash, run the following from the project directory.

```bash
node tools/album-demo.cjs | convert -delay 13 -dispose None ppm:- -loop 0 -interlace none preview/cat.gif
```

## Before any firmware change

Check the order SKU, model label, stock firmware version and update page, MCU, flash capacity/layout, display controller and pins. Confirm the exact board's backup and recovery path with the owner before flashing. USB-C may only carry power. Similar enclosures can require different images.

For a matching cc-monitor target the documented split is roughly 1 MB sketch, 1 MB OTA staging and 2 MB LittleFS. First pin and build the unmodified firmware and filesystem separately, run upstream native tests and its animation preview, and check sizes. Then adapt the artwork and activity mapping. Keep any unauthenticated endpoints on an isolated trusted network. Test actual colour, orientation, legibility, frame rate, reconnect and recovery on hardware.

## Verification

Run `node tests/preview.test.js`, `node tests/usage.test.mjs`, `python3 -B -m unittest discover -s tests -v` and `python3 -I desktop/companion.py --check`. Node is only needed for development tests.

- **Windows, 15 December 2026.** The project owner confirmed that a live Claude Desktop Code event appeared under **Latest event** and the cat changed animation. Individual event types were not recorded.
- **Automated checks under WSL.** Node 24.13.0 and Python 3.12.3 tests exercised the generated hook commands with synthetic input, a simulated HTTP request stream and a minimal DOM with mock fetch responses. Frames were inspected at 240 × 240 and enlarged. The WSL CLI reported 2.1.333. The Code tab has its own version.
- **Usage checks.** Claude Code 2.1.333 listed the integration as loaded at user scope in a temporary home. Its separate validator could not start a check in this environment. A synthetic measurement passed through the installed module to the GIF renderer. The optional Netpbm test decodes every frame and compares every pixel.
- **Windows, 23 December 2026.** The owner confirmed global hooks and a 1% usage reading outside Playground.
- **Mac launchers under WSL, 23 December 2026.** All four started the right script from a folder with spaces, and rejected a missing or old Python. The helper installed its plugin, received a hook event and removed the plugin in a scratch home. Finder, Gatekeeper and macOS Python were not tested.
- **Still unverified.** Native macOS operation, firmware builds, dynamic usage playback and the new network and restart controls on physical hardware. Tests use a simulated TV.
