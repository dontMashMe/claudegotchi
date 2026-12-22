# Claudegotchi — Codex project handoff

## 1. Goal and background

Build a personalized miniature desktop companion for my girlfriend as a Christmas gift. She is a frontend developer with an interest in graphic design, photography, games and gadgets, and uses Claude heavily for development ("claudemaxxing"). The inspiration is VibeTV, a miniature AI usage/status display, which was unsuitable because it did not ship to Croatia.

The gift challenge has a €40 budget. Target delivery is Christmas 2026 (December 25); as of December 15, time is limited. Prioritize a charming, working gift over a comprehensive platform. Hardware purchase/delivery status is unknown. Claudegotchi is a working name, not a final branding decision.

## 2. Hardware and upstream research

Preferred starting point: GeekMagic SmallTV, a small Wi-Fi-connected color display in a desktop enclosure. The original ESP8266 variant was discussed as having an ESP-12F, 4 MB flash, 240 × 240 IPS display, 2.4 GHz Wi-Fi and USB-C power. These specifications are provisional until the exact purchased model is identified. USB-C may be power-only; do not assume serial flashing is available through it.

Visually similar SmallTV variants (including ESP32-based Pro models) may require different firmware, display drivers, pin mappings and flash layouts. Do not flash anything until the exact hardware and recovery procedure are confirmed.

### Candidate upstream projects

- https://github.com/toffysoft/cc-monitor — preferred initial candidate. Previously described as PlatformIO/C++ firmware with a Windows tray companion, Claude usage collection, sprite import and OTA updates. Verify current README, hardware support, implementation and license before choosing it.
- https://github.com/tasocuk/smalltv-claude-monitor — alternative Claude usage display.
- https://github.com/giovi321/smalltv-mod — alternative general-purpose SmallTV firmware.
- https://github.com/kkarkos/claude-smalltv-pets — investigate if using an ESP32 variant or wanting multiple session pets.
- https://github.com/anthropics/claude-desktop-buddy — reference for Claude lifecycle integration and animated companions; not assumed to be compatible with SmallTV.
- https://vibetv.shop/en/products/vibe-tv — original product inspiration, not a dependency.

These links and descriptions originate from earlier chat research and have not been independently revalidated in this handoff. Check repository availability, licenses, supported boards, recent commits and actual features. Do not assume the preferred repository is necessarily the best option.

## 3. Product concept

A small animated pixel-art character that reacts to Claude Code activity and optionally displays session/weekly usage and reset times. Personalization is the main value: custom character, palette, boot screen, inside jokes and potentially a Christmas greeting. No final art direction or character has been selected.

Proposed states (creative suggestions, not all mandatory):

| State | Animation / presentation |
|---|---|
| Idle | Sleeping, floating Zs |
| Working | Furiously typing |
| Awaiting permission/input | Waving for attention |
| Task completed | Celebratory dance, then idle |
| High usage (e.g. 80%) | Sweating / distressed |
| Limit reached | Dramatically face down |
| Disconnected / stale data | Existential crisis or clear offline indicator |

Use a simple readable layout at native resolution. Avoid a cluttered dashboard. Treat usage level as an overlay or secondary visual modifier rather than letting it obscure important activity states. Do not display invented percentages when usage is unavailable.

## 4. Proposed architecture

```text
Claude Code (local computer)
    | lifecycle hooks / supported local integration
    v
Desktop companion (prefer reuse of upstream tray app)
    | normalized activity + optional usage snapshot
    | local Wi-Fi transport supported by firmware
    v
GeekMagic SmallTV firmware
    | state machine + sprite renderer
    v
240 x 240 display (verify actual panel)
```

Keep Claude credentials and usage collection on the computer. The device should receive only the minimal non-sensitive status data required to render the UI. Prefer the upstream transport and data model rather than inventing a protocol prematurely. If an adapter is needed, a possible logical payload is `state`, optional `sessionUsagePercent`, optional `weeklyUsagePercent`, optional reset timestamps, and `updatedAt`; this is illustrative, not an established API contract.

Investigate official Claude Code hooks for activity tracking. Verify actual event names and semantics against current documentation and the installed version. Permission waiting, completion, cancellation, errors and multiple sessions may require different handling. Do not conflate an individual tool completion with an entire task finishing. If supporting concurrent sessions, document aggregation rules; a single aggregate companion is sufficient for the MVP.

Usage retrieval may depend on an undocumented Anthropic endpoint in upstream implementations. Treat this as optional and potentially brittle. Prefer supported interfaces where available; handle unavailable data gracefully. Do not automate approvals, extract credentials unnecessarily, or send prompts, source code, file paths or tokens to the display.

## 5. Scope and priorities

### P0 — Christmas-ready MVP

- Confirm hardware, upstream compatibility, license and safe flashing/recovery path.
- Build and run the unmodified upstream firmware/companion where feasible.
- Render a personalized character and boot screen, with at least idle and working animations.
- Demonstrate state changes using mock data before integrating live Claude activity.
- Integrate live activity if feasible; show clear disconnected/stale status and reconnect automatically.
- Provide straightforward setup instructions for the recipient and a safe way to restore firmware.

### P1 — if time and hardware permit

- Permission/input waiting and task-completion animations.
- Session and weekly usage bars with reset times, when reliable data is available.
- Additional character expressions based on usage; configurable thresholds.
- Easy startup of desktop companion, persistent device settings and a Christmas greeting.

### P2 — explicitly defer unless requested

- Multiple independent session pets, theme editor, complex settings UI, remote access, support for other AI providers, custom enclosure, generalized plugin architecture.

A polished animated display with a working local integration is preferable to a half-finished feature-rich system. If live integration is blocked, a clearly labeled standalone animation/demo mode is an acceptable fallback, not a claim that live monitoring works.

## 6. Implementation workflow for Codex

1. Inspect the current workspace and any existing files; do not overwrite unrelated work. Determine whether hardware has arrived and obtain exact model/board information from me if missing.
2. Inspect candidate upstream repositories and current Claude Code documentation. Recommend the smallest viable implementation path, with evidence of hardware compatibility and license obligations. Prefer a fork or minimal modifications over a rewrite.
3. Establish a reproducible baseline build, document toolchain versions, and identify flash partition/OTA constraints and recovery options. Do not flash hardware without confirming the target and procedure with me.
4. Implement personalization and an offline/mock-state test path first. Keep assets separate from rendering and integration logic where practical. Respect RAM, flash and animation performance limits, especially on ESP8266.
5. Integrate the desktop companion and live events incrementally. Verify OS compatibility; Windows was discussed as a likely upstream target, but the recipient's actual OS and Claude installation method are unconfirmed.
6. Test and package a gift-ready build, preserving upstream attribution and documenting installation, configuration, troubleshooting and recovery.

Suggested repository layout only if appropriate to the chosen upstream; do not restructure a working fork merely to match this:

```text
PROJECT_BRIEF.md
AGENTS.md              # concise repo-specific development instructions, if needed
firmware/
desktop/
assets/
README.md
```

## 7. Verification / acceptance checklist

- [ ] Exact hardware model, flash layout and supported firmware established.
- [ ] Baseline and modified builds reproducible; firmware size fits target.
- [ ] Display orientation, colors, sprite transparency and text readability verified on device.
- [ ] Mock idle/working transitions function without Claude credentials.
- [ ] Live events tested where available, including completion and interrupted sessions.
- [ ] Missing usage data, stale updates, Wi-Fi loss, reboot and companion restart handled gracefully.
- [ ] No secrets in repository, firmware, logs, screenshots or transmitted payloads.
- [ ] Local network exposure minimized; review upstream authentication and OTA security. No internet port forwarding.
- [ ] Recovery procedure documented; actual hardware tests distinguished from build-only or simulated tests.
- [ ] Recipient can configure and use the device without developer intervention for routine operation.
- [ ] Upstream license and attribution requirements retained.

## 8. Open decisions / questions

- Has the device been ordered or received? Exact SKU, processor, flash size, display and current firmware?
- What OS and Claude client does the recipient actually use (Claude Code CLI, IDE integration, desktop, WSL, etc.)?
- Is usage monitoring essential or is an activity-aware pet enough?
- What character, visual style, colors, name and personal jokes should be used? Ask me rather than inventing personal details.
- Is local Wi-Fi communication permitted on the intended network? Is a USB-based alternative supported by the actual hardware?
- How much time remains for implementation and physical delivery?

## 9. Working instructions

I am a software developer and comfortable reviewing code, debugging and working with CLI tooling. I want to participate in interesting technical decisions, not blindly accept agent assumptions. Be explicit about uncertain hardware facts, upstream capabilities and API behavior. Ask targeted questions when a decision is irreversible or materially affects compatibility; otherwise make small reversible changes and document assumptions. Avoid unnecessary architecture and dependencies. Keep a record of what was actually tested versus inferred. Do not install untrusted software on corporate machines or access workplace credentials. Use personal/test environments for development.

**Initial Codex task:** Read this brief, inspect the workspace, validate the upstream candidates and identify the quickest safe route to a working personalized companion. Report the recommended upstream, hardware prerequisites, remaining questions and a short implementation plan before any hardware flashing or irreversible changes.
