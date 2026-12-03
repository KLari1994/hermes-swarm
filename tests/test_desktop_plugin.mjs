import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const pluginPath = path.resolve(__dirname, '../desktop/plugin.js')
const source = fs.readFileSync(pluginPath, 'utf8')

test('desktop/plugin.js imports only allowed Hermes SDK & React specifiers', () => {
  const importRe = /^\s*import\s+[\s\S]*?\s+from\s+['"]([^'"]+)['"]/gm
  const allowed = new Set(['@hermes/plugin-sdk', 'react', 'react/jsx-runtime'])
  const found = []
  let m
  while ((m = importRe.exec(source)) !== null) {
    found.push(m[1])
    assert.ok(allowed.has(m[1]), `Forbidden import specifier: ${m[1]}`)
  }
  assert.ok(found.includes('@hermes/plugin-sdk'), 'Must import @hermes/plugin-sdk')
  assert.ok(found.includes('react'), 'Must import react')
})

test('desktop/plugin.js stays clean of forbidden desktop surface patterns', () => {
  const forbidden = [
    ['eval', /(?<![\w$.])eval\(/],
    ['new Function', /\bnew\s+Function\(/],
    ['script tag', /<script\b/i],
    ['createElement script', /createElement\(\s*['"]script['"]\s*\)/],
    ['prototype patch', /\.prototype\.[\w$]+\s*=[^=]/],
    ['hardcoded hex color', /#[0-9a-fA-F]{6}\b/],
  ]
  for (const [label, re] of forbidden) {
    assert.equal(re.test(source), false, `Found forbidden pattern (${label}) in desktop/plugin.js`)
  }
})

test('desktop/plugin.js parses as valid ES module and exports id + register() + Pixel Nous Girl sprite', () => {
  assert.match(source, /export\s+default\s*\{/)
  assert.match(source, /id:\s*PLUGIN_ID/)
  assert.match(source, /register\s*\(\s*ctx\s*\)/)
  assert.match(source, /registerSettingsPage/)
  assert.match(source, /ROUTES_AREA/)
  assert.match(source, /SIDEBAR_NAV_AREA/)
  assert.match(source, /PANES_AREA/)
  assert.match(source, /model\.options/)
  assert.match(source, /function\s+NousGirlSprite/)
  assert.match(source, /function\s+PixelSwarmStage/)
  assert.match(source, /function\s+HandoffGraphView/)
  assert.match(source, /function\s+ProgressReelPanel/)
  assert.match(source, /const\s+ACCESSORY_GRIDS/)
  assert.match(source, /session\.create/)
  assert.match(source, /prompt\.submit/)
  assert.equal(source.includes('🐝'), false, 'No bee emoji in desktop/plugin.js')
})
