// Bundle-size gate for the two PWAs.
// Budgets apply to the gzipped size of the exported app in apps/<app>/out (every file that can be
// served to a phone, including self-hosted fonts, HTML, CSS, icons and JavaScript chunks).
// Set BUNDLE_BUDGET=gzip (default) or raw. Run `npm run build` first.
import { readdir, readFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { gzipSync } from 'node:zlib';
import path from 'node:path';

const APPS = [
  { name: 'household', dir: 'apps/household/out', limit: 1 * 1024 * 1024 },
  { name: 'collector', dir: 'apps/collector/out', limit: 2 * 1024 * 1024 },
];

const mode = process.env.BUNDLE_BUDGET === 'raw' ? 'raw' : 'gzip';

async function walk(dir) {
  const out = [];
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...(await walk(full)));
    else if (entry.isFile()) out.push(full);
  }
  return out;
}

function kb(bytes) {
  return `${(bytes / 1024).toFixed(1)} KB`;
}

function mb(bytes) {
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

let failed = false;
const rows = [];

for (const app of APPS) {
  if (!existsSync(app.dir)) {
    console.error(`[bundle] ${app.name}: ${app.dir} not found. Run "npm run build" first.`);
    failed = true;
    continue;
  }
  const files = await walk(app.dir);
  let raw = 0;
  let gzip = 0;
  const perFile = [];
  for (const file of files) {
    const data = await readFile(file);
    const gz = file.endsWith('.woff2') ? data.length : gzipSync(data, { level: 9 }).length;
    raw += data.length;
    gzip += gz;
    perFile.push({ file: path.relative(app.dir, file), raw: data.length, gzip: gz });
  }
  const actual = mode === 'raw' ? raw : gzip;
  const pass = actual <= app.limit;
  if (!pass) failed = true;
  perFile.sort((a, b) => (mode === 'raw' ? b.raw - a.raw : b.gzip - a.gzip));
  rows.push({ app, files: files.length, raw, gzip, actual, pass, top: perFile.slice(0, 5) });
}

for (const row of rows) {
  console.log(
    `[bundle] ${row.app.name.padEnd(9)} files=${String(row.files).padStart(3)} raw=${mb(row.raw)} gzip=${mb(row.gzip)} ` +
    `budget=${mb(row.app.limit)} (${mode}) -> ${row.pass ? 'PASS' : 'FAIL'}`,
  );
  for (const item of row.top) {
    console.log(`           ${mode === 'raw' ? kb(item.raw) : kb(item.gzip).padStart(9)}  ${item.file}`);
  }
}

if (rows.length === 0) {
  console.error('[bundle] No exported apps found.');
  process.exit(1);
}
if (failed) {
  console.error(`[bundle] Budget check failed (${mode}).`);
  process.exit(1);
}
console.log(`[bundle] All apps are within budget (${mode} size of exported app).`);
