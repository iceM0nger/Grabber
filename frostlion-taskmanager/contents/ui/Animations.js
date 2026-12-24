// [FL-SHELL-TASKS] Which animated icon belongs to which application.
.pragma library

// Sheets are contents/icons/<art>.png: 24 frames of 128 px, 6 x 4 cells, 12 per second.
// "network" and "volume" have no fixed art: they follow the real device state.
const catalog = [
    { id: "spectacle", name: "Spectacle lens", apps: ["org.kde.spectacle"] },
    { id: "network", name: "Network (cable or Wi-Fi)", apps: ["kcm_networkmanagement", "org.kde.plasma.networkmanagement"] },
    { id: "volume", name: "Volume waves", apps: ["kcm_pulseaudio", "org.kde.plasma.volume", "org.pulseaudio.pavucontrol", "pavucontrol"] },
    { id: "zen-ripple", name: "Zen water ripple", apps: ["zen", "zen-browser", "zen-twilight", "app.zen_browser.zen"] },
    { id: "zen-orbit", name: "Zen ice orbit", apps: [] }
]

const none = "none"

// The desktop ID in lower case, without its folder, scheme or ".desktop".
function key(id) {
    const text = String(id || "").split("?")[0]
    if (text.startsWith("preferred:")) return ""
    return text.split(/[/:]/).pop().toLowerCase().replace(/\.desktop$/, "")
}

function keys(url, appId) {
    return [key(url), key(appId)].filter(k => k.length > 0)
}

function find(id) {
    return catalog.find(a => a.id === id) || null
}

function automatic(url, appId) {
    for (const k of keys(url, appId)) {
        const match = catalog.find(a => a.apps.includes(k))
        if (match) return match.id
    }
    return ""
}

// The user's choice for this application: an animation, "none", or "" for automatic.
function chosen(choices, url, appId) {
    for (const k of keys(url, appId)) {
        const entry = Array.from(choices || []).find(c => String(c).startsWith(k + "="))
        if (entry) return String(entry).slice(k.length + 1)
    }
    return ""
}

function resolve(choices, url, appId) {
    const pick = chosen(choices, url, appId)
    if (pick === none) return ""
    return find(pick) ? pick : automatic(url, appId)
}

function withChoice(choices, url, appId, pick) {
    const ks = keys(url, appId)
    const rest = Array.from(choices || []).filter(c => !ks.some(k => String(c).startsWith(k + "=")))
    if (pick && ks.length) rest.push(ks[0] + "=" + pick)
    return rest
}
