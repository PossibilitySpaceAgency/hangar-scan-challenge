// Print the report on paper colours: light theme while the print dialog is up, then restore.
export function printReport() {
  const root = document.documentElement, theme = root.dataset.theme;
  root.dataset.theme = 'light';
  document.body.classList.add('rr-printing');
  const done = () => { root.dataset.theme = theme; document.body.classList.remove('rr-printing'); removeEventListener('afterprint', done); };
  addEventListener('afterprint', done);
  window.print();
}
