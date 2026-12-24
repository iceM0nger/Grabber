.pragma library
.import org.kde.taskmanager 0.1 as Tasks

function identity(ids) {
    return ids && ids.length === 1 && ids[0] ? String(ids[0]) : ""
}

// A QModelIndex names a position. Never retain one across a pointer gesture.
function each(tasks, row, visit) {
    if (row < 0 || row >= tasks.rowCount()) return
    const parent = tasks.makeModelIndex(row)
    const group = tasks.data(parent, Tasks.AbstractTasksModel.IsGroupParent)
    const count = group ? tasks.rowCount(parent) : 1
    for (let i = 0; i < count; ++i) {
        const idx = group ? tasks.makeModelIndex(row, i) : parent
        if (!tasks.data(idx, Tasks.AbstractTasksModel.IsWindow)
            || tasks.data(idx, Tasks.AbstractTasksModel.IsGroupParent)) continue
        const id = identity(tasks.data(idx, Tasks.AbstractTasksModel.WinIdList))
        if (id) visit(idx, id, i)
    }
}

function request(tasks, row, id, close) {
    if (!id) return false
    let target = null
    let matches = 0
    each(tasks, row, (idx, key) => {
        if (key === id) {
            target = idx
            ++matches
        }
    })
    if (matches !== 1) return false
    if (close) {
        if (!tasks.data(target, Tasks.AbstractTasksModel.IsClosable)) return false
        tasks.requestClose(target)
    } else {
        tasks.requestActivate(target)
    }
    return true
}

function entries(tasks, row, app) {
    const result = []
    each(tasks, row, (idx, id, i) => {
        const title = String(tasks.data(idx, Qt.DisplayRole) || "")
        // KWin exclusion is authoritative. Also avoid known private browser titles
        // even when a browser has not marked its window as excluded.
        const excluded = tasks.data(idx, Tasks.AbstractTasksModel.IsExcludedFromCapture) !== false
        const privateTitle = /private|incognito|приват|инкогнито|поверител|частно сърфиране|privat|privé|privad|匿名|プライベート|隐私|無痕/i.test(title)
        result.push({
            key: id,
            label: privateTitle ? app + " · Private window" : title || app,
            ordinal: i + 1,
            current: !!tasks.data(idx, Tasks.AbstractTasksModel.IsActive),
            closable: !!tasks.data(idx, Tasks.AbstractTasksModel.IsClosable),
            preview: !excluded && !privateTitle && !!title && id !== "0"
        })
    })
    return result
}
