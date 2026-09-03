<script lang="ts">
  import '../app.css';
  import Icon from '$lib/components/Icon.svelte';

  let { children } = $props();
</script>

<div class="app-shell">
  <main class="main-content" style="max-width: 1400px; margin: 0 auto; padding: 24px;">
    {@render children()}
  </main>
</div>
