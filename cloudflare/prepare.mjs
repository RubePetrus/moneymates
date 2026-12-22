import { execFileSync } from 'node:child_process';
import { cpSync, copyFileSync } from 'node:fs';
import { extname } from 'node:path';

// Pywrangler requires an isolated project without Flask's local requirements.txt.
// It reads the compatibility date and flags from the same config as Wrangler.
copyFileSync('wrangler.jsonc', 'cloudflare/wrangler.jsonc');
execFileSync('uvx', ['--python', '3.12', '--from', 'workers-py==1.17.10', 'pywrangler', 'sync'],
  { cwd: 'cloudflare', stdio: 'inherit' });
cpSync('cloudflare/python_modules', 'python_modules', { recursive: true });

// Keep the Worker module root separate from local databases, secrets and tests.
cpSync('app', 'cloudflare/src/app', {
  recursive: true,
  filter: path => ['', '.py', '.html', '.png'].includes(extname(path))
});
cpSync('app/static', 'cloudflare/public/static', { recursive: true });
