const fs = require('node:fs')
const path = require('node:path')

const includePython = process.env.FISH_EMBED_PYTHON && fs.existsSync(path.resolve(process.env.FISH_EMBED_PYTHON))
const extraResources = [
  { from: 'resources/backend', to: 'backend' },
]
if (includePython) extraResources.push({ from: 'resources/python', to: 'python' })

module.exports = {
  appId: 'com.fishharness.desktop',
  productName: 'Fish Harness',
  copyright: 'Copyright © 2026 Fish Harness contributors',
  directories: { output: 'release', buildResources: 'build' },
  files: ['dist/**/*', 'electron/**/*', 'package.json'],
  extraResources,
  asar: true,
  mac: {
    target: ['dmg', 'zip'],
    icon: 'build/icon.icns',
    category: 'public.app-category.developer-tools',
    hardenedRuntime: true,
    gatekeeperAssess: false,
    entitlements: 'build/entitlements.mac.plist',
    entitlementsInherit: 'build/entitlements.mac.plist',
  },
  win: {
    target: ['nsis'],
    icon: 'build/icon.ico',
  },
  linux: {
    target: ['AppImage', 'deb'],
    category: 'Development',
    icon: 'build/icons',
  },
  nsis: {
    oneClick: false,
    allowToChangeInstallationDirectory: true,
  },
}
