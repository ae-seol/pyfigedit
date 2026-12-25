/* Exercise the shipping frontend on bundled in-memory figures. No sessions or API server. */
import {createViewport} from './viewport.js';
import {createInspector,isNodeGeometry} from './inspector.js';
import {createLayers} from './layers.js';
import {rangeDialog} from './range-dialog.js';
import {selectedPanels} from './range-model.js';
import {$,el,button,installIcons,setPressed,modal,toast,menu,download,downloadText,copyText} from './ui.js';
import {uid,indexScene,members,same,mergeEdits,groupSelection,ungroupSelection,toggleLock,removeSelection} from './model.js';

installIcons();
const samples = ['spectra','wave','decay'];
const width = 1100;
const initial = new URL(location.href).searchParams.get('example');
const builtin = name => samples.includes(name) ? name : 'spectra';
const untouched = () => ({edits:{},groups:[],locked:[],names:{}});
const fonts=['DejaVu Sans','DejaVu Serif','DejaVu Sans Mono','STIXGeneral','cmr10'];
let sample=builtin(initial), scene, nodes=new Map(), selection=[], doc=untouched();
let tool='select',snap=true,drill=null,revision=0,epoch=0,session=0,historyIndex=0,history=[];
let worker,serial=0,booted=false,rendering=false,task,previewTimer,renderError=false;
let lastGood,settlers=[],pending=new Map(),originDigest=null;
let panelActive=false;
const canvas=$('viewport');
const expand=(ids)=>members(doc,scene,ids,nodes);
const locks=()=>[...new Set([...doc.locked,...expand(doc.locked)])];

function status(msg,kind=''){
  $('connection').textContent=msg;
  $('connection').className=kind;
}
function errorText(e){
  return e.message.split('\n').filter(Boolean).at(-1)?.slice(0,200)||'Could not render this change.';
}
function resetWorker(reason){
  worker?.terminate();worker=null;booted=false;
  for(const {reject,timer} of pending.values()){clearTimeout(timer);reject(Error(reason))}
  pending.clear();
}
function compute(action,extra={}){
  if(!worker){
    worker=new Worker(new URL('./engine-worker.js',import.meta.url),{type:'module'});
    worker.onerror=()=>resetWorker('Python did not start. Check your connection and retry.');
    worker.onmessage=({data:d})=>{
      const q=pending.get(d.id);if(!q)return;
      if(d.status){
        status(({runtime:'Starting Python…',dependencies:'Loading Matplotlib…',unpack:'Opening PyFigEdit…',
          imports:'Preparing fonts and tools…',ready:'Drawing the figure…'})[d.status]||'Getting ready…','busy');
        return;
      }
      pending.delete(d.id);clearTimeout(q.timer);
      if(d.error) q.reject(Error(d.error));
      else {booted=true;q.resolve(d.result)}
    };
  }
  const id=++serial;
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>resetWorker('Python did not respond. Check the connection and retry.'),150000);
    pending.set(id,{resolve,reject,timer});
    worker.postMessage({id,action,sample,edits:doc.edits,width,...extra});
  });
}
const tools=[['select','mouse-pointer-2','Select','v'],['pan','hand','Pan','h'],['note','type','Text','t'],
  ['segment','minus','Line','l'],['arrow','move-up-right','Arrow','a'],['rect','square','Rectangle','r'],['ellipse','circle','Ellipse','o']];
const viewport=createViewport(canvas,{
  onSelect:select,onDrill:id=>{drill=id;sync()},onCommit:patch,
  onCreate:(kind,props)=>{
    const id=uid('new:');
    const attrs=kind==='note'?{family:'DejaVu Sans',text:'Text',weight:'normal',rotation:0,style:'normal'}:{linestyle:'-'};
    chooseTool('select');
    change({...doc,edits:{...doc.edits,[id]:{kind,...attrs,zorder:12,visible:true,alpha:1,...props}}},'Add element',[id]);
  },
  onLayers:ids=>booted && !rendering && !task ? compute('layers',{ids}) : undefined,
  onText:(id,text)=>patch({[id]:{text}},'Edit text'),
  onStatus:msg=>toast(msg),
  onContext:contextMenu,
  onView:view=>{$('fit').textContent=Math.round(view.zoom*100)+'%'}
});
const layers=createLayers($('left'),{
  onSelect:select,onDrill:id=>{drill=id;sync()},onStatus:msg=>toast(msg),onNudge:nudge,
  onGroup:group,onUngroup:ungroup,onContext:contextMenu,
  onLock:ids=>change(toggleLock(doc,scene,ids),'Change position lock'),
  onVisible:(ids,v)=>patch(Object.fromEntries(expand(ids).filter(id=>'visible' in nodes.get(id).props).map(id=>[id,{visible:v}])),v?'Show object':'Hide object'),
  onRename:(id,name)=>change(id.startsWith('group:')?
    {...doc,groups:doc.groups.map(g=>g.id===id?{...g,name}:g)}:{...doc,names:{...doc.names,[id]:name}},'Rename layer')
});
const inspector=createInspector($('properties'),{
  onSelect:select,onCommit:patch,onPreview:preview,onCancel:cancelPreview,onStatus:msg=>toast(msg),
  onReset:resetObjects,positionInfo:()=>viewport.positionInfo(),positionBy:(dx,dy)=>viewport.positionBy(dx,dy),
  onLimits:ids=>limits(ids)
});
function contextMenu(event,ids){
  event.preventDefault();
  if(ids?.length)select(ids);
  if(!selection.length)return;
  const anchor={getBoundingClientRect:()=>({left:event.clientX,top:event.clientY,bottom:event.clientY,right:event.clientX})};
  menu(anchor,[['rotate-ccw','Reset properties',()=>resetObjects(expand(selection))],
    ['lock','Toggle position lock',()=>change(toggleLock(doc,scene,selection),'Change position lock')],
    ['trash-2','Hide or remove',remove]]);
}
function select(ids=[]){
  if(same(selection,ids))return;
  selection=[...new Set(ids)];
  side(false);
  if(innerWidth<=810)$('studio').classList.add('hide-left');
  if(selection.length && innerWidth<=600)$('studio').classList.remove('hide-right');
  sync();$('props-scroll').scrollTop=0;
}
function side(showHistory){
  panelActive=showHistory;
  $('props-scroll').hidden=showHistory;$('history-panel').hidden=!showHistory;
  setPressed($('properties-tab'),!showHistory);setPressed($('history'),showHistory);
  if(showHistory) historyList();
}
function historyList(){
  $('history-panel').replaceChildren(...history.map(({label},i)=>{
    const b=button(label, i>historyIndex?'future':'',()=>restore(i));
    b.prepend(el('small','',String(i)));
    if(i===historyIndex)b.setAttribute('aria-current','step');
    return b;
  }));
}
function sync(){
  if(!scene)return;
  const leaves=expand(selection);
  const shared={scene,selection,nodeIndex:nodes,documentId:String(session),...doc,drill,tool,snap,selectKind:'all'};
  viewport.setState({...shared,locked:locks()});
  layers.setState({...shared,canWindow:false});
  inspector.setState({...shared,locked:locks(),fonts,colormaps:[],selection:leaves.length?leaves:['fig']});
  $('undo').disabled=historyIndex<=0;$('redo').disabled=historyIndex>=history.length-1;
  $('reset').disabled=same(doc,untouched());
  if(panelActive)historyList();
  for(const b of document.querySelectorAll('[data-tool]'))setPressed(b,b.dataset.tool===tool);
  setPressed($('snap'),snap);
  $('integrity').textContent=scene.integrity.checked+' series checked';
}
function newScene(s){
  scene=s;nodes=indexScene(s);
  selection=selection.filter(k=>nodes.has(k)||doc.groups.some(g=>g.id===k));
}
function schedule(job){
  if(!scene)return;
  if(task && !task.preview && job.preview)return;
  task={...job,session,revision,epoch};
  void pump();
}
async function pump(){
  if(rendering)return;
  rendering=true;
  while(task){
    const next=task;task=null;
    if(booted)status('Drawing…','busy');
    else status('Starting Python…','busy');
    try{
      const result=await compute('render',{edits:next.edits});
      if(next.session!==session)continue;
      const s=result.scene;
      originDigest??=s.integrity.digest;
      if(originDigest!==s.integrity.digest)throw Error('Plotted data changed. Reset this example.');
      if(next.preview){
        if(next.epoch===epoch && next.revision===revision && !task){
          viewport.setState({scene:{...scene,image:s.image,preview:true}});
          const ranges=Object.fromEntries(s.nodes.filter(n=>n.kind==='axes').map(n=>[n.id,
            {x:[n.props.xmin,n.props.xmax],y:[n.props.ymin,n.props.ymax]}]));
          next.notify?.(null,ranges);
        }
      }else if(next.revision===revision){
        if(result.warnings?.length)throw Error(result.warnings[0]);
        newScene(s);lastGood={doc,history:history.slice(),index:historyIndex};
        renderError=false;sync();
      }
      if(!task)status('Matplotlib ready');
    } catch(err){
      if(next.session!==session || next.revision!==revision)continue;
      const msg=errorText(err);
      if(next.preview)next.notify?.(err);
      else if(lastGood){
        doc=lastGood.doc;history=lastGood.history;historyIndex=lastGood.index;
        selection=selection.filter(k=>nodes.has(k));
      }
      renderError=true;viewport.cancel();sync();
      status('Retry example','failed');toast(msg,'error');
    }
  }
  rendering=false;
  for(const done of settlers.splice(0))done();
}
function settle(){return rendering||task ? new Promise(resolve=>settlers.push(resolve)):Promise.resolve()}
function preview(patches,notify){
  if(!scene)return;
  clearTimeout(previewTimer);
  const edits=mergeEdits(doc.edits,patches,scene);
  const v=++epoch;
  previewTimer=setTimeout(()=>{if(v===epoch)schedule({edits,preview:true,notify})},75);
}
function cancelPreview(){
  epoch++;clearTimeout(previewTimer);
  if(task?.preview)task=null;
  if(scene)viewport.setState({scene});
}
function commit(){
  epoch++;revision++;clearTimeout(previewTimer);
  sync();schedule({edits:doc.edits});
}
function change(next,label='Edit',ids=selection){
  if(!scene || same(next,doc)){cancelPreview();return}
  doc=next;selection=[...ids];
  history.splice(historyIndex+1);history.push({doc,label,selection});
  if(history.length>101)history.shift();
  historyIndex=history.length-1;commit();
}
function patch(patches,label){change({...doc,edits:mergeEdits(doc.edits,patches,scene)},label)}
function restore(index){
  if(!history[index])return;
  doc=history[index].doc;selection=history[index].selection;
  historyIndex=index;commit();
}
function group(){
  const result=groupSelection(doc,selection);
  if(result)change(result.doc,'Group',result.selection);
}
function ungroup(){
  const result=ungroupSelection(doc,selection);
  if(result)change(result.doc,'Ungroup',result.selection);
}
function remove(){change(removeSelection(doc,scene,selection),'Remove selection',[])}
function resetObjects(ids){
  const edits={...doc.edits};
  for(const id of ids){
    if(id.startsWith('new:') || !edits[id])continue;
    const next=Object.fromEntries(Object.entries(edits[id]).filter(([k])=>doc.locked.includes(id)&&isNodeGeometry(nodes.get(id),k)));
    if(Object.keys(next).length)edits[id]=next;else delete edits[id];
  }
  change({...doc,edits},'Reset selection');
}
function chooseTool(value){tool=value;viewport.setState({tool});sync()}
async function limits(ids=selection){
  if(!scene)return;
  chooseTool('select');await settle();
  try{
    const result=await rangeDialog({nodes,doc,ids:selectedPanels(nodes,expand(ids)),locked:locks(),preview,cancelPreview});
    if(result)change({...doc,edits:mergeEdits(doc.edits,result.patch,scene)},'Axis limits',result.ids);
  }catch(e){toast(errorText(e),'error')}
}
function nudge(e){
  const delta={ArrowUp:[0,-1],ArrowDown:[0,1],ArrowLeft:[-1,0],ArrowRight:[1,0]}[e.key];
  if(!delta)return false;
  const factor=e.shiftKey?1:(e.ctrlKey||e.metaKey)?.01:.1;
  if(viewport.nudge(delta[0]*factor,delta[1]*factor)){
    e.preventDefault();e.stopPropagation();return true;
  }
  return false;
}
document.addEventListener('keydown',e=>{
  if(!scene || $('modal').open || e.defaultPrevented || e.target.closest('input,textarea,select,[contenteditable=true]'))return;
  if(nudge(e))return;
  const k=e.key.toLowerCase(),mod=e.metaKey||e.ctrlKey;
  if(mod && (k==='y'||k==='z')){
    e.preventDefault();restore(historyIndex+((k==='y'||e.shiftKey)?1:-1));
  }else if(mod&&k==='g'){e.preventDefault();e.shiftKey?ungroup():group()}
  else if(!mod && !e.altKey){
    if(e.key==='Delete'||e.key==='Backspace'){e.preventDefault();remove()}
    if(k==='s')$('snap').click();
    if(k==='0')viewport.fit();
    if(k==='escape'){viewport.cancel();chooseTool('select')}
    const t=tools.find(row=>row[3]===k);if(t)chooseTool(t[0]);
  }
});
for(const [key,glyph,label,hotkey] of tools){
  const b=button(label,'icon-btn',()=>chooseTool(key),glyph,16);
  b.title=label+'  '+hotkey.toUpperCase();b.dataset.tool=key;$('tool-buttons').append(b);
}
$('properties-tab').onclick=()=>side(false);$('history').onclick=()=>side(true);
$('undo').onclick=()=>restore(historyIndex-1);$('redo').onclick=()=>restore(historyIndex+1);
$('reset').onclick=()=>change(untouched(),'Reset all edits',[]);
$('zoom-out').onclick=()=>viewport.zoomBy(.8);$('zoom-in').onclick=()=>viewport.zoomBy(1.25);
$('fit').onclick=()=>viewport.fit();$('snap').onclick=()=>{snap=!snap;sync()};
$('limits').onclick=()=>limits();
function toggle(side){
  const studio=$('studio');
  studio.classList.toggle('hide-'+side);
  if(innerWidth<=810 && innerWidth>600 && !studio.classList.contains('hide-'+side))
    studio.classList.add('hide-'+(side==='left'?'right':'left'));
}
$('left-panel').onclick=()=>toggle('left');$('right-panel').onclick=()=>toggle('right');
function compact(){
  $('studio').classList.toggle('hide-left',innerWidth<1010);
  $('studio').classList.toggle('hide-right',innerWidth<=810 && innerWidth>600);
}
for (const v of [600,810,1009])matchMedia('(max-width:'+v+'px)').addEventListener('change',compact);
compact();
$('python').onclick=async()=>{
  if(!scene)return;
  await settle();
  const serial=session;
  modal('Edited Python',async (body,actions,done)=>{
    const info=el('p','demo-caption','Building the Python script…');
    const pre=el('pre','demo-code');body.append(info,pre);
    try{
      const {script}=await compute('code');
      if(serial!==session||!info.isConnected)return;
      info.textContent='Run this file with NumPy and Matplotlib to reproduce your edits.';
      pre.textContent=script;
      actions.append(button('Save .py','btn secondary',()=>downloadText(script,sample+'.py'),'download'),
        button('Copy Python','btn primary',async()=>{const ok=await copyText(script);if(!ok){const r=document.createRange();r.selectNodeContents(pre);getSelection().removeAllRanges();getSelection().addRange(r)}info.textContent=ok?'Copied':'Code selected. Use your copy shortcut.'},'copy'));
      actions.hidden=false;
    }catch(e){info.textContent=errorText(e)}
  },{wide:true});
};
$('export').onclick=async()=>{
  if(!scene)return;
  await settle();
  modal('Export example',(body,actions,done)=>{
    const group=el('div','export-choices');
    const info=el('p','demo-caption','Save a copy of the current Matplotlib figure.');
    body.append(info,group);
    for(const format of ['png','svg']){
      group.append(button(format==='png'?'PNG image':'SVG vector figure','btn secondary',async()=>{
        info.textContent='Rendering…';
        for(const b of group.children)b.disabled=true;
        try{
          const {data}=await compute('export',{format,dpi:160});
          if(!info.isConnected)return;
          const bytes=Uint8Array.from(atob(data),ch=>ch.charCodeAt(0));
          download(new Blob([bytes],{type:format==='png'?'image/png':'image/svg+xml'}),sample+'.'+format);
          done(true);
        }catch(e){info.textContent=errorText(e);for(const b of group.children)b.disabled=false}
      },'download'));
    }
    group.append(button('Python script','btn secondary',()=>{done();$('python').click()},'code'));
  });
};
async function openSample(name){
  session++;revision++;epoch++;
  const current=session;
  sample=builtin(name);originDigest=null;renderError=false;
  $('example').value=sample;
  if(window.parent!==window)window.parent.postMessage({sample},location.origin);
  viewport.cancel();task=null;doc=untouched();selection=[];drill=null;tool='select';
  side(false);scene=null;status('Opening example…','busy');
  $('workbench').inert=true;
  try{
    const res=await fetch('./examples/'+sample+'.json');
    if(!res.ok)throw Error('Example unavailable');
    const s=await res.json();
    if(current!==session)return;
    newScene(s);selection=[scene.nodes.find(n=>n.kind==='line').id];
    historyIndex=0;history=[{doc,selection,label:'Initial figure'}];
    lastGood={doc,history:history.slice(),index:0};
    sync();viewport.fit();$('workbench').inert=false;
    status('Example ready');
    if(booted)schedule({edits:{}});
  }catch(e){
    status('Retry example','failed');renderError=true;toast(errorText(e),'error');
  }
}
function start(){
  if(!worker && scene && !rendering)schedule({edits:doc.edits});
}
document.addEventListener('pointerenter',start);
document.addEventListener('focusin',start);
document.addEventListener('pointerdown',start,{capture:true});
$('connection').onclick=()=>{if(renderError)openSample(sample)};
$('example').onchange=e=>openSample(e.target.value);
openSample(sample);
