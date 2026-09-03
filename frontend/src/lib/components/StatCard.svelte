<script lang="ts">
  let { label, value, sub }: {
    label: string;
    value: string | number;
    sub?: string;
  } = $props();
</script>

<div class="stat-card">
  <div class="stat-label">{label}</div>
  <div class="stat-value">{value}</div>
  {#if sub}
    <div class="stat-sub">{sub}</div>
  {/if}
</div>
