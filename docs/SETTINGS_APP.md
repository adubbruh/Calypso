# Calypso Settings

**Status: the Menu Items page is built, and not yet confirmed on Linux Mint.**

One window for managing Nemo's right-click menu. People should not need to know whether
an item is built into Nemo, comes from Calypso, or belongs to an extension. The window
can still say so as extra detail.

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

- **Related settings:** three keys in `org.nemo.preferences` also affect the menu: the
  Delete item, and whether Copy to and Move to list bookmarks and drives. (Source)
- **Calypso's own features** keep their choices in `~/.config/calypso/settings.json`.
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

## Architecture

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

All modules are in `actions/calypso/`, so the window, the actions and the installer
share them:

| Module | Purpose | State |
| --- | --- | --- |
| `menu_items.py` | The list of items, with group, description, search and switches | Built |
| `preferences.py` | The user's choices for Calypso's features | Built, and used by the image tools |
| `native_settings.py` | What the installer changed, and undoing it | Built |
| `menu_layout.py` | Reading and changing the layout | Adds and removes the Image Tools submenu. Moving and renaming come with the Arrange page |
| `dialogs.py` | Error messages and forms | Built |

- Each item says what it supports, such as being on in only one place or needing a
  restart. The window shows only the controls that work.
- Settings that a newer Nemo adds appear under **Other**, with Nemo's own description.
- Extensions are found with the program that Nemo's own Preferences window uses.
- Preferences hold only what differs from the defaults. A missing or damaged file means
  defaults, and never stops an action from working.

### Rules for changes

1. **Nemo's configuration is the only source of truth.** Calypso keeps no second list of
   what is on. The window watches for outside changes and updates itself.
2. **Change single entries,** and keep everything Calypso does not recognize, including
   actions that are not installed and keyboard shortcuts.
3. **Check before writing** that the layout is still what was read. If not, reload and say so.
4. **Keep a copy** of the layout from before the first change, and offer to go back to it.
5. Settings that an administrator has locked are shown, but cannot be changed.

### Who made a change

| Change | On uninstall |
| --- | --- |
| The installer turned an item on | Undone, unless the user changed it since |
| The user changed it in Calypso Settings, even if the installer had turned it on | Kept |
| The user changed it in Nemo | Kept |
| Preferences for Calypso's features | Kept. The uninstaller says where they are |

The installer's record marks an item as the user's as soon as they change it in Calypso
Settings. The installer then no longer offers it either. The Arrange page needs the same
for the submenu that the installer adds.

### Nemo's layout editor

| Option | For | Against |
| --- | --- | --- |
| Open it from Calypso | Almost no work | A second window with other rules, and the side effects above |
| Put its code inside our window | Works in a test | Not meant for reuse, may change with any Nemo update, same side effects |
| **Arrange page of our own (recommended)** | One consistent window, keeps unknown entries | The largest part of the work |

Until our page exists, use Nemo's editor: **Edit > Preferences > Plugins**.

## Window

A persistent sidebar with three pages: **Menu Items**, **Features** and **Arrange**.
Changes apply at once. Arranging can be undone.

### Menu Items page

![The Menu Items page](images/menu-items.png)

- **Groups by function:** Open & Run, Copy & Move, Create, Organize & Delete, Image
  Tools, Archives & Sharing, View & Details, Desktop, and Other. Empty groups are hidden.
- **One row per item,** with a switch. Only items that are not self-explanatory have a
  description. Renamed actions show the user's name for them.
- **Items in two places,** such as Paste, have one switch for both, and an arrow to set
  each place. When only one is on, the switch is lighter with its knob in the middle, and
  the row says where the item is on. Clicking then turns it on everywhere.
- **Search** also finds other words for the same thing, such as "shortcut" for Make Link.
  Typing anywhere in the window starts a search.
- **Show technical details** is off by default. It adds where an item comes from, and
  the name of its setting, file or extension.
- **Extensions** look like other items. After one is changed, a bar at the bottom says
  that Nemo must restart. The button asks first, because restarting closes Nemo's windows.
  The desktop is a separate program, so there the change appears after the next login.
  (Source)

![An item that is on in only one place, with technical details](images/menu-items-details.png)

`calypso_settings.py` is the window with its sidebar, and `menu_items_page.py` is the
page. To add a page, give it contents in `PAGES`.

## Steps

Each can be tested on its own:

1. **Groundwork.** Shared modules and saved preferences. *Built.*
2. **Menu Items page.** Includes the window and its entry in the application menu.
   *Built. Not yet confirmed on Linux Mint.*
3. **Features page.** Rotate the original or a copy, default format, quality and size,
   and whether Remove metadata starts ticked.
4. **Arrange page.**

## Decisions

- **Scope:** every Nemo setting that affects the right-click menu, and no others.
- **Extensions:** installed ones can be managed. Installing missing ones is out of scope.
- **Arranging:** our own page, which keeps unknown data and entries for actions that are
  not installed.
