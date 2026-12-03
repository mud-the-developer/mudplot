import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { classify, select } from './affected.mjs';

const change = (status, file) => `${status}\0${file}\0`;

test('published manifest pages, site inputs and the Pages workflow select a build', () => {
  for (const file of ['SECURITY.ko.md', 'docs/SCIENTIFIC_QUALITY.md', 'examples/README.md',
    'site/app/global.css', 'site/package-lock.json', '.github/workflows/docs.yml']) {
    assert.equal(classify(change('M', file)).mode, 'build', file);
  }
  assert.equal(classify(change('D', 'docs/GUIDE.md') + change('A', 'moved.md')).mode, 'build');
});

test('code bodies, unpublished notes, internal evidence and unrelated renames skip', () => {
  const files = ['scripts/a.py', 'examples/publication_showcase.py', 'README.md', 'schemas/x.json',
    'docs/unpublished.md', 'mudplot-editor/src/main.rs', 'a\nsite/content.mjs'];
  const diff = files.map(file => change('M', file)).join('') + change('A', 'scripts/review_evidence/a.py') +
    change('M', 'docs/images/review_evidence/a.png') + change('D', 'old.txt') + change('A', 'new.txt');
  assert.deepEqual(classify(diff), { mode: 'skip' });
});

test('plot contents and source additions, deletions and type changes require a link check', () => {
  const targets = ['docs/images/plots/line.mplot.json', 'docs/images/pandas_demo.png',
    'examples/old.py', 'scripts/new.py', 'mudplot/some/module.py', 'dashboard/README.ko.md'];
  const statuses = ['M', 'D', 'D', 'A', 'T', 'D'];
  assert.deepEqual(classify(targets.map((p, i) => change(statuses[i], p)).join('')), { mode: 'targets', targets });
});

test('manual dispatch, unavailable comparisons and malformed diff records build', () => {
  assert.equal(select('workflow_dispatch').mode, 'build');
  for (const before of ['', '0'.repeat(40), '1'.repeat(40)]) assert.equal(select('push', before).mode, 'build');
  assert.equal(classify('M\0docs/GUIDE.md').mode, 'build');
});

test('use the deployed tree across skipped pushes and the merge first parent on PRs', t => {
  const cwd = mkdtempSync(join(tmpdir(), 'docs-diff-'));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const git = (...args) => execFileSync('git', args, { cwd, encoding: 'utf8' }).trim();
  git('init', '--quiet', '--initial-branch=main');
  git('config', 'user.name', 'Test');
  git('config', 'user.email', 'test@example.invalid');
  const commitFile = (file, text) => {
    writeFileSync(join(cwd, file), text);
    git('add', '--', file);
    git('-c', 'commit.gpgsign=false', 'commit', '-qm', text);
  };
  commitFile('other.txt', 'initial');
  const before = git('rev-parse', 'HEAD');
  git('branch', 'topic');
  commitFile('CHANGELOG.md', 'published only on main');
  git('checkout', '-q', 'topic');
  commitFile('other.txt', 'code only on topic');
  git('checkout', '-q', 'main');
  git('-c', 'commit.gpgsign=false', 'merge', '--no-ff', '-qm', 'synthetic merge', 'topic');
  assert.equal(select('pull_request', before, cwd).mode, 'skip');
  assert.equal(select('push', before, cwd).mode, 'build');
  assert.equal(select('push', git('rev-parse', 'HEAD^1'), cwd).mode, 'skip');
  const deployed = git('rev-parse', 'HEAD');
  git('checkout', '-q', '--detach', before);
  assert.equal(select('push', deployed, cwd).mode, 'skip');
  assert.equal(select('push', deployed, cwd, true).mode, 'build');
});
