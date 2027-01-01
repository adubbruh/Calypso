# Roadmap

Each milestone is small and can be tested on its own. The reasons behind these
choices are in [NEMO_ACTIONS.md](NEMO_ACTIONS.md).

1. **Copy File Path.** Includes install and uninstall. *Done. Confirmed on
   Linux Mint with Nemo 6.4.5.*
2. **Use what Nemo already has.** Nemo includes Make Link, Move To and Copy To,
   but hides them by default. Offer to turn them on, following the rules for
   native settings below. *Done.*
3. **Simple file actions.** Make Executable, and Move into New Folder. *Done.*
4. **Add to Application Menu.** For AppImages first. *Done. Confirmed on Linux Mint
   with Audacity and LumiSync.*
5. **Image Tools.** Convert Image, Resize Image, Rotate Left and Rotate Right, with an
   optional Image Tools submenu. *Built. Not yet confirmed on Linux Mint. See [how it works](IMAGE_TOOLS.md).*
6. **Troubleshoot Launch.** Explain why a program does not start.

**Planned component: [Calypso Settings](SETTINGS_APP.md).** One graphical window
for managing menu items, whether they come from Nemo, Calypso or an extension. Its
place in the order is not set. Milestones 2 and 5 lay the groundwork by changing
Nemo's settings and layout in a way it can reuse.

## Postponed

- **Inspect File,** indefinitely. Nemo's Properties window already covers much of
  it. This includes the permission changes and folder size planned with it.
- **Submenu organization** beyond Image Tools. Until then, Nemo's own layout editor can arrange
  Calypso's actions in submenus.

Optional later: Copy Terminal Path, Remove Executable Permission, and Add to
Application Menu for scripts and other programs.

## Principles

- **Expose before building.** Make existing Nemo features easy to find before
  writing replacements.
- **Long-term goals.** Menu organization, consistent wording and discoverability
  guide every milestone, even when a first version relies on Nemo's own labels.
- **Native settings belong to the user.** When Calypso changes one, it must:
  - ask first, and leave settings that are already as wanted alone
  - record the earlier state, including whether the user had ever set it
  - on uninstall, undo only its own changes, and keep anything the user has
    changed since

## Decisions

- **License:** GPL-3.0.
- **Make Link:** enable Nemo's own item under its own name for now. "Create
  Shortcut" is still the preferred wording, because it is clearer to people new to
  Linux. Nemo's label cannot be changed by configuration, so this will be
  revisited later.
- **Images:** rotating changes the original, as people expect. Converting and resizing
  create new files. Metadata is kept unless the user removes it.
- **Submenu:** Nemo has one layout file for all actions, and the user owns it.
  Calypso changes it only when asked.
