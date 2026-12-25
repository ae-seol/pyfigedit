// Lazy worker. Only the bundled examples and their generated code run here.
const base = 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/';
let runtime;
self.onmessage = async ({data:{id,code}}) => {
  try {
    if (!runtime) {
      self.postMessage({id,status:'Loading the Python runtime from jsDelivr…'});
      const {loadPyodide}=await import(base+'pyodide.mjs');
      runtime=await loadPyodide({indexURL:base});
      self.postMessage({id,status:'Loading NumPy and Matplotlib for this browser…'});
      await runtime.loadPackage(['numpy','matplotlib']);
      runtime.runPython('import matplotlib as mpl\nmpl.use("Agg")\nimport base64, io');
    }
    self.postMessage({id,status:'Drawing this figure with Matplotlib…'});
    const png=runtime.runPython(code.replace(/\nplt\.show\(\)\s*$/,'\n') + `
_png = io.BytesIO()
fig.savefig(_png, format="png", dpi=150)
plt.close(fig)
base64.b64encode(_png.getvalue()).decode("ascii")
`);
    self.postMessage({id,png,version:runtime.runPython('mpl.__version__')});
  } catch (err) {
    console.error('Matplotlib rendering failed',String(err).slice(-360));
    self.postMessage({id,error:true});
  }
};
