# Real Seasons for Linux

A free season-mod assistant for **Euro Truck Simulator 2** and **American Truck Simulator**.
You add your own season mods; the program loads the right one before the game starts.

**Status: beta.** Back up your game profile and saves first.

## Download

Download only from the author's official website: https://fairmods.blogspot.com

| Game | File |
|---|---|
| ETS2 | `RealSeasons-ETS2-x86_64.AppImage` |
| ATS | `RealSeasons-ATS-x86_64.AppImage` |

## Install

```
chmod +x RealSeasons-ETS2-x86_64.AppImage
./RealSeasons-ETS2-x86_64.AppImage
```

For x86_64 glibc distributions. Starts the game through Lutris, Steam, Bottles or Heroic. If FUSE is missing, add `--appimage-extract-and-run`.

## Where to put mods

The program creates a season folder next to itself: `seasons` (ETS2) or `seasons-ats` (ATS).

```
seasons/
├── 01 Frosty Winter/
│   ├── your_winter_mod.scs     <- one main mod, any file name
│   └── addons-fix/             <- fixes used only in winter
├── 02 Spring/
├── 03 New Summer/
├── 004 Early Autumn/           <- "00" = half as long
└── 005 Late Autumn/
```

In the game's mod manager enable `Real Seasons - ETS2` (or `ATS`) and the `RS Extra` slots.
Season mods are **not included**. Realistic Seasons mods by Grimes: https://grimesmods.wordpress.com/

## Features

- Change by calendar, every set number of days, by career time (read-only from your save) or manually
- Automatic detection of the game and mod folder
- 36 interface languages, simple and advanced views, diagnostic file

## Build from source

Run `./build.sh`. It downloads the build tools and libraries; results go to `dist/`.

`savefile.py` is under MPL 2.0. Bundled libraries keep their own licences: see [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt) and `THIRD-PARTY-LICENSES.zip` in the release.

## ☕ Support FairMods

If you enjoy FairMods and appreciate my work, consider supporting the project by buying me a coffee!

<p align="center">
  <a href="https://buycoffee.to/fairmods">
    <img src="https://img.shields.io/badge/☕_Buy_me_a_coffee-Support_FairMods-orange?style=for-the-badge" alt="Support FairMods on BuyCoffee" />
  </a>
</p>

Every coffee helps support the development and maintenance of FairMods. Thank you for your support! ❤️

## Licence

**Source-available, not open source.** See [LICENSE.md](https://github.com/adkomtel-web/Real-Seasons-Euro-Truck-Simulator-2-Automatic-Mod-Manager-for-Linux/blob/main/real-seasons-linux/LICENSE.md). Use at your own risk.

Author: Adam Konarzycki (AD-KOMTEL) · https://fairmods.blogspot.com

Not affiliated with SCS Software.
