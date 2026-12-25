// Builds all 4 EcoChain Next.js static exports into one dist/ folder for a single Vercel project:
//   /            -> apps/landing
//   /household/  -> apps/household
//   /collector/  -> apps/collector
//   /portal/     -> apps/portal
//
// Set NEXT_PUBLIC_API_URL to your deployed Render API URL (e.g. https://ecochain-api.onrender.com/api/v1).
// Site URL defaults to Vercel's VERCEL_PROJECT_PRODUCTION_URL / VERCEL_URL when NEXT_PUBLIC_SITE_URL is unset.
import { execSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';

const ROOT = process.cwd();
const DIST = path.join(ROOT, 'dist');

function resolveSiteUrl() {
  const explicit = (process.env.NEXT_PUBLIC_SITE_URL || process.env.NEXT_PUBLIC_LANDING_URL || '').trim();
  if (explicit) return explicit.replace(/\/+$/, '');
  const vercelHost = (process.env.VERCEL_PROJECT_PRODUCTION_URL || process.env.VERCEL_URL || '').trim();
  if (vercelHost) return `https://${vercelHost.replace(/^https?:\/\//, '').replace(/\/+$/, '')}`;
  return 'http://localhost:3003';
}

const siteUrl = resolveSiteUrl();
const apiUrl = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1').trim().replace(/\/+$/, '');

const sharedEnv = {
  ...process.env,
  NEXT_TELEMETRY_DISABLED: '1',
  NEXT_PUBLIC_API_URL: apiUrl,
  NEXT_PUBLIC_SITE_URL: siteUrl,
  NEXT_PUBLIC_LANDING_URL: siteUrl,
  NEXT_PUBLIC_HOUSEHOLD_URL: `${siteUrl}/household`,
  NEXT_PUBLIC_COLLECTOR_URL: `${siteUrl}/collector`,
  NEXT_PUBLIC_PORTAL_URL: `${siteUrl}/portal`,
};

console.log(`[build:vercel] SITE_URL=${siteUrl}`);
console.log(`[build:vercel] API_URL=${apiUrl}`);

rmSync(DIST, { recursive: true, force: true });
mkdirSync(DIST, { recursive: true });

const APPS = [
  { name: 'landing', workspace: '@eco/landing', basePath: '', outDir: 'apps/landing/out', target: DIST, isPwa: false },
  { name: 'household', workspace: '@eco/household', basePath: '/household', outDir: 'apps/household/out', target: path.join(DIST, 'household'), isPwa: true },
  { name: 'collector', workspace: '@eco/collector', basePath: '/collector', outDir: 'apps/collector/out', target: path.join(DIST, 'collector'), isPwa: true },
  { name: 'portal', workspace: '@eco/portal', basePath: '/portal', outDir: 'apps/portal/out', target: path.join(DIST, 'portal'), isPwa: false },
];

for (const app of APPS) {
  console.log(`\n[build:vercel] Building ${app.name} (basePath="${app.basePath || '/'}")...`);
  execSync(`npm run build -w ${app.workspace}`, {
    cwd: ROOT,
    stdio: 'inherit',
    env: { ...sharedEnv, NEXT_PUBLIC_BASE_PATH: app.basePath },
  });
  const src = path.join(ROOT, app.outDir);
  if (!existsSync(src)) {
    throw new Error(`Expected export folder not found: ${src}`);
  }
  mkdirSync(app.target, { recursive: true });
  cpSync(src, app.target, { recursive: true });

  if (app.isPwa && app.basePath) {
    patchManifest(path.join(app.target, 'manifest.webmanifest'), app.basePath);
    patchServiceWorker(path.join(app.target, 'sw.js'), app.basePath);
  }
}

// @eco/ui/fonts.css references url(/fonts/...); make sure root /fonts exists for all sub-apps.
const uiFonts = path.join(ROOT, 'packages/ui/src/fonts');
if (existsSync(uiFonts)) {
  cpSync(uiFonts, path.join(DIST, 'fonts'), { recursive: true });
}

console.log('\n[build:vercel] Done! Combined output ready in ./dist');

function patchManifest(filePath, basePath) {
  if (!existsSync(filePath)) return;
  const manifest = JSON.parse(readFileSync(filePath, 'utf8'));
  if (typeof manifest.start_url === 'string' && manifest.start_url.startsWith('/')) {
    manifest.start_url = `${basePath}${manifest.start_url}`;
  }
  manifest.scope = `${basePath}/`;
  if (Array.isArray(manifest.icons)) {
    manifest.icons = manifest.icons.map((icon) => ({
      ...icon,
      src: typeof icon.src === 'string' && icon.src.startsWith('/') ? `${basePath}${icon.src}` : icon.src,
    }));
  }
  writeFileSync(filePath, JSON.stringify(manifest, null, 2) + '\n', 'utf8');
}

function patchServiceWorker(filePath, basePath) {
  if (!existsSync(filePath)) return;
  let code = readFileSync(filePath, 'utf8');
  code = code.replace(/const SHELL = \[([^\]]*)\];/, (_, inner) => {
    const updated = inner.replace(/'(\/[^']*)'/g, `'${basePath}$1'`);
    return `const SHELL = [${updated}];`;
  });
  code = code.replace("caches.match('/home/')", `caches.match('${basePath}/home/')`);
  writeFileSync(filePath, code, 'utf8');
}
