# Roadmap

Each milestone is small and can be tested on its own. The reasons behind these
choices are in [NEMO_ACTIONS.md](NEMO_ACTIONS.md).

1. **Copy File Path.** Includes install and uninstall. *Done. Confirmed on
   Linux Mint with Nemo 6.4.5.*
2. **Use what Nemo already has.** Nemo includes Make Link, Move To and Copy To,
   but hides them by default. Offer to turn them on, following the rules for
   native settings below. *Done.*
3. **Simple file actions.** Make Executable, and Move into New Folder. *Built;
   needs a check on a real Linux Mint desktop.*
4. **Menu organization.** Offer a Calypso submenu without disturbing a layout
   the user already has.
5. **Inspect File.** A read-only window first. Permission changes and folder
   size come later.
6. **Applications.** Add to Application Menu, and Troubleshoot Launch.
7. **Image tools.** First decide between Mint's `nemo-image-converter` package
   and new actions. Originals must never be overwritten without warning.

**Planned component: [Calypso Settings](SETTINGS_APP.md).** One graphical window
for managing menu items, whether they come from Nemo, Calypso or an extension. Its
place in the order is not set. Milestones 2 and 4 lay the groundwork by changing
Nemo's settings and layout in a way it can reuse.

Optional later: Copy Terminal Path, and Remove Executable Permission.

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
- **Submenu:** Nemo has one layout file for all actions, and the user owns it.
  Calypso changes it only when asked.
