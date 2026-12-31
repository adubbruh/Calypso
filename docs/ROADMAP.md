# Roadmap

Each milestone is small and can be tested on its own. The reasons behind these
choices are in [NEMO_ACTIONS.md](NEMO_ACTIONS.md).

1. **Copy File Path.** Includes install and uninstall. *Built; needs a check on a
   real Linux Mint 22.2 desktop.*
2. **Use what Nemo already has.** Nemo includes Make Link, Move To and Copy To,
   but hides them by default. Offer to turn them on, and restore the previous
   settings on uninstall.
3. **Simple file actions.** Make Executable, and Move into New Folder.
4. **Menu organization.** Offer a Calypso submenu without disturbing a layout
   the user already has.
5. **Inspect File.** A read-only window first. Permission changes and folder
   size come later.
6. **Applications.** Add to Application Menu, and Troubleshoot Launch.
7. **Image tools.** First decide between Mint's `nemo-image-converter` package
   and new actions. Originals must never be overwritten without warning.

Optional later: Copy Terminal Path, and Remove Executable Permission.

## Open decisions

- **License.** The repository needs one before others can safely reuse the code.
- **"Create Shortcut" wording.** Nemo's own item is called "Make Link" and cannot
  be renamed by configuration. The choice is to enable it as it is, or to add a
  separate action with the clearer name.
- **Submenu.** Nemo has one layout file for all actions, and the user owns it.
  Calypso should change it only when asked.
