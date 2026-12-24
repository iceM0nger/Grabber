.pragma library

const grabber = "applications:io.github.snippy.Grabber.desktop"

function initial(existing, fallback, before) {
    const pins = Array.from(existing.length ? existing : fallback)
    if (!pins.some(url => String(url).split("/").pop().split(":").pop() === "io.github.snippy.Grabber.desktop")) {
        const pos = before ? pins.indexOf(before) : -1
        pins.splice(pos < 0 ? pins.length : pos, 0, grabber)
    }
    return pins
}
