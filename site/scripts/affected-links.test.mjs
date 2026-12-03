// Requires the locked site dependencies; uses the real Markdown/HTML resolver, not Next.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

test('resolution finds served plots and deleted links, not code samples or external links', t => {
  const cwd = mkdtempSync(join(tmpdir(), 'docs-links-'));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const write = (path, text) => writeFileSync(join(cwd, path), text);
  for (const path of ['site/scripts', 'docs/images', 'examples']) mkdirSync(join(cwd, path), { recursive: true });
  copyFileSync(new URL('./build.mjs', import.meta.url), join(cwd, 'site/scripts/build.mjs'));
  symlinkSync(fileURLToPath(new URL('../node_modules', import.meta.url)), join(cwd, 'site/node_modules'), 'dir');
  write('site/content.mjs', `export { internal, plot, repoUrl, source } from ${JSON.stringify(new URL('../content.mjs', import.meta.url).href)};
export const pages = [{ lang: 'en', file: 'docs/index.md', slug: 'index', url: '/en/' }];`);
  write('docs/index.md', `# Example
![served][plot]

[plot]: images/seen%2Epng

<a href="../examples/seen.py">Source</a>

\`[sample](images/unseen.png)\` and [external](https://example.com/examples/unseen.py)`);
  write('docs/images/seen.png', '');
  write('examples/seen.py', '');
  const git = (...args) => execFileSync('git', args, { cwd });
  git('init', '-q');
  git('add', '--', 'docs', 'examples');
  function referenced(...targets) {
    write('targets.json', JSON.stringify(targets));
    return JSON.parse(execFileSync(process.execPath, ['site/scripts/build.mjs', '--check-targets', 'targets.json'], { cwd, encoding: 'utf8' }));
  }
  assert.equal(referenced('docs/images/seen.png'), true);
  assert.equal(referenced('docs/images/unseen.png', 'examples/unseen.py'), false);
  git('rm', '--cached', '--', 'examples/seen.py');
  assert.equal(referenced('examples/seen.py'), true);
});
