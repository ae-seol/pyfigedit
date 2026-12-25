import { colors, styles, defaults, data, python } from './sample.js';

const $ = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const ns = 'http://www.w3.org/2000/svg';
const plot = $('plot');
const area = {x:90, y:68, w:622.5, h:300};
const samples = ['spectra','wave','decay'];
const history = [], future = [];
const clone = obj => JSON.parse(JSON.stringify(obj));
const clamp = (v,lo,hi) => Math.max(lo, Math.min(hi,v));
const round = n => Number(n.toFixed(4));
const selected = (item,on) => item.setAttribute('aria-pressed',String(on));
const measure = document.createElement('canvas').getContext('2d');
const textWidth = (text, size) => {
  measure.font = size+'px Arial, sans-serif';
  return measure.measureText(text).width;
};
const option = new URLSearchParams(location.search).get('example');
let state = defaults(samples.includes(option) ? option : 'spectra');
let series = 0, tab = 'line', pending, drag, legendBox;
const current = () => state.lines[series];
function svg(parent, name, attrs, text) {
  const n = document.createElementNS(ns,name);
  for (const [k,v] of Object.entries(attrs)) n.setAttribute(k,String(v));
  if (text !== undefined) n.textContent = text;
  parent.append(n);
  return n;
}
function line(parent,x1,y1,x2,y2,stroke='#424A56',width=1.2,pattern='none') {
  return svg(parent,'line',{x1,y1,x2,y2,stroke,'stroke-width':width,'stroke-dasharray':pattern});
}
function text(parent,caption,x,y,size,anchor='middle',attrs={}) {
  return svg(parent,'text',{x,y,'font-size':size,fill:'#202532','text-anchor':anchor,'font-family':'Arial, sans-serif',...attrs},caption);
}
function target(parent,name,description) {
  return svg(parent,'g',{'data-target':name,role:'button',tabindex:0,'aria-label':description});
}
function draw() {
  const {axes:a,lines,legend:l}=state;
  const {x,y,w,h}=area;
  plot.replaceChildren();
  svg(plot,'title',{},a.title);
  svg(plot,'rect',{width:750,height:435,fill:'white'});
  const clip = svg(svg(plot,'defs',{}),'clipPath',{id:'plot-clip'});
  svg(clip,'rect',{x,y,width:w,height:h});
  const ticks = target(plot,'axes','Edit plot title and axes');
  text(ticks,a.title,x,42,Math.min(23,23*w/Math.max(1,textWidth(a.title,23)*1.1)),'start',{'font-weight':650});
  const ty = value => y+h-(value-a.min)*h/(a.max-a.min);
  const tick = value => Math.abs(value)<1e-12 ? '0' : String(Number(value.toPrecision(6)));
  const count = state.sample==='spectra'?8:5;
  for (let i=0;i<=count;i++) {
    const t=x+i*w/count;
    line(ticks,t,y+h,t,y+h+6);
    text(ticks,tick(a.x0+i*(a.x1-a.x0)/count),t,y+h+24,14.5);
  }
  const rows=a.min<0 && a.max===-a.min ? 4 : 5;
  for (let i=0;i<=rows;i++) {
    const t=y+h-i*h/rows;
    if (a.grid && i>0) line(ticks,x,t,x+w,t,'#DBE1EA',1,'4 4');
    line(ticks,x-6,t,x,t);
    const label=tick(a.min+i*(a.max-a.min)/rows);
    text(ticks,label,x-13,t+5,Math.min(14.5,14.5*50/Math.max(1,textWidth(label,14.5))),'end');
  }
  line(ticks,x,y,x,y+h);
  line(ticks,x,y+h,x+w,y+h);
  text(ticks,a.xlabel,x+w/2,419,16.5);
  text(ticks,a.ylabel,23,y+h/2,16.5,'middle',{transform:`rotate(-90 23 ${y+h/2})`});
  const points = data(state.sample);
  const group = svg(plot,'g',{'clip-path':'url(#plot-clip)'});
  const paths = lines.map((s,index)=>points.map((p,i) =>
    (i?'L':'M')+round(x+w*i/(points.length-1))+' '+round(ty(p[index+1]))).join(' '));
  lines.forEach((s,i) => {
    if (s.shade) svg(group,'path',{d:`${paths[i]} L${x+w} ${ty(0)} L${x} ${ty(0)} Z`,fill:s.color,'fill-opacity':.105,'pointer-events':'none'});
  });
  lines.forEach((s,i)=>{
    const g=svg(group,'g',{'data-curve':i,tabindex:0,role:'button','aria-label':'Edit '+(s.label||'curve '+(i+1))});
    svg(g,'path',{class:'trace',d:paths[i],fill:'none',stroke:s.color,'stroke-width':s.width*100/72,'stroke-dasharray':styles[s.style][2],'stroke-linejoin':'round'});
    svg(g,'path',{class:'hit',d:paths[i],fill:'none',stroke:'transparent','stroke-width':22});
  });
  if (!l.show) return;
  const size=l.font*100/72;
  const lw=72+Math.max(...lines.map(s=>textWidth(s.label,size)));
  const lh=20+2*size+10;
  const left=clamp(x+l.x*w-lw*l.align,x,x+w-lw), top=clamp(y+l.y*h-lh*l.valign,y,y+h-lh);
  legendBox={left,top,lw,lh};
  const lg = target(plot,'legend','Edit or move legend');
  lg.setAttribute('transform',`translate(${left} ${top})`);
  svg(lg,'rect',{width:lw,height:lh,rx:5,stroke:l.frame?'#CED4DF':'none',fill:'white','fill-opacity':l.frame?.91:.001});
  lines.forEach((s,i)=>{
    const cy=10+size/2+(size+10)*i;
    line(lg,10,cy,49,cy,s.color,s.width*100/72,styles[s.style][2]);
    text(lg,s.label,60,cy+size*.33,size,'start');
  });
}

function display() {
  const c=current(), a=state.axes, l=state.legend;
  all('[data-sample]').forEach(b=>selected(b,b.dataset.sample===state.sample));
  all('[data-tab]').forEach(b=>{
    const on=b.dataset.tab===tab;
    selected(b,on);
    $(b.dataset.tab).hidden=!on;
  });
  all('[data-line]').forEach((b,i)=>{
    selected(b,series===i);
    b.firstElementChild.style.background=state.lines[i].color;
    b.lastElementChild.textContent=state.lines[i].label||'Curve '+(i+1);
  });
  all('[data-color]').forEach(b=>selected(b,b.dataset.color===c.color));
  all('[data-style]').forEach((b,i)=>selected(b,c.style===i));
  all('[data-position]').forEach((b,i)=>{
    const slot=i%3/2, row=Math.floor(i/3)/2;
    selected(b,l.x===anchor(slot) && l.y===level(row));
  });
  for (const [key,value] of Object.entries({...a,...l,...c,custom:c.color})) {
    const input = $(key);
    if (!(input instanceof HTMLInputElement) || (document.activeElement===input && pending)) continue;
    if (input.type==='checkbox') input.checked=value;
    else input.value=value;
  }
  for (const key of ['width','font']) {
    const r=$(key);
    r.style.setProperty('--pct',100*(r.value-r.min)/(r.max-r.min)+'%');
  }
  $('size').textContent=c.width.toFixed(1)+' pt';
  $('hex').textContent=c.color;
  $('fontSize').textContent=l.font+' pt';
  $('undo').disabled=!history.length;
  $('redo').disabled=!future.length;
  $('reset').disabled=JSON.stringify(state)===JSON.stringify(defaults(state.sample));
  $('tip').textContent=tab==='line'?'Drag the legend to move it':tab==='legend'?'Click a curve to edit its style':'Click a curve or drag the legend';
}
function update() { draw(); display(); }
function remember(before) {
  if (before && JSON.stringify(before)!==JSON.stringify(state)) {
    history.push(before);
    if (history.length>120) history.shift();
    future.length=0;
  }
}
function end() {
  remember(pending);
  pending=null;
  $('error').textContent='';
  display();
}
function change(fn) {
  end();
  const before=clone(state);
  fn();
  remember(before);
  update();
}
function restore(from,to) {
  if (drag) return;
  end();
  if (!from.length) return;
  to.push(clone(state));
  state=from.pop();
  update();
}
function make(label,key,value,fn) {
  const b=document.createElement('button');
  b.dataset[key]=value;
  b.setAttribute('aria-label',label);
  b.title=label;
  b.onclick=fn;
  return b;
}
const anchor=v=>v===0?.03:v===1?.97:.5;
const level=v=>v===0?.06:v===1?.94:.5;
for (const color of colors) {
  const btn=make(color,'color',color,()=>change(()=>current().color=color));
  btn.style.setProperty('--chip',color);
  btn.style.background=color;
  $('colors').insertBefore(btn,$('custom').parentElement);
}
styles.forEach(([name,_,pattern],i)=>{
  const btn=make(name,'style',i,()=>change(()=>current().style=i));
  const img=svg(btn,'svg',{viewBox:'0 0 38 12','aria-hidden':true});
  line(img,0,6,38,6,'currentColor',2.4,pattern);
  $('patterns').append(btn);
});
for (let i=0;i<9;i++) {
  const align=i%3/2,valign=Math.floor(i/3)/2;
  const btn=make(['Top','Middle','Bottom'][valign*2]+' '+['left','center','right'][align*2],'position',i,()=>{
    change(()=>Object.assign(state.legend,{show:true,x:anchor(align),y:level(valign),align,valign}));
  });
  btn.append(document.createElement('span'));
  document.querySelector('.positions').append(btn);
}
all('[data-sample]').forEach(b=>b.onclick=()=>{
  if (b.dataset.sample===state.sample) return;
  change(()=>{state=defaults(b.dataset.sample);series=0;tab='line';});
});
all('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;display()});
all('[data-line]').forEach(b=>b.onclick=()=>{series=Number(b.dataset.line);display()});
$('undo').onclick=()=>restore(history,future);
$('redo').onclick=()=>restore(future,history);
$('reset').onclick=()=>change(()=>{state=defaults(state.sample);series=0;tab='line';});
all('.settings input').forEach(el=>{
  el.addEventListener('input',()=>{
    const group=el.closest('.settings').id;
    const obj=group==='axes'?state.axes:group==='line'?current():state.legend;
    const key=el.id==='custom'?'color':el.id;
    let value=el.value;
    if (el.type==='checkbox') value=el.checked;
    if (el.type==='color') value=value.toUpperCase();
    if (el.type==='number' || el.type==='range') {
      value=round(el.valueAsNumber);
      if (!Number.isFinite(value) || !el.validity.valid || (key==='min' && value>=obj.max) || (key==='max' && value<=obj.min)) {
        $('error').textContent='Use a range between −100 and 100 with the minimum below the maximum.';
        return;
      }
    }
    $('error').textContent='';
    if (!pending) pending=clone(state);
    obj[key]=value;
    update();
  });
  el.addEventListener('change',end);
  el.addEventListener('blur',end);
});
function choose(target) {
  const item=target.closest('[data-target],[data-curve]');
  if (!item) return;
  tab=item.dataset.target||'line';
  if (tab==='line') series=Number(item.dataset.curve);
  display();
}
function point(e) {
  return new DOMPoint(e.clientX,e.clientY).matrixTransform(plot.getScreenCTM().inverse());
}
function moveLegend(left,top) {
  const {lw,lh}=legendBox;
  const {x,y,w,h}=area;
  Object.assign(state.legend,{
    x:round(clamp((left-x)/w,0,1-lw/w)), y:round(clamp((top-y)/h,0,1-lh/h)),align:0,valign:0
  });
}
plot.addEventListener('click',e=>choose(e.target));
plot.addEventListener('pointerdown',e=>{
  if (drag || e.button!==0 || !e.target.closest('[data-target=legend]')) return;
  e.preventDefault();
  document.activeElement?.blur();
  choose(e.target);
  const p=point(e);
  drag={id:e.pointerId,before:clone(state),dx:p.x-legendBox.left,dy:p.y-legendBox.top};
  plot.setPointerCapture(e.pointerId);
});
plot.addEventListener('pointermove',e=>{
  if (!drag || drag.id!==e.pointerId) return;
  const p=point(e);
  moveLegend(p.x-drag.dx,p.y-drag.dy);
  draw();
});
function stop(cancel) {
  if (!drag) return;
  if (cancel) state=drag.before;
  else remember(drag.before);
  if (plot.hasPointerCapture(drag.id)) plot.releasePointerCapture(drag.id);
  drag=null; update();
}
plot.addEventListener('pointerup',e=>{if (drag?.id===e.pointerId) stop(false)});
plot.addEventListener('pointercancel',()=>stop(true));
plot.addEventListener('lostpointercapture',()=>stop(true));
document.addEventListener('keydown',e=>{
  if ($('codeModal').open) return;
  if (e.key==='Escape' && drag) {stop(true);return}
  if (e.target instanceof HTMLInputElement) {
    if (e.key==='Enter') e.target.blur();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && ['y','z'].includes(e.key.toLowerCase())) {
    e.preventDefault();
    if (e.shiftKey || e.key.toLowerCase()==='y') $('redo').click();
    else $('undo').click();
  }
  if (plot.contains(e.target) && ['Enter',' '].includes(e.key)) {e.preventDefault();choose(e.target)}
  if (tab==='legend' && state.legend.show && e.key.startsWith('Arrow') && !drag) {
    const [dx,dy]=({ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]})[e.key];
    const step=e.shiftKey?10:1;
    e.preventDefault();
    change(()=>moveLegend(legendBox.left+dx*step,legendBox.top+dy*step));
    plot.querySelector('[data-target=legend]')?.focus({preventScroll:true});
  }
});
function save(body,mime,extension) {
  const url=URL.createObjectURL(new Blob([body],{type:mime}));
  const link=document.createElement('a');
  link.href=url; link.download='pyfigedit-'+state.sample+'.'+extension;
  link.click(); setTimeout(()=>URL.revokeObjectURL(url),2000);
}
$('svg').onclick=()=>{
  const copy=plot.cloneNode(true);
  copy.removeAttribute('id');
  copy.setAttribute('width',750);copy.setAttribute('height',435);
  copy.querySelectorAll('.hit').forEach(n=>n.remove());
  copy.querySelectorAll('g').forEach(n=>['role','tabindex','aria-label','data-curve','data-target'].forEach(k=>n.removeAttribute(k)));
  save(new XMLSerializer().serializeToString(copy),'image/svg+xml','svg');
};
let worker, generation=0, timeout;
function renderStatus(message) {
  $('runState').textContent=message;
}
function finishRun() {
  clearTimeout(timeout);
  $('execute').disabled=false;
}
function fail() {
  finishRun();
  worker?.terminate();worker=null;
  renderStatus('Could not load or run Matplotlib. Retry with a network connection or save the Python file to run locally.');
}
function run() {
  if ($('execute').disabled) return;
  $('render').hidden=false;
  $('output').hidden=true;
  $('execute').disabled=true;
  renderStatus('Starting Python in this tab…');
  timeout=setTimeout(fail,150000);
  try {
    if (!worker) {
      worker=new Worker(new URL('./renderer.js',import.meta.url),{type:'module'});
      worker.onerror=fail;
      worker.onmessage=({data:d})=>{
        if (d.id!==generation) return;
        if (d.error) { fail(); return; }
        if (d.status) {renderStatus(d.status);return}
        $('output').src='data:image/png;base64,'+d.png;
        $('output').hidden=false;
        renderStatus('Rendered with Matplotlib '+d.version+' in your browser.');
        finishRun();
      };
    }
    worker.postMessage({id:generation,code:python(state)});
  } catch {fail()}
}
function openCode(render) {
  $('source').textContent=python(state);
  $('render').hidden=true;
  $('codeModal').showModal();
  if (render) run();
}
$('codeModal').addEventListener('close',()=>{
  if ($('execute').disabled) {worker?.terminate();worker=null;}
  generation++; finishRun();
});
$('python').onclick=()=>openCode(false);
$('run').onclick=()=>openCode(true);
$('execute').onclick=run;
$('close').onclick=()=>$('codeModal').close();
$('download').onclick=()=>save(python(state),'text/x-python;charset=utf-8','py');
$('copy').onclick=async()=>{
  const label=$('copy').lastChild;
  try { await navigator.clipboard.writeText(python(state));label.textContent='Copied'; }
  catch {
    const r=document.createRange();r.selectNodeContents($('source'));
    const s=getSelection();s.removeAllRanges();s.addRange(r);label.textContent='Press Ctrl+C';
  }
  setTimeout(()=>label.textContent='Copy code',2100);
};
update();
