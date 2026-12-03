import { execFileSync, spawnSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { internal, pages, plot, source } from '../content.mjs';

const published = new Set(pages.map(({ file }) => file));

// Input is git diff --name-status -z --no-renames: a rename has both D and A.
export function classify(diff) {
  const fields = diff.split('\0');
  if (fields.pop() !== '' || fields.length % 2) return { mode: 'build' };
  const targets = [];
  for (let i = 0; i < fields.length; i += 2) {
    const status = fields[i], file = fields[i + 1];
    if (!['A', 'D', 'M', 'T'].includes(status) || !file || file.startsWith('site/') ||
        published.has(file) || file === '.github/workflows/docs.yml') return { mode: 'build' };
    if (!internal.test(file) && (plot.test(file) || (status !== 'M' && source.test(file)))) {
      targets.push(file);
    }
  }
  return targets.length ? { mode: 'targets', targets } : { mode: 'skip' };
}

export function select(event, published, cwd, forced = false) {
  // checkout leaves HEAD at the event's synthetic merge, not the moving base branch.
  const base = event === 'pull_request' ? 'HEAD^1' : published;
  if (event !== 'pull_request' && (event !== 'push' || !/^[a-f\d]{40}$/.test(base) || /^0+$/.test(base))) {
    return { mode: 'build' };
  }
  try {
    // An out-of-order run must not roll back an already deployed descendant.
    // A deliberate branch rewind, on the other hand, needs the real tree diff.
    if (event === 'push' && !forced &&
        spawnSync('git', ['merge-base', '--is-ancestor', 'HEAD', base], { cwd }).status === 0) {
      return { mode: 'skip' };
    }
    const diff = execFileSync('git', ['diff', '--no-renames', '--no-ext-diff', '--name-status', '-z', base, 'HEAD', '--'], {
      cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'],
    });
    return classify(diff);
  } catch {
    console.error('Cannot compare the event commits; building documentation.');
    return { mode: 'build' };
  }
}

if (fileURLToPath(import.meta.url) === process.argv[1]) {
  const { mode, targets } = select(process.env.GITHUB_EVENT_NAME, process.env.PUBLISHED_SHA,
    undefined, process.env.FORCED_PUSH === 'true');
  if (targets) writeFileSync(process.argv[2], JSON.stringify(targets));
  console.log(mode);
}
