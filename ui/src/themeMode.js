// Hosted pages share the lab preference on the same origin. A standalone
// visitor without a saved preference follows the device colour scheme.
export function followTheme(onChange = () => {}) {
  const media = matchMedia('(prefers-color-scheme: dark)');
  const root = document.documentElement;
  function apply() {
    let mode;
    try { mode = localStorage.getItem('hsc-theme'); } catch { /* storage blocked */ }
    const theme = ['dark', 'light'].includes(mode) ? mode : media.matches ? 'dark' : 'light';
    if (root.dataset.theme === theme) return;
    root.dataset.theme = theme;
    onChange();
  }
  media.addEventListener('change', apply);
  addEventListener('storage', apply);
  apply();
}
