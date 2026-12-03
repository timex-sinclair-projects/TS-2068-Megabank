/*
 * Megabank firmware installer: the page.
 *
 *   1. Firmware   the release this site was built with (firmware/), or a
 *                 UF2 the user picks.
 *   2. Connect    Web Serial to the controller's USB console: the banner
 *                 ("Megabank controller vN") says it is the board, and which
 *                 firmware it runs.
 *   3. Install    'u' on the console reboots it into BOOTSEL; the page writes
 *                 the UF2 over WebUSB (PICOBOOT), or onto the RP2350 drive,
 *                 and the controller restarts.
 *   4. Check      reopen the console and read the banner again.
 *
 * A board that won't connect can be put in BOOTSEL by hand (hold BOOTSEL,
 * press RUN, or plug the USB cable in with BOOTSEL held); Install then skips
 * the console.
 */

import { UsbBootsel, DriveBootsel, parseUf2, contains, sleep } from './flasher.js'

const RPI_VID = 0x2E8A
const BANNER = /Megabank controller v(\d+)/

const $ = (id) => document.getElementById(id)
const state = { fw: null, port: null, installed: null }

function log(msg, cls = '') {
    const li = document.createElement('li')
    li.textContent = msg
    if (cls) li.className = cls
    $('log').appendChild(li)
    li.scrollIntoView({ block: 'nearest' })
}

function progress(f) {
    $('bar').hidden = false
    $('bar').value = Math.max(0, Math.min(1, f))
}

function busy(on) {
    for (const b of document.querySelectorAll('button:not(#pick)')) b.disabled = on
    if (!on) refresh()
}

function refresh() {
    $('install').disabled = !state.fw
    $('install-bootsel').disabled = !state.fw
}

// ---------------------------------------------------------------------------
// The firmware
// ---------------------------------------------------------------------------
function useFirmware(bytes, name, label) {
    try {
        const img = parseUf2(bytes, name)
        state.fw = { bytes, name, img, label }
        $('fw-chosen').textContent = `${label}: ${name}, ${(img.data.length / 1024).toFixed(1)} KB at 0x${img.address.toString(16)}`
        $('fw-chosen').className = 'ok'
    } catch (e) {
        state.fw = null
        $('fw-chosen').textContent = e.message
        $('fw-chosen').className = 'error'
    }
    refresh()
}

async function loadRelease() {
    try {
        const meta = await (await fetch('firmware/version.json', { cache: 'no-cache' })).json()
        const r = await fetch('firmware/megabank.uf2', { cache: 'no-cache' })
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        const bytes = new Uint8Array(await r.arrayBuffer())
        $('rel-name').textContent = `${meta.tag} (controller v${meta.version}, ${meta.date})`
        if (meta.url) $('rel-name').href = meta.url
        state.release = { bytes, label: `Release ${meta.tag}`, version: meta.version }
        if ($('src-release').checked) useFirmware(bytes, 'megabank.uf2', state.release.label)
    } catch (e) {
        $('rel-name').textContent = 'not available here; pick a UF2 file instead'
        $('rel-name').removeAttribute('href')
        $('src-release').disabled = true
        $('src-file').checked = true
        $('file-row').hidden = false
    }
}

function wireFirmwareChoice() {
    $('src-release').addEventListener('change', () => {
        $('file-row').hidden = true
        if (state.release) useFirmware(state.release.bytes, 'megabank.uf2', state.release.label)
    })
    $('src-file').addEventListener('change', () => {
        $('file-row').hidden = false
        state.fw = null
        $('fw-chosen').textContent = ''
        refresh()
    })
    $('file').addEventListener('change', async () => {
        const f = $('file').files[0]
        if (f) useFirmware(new Uint8Array(await f.arrayBuffer()), f.name, 'Your file')
    })
}

// ---------------------------------------------------------------------------
// The console
// ---------------------------------------------------------------------------

/** Open the port, send a key, collect what comes back for `ms`. */
async function talk(port, key, ms = 1500) {
    await port.open({ baudRate: 115200 })
    // The SDK's USB console sends nothing until DTR is up.
    try { await port.setSignals({ dataTerminalReady: true, requestToSend: true }) } catch (_e) { /* */ }
    let text = ''
    const reader = port.readable.getReader()
    const writer = port.writable.getWriter()
    try {
        await writer.write(new TextEncoder().encode(key))
        const end = Date.now() + ms
        const dec = new TextDecoder()
        while (Date.now() < end) {
            const t = sleep(end - Date.now()).then(() => ({ timeout: true }))
            const r = await Promise.race([reader.read(), t])
            if (r.timeout || r.done) break
            text += dec.decode(r.value, { stream: true })
            if (key === '?' && BANNER.test(text)) break
        }
    } finally {
        // After 'u' the device is gone, and these can throw.
        try { await reader.cancel() } catch (_e) { /* */ }
        try { reader.releaseLock(); writer.releaseLock(); await port.close() } catch (_e) { /* */ }
    }
    return text
}

/** The firmware version the banner gives, or null if it isn't the Megabank. */
async function readVersion(port) {
    const m = BANNER.exec(await talk(port, '?'))
    return m ? Number(m[1]) : null
}

async function connect() {
    if (!('serial' in navigator)) {
        log('This browser has no Web Serial: use desktop Chrome or Edge.', 'error')
        return
    }
    busy(true)
    try {
        const port = await navigator.serial.requestPort({ filters: [{ usbVendorId: RPI_VID }] })
        const v = await readVersion(port)
        if (v === null) {
            log('That port did not answer as the Megabank controller. Is it the TS-Pico? Pick the other one.', 'error')
            return
        }
        state.port = port
        state.installed = v
        $('installed').textContent = `Megabank controller v${v}`
        log(`Connected: Megabank controller v${v}.`, 'ok')
        if (state.fw && /^Release/.test(state.fw.label) && state.release?.version === v) {
            log('It already runs this release. Install it again only if you mean to.')
        }
    } catch (e) {
        if (e.name !== 'NotFoundError') log(`Connect: ${e.message}`, 'error')
    } finally {
        busy(false)
    }
}

/** After the install, find the console again and read the banner. */
async function check() {
    log('Waiting for the controller to restart...')
    for (let i = 0; i < 20; i++) {
        await sleep(1000)
        const ports = await navigator.serial?.getPorts?.() || []
        for (const p of ports) {
            if (p.getInfo().usbVendorId !== RPI_VID) continue
            try {
                const v = await readVersion(p)
                if (v !== null) {
                    $('installed').textContent = `Megabank controller v${v}`
                    log(`Done: the controller restarted and runs v${v}.`, 'ok')
                    return
                }
            } catch (_e) { /* not back yet, or someone else's port */ }
        }
    }
    log('Written, but the page could not reach the console afterwards. Connect again to check, or open it in a terminal (any key prints the version).', 'warn')
}

// ---------------------------------------------------------------------------
// Install
// ---------------------------------------------------------------------------

/** A handle on the boot ROM: WebUSB if it opens, else the drive. Called from
 *  a click, so the pickers are allowed. */
async function bootloader() {
    if (UsbBootsel.supported()) {
        const found = await UsbBootsel.find(6000)
        if (found) return found
        log('Pick "RP2350 Boot" in the browser\'s list.')
        try {
            return await UsbBootsel.request()
        } catch (e) {
            if (e.name === 'NotFoundError') throw new Error('no bootloader picked')
            log(`WebUSB could not open it (${e.message}); using the drive instead.`, 'warn')
        }
    }
    if (!DriveBootsel.supported()) throw new Error('this browser can reach neither the bootloader nor its drive')
    log('Pick the RP2350 drive in the folder picker.')
    return await DriveBootsel.pick()
}

async function install(viaConsole) {
    const fw = state.fw
    if (!fw) return
    busy(true)
    $('bar').hidden = true
    let boot = null
    try {
        if (viaConsole) {
            if (!state.port) {
                log('Connect to the board first, or use "It\'s already in BOOTSEL".', 'error')
                return
            }
            log('Asking the controller to restart into BOOTSEL...')
            await talk(state.port, 'u', 300)
            await sleep(1500)
        }
        // The click that started this has been used by the waits above in
        // some browsers; ask for a fresh one before a picker if we need it.
        boot = await UsbBootsel.find(viaConsole ? 6000 : 0)
        if (!boot) {
            $('pick').hidden = false
            await new Promise((res) => { $('pick').onclick = res })
            $('pick').hidden = true
            boot = await bootloader()
        }
        log(`Found ${boot.describe()}.`)

        if (boot.kind === 'usb') {
            // Without the console we can't tell the Megabank from a TS-Pico v3
            // (both RP2350s): look for the Megabank's banner in what's there.
            if (!viaConsole) {
                const now = await boot.read(fw.img.address, Math.max(fw.img.data.length, 128 * 1024))
                const blank = now.every((b) => b === 0xFF)
                if (!blank && !contains(now, 'Megabank controller') &&
                    !confirm('The firmware on this RP2350 is not the Megabank\'s. If it is a TS-Pico v3 card, this would replace its firmware. Write anyway?')) {
                    log('Stopped: nothing written.', 'warn')
                    await boot.close()
                    return
                }
            }
            log(`Writing ${fw.name}...`)
            await boot.write(fw.img, fw.name, progress)
            log('Written and read back.', 'ok')
            await boot.reboot()
        } else {
            if (!viaConsole && !confirm('Is this the Megabank\'s drive, not a TS-Pico v3 card\'s? Only one RP2350 should be in BOOTSEL.')) {
                log('Stopped: nothing written.', 'warn')
                return
            }
            log(`Writing ${fw.name} onto ${boot.describe()}...`)
            await boot.writeFile(fw.bytes, fw.name, progress)
            log('Written; the controller is restarting.', 'ok')
        }
        progress(1)
        if ('serial' in navigator) await check()
    } catch (e) {
        log(`Install: ${e.message}`, 'error')
        log('The controller is safe in BOOTSEL: run Install again ("It\'s already in BOOTSEL").', 'warn')
        if (boot) await boot.close()
    } finally {
        $('pick').hidden = true
        busy(false)
    }
}

// ---------------------------------------------------------------------------
if (!('serial' in navigator) && !('usb' in navigator) && !('showDirectoryPicker' in window)) {
    $('unsupported').hidden = false
}
wireFirmwareChoice()
$('connect').addEventListener('click', connect)
$('install').addEventListener('click', () => install(true))
$('install-bootsel').addEventListener('click', () => install(false))
refresh()
loadRelease()
