"""Retain a FigureEngine in the worker. The only sources are the three bundled samples."""
import base64
import json
import sys
import time
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
import numpy as np
from pyfigedit import __version__ as version
from pyfigedit.engine import FigureEngine
from pyfigedit import zoom
# A fresh Pyodide worker has no Python thread pool.
zoom._THREADS = 1
engine = None
sample = None
source = None

def dispatch(request, bundled_source):
    global engine, sample, source
    req=json.loads(request)
    cmd=req.get("action","render")
    key=req.get("sample","spectra")
    edits=req.get("edits",{})
    width=max(480,min(int(req.get("width",850)),1500))
    if key != sample or engine is None:
        ns={}
        exec(compile(bundled_source,"sample.py","exec"),ns)
        fresh=FigureEngine(ns["fig"])
        engine,sample,source=fresh,key,bundled_source
    if cmd == "render":
        result=engine.render(edits,width=width)
    elif cmd == "layers":
        engine.render(edits,width=width)
        result=engine.layers(req.get("ids",[]))
    elif cmd == "code":
        engine.render(edits,width=width)
        code=engine.code(dict(source=source,arguments={}),"",edits)
        result={"entry":code["entry"],"layout":code["layout"],"function":code["function"],"edited":code["edited"],"extra":code["extra"]}
        result["script"]=code["edited"].rstrip()+'\n\nif __name__ == "__main__":\n    import matplotlib.pyplot as plt\n    fig = make_figure()\n    plt.show()\n'
    elif cmd == "export":
        fmt=req["format"]
        if fmt not in ("png","svg"): raise ValueError("Unsupported format")
        dpi=max(72,min(200,int(req.get("dpi",144))))
        raw=engine.export(edits,format=fmt,dpi=dpi)
        result={"format":fmt,"data":base64.b64encode(raw).decode("ascii")}
    elif cmd == "diagnostics":
        result={"pyfigedit":version,"matplotlib":matplotlib.__version__,"python":sys.version.split()[0],"numpy":np.__version__,
                "modules":sorted(k for k in sys.modules if k.startswith('pyfigedit'))}
    else: raise ValueError("Unknown action")
    return json.dumps(result,separators=(",",":"),ensure_ascii=False,allow_nan=False)
