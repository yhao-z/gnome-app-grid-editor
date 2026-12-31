# App Grid Editor

**Make your app menu neat — just drag things where you want them.**

English | [中文](README.zh-CN.md) · [For developers / AI agents](AGENTS.md)

![App Grid Editor](docs/screenshots/editor-light-zh.png)

## What is it?

When you press the <kbd>Super</kbd> key (the Windows key), your computer shows all its apps as a big
grid. It's the "app menu". On GNOME, moving icons around in there is a pain: you have to press and
hold, drag one icon at a time, and wait for pages to flip.

This tool gives you a web page where you simply **drag icons with your mouse**:

- put the apps you use every day on **page 1**,
- put the rest into **folders**, like "Games" or "Office",
- press **Save & apply** — your real app menu changes right away.

No restart. No logging out. Nothing is downloaded from the internet.

## How do I get it?

Open a terminal, paste these three lines, press Enter:

```bash
git clone https://github.com/yhao-z/gnome-app-grid-editor.git
cd gnome-app-grid-editor
./install.sh
```

Then open your app menu and click **应用菜单排序** (English name: *App Grid Editor*).
It might be sitting inside one of the folders it made for you.

It works on GNOME 45 – 51, with the Python that every GNOME computer already has.

## How do I use it?

1. Drag icons with the mouse — you don't need to hold the button down first.
2. Page 1 is what you see first. Folders are tidy boxes. Apps you haven't placed wait at the bottom.
3. Press **Save & apply**. That's the whole thing.

## How do I undo it?

```bash
./uninstall.sh
```

That deletes the tool and puts your app menu back to the way GNOME normally shows it.

## License

MIT
