const demo = document.querySelector('#editor');
const expand = document.querySelector('#expand-demo');
expand.addEventListener('click',async event=>{
  if(!document.fullscreenEnabled || event.ctrlKey || event.metaKey || event.shiftKey)return;
  event.preventDefault();
  try {await demo.requestFullscreen();}
  catch {window.open(expand.href,'_blank','noopener');}
});
const param = new URLSearchParams(location.search).get('example');
if (['spectra','wave','decay'].includes(param)) {
  demo.src = expand.href = './studio/?example=' + param;
  document.getElementById('playground').scrollIntoView();
}
window.addEventListener('message', e=>{
  if (e.origin !== location.origin || e.source !== demo.contentWindow) return;
  if (['spectra','wave','decay'].includes(e.data?.sample)) expand.href = './studio/?example=' + e.data.sample;
});
for (const button of document.querySelectorAll('[data-copy]')) {
  button.addEventListener('click',async()=>{
    const node=document.getElementById(button.dataset.copy);
    const label=button.querySelector('span');
    try {
      await navigator.clipboard.writeText(node.textContent);
      label.textContent='Copied';
    } catch {
      const range=document.createRange();
      range.selectNodeContents(node);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      label.textContent='Selected';
    }
    setTimeout(()=>label.textContent='Copy',1700);
  });
}
