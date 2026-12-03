# Megabank firmware installer

A static page that puts the controller firmware on a Megabank card from
Chrome or Edge, with no drive to drag onto and no `picotool`. It is served
by GitHub Pages from this directory, with the latest `controller-v*`
release's `megabank.uf2` copied in beside it (`firmware/`) by
[`.github/workflows/firmware.yml`](../.github/workflows/firmware.yml).
Modelled on the TS-Pico web updater (tspico-firmware-build, `web-updater/`).

## What a run does

1. **Firmware.** The release the site carries (`firmware/megabank.uf2` and
   `firmware/version.json`), or a UF2 the user picks. Either is checked
   before anything is written: every block must be the RP2350 Arm family
   (`E48BFF59`), in flash, and below the settings sector, so an RP2040 image
   or a TS-Pico UF2 is refused.
2. **Connect.** Web Serial to the controller's USB console. Any key the
   console doesn't know prints the help, whose first line is
   `Megabank controller vN`: the page sends `?` and reads N. A port that
   doesn't answer that way (the TS-Pico v3's, say) is refused.
3. **Install.** `u` on the console: the controller calls `reset_usb_boot` and
   comes back as the RP2350 boot ROM. The page writes the image over WebUSB
   (PICOBOOT, [vendor/picoflash](vendor/picoflash/README.md)): erase the
   sectors it covers, write, read back, reboot. If WebUSB can't open the boot
   ROM (Linux without picotool's udev rule), it writes the UF2 onto the
   RP2350 drive through the File System Access API instead.
4. **Check.** It reopens the console and reads the banner again.

*It's already in BOOTSEL* skips steps 2 and 3's console part, for a board put
in BOOTSEL by hand (hold BOOTSEL, press RUN). Without the console the page
can't tell the Megabank from a TS-Pico v3 (both RP2350s), so over WebUSB it
reads what's in flash and asks before overwriting firmware that has no
`Megabank controller` string in it; on the drive path it asks outright.

**What it never touches:** the last 4K sector of the 16 MB flash
(`0xFFF000`), where the controller keeps BASE and SIZE. There is no wipe.
The RAM disk is in the battery-backed SRAM, not the controller's flash.

## Files

| File | |
|---|---|
| `index.html`, `installer.css` | the page |
| `app.js` | the steps above |
| `flasher.js` | the UF2 check and the two ways to write (from the TS-Pico updater's `flasher.js`, cut to the RP2350 and without the wipe) |
| `vendor/picoflash/` | PICOBOOT over WebUSB, MIT, © Piers Finlayson; copied from the TS-Pico updater |

## Trying it locally

```bash
mkdir -p installer/firmware
cp <build>/megabank.uf2 installer/firmware/
echo '{"tag":"local","version":4,"date":"today"}' > installer/firmware/version.json
python3 -m http.server 8765 --directory installer
```

Then open `http://localhost:8765/` in Chrome: Web Serial and WebUSB work on
localhost without HTTPS. `installer/firmware/` is gitignored.

## Releasing firmware

Bump `VERSION` in `firmware/controller/main.c`, merge, then push a tag
`controller-vN` with the same N. The workflow builds the UF2, makes the
release, and redeploys the page with it.
