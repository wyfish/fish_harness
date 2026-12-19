#!/usr/bin/env node
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const APP_ROOT = path.resolve(__dirname, '..')
const REPO_ROOT = path.resolve(APP_ROOT, '..', '..')
const SRC = path.join(REPO_ROOT, 'src', 'fish_harness')
const DEST_ROOT = path.join(APP_ROOT, 'resources')
const BACKEND_DEST = path.join(DEST_ROOT, 'backend', 'src', 'fish_harness')

function copyTree(from, to) {
  fs.rmSync(to, { recursive: true, force: true })
  fs.mkdirSync(path.dirname(to), { recursive: true })
  fs.cpSync(from, to, {
    recursive: true,
    filter: (src) => !src.includes('__pycache__') && !src.endsWith('.pyc'),
  })
}

copyTree(SRC, BACKEND_DEST)
console.log(`staged backend: ${path.relative(REPO_ROOT, BACKEND_DEST)}`)

const embed = process.env.FISH_EMBED_PYTHON
if (embed) {
  let source = path.resolve(embed)
  if (fs.existsSync(path.join(source, 'bin', 'python3'))) {
    // already a runtime root
  } else if (fs.existsSync(source) && fs.statSync(source).isFile()) {
    source = path.resolve(source, '..', '..')
  }
  const bin = process.platform === 'win32' ? path.join(source, 'python.exe') : path.join(source, 'bin', 'python3')
  if (!fs.existsSync(bin)) {
    console.error(`FISH_EMBED_PYTHON does not point to a usable python runtime: ${embed}`)
    process.exit(1)
  }
  const pythonDest = path.join(DEST_ROOT, 'python')
  fs.rmSync(pythonDest, { recursive: true, force: true })
  fs.cpSync(source, pythonDest, { recursive: true, verbatimSymlinks: true })
  console.log(`staged python runtime: ${path.relative(REPO_ROOT, pythonDest)}`)
}

const builderBuild = path.join(APP_ROOT, 'build')
fs.mkdirSync(builderBuild, { recursive: true })
const entitlements = path.join(builderBuild, 'entitlements.mac.plist')
if (!fs.existsSync(entitlements)) {
  fs.writeFileSync(entitlements, `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>com.apple.security.automation.apple-events</key>
  <true/>
</dict>
</plist>
`)
}
