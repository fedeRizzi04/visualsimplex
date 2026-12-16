// Builds the Python wheels the browser installs and records where they are in src/runtime/wheels.json.
//
// The wheels go in a directory named after their content, because their filenames only change at a version bump: at a
// fixed URL the browser could keep serving a cached wheel to a newer frontend. The frontend imports wheels.json, so
// the paths are part of the bundle itself and each build can only ever load the wheels it was built with.

import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const webRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const workspaceRoot = resolve(webRoot, '..')
const outputDirectory = join(webRoot, 'public', 'wheels')
const manifestPath = join(webRoot, 'src', 'runtime', 'wheels.json')

function findWheel(prefix) {
  const matches = readdirSync(outputDirectory).filter((name) => name.startsWith(prefix) && name.endsWith('.whl'))
  if (matches.length !== 1) {
    throw new Error(`expected exactly one ${prefix}*.whl in ${outputDirectory}, found ${matches.length}`)
  }
  return matches[0]
}

rmSync(outputDirectory, { recursive: true, force: true })
mkdirSync(outputDirectory, { recursive: true })

execFileSync('uv', ['build', '--all-packages', '--wheel', '--out-dir', outputDirectory], {
  cwd: workspaceRoot,
  stdio: 'inherit',
})

const library = findWheel('visualsimplex-')
const bridge = findWheel('visualsimplex_bridge-')

const hash = createHash('sha256')
for (const wheel of [library, bridge]) hash.update(readFileSync(join(outputDirectory, wheel)))
const version = hash.digest('hex').slice(0, 12)

mkdirSync(join(outputDirectory, version))
for (const wheel of [library, bridge]) renameSync(join(outputDirectory, wheel), join(outputDirectory, version, wheel))

// Paths are relative to the root the app is served from.
const manifest = {
  library: `wheels/${version}/${library}`,
  bridge: `wheels/${version}/${bridge}`,
}
writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`)

console.log(`wheels ready: ${manifest.library}, ${manifest.bridge}`)
