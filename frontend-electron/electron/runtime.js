const { app } = require('electron')

// 开发态判定只有一个产地。
//
// `electron .` 从源码启动时 `process.defaultApp === true`；打包后的应用没有这个标记。
// ⚠️ 不能只信 `app.isPackaged`：实测 Electron 33.4.11 / Windows 下直接 `electron .`
// 它也会返回 true，于是开发态会去加载 dist/、找 resources/backend（表现为
// "改了前端没反应"和"后端永远起不来"）。两者取并集才是可靠判据。
const isDev = Boolean(process.defaultApp) || !app.isPackaged

module.exports = { isDev, isPackaged: !isDev }
