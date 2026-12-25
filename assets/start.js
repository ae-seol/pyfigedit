if (new URL(location.href).searchParams.has('example')) {
  document.getElementById('playground').scrollIntoView();
}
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
