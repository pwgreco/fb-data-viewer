<script lang="ts">
  import { get, fmtDate, type Thread } from '../lib/api';
  import ThreadView from '../lib/ThreadView.svelte';
  import { route } from '../lib/router.svelte';
  import { app } from '../lib/status.svelte';

  let threads = $state<Thread[]>([]);
  let owner = $state<string | null>(null);
  let filter = $state('');
  let folder = $state('all');
  let loaded = $state(false);

  $effect(() => {
    void app.version;
    get<{ owner: string | null; threads: Thread[] }>('/api/threads').then((r) => {
      threads = r.threads;
      owner = r.owner;
      loaded = true;
    });
  });

  let folders = $derived([...new Set(threads.map((t) => t.folder))].sort());
  let shown = $derived.by(() => {
    const f = filter.trim().toLowerCase();
    return threads.filter(
      (t) =>
        (folder === 'all' || t.folder === folder) &&
        (!f ||
          (t.title ?? '').toLowerCase().includes(f) ||
          t.participants.some((p) => p.toLowerCase().includes(f))),
    );
  });

  let selectedId = $derived(Number(route.path.split('/')[2]) || null);
  let focus = $derived(Number(route.params.get('m')) || null);

  function label(t: Thread): string {
    if (t.title) return t.title;
    const others = t.participants.filter((p) => p !== owner);
    return others.join(', ') || 'Conversation';
  }
</script>

<div class="messages">
  <aside>
    <div class="tools">
      <input placeholder="Filter conversations" bind:value={filter} aria-label="Filter" />
      {#if folders.length > 1}
        <select bind:value={folder} aria-label="Folder">
          <option value="all">All folders</option>
          {#each folders as f (f)}<option value={f}>{f.replaceAll('_', ' ')}</option>{/each}
        </select>
      {/if}
    </div>
    <div class="list">
      {#each shown as t (t.id)}
        <a class="thread" class:active={t.id === selectedId} href="#/messages/{t.id}">
          <div class="row">
            <span class="title">{label(t)}</span>
            <span class="muted small">{fmtDate(t.last_ts)}</span>
          </div>
          <div class="muted small">
            {t.count.toLocaleString()} messages{#if t.participants.length > 2}
              · {t.participants.length} people{/if}{#if t.folder !== 'inbox'}
              · {t.folder.replaceAll('_', ' ')}{/if}
          </div>
        </a>
      {:else}
        <p class="muted pad">{loaded ? 'No conversations.' : 'Loading…'}</p>
      {/each}
    </div>
  </aside>
  <section>
    {#if selectedId}
      {#key selectedId}
        <ThreadView threadId={selectedId} {focus} {owner} />
      {/key}
    {:else}
      <div class="empty">Pick a conversation.</div>
    {/if}
  </section>
</div>

<style>
  .messages {
    display: flex;
    height: 100%;
  }
  aside {
    width: 320px;
    flex-shrink: 0;
    display: flex;
    flex-direction: column;
    border-right: 1px solid var(--line);
    background: var(--panel);
  }
  .tools {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 12px;
    border-bottom: 1px solid var(--line);
  }
  .list {
    flex: 1;
    overflow-y: auto;
  }
  .thread {
    display: block;
    padding: 10px 14px;
    color: var(--text);
    border-bottom: 1px solid #ffffff08;
  }
  .thread:hover {
    background: var(--panel-2);
    text-decoration: none;
  }
  .thread.active {
    background: var(--panel-2);
    box-shadow: inset 3px 0 var(--accent);
  }
  .row {
    display: flex;
    justify-content: space-between;
    gap: 8px;
  }
  .title {
    font-weight: 550;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .small {
    font-size: 12px;
    white-space: nowrap;
  }
  .pad {
    padding: 14px;
  }
  section {
    flex: 1;
    min-width: 0;
  }
</style>
