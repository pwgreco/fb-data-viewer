<script lang="ts">
  import Gallery from './routes/Gallery.svelte';
  import Messages from './routes/Messages.svelte';
  import Search from './routes/Search.svelte';
  import StatusPage from './routes/Status.svelte';
  import { route } from './lib/router.svelte';
  import { app } from './lib/status.svelte';

  const tabs = [
    { path: '/gallery', label: 'Gallery' },
    { path: '/messages', label: 'Messages' },
    { path: '/search', label: 'Search' },
    { path: '/status', label: 'Status' },
  ];

  let section = $derived('/' + (route.path.split('/')[1] ?? 'gallery'));
  let job = $derived(app.status?.index);
</script>

<div class="shell">
  <header>
    <span class="brand">FB Data Viewer</span>
    <nav>
      {#each tabs as t (t.path)}
        <a href={'#' + t.path} class:active={section === t.path}>{t.label}</a>
      {/each}
    </nav>
    <div class="spacer"></div>
    {#if job?.running}
      <a class="busy" href="#/status" title={job.detail}>
        <span class="dot"></span>
        {job.phase}{#if job.total && job.phase !== 'dedupe'}&nbsp;{job.done}/{job.total}{/if}
      </a>
    {:else if job?.error}
      <a class="busy err" href="#/status">indexing failed</a>
    {/if}
    {#if app.error}<span class="busy err">server unreachable</span>{/if}
  </header>
  <main>
    {#if section === '/messages'}
      <Messages />
    {:else if section === '/search'}
      <Search />
    {:else if section === '/status'}
      <StatusPage />
    {:else}
      <Gallery />
    {/if}
  </main>
</div>

<style>
  .shell {
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  header {
    display: flex;
    align-items: center;
    gap: 20px;
    padding: 0 16px;
    height: 52px;
    border-bottom: 1px solid var(--line);
    background: var(--panel);
    flex-shrink: 0;
  }
  .brand {
    font-weight: 650;
    letter-spacing: 0.2px;
  }
  nav {
    display: flex;
    gap: 4px;
  }
  nav a {
    color: var(--muted);
    padding: 6px 12px;
    border-radius: 8px;
  }
  nav a:hover {
    color: var(--text);
    text-decoration: none;
    background: var(--panel-2);
  }
  nav a.active {
    color: var(--text);
    background: var(--panel-2);
  }
  .spacer {
    flex: 1;
  }
  .busy {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
  }
  .busy.err {
    color: var(--danger);
  }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--accent);
    animation: pulse 1.2s infinite ease-in-out;
  }
  @keyframes pulse {
    50% {
      opacity: 0.3;
    }
  }
  main {
    flex: 1;
    min-height: 0;
  }
</style>
