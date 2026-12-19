import { ic } from './icons.js';

export function mountTheme(label) {
  const media = matchMedia('(prefers-color-scheme: light)');
  const select = label.querySelector('select');
  try { select.value = localStorage.getItem('hsc-theme') ?? 'dark'; } catch { select.value = 'dark'; }
  if (!select.value) select.value = 'dark';
  const apply = () => {
    const mode = select.value;
    document.documentElement.dataset.theme = mode === 'auto' ? (media.matches ? 'light' : 'dark') : mode;
    label.querySelector('span').innerHTML = ic({ auto: 'auto', light: 'sun', dark: 'moon' }[mode]);
    label.dataset.hint = 'Theme · ' + select.selectedOptions[0].text;
    window.dispatchEvent(new Event('themechange'));
  };
  select.onchange = () => {
    try { localStorage.setItem('hsc-theme', select.value); } catch { /* private mode */ }
    apply();
  };
  media.addEventListener('change', apply);
  apply();
}
