const editor = document.getElementById('editor');
const expand = document.getElementById('expand-demo');
const example = new URL(location.href).searchParams.get('example');
if (['spectra', 'wave', 'decay'].includes(example)) {
  editor.src = './studio/quick.html?example=' + example;
  expand.href = './studio/?example=' + example;
  document.getElementById('playground').scrollIntoView();
}
expand.addEventListener('click', async (event) => {
  if (!document.fullscreenEnabled || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  try {
    await editor.requestFullscreen();
  } catch {
    window.open(expand.href, '_blank', 'noopener');
  }
});
for (const button of document.querySelectorAll('[data-copy]')) {
  button.addEventListener('click', async () => {
    const node = document.getElementById(button.dataset.copy);
    const label = button.querySelector('span');
    try {
      await navigator.clipboard.writeText(node.textContent);
      label.textContent = 'Copied';
    } catch {
      const range = document.createRange();
      range.selectNodeContents(node);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      label.textContent = 'Selected';
    }
    setTimeout(() => (label.textContent = 'Copy'), 1700);
  });
}
