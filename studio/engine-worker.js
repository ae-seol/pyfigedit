import {defaults,python} from './sample.js';

const CDN = 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/';
let runtime;
const now=()=>Math.round(performance.now());

async function fetchLocal(path,kind) {
  const response = await fetch(new URL(path,import.meta.url));
  if(!response.ok) throw new Error('Missing local asset '+path);
  return response[kind]();
}
async function start(id) {
  const mark=status=>postMessage({id,status,t:now()});
  mark('runtime');
  const bundle=Promise.all([fetchLocal('engine.zip','arrayBuffer'),fetchLocal('browser_engine.py','text')]);
  const {loadPyodide}=await import(CDN+'pyodide.mjs');
  const py=await loadPyodide({indexURL:CDN});
  mark('dependencies');
  await py.loadPackage(['numpy','matplotlib']);
  mark('unpack');
  const [zip,adapter]=await bundle;
  py.unpackArchive(zip,'zip');
  mark('imports');
  py.runPython(adapter);
  mark('ready');
  return py;
}

async function call(data) {
  const {id,action='render',sample='spectra',edits={},format,dpi,width,ids}=data;
  const t=now();
  try {
    if(!['spectra','wave','decay'].includes(sample)) throw new Error('Unknown sample');
    runtime ||= await start(id);
    const source=python(defaults(sample)).replace(/\nplt\.show\(\)\s*$/,'\n');
    runtime.globals.set('_bundled',source);
    runtime.globals.set('_request',JSON.stringify({action,sample,edits,format,dpi,width,ids}));
    const out=runtime.runPython('dispatch(_request,_bundled)');
    postMessage({id,result:JSON.parse(out),elapsed:now()-t});
  } catch(e) {
    postMessage({id,error:String(e).slice(-5400),elapsed:now()-t});
  }
}
// Serialize edits even while the runtime is still loading.
let queue=Promise.resolve();
self.onmessage=e=>{queue=queue.then(()=>call(e.data));};
