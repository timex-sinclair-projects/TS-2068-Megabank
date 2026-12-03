/*
 * Megabank firmware installer: writing a UF2 to the controller in BOOTSEL.
 *
 * Adapted from the TS-Pico web updater's flasher.js
 * (tspico-firmware-build/web-updater/), cut down to the one chip the board
 * has, the RP2350B, and to writing one image: no wipe. The controller keeps
 * BASE and SIZE in the last 4K sector of its 16 MB flash (offset 0xFFF000),
 * and a UF2 only touches the sectors it covers, so the settings survive.
 *
 * Two ways in, one interface (writeUf2 / reboot):
 *
 *   UsbBootsel    WebUSB + PICOBOOT (vendor/picoflash). Erases, writes,
 *                 reads back and reboots with no drive and no drag. Fine on
 *                 macOS, ChromeOS and Windows (the RP2350's boot ROM has
 *                 Microsoft OS descriptors, so Windows binds WinUSB itself);
 *                 Linux needs picotool's udev rule.
 *
 *   DriveBootsel  File System Access API on the RP2350 drive. The user picks
 *                 the drive once and the page writes the UF2 onto it, as a
 *                 drag would. Any desktop Chrome or Edge, no driver.
 */

import { Picoboot } from './vendor/picoflash/picoboot.js'

const FLASH_BASE = 0x10000000
const FLASH_SIZE = 16 * 1024 * 1024          // GD25Q128E
const SETTINGS = FLASH_BASE + 0xFFF000       // the controller's settings sector
const FAMILY_RP2350_ARM_S = 0xE48BFF59
const SECTOR = 4096
const ERASE_CHUNK = 64 * 1024
const WRITE_CHUNK = 16 * 1024
const UF2_FLAG_NOT_MAIN_FLASH = 0x00000001
const UF2_FLAG_FAMILY = 0x00002000

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

/** Parse a UF2 for the controller: every block must be the RP2350 (Arm,
 *  secure) family, in flash, and clear of the settings sector. Returns the
 *  image as one buffer from its lowest address, 0xFF in any gap. */
export function parseUf2(bytes, name) {
    if (bytes.length < 512 || bytes.length % 512) {
        throw new Error(`${name} is not a UF2 (size ${bytes.length})`)
    }
    const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
    const blocks = []
    let lo = Infinity, hi = 0
    for (let off = 0; off < bytes.length; off += 512) {
        if (v.getUint32(off, true) !== 0x0A324655 || v.getUint32(off + 4, true) !== 0x9E5D5157 ||
            v.getUint32(off + 508, true) !== 0x0AB16F30) {
            throw new Error(`${name} is not a UF2 (bad magic in block ${off / 512})`)
        }
        const flags = v.getUint32(off + 8, true)
        if (flags & UF2_FLAG_NOT_MAIN_FLASH) continue
        if (!(flags & UF2_FLAG_FAMILY) || v.getUint32(off + 28, true) !== FAMILY_RP2350_ARM_S) {
            throw new Error(`${name} is not an RP2350 (Arm) UF2, so it isn't Megabank controller firmware`)
        }
        const addr = v.getUint32(off + 12, true)
        const size = v.getUint32(off + 16, true)
        if (size > 476) throw new Error(`${name}: block ${off / 512} is malformed`)
        blocks.push({ addr, data: bytes.subarray(off + 32, off + 32 + size) })
        lo = Math.min(lo, addr)
        hi = Math.max(hi, addr + size)
    }
    if (!blocks.length) throw new Error(`${name} has nothing to write`)
    if (lo < FLASH_BASE || lo % SECTOR || hi > FLASH_BASE + FLASH_SIZE) {
        throw new Error(`${name} doesn't fit the controller's flash (0x${lo.toString(16)}-0x${hi.toString(16)})`)
    }
    if (hi > SETTINGS) {
        throw new Error(`${name} reaches the settings sector (0x${SETTINGS.toString(16)}): not a controller image`)
    }
    const data = new Uint8Array(hi - lo).fill(0xFF)
    for (const b of blocks) data.set(b.data, b.addr - lo)
    return { address: lo, data }
}

/** Does this text appear in these bytes? (Used to recognise the Megabank's
 *  own firmware in flash before overwriting it.) */
export function contains(bytes, text) {
    const pat = new TextEncoder().encode(text)
    outer: for (let i = 0; i + pat.length <= bytes.length; i++) {
        for (let j = 0; j < pat.length; j++) if (bytes[i + j] !== pat[j]) continue outer
        return true
    }
    return false
}

// ---------------------------------------------------------------------------
// WebUSB / PICOBOOT
// ---------------------------------------------------------------------------
export class UsbBootsel {
    static supported() {
        return typeof navigator.usb !== 'undefined'
    }

    /** Ask for the device (needs a click). */
    static async request() {
        const pb = await Picoboot.requestDevice()
        return await UsbBootsel.open(pb)
    }

    /** A BOOTSEL RP2350 this page already has permission for, or null.
     *  Polls up to `ms` for it to appear. No click needed. */
    static async find(ms = 0) {
        const end = Date.now() + ms
        do {
            const list = await Picoboot.getDevices()
            if (list.length) {
                try { return await UsbBootsel.open(list[0]) } catch (_e) { /* still enumerating */ }
            }
            if (Date.now() >= end) break
            await sleep(500)
        } while (true)
        return null
    }

    static async open(pb) {
        const conn = await pb.connect()
        if (!pb.target || pb.target.type !== 'RP2350') {
            try { await pb.disconnect() } catch (_e) { /* */ }
            throw new Error('that is an RP2040 in BOOTSEL (a Pico or a TS-Pico 2.x), not the Megabank')
        }
        await conn.setExclusiveAccess(1)
        await conn.exitXip()
        return new UsbBootsel(pb, conn)
    }

    constructor(pb, conn) {
        this.pb = pb
        this.conn = conn
        this.kind = 'usb'
    }

    describe() {
        return `USB bootloader (${this.pb.getInfo()})`
    }

    /** Read `len` bytes of flash from `address`. */
    async read(address, len) {
        const out = new Uint8Array(len)
        for (let off = 0; off < len; off += WRITE_CHUNK) {
            out.set(await this.conn.flashRead(address + off, Math.min(WRITE_CHUNK, len - off)), off)
        }
        return out
    }

    /** Erase what the image covers, write it, read it back. */
    async write(img, name, progress = () => {}) {
        const { address } = img
        const len = Math.ceil(img.data.length / SECTOR) * SECTOR
        const data = new Uint8Array(len).fill(0xFF)
        data.set(img.data)
        const total = 3 * len
        let done = 0
        const tick = (n) => progress((done += n) / total)
        for (let off = 0; off < len; off += ERASE_CHUNK) {
            const n = Math.min(ERASE_CHUNK, len - off)
            await this.conn.flashErase(address + off, n)
            tick(n)
        }
        for (let off = 0; off < len; off += WRITE_CHUNK) {
            const chunk = data.subarray(off, off + WRITE_CHUNK)
            await this.conn.flashWrite(address + off, chunk)
            tick(chunk.length)
        }
        for (let off = 0; off < len; off += WRITE_CHUNK) {
            const back = await this.conn.flashRead(address + off, Math.min(WRITE_CHUNK, len - off))
            for (let i = 0; i < back.length; i++) {
                if (back[i] !== data[off + i]) {
                    throw new Error(`${name}: verify failed at 0x${(address + off + i).toString(16)}`)
                }
            }
            tick(back.length)
        }
    }

    async reboot() {
        try { await this.conn.reboot(100) } catch (_e) { /* it may go before it answers */ }
        await this.close()
    }

    async close() {
        try { await this.pb.disconnect() } catch (_e) { /* gone already */ }
    }
}

// ---------------------------------------------------------------------------
// File System Access API: the RP2350 drive
// ---------------------------------------------------------------------------
export class DriveBootsel {
    static supported() {
        return typeof window.showDirectoryPicker === 'function'
    }

    static async pick() {
        const dir = await window.showDirectoryPicker({ id: 'rp2350', mode: 'readwrite' })
        const d = new DriveBootsel(dir)
        const what = await d.chip()
        if (what === 'RP2040') {
            throw new Error(`"${dir.name}" is an RP2040's drive (a Pico or a TS-Pico 2.x), not the Megabank's`)
        }
        if (what !== 'RP2350') {
            throw new Error(`"${dir.name}" isn't the RP2350 drive (no INFO_UF2.TXT naming one)`)
        }
        return d
    }

    constructor(dir) {
        this.dir = dir
        this.kind = 'drive'
    }

    describe() {
        return `the ${this.dir.name} drive`
    }

    async chip() {
        try {
            const f = await (await this.dir.getFileHandle('INFO_UF2.TXT')).getFile()
            const text = await f.text()
            if (/RP2350/.test(text)) return 'RP2350'
            if (/RPI-RP2/.test(text)) return 'RP2040'
        } catch (_e) { /* not there */ }
        return null
    }

    async waitGone(ms) {
        const end = Date.now() + ms
        while (Date.now() < end) {
            if ((await this.chip()) === null) return true
            await sleep(300)
        }
        return false
    }

    /** Write the UF2 file as it came. The boot ROM writes the blocks as they
     *  land and reboots after the last, so the end of Chrome's write (closing
     *  and renaming its temp file) can fail because the drive has gone: that
     *  is success, and the drive vanishing is how we know. */
    async writeFile(bytes, name, progress = () => {}) {
        progress(0.05)
        let err = null
        try {
            const fh = await this.dir.getFileHandle(name, { create: true })
            const w = await fh.createWritable()
            await w.write(bytes)
            progress(0.6)
            await w.close()
        } catch (e) {
            err = e
        }
        if (!(await this.waitGone(15000))) {
            throw err || new Error(`wrote ${name} but the controller didn't reboot`)
        }
        progress(1)
    }

    async reboot() { /* a UF2 write reboots by itself */ }
    async close() {}
}
