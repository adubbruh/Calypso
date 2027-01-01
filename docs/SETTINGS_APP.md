# Calypso Settings (proposed)

**Status: proposal. Nothing is built yet.** One window for managing Nemo's right-click
menu. People should not need to know whether an item is built into Nemo, comes from
Calypso, or belongs to an extension. The window can still say so as extra detail.

Findings are marked **Tested** (seen in Nemo 6.4.5), **Source** (read in its code) or
**Assumed**.

## Requirements

- A native GTK 3 application, opened when needed. No background service or panel applet.
- Show the real configuration, including changes made elsewhere.
- Change Nemo's settings and layout safely and reversibly.

## What can be configured today

| Kind of item | On/off | Order, submenus, name, icon, shortcut | Takes effect |
| --- | --- | --- | --- |
| Built into Nemo (28 switches) | Yes | No | At once (Tested) |
| Actions, from Calypso or others | Yes | Yes | At once (Tested) |
| Extensions | Yes, as a whole | No | After Nemo restarts (Source) |

| Setting | Where it is kept |
| --- | --- |
| Built-in items | `org.nemo.preferences.menu-config`, one key per item |
| Actions turned off | File names in `org.nemo.plugins disabled-actions` |
| Extensions turned off | Names in `org.nemo.plugins disabled-extensions` |
| Arrangement of actions | `~/.config/nemo/actions-tree.json` |

- **Calypso's features have no saved preferences yet.** Their defaults are constants in
  the code. [IMAGE_TOOLS.md](IMAGE_TOOLS.md#for-calypso-settings) lists them.
- A switch that is on only allows an item. Nemo still hides it where it does not apply.

## Limits of menu organization

These come from Nemo, and no settings application can remove them:

- **Built-in and extension items cannot be moved, renamed or put in a submenu.** All
  actions stay together in one block of the menu. (Source, and seen in every test)
- An extension cannot be turned off for only one of its items. (Source)
- One arrangement applies everywhere: to files, folders, the background and the desktop.
  (Source)
- An action missing from the layout appears after the ones in it. (Tested)
- Submenus can be nested. A submenu is hidden when nothing in it applies. (Tested)
- Separators work in the main menu. Inside a submenu, the line did not appear between
  the items where it was placed. (Tested)
- If the layout is damaged, Nemo lists all actions without arrangement. (Tested)

**Nemo's own layout editor** edits the same file, and has side effects:

- Saving forgets the place of every action that is not installed at that moment, and
  removes such names from the list of disabled actions. (Tested)
- It does not notice changes to the file while it is open, and saving overwrites them.
  (Source)

## What can be reused

| Module | Use | Change needed |
| --- | --- | --- |
| `lib/native_settings.py` | Read, change and undo built-in switches | Covers 3 of 28 items, and can only turn them on. Separate the questions it asks from the work |
| `lib/menu_layout.py` | Check, change and undo the layout safely | Can only add the Image Tools submenu. Add move, rename, group and remove |
| `dialogs.py` | Error and detail messages, form layout | None |
| `menu_entry.py` | List and remove applications Calypso added | Removing is new. Only if that page is wanted |
| `images.py`, `image_batch.py` | Nothing in the window itself | Read defaults from saved preferences |
| `install.sh`, `uninstall.sh` | Install the window and its menu entry | `lib/` is not installed today, so the window could not use it |

From Linux Mint: `python3-xapp` has the switches, rows and sections used by Cinnamon's
System Settings, and Cinnamon already depends on it. (Source) Its look and behavior in
Calypso still need to be tried.

## Proposed architecture

```
Settings window        What people see. No knowledge of files or keys.
       |
Menu model             One list of items, whatever their origin.
       |
  +----+---------+-------------+--------------+
Built-in      Actions      Extensions     Preferences
  |              |             |               |
Nemo's settings  + layout  Nemo's settings  Calypso's own file
```

- **Menu model.** Every item has a name, icon, origin and state, and says what it
  supports: on/off, arranging, or needing a restart. The window shows only the controls
  that work. New kinds of item need a new source, not a new window.
- **Sources.** One small module each, without any window code, so each can be tested
  alone and used by the installer too.
- **Preferences.** One file, `~/.config/calypso/settings.json`, holding only what
  differs from the defaults. Actions read it when they start. A missing or damaged
  file means defaults, and never stops an action from working.
- **One place for code.** Move `lib/` into `actions/calypso/`, which is already
  installed. The window, the actions and the installer then share the same modules.

### Rules for changes

1. **Nemo's configuration is the only source of truth.** Calypso keeps no second list of
   what is on. The window watches for outside changes and updates itself.
2. **Change single entries,** and keep everything Calypso does not recognize, including
   actions that are not installed and keyboard shortcuts.
3. **Check before writing** that the layout is still what was read. If not, reload and say so.
4. **Keep a copy** of the layout from before Calypso's first change, and offer to go
   back to it.
5. **Record the earlier value** of each setting, in the records the installer already
   uses. Add the value Calypso set, so that turning items off can be undone too.
   Records from today's version must keep working.
6. Settings that an administrator has locked are shown, but cannot be changed.

### Nemo's layout editor

| Option | For | Against |
| --- | --- | --- |
| Open it from Calypso | Almost no work | A second window with other rules, and the side effects above |
| Put its code inside our window | Works in a test | Not meant for reuse, may change with any Nemo update, same side effects |
| **Arrange page of our own (recommended)** | One consistent window, keeps unknown entries | The largest part of the work |

Until our page exists, the window can open Nemo's editor.

## Starting point for the design

Four pages, to be discussed:

- **Menu Items:** every item with a switch, grouped by where it appears, with search.
  The origin is a small label.
- **Arrange:** actions only. Order, submenus, names and icons. A short note says why
  built-in items are not listed.
- **Features:** defaults for the image tools.
- **Restore:** go back to the earlier arrangement or to Nemo's defaults.

## Proposed steps

Each can be tested on its own:

1. **Groundwork.** Shared modules and saved preferences. Nothing visible changes.
2. **Menu Items page.** Includes the window, its entry in the application menu, and a
   button for Nemo's layout editor.
3. **Features page.**
4. **Arrange page,** and restoring.

## Decisions needed

1. **Scope of Nemo's preferences.** *Recommended:* only those that affect the right-click
   menu. Nemo's own window already handles the rest.
2. **When changes apply.** *Recommended:* at once, as in Cinnamon's System Settings, with
   Undo on the Arrange page. The alternative is a Save button.
3. **Uninstalling.** *Recommended:* return switches to how they were, as now. Keep the
   arrangement of other actions, and remove only Calypso's.
4. **Arrange page.** *Recommended:* build our own, as the last step.
5. **Extensions.** *Recommended:* show the installed ones with a switch and a note about
   restarting Nemo. Do not install missing ones, which needs administrator rights.
6. **First feature preferences.** *Recommended:* rotate the original or a copy, default
   format, quality and size, and whether Remove metadata starts ticked.
