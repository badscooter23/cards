import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

async function withPreview(stats, run) {
  const server = spawn(process.execPath, [fileURLToPath(new URL('../preview.mjs', import.meta.url))], {
    env: { ...process.env, SOLODECK_PORT: '0', SOLODECK_PREVIEW_STATS: stats },
    stdio: ['ignore', 'pipe', 'inherit']
  });
  const stopped = once(server, 'exit');
  try {
    for await (const line of createInterface({ input: server.stdout })) {
      if (!line.startsWith('SoloDeck preview: ')) continue;
      const url = new URL('/api', line.slice('SoloDeck preview: '.length));
      return await run(async (command, payload = {}) => {
        const response = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ command, payload }),
          signal: AbortSignal.timeout(60000)
        });
        const result = await response.json();
        assert.ok(result.ok, result.error);
        return result.value;
      });
    }
    assert.fail('Preview stopped before listening');
  } finally {
    server.kill('SIGTERM');
    await stopped;
  }
}

test('Save & Exit and graceful server shutdown both survive a restart', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'solodeck-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const stats = join(dir, 'results.tsv');
  const deal = { game_id: 'spider-2', seed: '18446744073709551615' };
  let before, after, saved;
  await withPreview(stats, async invoke => {
    before = await invoke('new_game', deal);
    after = await invoke('action', { kind: 'draw' });
    saved = await invoke('save_exit');
    assert.equal(saved.seed, deal.seed);
  });
  await withPreview(stats, async invoke => {
    assert.deepEqual(await invoke('checkpoint'), saved);
    assert.deepEqual((await invoke('resume')).tableau, after.tableau);
    assert.equal(await invoke('checkpoint'), null);
    assert.equal((await invoke('stats')).overall.played, 0);
    // Leave the resumed deal open as the server shuts down.
  });
  await withPreview(stats, async invoke => {
    const restored = await invoke('resume');
    assert.equal(restored.moves, 1);
    assert.equal(restored.game_id, deal.game_id);
    assert.deepEqual((await invoke('undo')).tableau, before.tableau);
    await invoke('exit');
    await invoke('exit');
    assert.equal(await invoke('checkpoint'), null);
    assert.equal((await invoke('stats')).overall.abandoned, 1);
  });
});
