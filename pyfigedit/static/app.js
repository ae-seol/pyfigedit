import { createTabs, historyRows, historyPreview, fillPanelTray, arrangePanels } from './pages.js';
import { createCamera } from './camera.js';
import { createOrbitPreview } from './orbit.js';
import { createPaper } from './paper.js';
import { preferences } from './preferences.js';
import { createViews } from './views.js';
import { createInspector, isNodeGeometry } from './inspector.js';
import { createLayers } from './layers.js';
import { createStylePanel } from './stylepanel.js';
import { rangeDialog } from './range-dialog.js';
import { colorDialog } from './color-dialog.js';
import {
  rangeTools,
  annotationTools,
  dataTools,
  axisInfo,
  dimensions,
  supportsFits,
  cursorText,
  gestureText,
  dataAt,
  selectedPanels,
  sharedIds,
  limitPatch,
  selectedRangePatch,
} from './range-model.js';
import { createDock } from './dock.js';
import { numericFile, plotDialog } from './plot-data.js';
import { exampleDialog, exportDialog, helpDialog, saveAsDialog, reopenDialog, splitAxesDialog } from './dialogs.js';
import { notebookDialog } from './notebook.js';
import { renderArtwork, cancelExport } from './export-progress.js';
import { icon } from './icons.js';
import {
  el,
  $,
  button,
  connect,
  api,
  download,
  installIcons,
  setPressed,
  toast,
  menu,
  useTab,
  closeMenu,
  modal,
  ask,
  stem,
} from './ui.js';
import {
  uid,
  indexScene,
  layerCaption,
  members,
  meta,
  emptyLayout,
  same,
  mergeEdits,
  scaleTargets,
  groupSelection,
  ungroupSelection,
  toggleLock,
  extractStyle,
  transferStyle,
  removeSelection,
  panelLabels,
  outsidePage,
  labelMargins,
  labelOverlaps,
  printReport,
} from './model.js';

installIcons();
const requestedTab = new URLSearchParams(location.search).get('tab');
const showTransfer = new URLSearchParams(location.search).get('examples') === 'transfer';
connect();
const TOOLS = [
  ['select', 'mouse-pointer-2', 'Select', 'V'],
  ['pan', 'hand', 'Pan', 'H'],
  ['camera', 'camera', 'Camera tool', ''],
  ['note', 'type', 'Text', 'T'],
  ['segment', 'minus', 'Line', 'L'],
  ['arrow', 'move-up-right', 'Arrow', 'A'],
  ['rect', 'square', 'Rectangle', 'R'],
  ['ellipse', 'circle', 'Ellipse', 'O'],
];
const ALIGN = [
  ['left', 'align-start-vertical', 'Align left edges'],
  ['cx', 'align-center-vertical', 'Center horizontally'],
  ['right', 'align-end-vertical', 'Align right edges'],
  ['top', 'align-start-horizontal', 'Align top edges'],
  ['cy', 'align-center-horizontal', 'Center vertically'],
  ['bottom', 'align-end-horizontal', 'Align bottom edges'],
];
let config = {},
  session = '',
  scene = null,
  doc = {
    name: 'Untitled',
    source: '',
    edits: {},
    names: {},
    groups: [],
    locked: [],
    preset: '',
    palette: '',
  };
let selection = [],
  drill = null,
  tool = 'select',
  snap = true,
  view = { zoom: 1, fit: true },
  nodes = new Map(),
  copiedStyle = null;
let running = false,
  converting = false,
  grayProof = false,
  rendering = false,
  writing = false,
  closed = false,
  ambient = false,
  sourceDirty = false,
  unsavedDraft = false,
  savedDoc = doc,
  sourceTitle = '';
let undo = [],
  redo = [],
  thumbnails = new Map(),
  checkpoints = [],
  savedCheckpoints = checkpoints,
  pinJob = null,
  lastGood = null,
  revision = 0,
  previewRev = 0,
  previewEpoch = 0,
  commitJob = null,
  previewJob = null,
  pump = null,
  spinTimer;
let showSide = 'properties',
  renderWidth = 1500,
  booting = true;
let wheelJob, wheelTimer;
let repeatingNudge = false,
  nudgeTimer;
let activeTab = 'main',
  tabRows = [],
  switching = false,
  leavingTab = false,
  styleRequest = 0,
  currentInputs = {},
  plotKind = '',
  reviewImage = '',
  pickKind = 'all';
let paperState = {},
  savedPaper = paperState,
  pendingPlacement = null;
const parked = new Map();
let starter = null;
function rememberStarter() {
  starter =
    tabRows.length === 1 && !requestedTab
      ? { key: activeTab, doc, fields: dock.draftFields(), paper: paperState }
      : null;
}
function untouchedStarter() {
  return starter &&
    starter.key === activeTab &&
    tabRows.length === 1 &&
    !dirty() &&
    !views.external &&
    !undo.length &&
    !redo.length &&
    !sourceTitle &&
    starter.doc === doc &&
    same(starter.fields, dock.draftFields()) &&
    same(starter.paper, paperState)
    ? activeTab
    : null;
}
async function retireStarter(key) {
  if (!key || !starter || starter.key !== key || activeTab === key) return;
  const old = parked.get(key);
  if (!old || old.dirty || old.doc !== starter.doc || !same(old.dock.draft, starter.fields)) return;
  starter = null;
  await closeTab(key);
}
const paintTabs = createTabs({
  select: safe(switchTab),
  close: safe(closeTab),
  single: key => views.single(key),
  closeAll: safe(closeAllTabs),
  page: safe(addPageWith),
  saveOne: safe(() => save(false)),
  drag: (node, key) => views.drag(node, key),
  viewItems: (key) => views.items(key),
});
const paper = createPaper({
  onClose: () => {
    setSide(showSide);
    sync();
    $('zoom-value').textContent = Math.round(view.zoom * 100) + '%';
  },
  onChange: (next) => {
    paperState = next;
    markDirty();
  },
  onSelect: (ids) => {
    paper.close();
    select(ids);
    setSide('properties');
  },
  onZoom: (value) => {
    $('zoom-value').textContent = Math.round(value * 100) + '%';
  },
});

const status = (message) => toast(message);
const hasScene = () => Boolean(session && scene);
const staleDetails = new WeakSet();
const expand = (ids) => members(doc, scene, ids, nodes);
const validSelected = () => expand(selection);
const dirty = () =>
  unsavedDraft ||
  checkpoints !== savedCheckpoints ||
  !same(paperState, savedPaper) ||
  (savedDoc !== doc &&
    !same({ ...meta(savedDoc), edits: savedDoc.edits }, { ...meta(doc), edits: doc.edits }));
function error(err, open = false) {
  const message = err.message || String(err);
  const details = [err.log, err.trace].filter(Boolean).join('\n');
  const loc = [...String(err.trace || '').matchAll(/File "([^"]+)", line (\d+)/g)]
    .reverse()
    .find((m) => m[1].endsWith(dock.sourceName()));
  dock.log(message, details, 'error', loc ? +loc[2] : 0);
  if (open && err.missing && !doc.sheet) {
    dock.missing(err.missing);
    toast('Python could not find ' + err.missing + '. Select it, then Run.', 'error', {
      scope: 'missing',
      label: 'Add files',
      action: () => $('data-input').click(),
    });
    return;
  }
  toast(message.slice(0, 260), 'error', { scope: 'log', label: 'Show log', action: () => dock.show('log') });
  if (open) dock.show('log');
}
function safe(fn) {
  return (...args) => {
    try {
      Promise.resolve(fn(...args)).catch((err) => error(err));
    } catch (e) {
      error(e);
    }
  };
}
// Matplotlib scripts often end in show(). Suppressing this local window
// is normal when embedding the plot. Keep the message in the log.
function displayWarnings(result) {
  return (result.warnings || []).filter((v) => {
    if (v.startsWith('Top-level code already created a figure')) return false;
    if (/^Suppressed \d+ (show|close|pause)\(\) call\(s\) while capturing the figure\.$/.test(v))
      return false;
    return (
      !result.authorCase || !/^Suppressed \d+ savefig\(\) call\(s\) while capturing the figure\.$/.test(v)
    );
  });
}
function recordResult(result, action = '') {
  const warnings = result.warnings || [],
    log = result.log || '';
  const actionable = displayWarnings(result);
  if (action || log || warnings.length)
    dock.log(
      action || 'Matplotlib',
      [log, ...warnings].filter(Boolean).join('\n'),
      actionable.length ? 'warn' : ''
    );
  if (actionable.length)
    toast(actionable[0].slice(0, 145), '', { scope: 'log', label: 'Show log', action: () => dock.show('log') });
}

const orbit = createOrbitPreview((token, id, version) =>
  api('orbit', { session: token, panel: id, version })
);
let ballFrame = 0,
  ballClock,
  livePose;
const cameraActions = {
  commit: patch,
  direct(value) {
    if (value !== undefined) toolSelect(value ? 'camera' : 'select');
    return tool === 'camera';
  },
  change(key, values, live) {
    const node = nodes.get(key);
    if (!node || running || writing || switching || closed) return;
    const pose = { ...node.props, ...doc.edits[key], ...values };
    if (live) {
      orbit.show(key, pose);
      livePose = pose;
      if (ballFrame) return;
      ballClock = views.host.ownerDocument.defaultView;
      ballFrame = ballClock.requestAnimationFrame(() => {
        ballFrame = 0;
        if (camera.active() !== key) return;
        camera.update(livePose);
        views.updateCamera(livePose);
      });
      return;
    }
    if (ballFrame) ballClock.cancelAnimationFrame(ballFrame);
    ballFrame = 0;
    if (Object.values(values).some((v) => v === null)) orbit.cancel();
    else orbit.show(key, pose, true);
    const oldDoc = doc;
    patch({ [key]: values }, 'Camera view');
    if (oldDoc === doc) orbit.cancel();
  },
  cancel() {
    if (ballFrame) ballClock.cancelAnimationFrame(ballFrame);
    ballFrame = 0;
    orbit.cancel();
    const id = camera.active();
    if (!id || !nodes.has(id)) return;
    const original = { ...nodes.get(id).props, ...doc.edits[id] };
    camera.update(original);
    views.updateCamera(original);
  },
};
const camera = createCamera($('camera'), cameraActions);
let pointerFrame = 0, pointerReadout = '';
const viewportEvents = {
  onPanHold: paintToolButtons,
  onPick3D: (panel, point, scale) => api('pick3d', { session, panel, point, scale }),
  onOrbit: cameraActions.change,
  onOrbitCancel: cameraActions.cancel,
  onCamera: () => {
    if (showSide !== 'properties') setSide('properties');
    if (views.external) views.showCamera();
    else if (innerWidth > 720 && $('studio').classList.contains('hide-right')) panel('right', true);
  },
  onOpenPanel: safe(switchTab),
  onLayers: (ids) => {
    if (session && !running && !writing && !pump && !commitJob)
      return api('layers', { session, ids });
  },
  onDetail: (box, width, source, request) => {
    if (source !== scene || !session || staleDetails.has(source)) return false;
    if (!running && !writing && !converting && !pump && !commitJob && !previewJob)
      return api('detail', { session, frame: source.frame, box, width, ...request }, { blob: true }).catch(err => {
        if (err.status === 409 && source === scene) {
          staleDetails.add(source);
          recordResult({ warnings: [err.message] }, 'Zoom');
        }
        throw err;
      });
  },
  onSelect: select,
  onDrill: setDrill,
  onCommit: patch,
  onCreate: addObject,
  onDataGesture: safe(dataGesture),
  async onSamplePreview(panel, start, source) {
    if (!session || scene !== source || running || switching || writing || converting) return;
    const token = session, rev = revision;
    const operation = { tool: 'pointlabel', panel, start, snapSample: true, previewSample: true };
    const result = await api('range', { session: token, operation });
    if (session === token && revision === rev && scene === source) return result.sample;
  },
  onDataReadout: gestureText,
  onDataWheel: dataWheel,
  onDataMove: safe((operation) => dataGesture({ ...operation, tool: 'dataMove' })),
  onText: (id, text) => patch({ [id]: { text } }, 'Edit text'),
  onContext: (event, ids) => {
    if (views.external) window.focus();
    contextMenu(event, ids);
  },
  onStatus: status,
  onView: (data) => {
    if (paper.active()) return;
    view = data;
    $('zoom-value').textContent = !hasScene() && reviewImage ? 'Fit' : Math.round(data.zoom * 100) + '%';
  },
  onPointer(point) {
    const fig = nodes.get('fig')?.props;
    const coords = point?.panel && cursorText(nodes.get(point.panel), point);
    pointerReadout =
      coords ||
      (point && fig && point.x >= 0 && point.x <= 1 && point.y >= 0 && point.y <= 1
        ? 'X ' + (point.x * fig.width).toFixed(1) + '   Y ' + (point.y * fig.height).toFixed(1) + ' mm'
        : '');
    // Pointer events can arrive much faster than the display. Avoid forcing
    // layout between successive position reads on the same animation frame.
    if (!pointerFrame) pointerFrame = requestAnimationFrame(() => {
      pointerFrame = 0;
      const target = $('pointer');
      if (target.textContent !== pointerReadout) target.textContent = pointerReadout;
    });
  },
};
const inspectorEvents = {
  positionInfo: () => viewport.positionInfo(),
  positionBy: (dx, dy) => viewport.positionBy(dx,dy),
  onSelect: select,
  onSplitLegend: splitLegends,
  onStatus: status,
  onCommit: patch,
  onPreview: preview,
  onCancel: cancelPreview,
  onReset: resetObjects,
  onLimits: safe((...args) => {
    if (views.external) window.focus();
    return openLimits(...args);
  }),
  onColorLimits: safe((...args) => {
    if (views.external) window.focus();
    return openColorLimits(...args);
  }),
};
const inspector = createInspector($('properties'), inspectorEvents);
let viewport;
const views = createViews({
  viewport: viewportEvents,
  camera: cameraActions,
  inspector: inspectorEvents,
  focus: (v) => {
    viewport = v;
  },
  busy: () => running || writing || converting || closed || switching || booting || $('modal').open,
  tools: TOOLS,
  tool: toolSelect,
  history: historyStep,
  keydown: shortcuts,
  documentCommand,
  parked: (key) => (key === activeTab ? { doc, scene, grayProof, sourceView: reviewImage } : parked.get(key)),
  tabs: listedTabs,
  repaint: markDirty,
  restore: (value) => {
    proof(grayProof);
    sync();
    viewport.restoreView(value);
  },
  select: safe((key, arrange) => switchTab(key, null, arrange)),
  runPage: safe(async key => {
    await switchTab(key);
    if (key === activeTab) await runLinked();
  }),
  place: safe(async (key, pane, point) => {
    await switchTab(pane.key, null, () => pane);
    if (pane === views.pane && activeTab === pane.key) await placeTab(key, point);
  }),
});
const layers = createLayers($('left'), {
  onSelect: select,
  onWindow: safe(openWindowed),
  onSurfaceLabel: (id) => {
    select([id]);
    panel('right', true);
    setSide('properties');
    requestAnimationFrame(() => camera.focusZ());
  },
  onDrill: setDrill,
  onContext: contextMenu,
  onLock: lockObjects,
  onVisible: setVisibility,
  onRename: rename,
  onGroup: group,
  onNudge: nudgeKey,
  onUngroup: ungroup,
  onStatus: status,
});
const styles = createStylePanel($('style-panel'), { onApply: applyStyle, onStatus: status });
const defaultTools = el('div', 'font-library style-defaults');
defaultTools.append(
  button('Apply defaults', 'btn secondary', applyDefaults),
  button('Fonts & defaults', 'btn quiet', configureDefaults, 'settings-2', 14)
);
$('style-panel').prepend(defaultTools);
const dock = createDock({
  exportPair: safe(() => exportFigure('function')),
  plotFile: safe((name) => importPlot(null, name)),
  canPlot: numericFile,
  run: safe(run),
  save: safe(pinCheckpoint),
  isPage: () => Boolean(doc.sheet),
  changed: (flag, unsaved) => {
    sourceDirty = flag;
    unsavedDraft = unsaved;
    markDirty();
  },
  resetSource: () => {
    sourceTitle = '';
  },
  error,
  hasScene,
  name: () => doc.name,
  getCode: async () => {
    await settle();
    return api('code', { session });
  },
});

function markDirty() {
  $('dirty-mark').hidden = !dirty();
  $('history').title = (hasScene() ? 'History · Ctrl+S pins a checkpoint' : 'View saved history') +
    (checkpoints.length ? ' · ' + checkpoints.length + ' pinned' : '');
  document.title =
    doc.name + ' · ' + (document.documentElement.dataset.appTitle || 'PyFigEdit') + ' · ' + location.port;
  const tabs = listedTabs();
  paintTabs(views.tabGroups(tabs, activeTab), activeTab);
  views.paint(tabs, running || writing || booting || switching || converting || closed);
}
const fontMeasure = document.createElement('canvas').getContext('2d');
function measureName() {
  fontMeasure.font = '600 13px Inter, "Malgun Gothic", sans-serif';
  $('doc-name').style.width =
    Math.min(320, Math.max(75, Math.ceil(fontMeasure.measureText($('doc-name').value).width) + 20)) + 'px';
}
// A reference example left open beside a user's plot is not part of its project.
// Linked page sources are still collected by linkedTabs() on a single-tab save.
function separateReference() {
  return tabRows.some((t) => t.transfer) && tabRows.some((t) => !t.transfer);
}
function saveChoices() {
  const single = ['save', 'Save this tab', safe(() => save(false)), 'Ctrl Shift S'];
  const all = [
    'save',
    'Save all tabs (' + tabRows.length + ')',
    safe(() => save(true)),
  ];
  return tabRows.length > 1 ? [single, all] : [['save', 'Save project', safe(() => save(false)), 'Ctrl Shift S']];
}
function controls() {
  defaultTools.firstElementChild.hidden = !Object.keys(config.defaults?.style || {}).length;
  const active = hasScene(),
    busy = running || writing;
  const savedHistory = !active && !!(checkpoints.length || undo.length || redo.length);
  $('history').disabled = busy || (!active && !savedHistory);
  const savedPreview = !active && !!reviewImage && !paper.active();
  for (const id of ['zoom', 'zoom-in', 'zoom-out', 'fit']) $(id).disabled = savedPreview;
  if (!paper.active()) $('zoom-value').textContent = savedPreview ? 'Fit' : Math.round(view.zoom * 100) + '%';
  $('run').hidden = !!doc.sheet;
  $('linked-actions').inert = busy || booting || switching;
  $('fit-labels').disabled = busy || rendering || switching;
  const axesCount = splitTargets().length;
  const byObject = !doc.sheet && axesCount === 1 && canSplitObjects();
  const separable = doc.sheet ? pageItems().length > 0 : axesCount > 1 || byObject;
  const split = currentSplit();
  const rejoin = $('split-history');
  rejoin.hidden = !split && !tabRows.some(t=>t.id===activeTab && t.redoSplit);
  rejoin.disabled = busy || switching || converting || booting;
  const caption = split ? 'Merge' : 'Redo split';
  rejoin.querySelector('span').textContent = caption;
  rejoin.setAttribute('aria-label', caption);
  rejoin.title = split ? 'Merge edits into the full original figure or undo the split' : 'Restore the last split and its edits';
  $('split-axes').hidden = !!split;
  $('split-axes').disabled = !!split || busy || booting || switching || converting || !session || !separable;
  const splitCaption = byObject ? 'Split objects' : 'Split by axes';
  $('split-axes').querySelector('span').textContent = splitCaption;
  $('split-axes').setAttribute('aria-label', splitCaption);
  $('split-axes').title = doc.sheet ? 'Open linked sources beside the page' :
    byObject ? 'Edit individual curves or legends in linked tabs' :
    separable ? 'Edit smaller groups of axes beside the full page' : 'Select a figure with multiple axes or objects';
  $('save-scope').hidden = false;
  const mixed = separateReference();
  const multiple = tabRows.length > 1;
  const saveText = mixed
    ? doc.sheet
      ? 'Save page'
      : 'Save tab'
    : multiple
      ? 'Save all (' + tabRows.length + ')'
      : 'Save';
  $('save').querySelector('span').textContent = saveText;
  $('save').setAttribute('aria-label', multiple ? saveText : 'Save project');
  $('save').title =
    (mixed
      ? doc.sheet
        ? 'Save this page and its linked figures'
        : 'Save this tab only. Use Save options to include other tabs'
      : multiple
        ? 'Save all ' + tabRows.length + ' tabs and history'
        : 'Save editable project and history') + (mixed || !multiple ? ' · Ctrl+Shift+S' : '');
  if (split && multiple && !mixed)
    $('save').title = 'Save all tabs, including the full original, the split page and its source tabs.';
  $('save-scope').disabled = busy || booting || switching;
  $('preflight').disabled = busy || !active;
  $('new-page').disabled = busy || booting || switching;
  $('file-tabs').inert = busy || switching;
  $('select-kind').disabled = busy || !active;
  $('select-kind').classList.toggle('filter-on', pickKind !== 'all');
  $('select-kind').title = 'Select by type · ' + (pickKind === 'all' ? 'All' : pickKind);
  $('add-panel').disabled = $('arrange-panels').disabled = busy || !active;
  $('run').disabled = busy || booting;
  $('undo').disabled = busy || !active || !undo.length;
  $('redo').disabled = busy || !active || !redo.length;
  $('undo').title = 'Undo  Ctrl Z' + (undo.length ? ' · ' + undo.at(-1).label : '');
  $('redo').title = 'Redo  Ctrl Shift Z' + (redo.length ? ' · ' + redo.at(-1).label : '');
  $('code-export').disabled = $('export').disabled = $('copy-output').disabled = !active || busy;
  $('run').disabled =
    $('open-source').disabled =
    $('save').disabled =
    $('file-menu').disabled =
      busy || booting;
  $('doc-name').disabled = busy;
  $('group-menu').disabled = $('align-menu').disabled = $('panel-labels').disabled = !active;
  for (const id of ['range-menu', 'annotation-menu', 'proof']) $(id).disabled = !active || busy || converting;
  $('left').inert = busy || !active;
  $('right').inert = busy || (!active && !savedHistory);
  // A saved project can expose its existing previews before running Python.
  // Leave editing and style controls unavailable until there is a live scene.
  $('style-tab').disabled = !active;
  for (const id of ['props-scroll', 'style-panel', 'paper-controls']) $(id).inert = !active;
  views.host.inert = busy || !active || converting;
  views.tools(displayedTool(), undo.length, redo.length, busy, active);
  const spatial = dimensions(rangeReference()).length === 3;
  $('annotation-menu').disabled = busy || !active || converting || spatial;
  $('annotation-menu').title = spatial
    ? 'Select a 2D data panel for guides and insets.'
    : 'Inset, guides, bands, points and scale bars';
  $('range-menu').title = spatial
    ? 'X, Y and Z limits · Alt + wheel zooms all three axes'
    : 'X and Y limits, box zoom and fit';
  $('dock-content').inert = busy;
  $('connection').className = 'connection ' + (closed ? 'error' : running ? '' : active ? 'ready' : '');
  $('connection').lastElementChild.textContent = closed
    ? 'Disconnected'
    : running
      ? 'Running Python'
      : active
        ? 'Local server'
        : booting
          ? 'Connecting'
          : 'Ready to run';
  $('connection').title = (document.documentElement.dataset.appTitle || 'PyFigEdit') + ' · ' + location.host;
  $('runtime').textContent = config.python
    ? location.host + '  ·  Python ' + config.python + '  ·  Matplotlib ' + config.matplotlib
    : '';
  const checks = scene?.integrity?.checked;
  $('integrity').hidden = !checks;
  const errors = scene?.nodes.filter((n) => n.errorSeries) || [];
  const count = checks - errors.length + new Set(errors.map((n) => n.errorSeries)).size;
  const summary = errors.length && count > 0
    ? count + ' series · ' + checks + ' components checked'
    : checks + ' series checked';
  $('integrity').textContent = checks
    ? summary + (scene.integrity.complete === false ? ' · partial' : ' · values unchanged')
    : '';
  $('object-count').textContent = active
    ? selection.length
      ? selection.length + ' selected'
      : Math.max(0, nodes.size - 1) + ' objects'
    : '';
  if (!active) $('timing').textContent = '';
  $('board-label').hidden = !active;
  if (active) {
    const fig = nodes.get('fig')?.props;
    if (fig)
      $('board-label').lastElementChild.textContent =
        Number(fig.width.toFixed(2)) + ' × ' + Number(fig.height.toFixed(2)) + ' mm';
  }
  if (document.activeElement !== $('doc-name')) {
    $('doc-name').value = doc.name;
    measureName();
  }
  $('drill-out').hidden = !drill;
  if (drill)
    $('drill-out').lastElementChild.textContent =
      (doc.groups.find((g) => g.id === drill)?.name || 'Group') + ' Exit';
  markDirty();
}
function sync(opts = {}) {
  if (tool === 'camera' && !scene?.orbit?.panels.length) toolSelect('select');
  const groupIds = new Set(doc.groups.map((g) => g.id));
  if (drill && !groupIds.has(drill)) drill = null;
  const shared = {
    scene,
    nodeIndex: nodes,
    selection,
    groups: doc.groups,
    selectKind: pickKind,
    drill,
    tool,
    snap,
    locked: doc.locked,
    edits: doc.edits,
    names: doc.names,
  };
  const leaves = validSelected();
  const locked = [...new Set([...doc.locked, ...expand(doc.locked)])];
  viewport.setState({ ...shared, locked, documentId: session });
  camera.sync(nodes, leaves, doc.edits, locked);
  views.syncCamera(nodes, leaves, doc.edits, locked);
  const orbitId = camera.active() || (scene?.orbit?.panels.length === 1 ? scene.orbit.panels[0] : null);
  orbit.prepare(views.host, scene, session, orbitId);
  layers.setState({ ...shared, documentId: session, canWindow:
    !!currentSplit() || views.canRestore(activeTab) || !!tabRows.find(t=>t.id===activeTab)?.redoSplit ||
    (doc.sheet ? !!pageItems().length : splitTargets().length>1 || canSplitObjects()) });
  const properties = {
    ...shared,
    documentId: session,
    selection: leaves.length ? leaves : ['fig'],
    locked,
    fonts: config.fonts || [],
    colormaps: config.colormaps || [],
  };
  inspector.setState(properties);
  const fitting = labelMargins(scene, locked);
  $('fit-labels').hidden = !fitting || !!doc.sheet;
  if (fitting)
    $('fit-labels').title =
      'Make room for ' + fitting.names.join(', ') + ' without changing the axis limits or page size';
  views.updateInspector(properties);
  styles.setState({
    scene,
    selection: leaves,
    noSelection: !selection.length,
    catalog: config.catalog,
    fonts: config.fonts || [],
    preset: doc.preset,
    palette: doc.palette,
    customColors: doc.customColors || [],
    busy: running || writing || rendering,
  });
  $('quick').hidden =
    doc.sheet || !scene || (!!selection.length && !(selection.length === 1 && selection[0] === 'fig'));
  for (const node of $('quick').querySelectorAll('[data-preset]'))
    node.classList.toggle('active', node.dataset.preset === doc.preset);
  if (opts.scroll) $('props-scroll').scrollTop = 0;
  updatePageUI();
  if (showSide === 'history') drawHistory();
  controls();
  if (lastGood?.doc === doc && hasScene()) refreshVisiblePages();
}
function newScene(value) {
  scene = value;
  for (const node of scene?.nodes || []) {
    if (node.name?.includes('$')) node.displayName = layerCaption(node.name);
    if (typeof node.props?.text === 'string' && node.props.text.includes('$'))
      node.displayText = layerCaption(node.props.text);
    if (node.errorSeries && node.typeName === 'Error bars') {
      const match = /^([XY]) error bars · Error bars (\d+)$/.exec(node.name);
      if (match) node.displayName = match[1] + ' errors ' + match[2];
    }
  }
  nodes = indexScene(scene);
}
function select(ids) {
  const next = [...new Set(ids || [])];
  if (same(selection, next)) return;
  selection = next;
  if (
    selection.length &&
    showSide === 'style' &&
    tool !== 'pan' &&
    !$('style-panel').querySelector('[data-scope=selection][aria-pressed=true]')
  )
    setSide('properties');
  sync({ scroll: true });
}
function setDrill(id) {
  drill = id || null;
  sync();
}
function setSide(name) {
  showSide = name;
  $('props-scroll').hidden = name !== 'properties';
  $('style-panel').hidden = name !== 'style';
  $('history-panel').hidden = name !== 'history';
  setPressed($('history'), name === 'history');
  if (name === 'history') drawHistory();
  setPressed($('properties-tab'), name === 'properties');
  setPressed($('style-tab'), name === 'style');
}
function toolSelect(value) {
  if (value === 'camera' && (tool === 'camera' || !scene?.orbit?.panels.length)) value = 'select';
  if (tool !== value) cancelWheel();
  const cameraChanged = (value === 'camera') !== (tool === 'camera');
  tool = value;
  viewport.setState({ tool });
  if (cameraChanged) {
    camera.update({});
    views.updateCamera({});
  }
  paintToolButtons();
}
// A held wheel button borrows Pan without changing the selected edit tool.
function displayedTool() {
  return viewport.middlePan ? 'pan' : tool;
}
function paintToolButtons() {
  const current = displayedTool();
  for (const node of $('tool-buttons').children) setPressed(node, node.dataset.tool === current);
  const active = dataTools.find((item) => item[0] === current);
  setPressed($('range-menu'), rangeTools.includes(active));
  setPressed($('annotation-menu'), annotationTools.includes(active));
  const hint = $('tool-hint');
  hint.hidden = !active;
  if (active) {
    hint.querySelector('strong').textContent = active[2];
    const count = rangeTools.includes(active) ? selectedPanels(nodes, validSelected()).length : 0;
    hint.querySelector('span').textContent =
      active[4] + (count > 1 ? ' Ctrl+drag to apply to ' + count + ' selected. Check units.' : '');
  }
  if (doc.sheet)
    $('page-start').hidden = current !== 'select' || Object.keys(doc.edits).some((k) => k.startsWith('new:'));
  views.tools(current, undo.length, redo.length, running || writing, hasScene());
}

function proof(value, announce = false) {
  grayProof = !!value;
  setPressed($('proof'), grayProof);
  views.host.dataset.proof = grayProof ? 'gray' : 'color';
  $('proof-hint').hidden = !grayProof;
  $('paper-preview').classList.toggle('is-gray', grayProof);
  if (grayProof && announce) toast('Grayscale preview. Exports and Python code retain their colors.');
}

function panelLocks() {
  return [...new Set([...doc.locked, ...expand(doc.locked)])];
}

function toolItems(items) {
  return items.map(([id, glyph, label, key]) => [
    id === tool ? 'check' : glyph,
    label,
    () => toolSelect(id),
    key,
  ]);
}

function rangeReference() {
  const selected = selectedPanels(nodes, validSelected());
  return (
    nodes.get(selected[0]) || [...nodes.values()].find((n) => n.kind === 'axes' && n.props.visible !== false)
  );
}
function rangeMenu() {
  const ref = rangeReference();
  const dims = dimensions(ref);
  const spatial = dims.length === 3;
  const peers = [...nodes.values()].filter(
    (n) => n.kind === 'axes' && n.props.visible !== false && dimensions(n).length === dims.length
  );
  const fits = supportsFits(ref);
  menu($('range-menu'), [
    ['sliders-horizontal', 'Axis limits…', safe(() => openLimits()), 'D'],
    ...(spatial ? [] : [null, ...toolItems(rangeTools)]),
    null,
    ['scan', 'Fit all data', safe(() => quickRange('data')), 'F', !fits],
    ...(spatial
      ? [['move-vertical', 'Fit Z to visible X / Y', safe(() => quickRange('window', 'z')), null, !fits]]
      : []),
    [
      'move-vertical',
      spatial ? 'Fit Y to visible X / Z' : 'Fit Y to visible X',
      safe(() => quickRange('window')),
      null,
      !fits,
    ],
    ['rotate-ccw', 'Restore source limits', safe(() => quickRange('reset')), null, ref?.kind === 'inset'],
    null,
    [
      'arrow-left-right',
      'Match panel limits…',
      safe(() => openLimits(undefined, Object.fromEntries(dims.map((d) => [d, { mode: 'match' }])))),
      null,
      peers.length < 2,
    ],
    ['palette', 'Color range…', safe(() => openColorLimits()), 'C', !scaleTargets(nodes).length],
  ]);
}

async function openLimits(ids, initial) {
  if (!hasScene() || converting || running || writing || $('modal').open) return;
  toolSelect('select');
  await settle();
  if (!hasScene() || running || writing || $('modal').open) return;
  const chosen = selectedPanels(nodes, ids || validSelected());
  const result = await rangeDialog({
    nodes,
    doc,
    ids: chosen,
    initial,
    locked: panelLocks(),
    preview,
    cancelPreview,
  });
  if (result) {
    setSide('properties');
    change({ ...doc, edits: mergeEdits(doc.edits, result.patch, scene) }, 'Axis limits', result.ids);
  }
}

async function openColorLimits(ids) {
  if (!hasScene() || converting || running || writing || $('modal').open) return;
  toolSelect('select');
  await settle();
  if (!hasScene() || running || writing || $('modal').open) return;
  const picked = ids || validSelected();
  const result = await colorDialog({ nodes, doc, ids: picked, preview, cancelPreview });
  if (result) {
    setSide('properties');
    change(
      { ...doc, edits: mergeEdits(doc.edits, result.patch, scene) },
      'Color range',
      picked.length === 1 &&
        nodes.get(picked[0])?.kind === 'colorbar' &&
        result.ids.length === 1 &&
        scaleTargets(nodes, picked)[0] === result.ids[0]
        ? picked
        : result.ids
    );
  }
}

async function quickRange(mode, dim = 'y') {
  if (!hasScene() || converting || running || writing) return;
  await settle();
  const available = [...nodes.values()].filter((n) => n.kind === 'axes' && n.props.visible !== false);
  const chosen = selectedPanels(nodes, validSelected());
  const ids = chosen.length ? chosen : available.length === 1 ? [available[0].id] : [];
  const dims = dimensions(rangeReference());
  const rules = mode === 'window' ? { [dim]: { mode } } : Object.fromEntries(dims.map((d) => [d, { mode }]));
  if (!ids.length || ids.some((key) => dimensions(nodes.get(key)).length !== dims.length))
    return openLimits(undefined, rules);
  const proposal = limitPatch(nodes, ids, ids[0], rules, panelLocks());
  toolSelect('select');
  const next = mergeEdits(doc.edits, proposal, scene);
  if (mode === 'reset' && same(doc.edits, next))
    return toast('Already at source limits. Use Fit all data to show the full range.');
  change({ ...doc, edits: next }, mode === 'reset' ? 'Restore source limits' : 'Fit data', ids);
}

function cancelWheel() {
  clearTimeout(wheelTimer);
  wheelJob = null;
}
function dataWheel({ panel, start, dims, step, useSelection = false }) {
  if (!hasScene() || running || writing || !Number.isFinite(step)) return;
  const total =
    wheelJob?.panel === panel && wheelJob?.dims === dims && wheelJob?.useSelection === useSelection
      ? wheelJob.step + step
      : step;
  wheelJob = { panel, start, dims, step: total, useSelection, session, rev: revision };
  clearTimeout(wheelTimer);
  wheelTimer = setTimeout(
    safe(async () => {
      const task = wheelJob;
      if (!task) return;
      await settle();
      if (task !== wheelJob || task.session !== session || task.rev !== revision || $('modal').open) return;
      cancelWheel();
      if (!task.step) return;
      await dataGesture({
        tool: 'rangeWheel',
        panel: task.panel,
        start: task.start,
        dims: task.dims,
        useSelection: task.useSelection,
        factor: Math.exp(Math.min(2.2, Math.max(-2.2, task.step * 0.002))),
      });
    }),
    100
  );
}

async function dataGesture(operation) {
  if (!hasScene() || converting || running || writing) return;
  const id = operation.panel,
    pane = nodes.get(id);
  if (!pane) return;
  if (dimensions(pane).length === 3) {
    if (operation.tool === 'rangeWheel') {
      const rules = {};
      for (const dim of dimensions(pane)) {
        const a = axisInfo(pane, dim),
          t = (1 - operation.factor) / 2;
        const min = dataAt(a, t),
          max = dataAt(a, 1 - t);
        if (min === null || max === null) return status('Use Axis limits to set this scale.');
        rules[dim] = { mode: 'manual', min, max };
      }
      const next = limitPatch(nodes, [id], id, rules, panelLocks());
      change({ ...doc, edits: mergeEdits(doc.edits, next, scene) }, 'Zoom XYZ', [id]);
    } else if (operation.tool?.startsWith('range')) return openLimits([id]);
    else status('Select a 2D panel for data annotations.');
    return;
  }
  const held = panelLocks();
  if (held.includes(id) || held.includes(operation.id)) return status('Unlock this object to continue.');
  const token = session,
    rev = revision,
    requested = doc,
    original = scene;
  const targeted = operation.useSelection ? validSelected() : null;
  converting = true;
  views.host.toggleAttribute('data-converting', true);
  controls();
  try {
    await settle();
    // Two quick pans are relative displacements. Apply the second to the
    // first one's committed limits only if its panel and document survived.
    const current = nodes.get(id);
    const samePanel = operation.tool === 'rangePan' && requested === doc &&
      current?.kind === pane.kind && current.props?.visible !== false &&
      dimensions(current).length === 2 && same(current.box, pane.box) &&
      original.width === scene?.width && original.height === scene?.height;
    if (session !== token || revision !== rev || (original !== scene && !samePanel) || running || writing) {
      return status('Figure changed. Drag again.');
    }
    const { create, patch: values } = await api('range', { session, operation });
    if (session !== token || revision !== rev || running || writing) return;
    const kind = operation.tool;
    if (create) {
      setSide('properties');
      addObject(kind, create);
    } else if (values && Object.keys(values).length) {
      if (kind === 'dataMove') {
        patch(values, 'Move guide or band');
      } else if (kind === 'insetROI') {
        patch(values, 'Edit inset region');
      } else {
        for (const key of Object.keys(values[id] || {}))
          if (sharedIds(current, key[0]).some((peer) => held.includes(peer)))
            return status('Check the locks on linked panels.');
        const planned = targeted ? selectedRangePatch(nodes, id, targeted, values[id], held) : values;
        if (!['rangePan', 'rangeWheel'].includes(kind)) toolSelect('select');
        setSide('properties');
        change(
          { ...doc, edits: mergeEdits(doc.edits, planned, scene) },
          targeted ? 'Set panel limits' : kind === 'rangePan' ? 'Pan axes' : 'Zoom to region',
          targeted ? selection : [id]
        );
      }
    }
  } finally {
    converting = false;
    views.host.toggleAttribute('data-converting', false);
    controls();
  }
}
function snapToggle() {
  snap = !snap;
  setPressed($('snap'), snap);
  viewport.setState({ snap });
}
function quickStyles() {
  const root = $('quick'),
    head = el('div', 'quick-heading');
  const more = button('See all', 'quick-more', () => setSide('style'));
  more.append(icon('chevron-right', 12));
  head.append(el('h3', '', 'Quick styles'), more);
  const widths = el('div', 'psp-segments quick-width');
  widths.setAttribute('role', 'group');
  widths.setAttribute('aria-label', 'Quick style width');
  root.replaceChildren(head, widths);
  let column = null;
  for (const [key, name] of [[null, 'Keep size'], ['single', 'Single'], ['double', 'Double']]) {
    const option = button(name, 'psp-segment', () => {
      column = key;
      for (const sibling of widths.children) setPressed(sibling, sibling === option);
      for (const row of root.querySelectorAll('[data-preset]')) {
        const style = config.catalog.presets.find((item) => item.id === row.dataset.preset);
        row.querySelector('small').textContent = key ? style[key] + ' mm' : '';
      }
    });
    option.dataset.column = key || 'keep';
    option.title = key ? name + ' column · keep aspect ratio' : 'Keep current figure size';
    setPressed(option, !key);
    widths.append(option);
  }
  for (const id of ['nature-communications', 'pnas', 'prl', 'ieee']) {
    const preset = config.catalog.presets.find((p) => p.id === id);
    if (!preset) continue;
    const palette = config.catalog.palettes.find((p) => p.id === preset.palette);
    const b = button(preset.name, 'quick-choice', () =>
      applyStyle({ preset: id, column, targets: null }, preset.name)
    );
    b.dataset.preset = id;
    const colors = el('div', 'quick-swatch');
    for (const color of palette.colors.slice(0, 4)) {
      const chip = el('i');
      chip.style.background = color;
      colors.append(chip);
    }
    b.append(el('small'), colors);
    root.append(b);
  }
  root.append(
    button(
      'Place on a new page',
      'btn secondary compose-here',
      safe(() => addPageWith(activeTab)),
      'panels-top-left'
    )
  );
}

function snapshot(label = '') {
  return { doc, selection: [...selection], drill, label };
}
function restore(s) {
  doc = s.doc;
  selection = s.selection;
  drill = s.drill;
}
function remember() {
  lastGood = { ...snapshot(), undo: [...undo], redo: [...redo] };
}
function change(next, label = 'Edit', selectAfter = selection) {
  if (!hasScene() || running || writing || leavingTab) return;
  if (same(doc.edits, next.edits) && same(meta(doc), meta(next))) {
    cancelPreview();
    newScene({ ...scene });
    sync();
    return;
  }
  if (!(repeatingNudge && label === 'Nudge' && undo.at(-1)?.label === label))
    undo = [...undo.slice(-99), snapshot(label)];
  redo = [];
  doc = next;
  selection = [...selectAfter];
  queueCommit(label);
}
function patch(values, label = 'Change properties') {
  // The built-in field template uses the very same variable for height and
  // color. Respect independent colorbar labels and arbitrary authored plots.
  if (['surface', 'contour3d', 'map'].includes(plotKind)) {
    for (const [key, fields] of Object.entries(values)) {
      const changed = nodes.get(key);
      const text = changed?.kind === 'zlabel' ? fields.text : fields.zLabel;
      if (text === undefined) continue;
      const axis = changed.kind === 'zlabel' ? nodes.get(changed.parent) : changed;
      const bar = scene.nodes.find(
        (n) => n.kind === 'colorbar' && nodes.get(n.colorSource)?.parent === axis.id
      );
      const caption =
        bar && scene.nodes.find((n) => n.parent === bar.id && ['xlabel', 'ylabel'].includes(n.kind));
      if (
        !caption ||
        values[bar.id] ||
        values[caption.id] ||
        doc.locked.includes(bar.id) ||
        doc.locked.includes(caption.id)
      )
        continue;
      if ((axis.props.zLabel ?? '') === (caption.props.text ?? ''))
        values = { ...values, [caption.id]: { text } };
    }
  }
  change({ ...doc, edits: mergeEdits(doc.edits, values, scene) }, label);
}
function historyItem(item, images) {
  return { label: item.label, ...meta(item.doc), edits: item.doc.edits, thumbnail: images.get(item.doc) };
}
function historyTargets(state) {
  const refs = new Set([...Object.keys(state.edits), ...state.locked, ...Object.keys(state.names)]);
  for (const props of Object.values(state.edits)) {
    if (props.panel) refs.add(props.panel);
    if (props.legendSource) refs.add(props.legendSource);
  }
  for (const group of state.groups) for (const id of group.children) refs.add(id);
  return [...refs].filter(id => !/^(new|group):/.test(id));
}
function checkpointAnchors(state, catalog = {}) {
  return Object.fromEntries(historyTargets(state).filter(id => catalog[id]).map(id => [id, catalog[id]]));
}
// Manual checkpoints belong to the tab, independently of undo, redo and the
// eight-entry preview cache. Capture the committed image, never a hover preview.
function pinCheckpoint() {
  if (pinJob) return pinJob;
  if (running || writing || switching || converting || closed || !hasScene())
    return toast('Wait for the figure to finish rendering before pinning a checkpoint.');
  pinJob = addCheckpoint().finally(() => { pinJob = null; });
  return pinJob;
}
async function addCheckpoint() {
  const tab = activeTab, token = session;
  await settle();
  if (tab !== activeTab || token !== session || !hasScene() || closed) return;
  const state = structuredClone({ ...meta(doc), edits: doc.edits, anchors: checkpointAnchors(doc, doc.anchors) });
  const thumbnail = await historyPreview(scene.image);
  if (!thumbnail) throw Error('Could not capture a preview. Try pinning again.');
  if (tab !== activeTab || token !== session || closed) return;
  const lastNumber = checkpoints.reduce((max, point) =>
    Math.max(max, Number(/^Checkpoint (\d+)/.exec(point.label)?.[1]) || 0), checkpoints.length);
  const label = 'Checkpoint ' + (lastNumber + 1) + ' · ' +
    new Date().toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'medium', hour12: false });
  checkpoints = [...checkpoints, { ...state, label, thumbnail }];
  repeatingNudge = false;
  markDirty();
  if (showSide === 'history') drawHistory();
  toast('Checkpoint pinned in this tab. Save the project to keep it after closing.', 'ok',
    { label: 'History', action: () => setSide('history') });
}
async function restoreCheckpoint(row) {
  if (!hasScene() || running || writing || switching) return;
  await settle();
  if (!checkpoints.includes(row)) return;
  const original = session, rev = revision, tab = activeTab;
  const layout = {
    schema: 'pyfigedit-layout/1', ...meta(row), edits: row.edits, anchors: row.anchors || {},
  };
  const { settings, stale } = await api('layout/open', { session, layout });
  if (tab !== activeTab || session !== original || rev !== revision || running || writing ||
      switching || !checkpoints.includes(row)) return;
  if (stale.length) {
    dock.log('Checkpoint targets changed', stale.join('\n'), 'warn');
    toast('The figure changed. Checkpoint kept. No edits applied.', '', {
      label: 'Show log', action: () => dock.show('log'),
    });
    return;
  }
  change({ ...doc, ...settings, name: row.name }, 'Restore · ' + row.label, []);
}
function renameCheckpoint(row, label) {
  if (running || writing || switching || !checkpoints.includes(row)) return;
  checkpoints = checkpoints.map(point => point === row ? { ...point, label } : point);
  markDirty();
  drawHistory();
}
async function removeCheckpoint(row) {
  if (running || writing || switching || !checkpoints.includes(row)) return;
  if (!(await ask('Remove checkpoint?', row.label + ' and its preview will be removed from this tab.', 'Remove', true)))
    return;
  if (!checkpoints.includes(row)) return;
  checkpoints = checkpoints.filter((p) => p !== row);
  if (checkpoints.length === savedCheckpoints.length && checkpoints.every((p, i) => p === savedCheckpoints[i]))
    checkpoints = savedCheckpoints;
  markDirty();
  drawHistory();
}
function rememberThumbnail(key, src, images) {
  if (!src) return;
  images.delete(key);
  images.set(key, src);
  while (images.size > 8) images.delete(images.keys().next().value);
}
function captureThumbnail() {
  if (!scene?.image) return;
  const key = doc,
    images = thumbnails;
  historyPreview(views.host.querySelector('.pfe-vp-image')).then((src) => {
    if (!src) return;
    rememberThumbnail(key, src, images);
    if (images === thumbnails && showSide === 'history') drawHistory();
  });
}
function drawHistory() {
  const states = [...undo, snapshot(), ...[...redo].reverse()];
  const first = undo.length + redo.length >= 100 ? 'Oldest available edit' : 'Initial figure';
  const labels = [first, ...undo.map((s) => s.label), ...[...redo].reverse().map((s) => s.label)];
  const current = undo.length;
  historyRows(
    $('history-panel'),
    states,
    labels,
    current,
    thumbnails,
    safe(async (next) => {
      if (!hasScene() || running || writing || current === next) return;
      const before = revision;
      await settle();
      if (revision !== before || current !== undo.length) return;
      undo = states.slice(0, next).map((s, i) => ({ ...s, label: labels[i + 1] }));
      redo = states
        .slice(next + 1)
        .map((s, i) => ({ ...s, label: labels[next + 1 + i] }))
        .reverse();
      restore(states[next]);
      queueCommit('Restore · ' + labels[next]);
    }),
    {
      checkpoints, previewOnly: !hasScene(), pin: safe(pinCheckpoint), restore: safe(restoreCheckpoint),
      rename: renameCheckpoint, remove: safe(removeCheckpoint),
      nameFor: id => nodes.get(id)?.displayName || nodes.get(id)?.name || doc.anchors?.[id]?.[1],
    }
  );
}
$('history').onclick = () => setSide(showSide === 'history' ? 'properties' : 'history');

function historyStep(back) {
  if (running || writing || leavingTab || !hasScene()) return;
  const list = back ? undo : redo;
  if (!list.length) return;
  const item = list.at(-1),
    prev = snapshot(item.label);
  if (back) {
    undo = list.slice(0, -1);
    redo = [...redo, prev];
  } else {
    redo = list.slice(0, -1);
    undo = [...undo, prev];
  }
  restore(item);
  queueCommit((back ? 'Undo · ' : 'Redo · ') + item.label);
}
function queueCommit(label) {
  ++revision;
  ++previewRev;
  ++previewEpoch;
  previewJob = null;
  commitJob = { rev: revision, session, label, state: { ...snapshot(), undo: [...undo], redo: [...redo] } };
  startPump();
  sync();
}
function preview(values, notify) {
  if (!hasScene() || running || writing) return;
  previewJob = {
    rev: ++previewRev,
    epoch: previewEpoch,
    session,
    edits: mergeEdits(doc.edits, values, scene),
    notify,
  };
  // Keyboard and spinner actions can commit in this same turn. Do not
  // block the final render on an identical, already obsolete preview.
  if (scene.nodes.length >= 100 && !notify) {
    const task = previewJob;
    queueMicrotask(() => {
      if (previewJob === task) startPump();
    });
  } else startPump();
}
function cancelPreview() {
  previewRev++;
  previewEpoch++;
  previewJob = null;
  if (scene) viewport.setState({ scene });
}
function startPump() {
  if (!pump)
    pump = runPump().finally(() => {
      pump = null;
      if (commitJob || previewJob) startPump();
    });
}
async function settle() {
  cancelPreview();
  while (pump) await pump;
}
function spin(yes) {
  clearTimeout(spinTimer);
  if (yes)
    spinTimer = setTimeout(() => {
      $('drawing-status').hidden = false;
    }, 220);
  else $('drawing-status').hidden = true;
  rendering = yes;
  $('fit-labels').disabled = yes || running || writing || switching;
  styles.setState({ busy: yes || running || writing });
}
function unpackGeometry(node) {
  if (!node.geometry64) return node;
  const [field, sizes, base64] = node.geometry64;
  const bytes = Uint8Array.fromBase64
    ? Uint8Array.fromBase64(base64)
    : Uint8Array.from(atob(base64), c => c.charCodeAt(0));
  const coords = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let i = 0;
  const paths = sizes.map(size => Array.from({length:size}, () => {
    const point = [coords.getFloat64(i,true),coords.getFloat64(i+8,true)];
    i += 16;
    return point;
  }));
  node[field] = field === 'points' ? paths[0] : paths;
  delete node.geometry64;
  return node;
}
async function runPump() {
  while (commitJob || previewJob) {
    const commit = commitJob;
    const task = commit || previewJob;
    if (commit) commitJob = null;
    else previewJob = null;
    if (commit) spin(true);
    try {
      const result = await api(
        'render',
        commit
          ? {
              session: task.session,
              edits: task.state.doc.edits,
              base: lastGood?.scene?.frame,
              width: renderWidth,
              meta: meta(task.state.doc),
            }
          : {
              session: task.session,
              edits: task.edits,
              base: lastGood?.scene?.frame,
              width: renderWidth,
              preview: true,
              includeRanges: Boolean(task.notify),
            }
      );
      if (session !== task.session) continue;
      if (result.prefix)
        result.scene.image = lastGood.scene.image.slice(0, result.prefix) + result.scene.image;
      if (!commit) {
        // Draw the latest completed preview even if a newer input is waiting.
        // Only the last request updates numeric feedback in the inspector.
        if (task.epoch === previewEpoch && scene && !commitJob) {
          viewport.setState({ scene: { ...scene, image: result.scene.image, preview: true } });
          if (task.rev === previewRev) task.notify?.(null, result.scene.ranges, result.scene.colorLimits);
        }
        continue;
      }
      if (result.updates) {
        const updates = new Map(result.updates.map((node) => [node.id, unpackGeometry(node)]));
        result.scene.bindings = lastGood.scene.bindings;
        result.scene.nodes = lastGood.scene.nodes.map((node) => updates.get(node.id) || node);
      }
      lastGood = { ...task.state, scene: result.scene };
      if (task.rev !== revision) continue;
      newScene(result.scene);
      $('timing').textContent = result.cached ? 'Cached' : result.ms + ' ms';
      recordResult(result);
      sync();
      captureThumbnail();
      dock.invalidate();
    } catch (err) {
      if (!commit && task.rev === previewRev && task.session === session) task.notify?.(err);
      if (commit && task.rev === revision && task.session === session) {
        orbit.cancel();
        if (lastGood) {
          restore(lastGood);
          undo = lastGood.undo;
          redo = lastGood.redo;
          newScene({ ...(lastGood.scene || scene) });
        }
        ++previewRev;
        previewJob = null;
        sync();
        error(err);
      }
    } finally {
      if (commit) spin(false);
    }
  }
}

async function applyDefaults() {
  const style = config.defaults?.style || {};
  if (Object.keys(style).length) return applyStyle({ ...style, targets: null }, 'Apply defaults');
  toast('Choose a starting style or font in Fonts & defaults.');
}
async function configureDefaults() {
  if (booting || running || writing) return;
  const choice = await preferences(
    config,
    (fonts) => {
      config.fonts = fonts;
      sync();
    },
    hasScene()
  );
  controls();
  if (choice?.apply) await applyDefaults();
  else if (choice) toast('Defaults saved on this computer.', 'ok');
}

async function applyStyle(request, label) {
  if (!hasScene() || running || writing || leavingTab) return;
  const token = session, tab = activeTab, rev = revision, id = ++styleRequest;
  const current = () => !leavingTab && !closed && token === session &&
    tab === activeTab && rev === revision && id === styleRequest;
  try {
    await settle();
    if (!current()) return;
    if (doc.locked.includes('fig') && request.column) {
      toast('Unlock the figure size first.');
      return;
    }
    if (request.targets?.includes('fig')) request = { ...request, targets: null };
    const response = await api('style', { session: token, ...request }, { tab });
    if (!current()) return;
    const preset = request.preset || doc.preset;
    const custom = Array.isArray(request.palette);
    const pal = custom
      ? 'custom'
      : request.palette ||
        (request.preset && !request.keep_colors
          ? config.catalog.presets.find((p) => p.id === preset)?.palette
          : '') ||
        doc.palette;
    if (!Object.keys(response.patch).length) {
      toast('No applicable changes.');
      return;
    }
    change(
      {
        ...doc,
        edits: mergeEdits(doc.edits, response.patch, scene),
        preset,
        palette: pal,
        customColors: custom ? request.palette : doc.customColors,
      },
      label || 'Change style'
    );
  } catch (err) {
    if (current()) error(err);
  }
}

function resettableFields(id) {
  const node = nodes.get(id);
  if (!node || (id.startsWith('new:') && !node.authored)) return [];
  return Object.keys(doc.edits[id] || {}).filter(
    (key) => key !== 'kind' && !(doc.locked.includes(id) && isNodeGeometry(node, key))
  );
}
function resetObjects(ids) {
  const next = { ...doc.edits };
  for (const id of ids) {
    const fields = resettableFields(id);
    if (!fields.length) continue;
    next[id] = { ...next[id] };
    for (const key of fields) delete next[id][key];
    if (!Object.keys(next[id]).length) delete next[id];
  }
  change({ ...doc, edits: next }, 'Reset selection');
}
function resetAll() {
  if (!hasScene()) return;
  const reset = emptyLayout(doc);
  change({ ...reset, anchors: doc.anchors }, 'Reset all edits', []);
}
function addObject(kind, props) {
  const id = uid('new:');
  const defaults =
    kind === 'note'
      ? {
          family:
            (config.defaults?.style?.typography?.family !== 'keep' &&
              config.defaults?.style?.typography?.family) ||
            'DejaVu Sans',
          weight: 'normal',
          style: 'normal',
          rotation: 0,
          alpha: 1,
          text: 'Text',
        }
      : annotationTools.some((item) => item[0] === kind)
        ? {}
        : { linestyle: '-' };
  const record = { kind, ...defaults, zorder: 12, visible: true, ...props };
  const groups = doc.groups.map((g) => (g.id === drill ? { ...g, children: [...g.children, id] } : g));
  toolSelect('select');
  change({ ...doc, groups, edits: { ...doc.edits, [id]: record } }, 'Add element', [id]);
}
function addPanelLabels(format) {
  if (!hasScene()) return;
  const tags = panelLabels(scene, validSelected(), format);
  if (!tags.length) {
    toast('No visible panels.');
    return;
  }
  const edits = { ...doc.edits },
    ids = [];
  const fig = nodes.get('fig').props;
  let count = 0;
  for (const { panel, text, existing } of tags) {
    if (existing) {
      ids.push(existing);
      if (edits[existing]?.panel === panel && edits[existing].text !== text) {
        edits[existing] = { ...edits[existing], text };
        count++;
      }
      continue;
    }
    const id = uid('new:');
    const font = [...nodes.values()].find((n) => n.parent === panel && n.kind === 'xlabel')?.props;
    edits[id] = {
      kind: 'note',
      panel,
      text,
      x: 0,
      y: 0,
      dx: 2 / fig.width,
      dy: 1.8 / fig.height,
      ha: 'left',
      va: 'top',
      size: font?.size || 10,
      family: font?.family || 'DejaVu Sans',
      weight: 'bold',
      style: 'normal',
      color: font?.color || '#182233',
      alpha: 1,
      rotation: 0,
      visible: true,
      zorder: 15,
    };
    ids.push(id);
    count++;
  }
  toolSelect('select');
  if (!count) {
    select(ids);
    toast('Selected existing panel labels.');
    return;
  }
  change({ ...doc, edits }, 'Add panel labels', ids);
  setSide('properties');
}
function panelLabelMenu() {
  const selected = validSelected().some((id) => ['axes', 'panel'].includes(nodes.get(id)?.kind));
  const formats = [
    ['(a)', '(a)   (b)   (c)'],
    ['a', 'a    b    c'],
    ['(A)', '(A)   (B)   (C)'],
    ['A', 'A    B    C'],
    ['(1)', '(1)   (2)   (3)'],
  ];
  menu($('panel-labels'), [
    selected ? 'Label selected panels' : 'Label all panels',
    ...formats.map(([format, label]) => ['type', label, () => addPanelLabels(format)]),
    null,
    ['mouse-pointer-2', 'Select labels', () => viewport.selectByKind('labels')],
    ...(doc.sheet
      ? [
          [
            'trash-2',
            'Remove page labels',
            () => {
              const tags = Object.entries(doc.edits)
                .filter(
                  ([, p]) =>
                    p.kind === 'note' &&
                    p.panel &&
                    doc.edits[p.panel]?.kind === 'panel' &&
                    /^\(?[a-z0-9]{1,3}\)?$/i.test(p.text)
                )
                .map(([id]) => id);
              change(removeSelection(doc, scene, tags), 'Remove page labels', []);
            },
          ],
        ]
      : []),
  ]);
}
function duplicate() {
  const ids = validSelected().filter((k) => k.startsWith('new:') && (doc.edits[k] || nodes.get(k)?.authored));
  if (!ids.length) {
    toast('Choose a shape, text or a placed panel to duplicate.');
    return;
  }
  const edits = { ...doc.edits },
    newIds = [];
  const copies = new Map(ids.map((id) => [id, uid('new:')]));
  for (const [label, spec] of Object.entries(doc.edits)) {
    if (
      spec.kind === 'note' &&
      copies.has(spec.panel) &&
      doc.edits[spec.panel]?.kind === 'panel' &&
      !copies.has(label)
    ) {
      copies.set(label, uid('new:'));
      ids.push(label);
    }
  }
  const fig = nodes.get('fig').props;
  for (const key of ids) {
    const a = { ...nodes.get(key)?.authored, ...edits[key] },
      id = copies.get(key);
    if (a.kind === 'note' && copies.has(a.panel)) {
      edits[id] = { ...a, panel: copies.get(a.panel) };
      continue;
    }
    if (['vline', 'hline', 'vspan', 'hspan'].includes(a.kind)) {
      const dim = a.kind.startsWith('v') ? 'x' : 'y';
      const axis = axisInfo(nodes.get(a.panel), dim);
      const copy = { ...a };
      const log = axis.scale === 'log';
      for (const field of a.kind.endsWith('line') ? ['value'] : ['start', 'end']) {
        const t = log
          ? Math.log(a[field] / axis.min) / Math.log(axis.max / axis.min)
          : (a[field] - axis.min) / (axis.max - axis.min);
        if (log || axis.scale === 'linear')
          copy[field] = dataAt(axis, t + (t > 0.95 ? -0.035 : 0.035)) ?? a[field];
      }
      edits[id] = copy;
    } else if (a.kind === 'inset') {
      const parent = nodes.get(a.panel)?.box;
      edits[id] = {
        ...a,
        x: a.x + 2 / fig.width / (parent?.[2] || 1),
        y: a.y + 2 / fig.height / (parent?.[3] || 1),
      };
    } else {
      edits[id] = a.panel
        ? { ...a, dx: (a.dx || 0) + 2 / fig.width, dy: (a.dy || 0) + 2 / fig.height }
        : { ...a, x: a.x + 2 / fig.width, y: a.y + 2 / fig.height };
    }
    newIds.push(id);
  }
  change({ ...doc, edits }, 'Duplicate element', newIds);
}
function remove() {
  const next = removeSelection(doc, scene, selection);
  if (same(next.edits, doc.edits)) return toast('This object cannot be deleted.');
  change(next, 'Remove or hide', []);
}
function group() {
  const result = groupSelection(doc, selection);
  if (result) change(result.doc, 'Group', result.selection);
  else toast('Select two or more objects.');
}
function splitLegends() {
  const legends = validSelected().map((id) => nodes.get(id)).filter((n) => n?.legendParts?.length);
  if (!legends.length) return;
  const edits = { ...doc.edits };
  const selected = [];
  for (const legend of legends) {
    edits[legend.id] = { ...edits[legend.id], visible: false };
    for (const part of legend.legendParts) {
      const id = uid('new:');
      edits[id] = {
        kind: 'legend',
        legendSource: legend.id,
        ...(legend.parent !== 'fig' ? { panel: legend.parent } : {}),
        ...part,
        visible: true,
      };
      selected.push(id);
    }
    if (legend.legendTitle) {
      const id = uid('new:');
      edits[id] = { kind: 'note', ...legend.legendTitle, ha: 'left', va: 'top', visible: true };
      selected.push(id);
    }
  }
  change({ ...doc, edits }, 'Ungroup legend entries', selected.slice(0, 1));
}
function ungroup() {
  if (selection.some((id) => nodes.get(id)?.legendParts?.length)) return splitLegends();
  if (!selection.some((id) => id.startsWith('group:'))) return toast('Select a group to split.');
  const result = ungroupSelection(doc, selection);
  change(result.doc, 'Ungroup', result.selection);
}
function lockObjects(ids) {
  change(toggleLock(doc, scene, ids), 'Change position lock');
}
function setVisibility(ids, value) {
  const changes = {};
  for (const id of expand(ids)) if ('visible' in nodes.get(id).props) changes[id] = { visible: value };
  if (!Object.keys(changes).length) return toast('Visibility cannot be changed.');
  patch(changes, value ? 'Show object' : 'Hide object');
}
function rename(id, name) {
  if (id.startsWith('group:'))
    change({ ...doc, groups: doc.groups.map((g) => (g.id === id ? { ...g, name } : g)) }, 'Rename group');
  else change({ ...doc, names: { ...doc.names, [id]: name } }, 'Rename layer');
}
async function copySelectionPng() {
  const ids = validSelected();
  if (!ids.length || !hasScene()) return;
  const token = session;
  const win = views.host.ownerDocument.defaultView;
  if (!win.navigator.clipboard?.write || !win.ClipboardItem)
    throw Error('This browser cannot copy PNG images to the clipboard.');
  const png = settle().then(() => {
    if (session !== token) throw Error('Figure changed before copying.');
    return api('selection-png', { session: token, ids }, { blob: true });
  });
  await win.navigator.clipboard.write([new win.ClipboardItem({ 'image/png': png })]);
  toast('Selection copied as PNG', 'ok');
}
function copyStyle() {
  const ids = validSelected();
  if (ids.length !== 1) {
    toast('Select one object to copy its style.');
    return;
  }
  copiedStyle = extractStyle(nodes.get(ids[0]));
  if (copiedStyle) toast('Style copied · Ctrl Alt V to paste', 'ok');
}
function pasteStyle() {
  const patchMap = transferStyle(
    copiedStyle,
    validSelected().map((id) => nodes.get(id))
  );
  if (!Object.keys(patchMap).length) return toast('No compatible style changes.');
  patch(patchMap, 'Paste style');
}
function groupItems() {
  return [
    ['group', 'Group', group, 'Ctrl G', selection.length < 2],
    ['ungroup', selection.some((id) => nodes.get(id)?.legendParts) ? 'Ungroup legend entries' : 'Ungroup',
      ungroup, 'Ctrl Shift G', !selection.some((id) => id.startsWith('group:') || nodes.get(id)?.legendParts)],
    ['lock', 'Toggle position lock', () => lockObjects(selection), null, !selection.length],
  ];
}
let alignmentBase = 'first',
  alignGroups = true;
function alignmentMenu(anchor = $('align-menu')) {
  const panel = el('div', 'arrange-panel');
  const relative = el('select');
  relative.setAttribute('aria-label', 'Relative to');
  for (const [key, name] of [
    ['first', 'First selected'],
    ['last', 'Last selected'],
    ['selection', 'Selection bounds'],
    ['largest', 'Largest object'],
    ['smallest', 'Smallest object'],
    ['page', 'Page'],
  ])
    relative.add(new Option(name, key));
  relative.value = selection.length < 2 ? 'page' : alignmentBase;
  relative.onchange = () => {
    alignmentBase = relative.value;
    viewport.previewAlignment(null);
  };
  const label = el('label', 'arrange-reference', 'Relative to');
  label.append(relative);
  const groupBy = el('input');
  groupBy.type = 'checkbox';
  groupBy.checked = alignGroups;
  const toggle = el('label', 'check');
  toggle.append(groupBy, el('span', '', 'Keep groups together'));
  const row = el('div', 'arrange-buttons');
  const hint = el('div', 'arrange-hint', 'Hover to preview alignment');
  for (const [mode, glyph, name] of ALIGN) {
    const b = button(
      name,
      'icon-btn',
      () => {
        closeMenu();
        viewport.align(mode, relative.value, alignGroups);
      },
      glyph,
      18
    );
    b.disabled = !selection.length;
    b.onmouseenter = b.onfocus = () => {
      hint.textContent = name;
      viewport.previewAlignment(mode, relative.value, alignGroups);
    };
    b.onmouseleave = b.onblur = () => {
      hint.textContent = 'Hover to preview alignment';
      viewport.previewAlignment(null);
    };
    row.append(b);
  }
  panel.append(label, toggle, row, hint);
  const noSize = viewport.sizeCount() < 2;
  const spread = ['x', 'y'].map((axis, i) =>
    button(
      i ? 'Equal vertical gaps' : 'Equal horizontal gaps',
      '',
      () => {
        closeMenu();
        viewport.distribute(axis, alignGroups);
      },
      i ? 'align-vertical-distribute-center' : 'align-horizontal-distribute-center'
    )
  );
  const refresh = () => {
    alignGroups = groupBy.checked;
    const n = alignGroups ? selection.length : validSelected().length;
    for (const btn of spread) btn.disabled = n < 3;
  };
  groupBy.onchange = refresh;
  refresh();
  menu(anchor, [
    'Align & distribute',
    panel,
    null,
    ...spread,
    null,
    'Match first panel or shape',
    ['move-horizontal', 'Match width', () => viewport.matchSize('w'), null, noSize],
    ['move-vertical', 'Match height', () => viewport.matchSize('h'), null, noSize],
    ['square-dashed', 'Match both', () => viewport.matchSize('wh'), null, noSize],
  ]);
  if (innerWidth > 1050) $('popup').style.left = innerWidth - $('popup').offsetWidth - 10 + 'px';
  $('popup').addEventListener('menuclose', () => viewport.previewAlignment(null), { once: true });
}
function contextMenu(event, ids) {
  if (!hasScene()) return;
  if (!same(selection, ids)) select(ids);
  const targets = validSelected();
  if (!targets.length)
    return menu(event, [
      ['scan', 'Fit to screen', () => viewport.fit(), '0'],
      ['undo-2', 'Undo', () => historyStep(true), 'Ctrl Z', !undo.length],
      [
        'sliders-horizontal',
        'Figure properties',
        () => {
          select(['fig']);
          setSide('properties');
        },
      ],
    ]);
  const show = targets.every((id) => nodes.get(id)?.props.visible === false);
  menu(event, [
    ...(!currentSplit() && !doc.sheet && splitTargets().length > 1 && targets.some((id) => nodes.get(id)?.kind === 'axes')
      ? [['panels-top-left', 'Split selected axes', safe(() => splitAxes(true))]] : []),
    ['copy', 'Copy as PNG', safe(copySelectionPng), 'Ctrl C'],
    ['paintbrush', 'Copy style', copyStyle, 'Ctrl Alt C', targets.length !== 1],
    ['clipboard-paste', 'Paste style', pasteStyle, 'Ctrl Alt V', !copiedStyle],
    null,
    ...groupItems(),
    ['align-start-vertical', 'Align & distribute', () => alignmentMenu(event), '›'],
    null,
    [
      show ? 'eye' : 'eye-off',
      show ? 'Show' : 'Hide',
      () => setVisibility(ids, show),
      null,
      !targets.some((id) => 'visible' in nodes.get(id).props),
    ],
    [
      'rotate-ccw',
      'Reset selected edits',
      () => resetObjects(targets),
      null,
      !targets.some((id) => resettableFields(id).length),
    ],
    ['trash-2', 'Remove or hide', remove, 'Delete', false, 'bad'],
  ]);
}

function loading(
  active,
  title = 'Running Python',
  detail = 'Loading data and drawing the figure',
  stop = true
) {
  $('loading').hidden = !active;
  $('loading').querySelector('strong').textContent = title;
  $('loading').querySelector('div span').textContent = detail;
  $('cancel-run').hidden = !stop;
}
function adopt(result, { fresh = false, wasDirty = false } = {}) {
  cancelWheel();
  // Previous failures stay in the current project's log, never over a new
  // figure or a successful retry.
  $('notices').replaceChildren();
  if (fresh) {
    dock.clearLog();
    proof(false);
  }
  revision++;
  previewRev++;
  const previous =
    !fresh && doc.source === result.project.source && dock.keep() && !result.stale?.length
      ? { undo, redo }
      : null;
  if (previous) {
    const compatible = step => historyTargets(step.doc).every(id =>
      !doc.anchors?.[id] || same(doc.anchors[id], result.project.anchors?.[id]));
    previous.undo = undo.filter(compatible);
    previous.redo = redo.filter(compatible);
  }
  const oldSelection = selection;
  session = result.session || '';
  doc = result.project;
  ambient = !!result.ambient;
  currentInputs = result.inputs || {};
  plotKind = result.plotKind || '';
  if (session) reviewImage = '';
  newScene(result.scene || null);
  const valid = new Set([...nodes.keys(), ...doc.groups.map((g) => g.id)]);
  selection = fresh ? [] : oldSelection.filter((id) => valid.has(id) && !(result.stale || []).includes(id));
  drill = null;
  const history = doc.history;
  if (fresh) checkpoints = savedCheckpoints = (doc.checkpoints || []).map(row =>
    row.anchors ? row : { ...row, anchors: checkpointAnchors(row, doc.anchors) });
  if (history || doc.checkpoints) {
    const { history: saved, checkpoints: pinned, ...clean } = doc;
    doc = clean;
  }
  const oldThumbnails = thumbnails;
  thumbnails = new Map();
  const restoreSteps = (key) => {
    if (result.stale?.length) return [];
    const items = history?.[key] || previous?.[key]?.map((item) => historyItem(item, oldThumbnails)) || [];
    return items.map(({ label, thumbnail, ...state }) => {
      const step = { doc: { ...doc, ...state }, label, selection: [], drill: null };
      rememberThumbnail(step.doc, thumbnail, thumbnails);
      return step;
    });
  };
  undo = restoreSteps('undo');
  redo = restoreSteps('redo');
  sourceTitle = '';
  if (!wasDirty && !result.stale?.length) savedDoc = doc;
  else savedDoc = { ...doc, edits: null };
  remember();
  lastGood.scene = scene;
  toolSelect('select');
  $('entry-label').textContent = doc.sheet
    ? 'Page'
    : session
      ? result.entry
        ? result.entry + '()'
        : doc.filename + ' · script'
      : '';
  $('timing').textContent = result.ms === undefined ? '' : result.ms + ' ms';
  dock.load(doc, result.files, result.inputs, ambient, scene?.bindings || []);
  sync({ scroll: true });
  captureThumbnail();
  if (fresh) setSide('properties');
  if (fresh && scene) viewport.fit();
  if (session)
    recordResult(result, 'Finished · ' + doc.filename + ' · ' + (result.buildMs ?? result.ms) + ' ms');
}
async function runRequest(route, body, fresh = false, wasDirty = false) {
  if (running || writing || closed) return;
  const firstRun = route === 'run' && !hasScene();
  const autoStyle =
    !doc.sheet &&
    config.defaults?.auto &&
    Object.keys(config.defaults.style).length &&
    (route === 'example' ||
      (route === 'start' && !Object.keys(doc.edits || {}).length) ||
      (route === 'run' && (fresh || (!session && !doc.source))));
  let complete = false;
  running = true;
  try {
    await settle();
    controls();
    dock.setBusy(true);
    loading(true);
    $('cancel-run').disabled = false;
    const result = await api(route, { ...body, width: renderWidth });
    adopt(result, { fresh, wasDirty });
    complete = true;
    if (result.stale?.length) dock.show('log');
    const warnings = displayWarnings(result);
    if (dock.active() === 'log' && !result.stale?.length && !warnings.length) dock.show('source');
    if (
      rollupAfterRun() ||
      (firstRun && !result.stale?.length && !warnings.length && ['source', 'data'].includes(dock.active()))
    ) {
      dock.show('');
      viewport.fit();
    }
  } catch (err) {
    if (!scene) dock.show('source');
    error(err, true);
  } finally {
    running = false;
    booting = false;
    loading(false);
    dock.setBusy(false);
    sync();
  }
  if (complete && autoStyle) await applyDefaults();
}
function rollupAfterRun() {
  return $('dock').classList.contains('expanded') && dock.active() === 'source';
}
async function run() {
  if (running || writing || closed || booting) return;
  if (doc.sheet) return;
  if (paper.active()) paper.close();
  const draft = dock.getDraft();
  const keep = dock.keep();
  const project = { ...(keep ? doc : emptyLayout(doc)), ...draft, name: sourceTitle || doc.name };
  if (!draft.source.trim()) {
    dock.show('source');
    dock.focus();
    toast('Enter Python code first.');
    return;
  }
  await runRequest('run', { project }, !!sourceTitle, dirty());
  if (hasScene() && pendingPlacement?.sources.includes(activeTab)) await finishPlacement();
}

// Browser tabs retain their own selection, unsaved Python draft, view, log and
// undo tree. Committed Matplotlib figures stay in their own local workers.
function listedTabs() {
  const counts = new Map();
  return tabRows.map((t) => {
    const here = t.id === activeTab,
      old = parked.get(t.id);
    const title = here ? sourceTitle || doc.name : old?.sourceTitle || old?.doc?.name || t.name;
    const index = 1 + (counts.get(title) || 0);
    counts.set(title, index);
    return {
      ...t,
      name: index === 1 ? title : title + ' (' + index + ')',
      ready: here ? hasScene() : old ? !!old.session : t.ready,
      image: (here ? scene?.image : old?.scene?.image) || t.thumb,
      dirty: here ? dirty() : !!old?.dirty,
    };
  });
}
function anyDirty() {
  return dirty() || listedTabs().some((t) => t.dirty);
}
function collectTab() {
  return {
    doc,
    scene,
    selection,
    drill,
    session,
    savedDoc,
    ambient,
    sourceDirty,
    unsavedDraft,
    sourceTitle,
    undo,
    redo,
    thumbnails,
    checkpoints,
    savedCheckpoints,
    lastGood,
    showSide,
    grayProof,
    dirty: dirty(),
    dock: dock.take(),
    plotKind,
    view: viewport.viewState(),
    inputs: currentInputs,
    entry: $('entry-label').textContent,
    timing: $('timing').textContent,
    paper: paperState,
    savedPaper,
    sourceView: reviewImage,
    pickKind,
    pageVersion: pageVersion(),
    scroll: $('props-scroll').scrollTop,
  };
}
function parkedProject(item) {
  const [, source, filename, entry, cwd, json] = item.dock.draft;
  let args;
  try {
    args = JSON.parse(json || '{}');
    if (!args || Array.isArray(args) || typeof args !== 'object') throw Error();
  } catch {
    throw Error('Check the arguments in ' + item.doc.name + '.');
  }
  const project = {
    ...item.doc,
    source,
    filename,
    entry,
    cwd,
    arguments: args,
    name: item.sourceTitle || item.doc.name,
    paper: item.paper,
  };
  if (item.undo.length || item.redo.length) {
    const pack = (step) => historyItem(step, item.thumbnails);
    project.history = { undo: item.undo.map(pack), redo: item.redo.map(pack) };
  }
  if (item.checkpoints.length) project.checkpoints = item.checkpoints;
  return project;
}
function pageVersion(page = doc) {
  return Object.values(page.edits || {})
    .filter((e) => e.kind === 'panel')
    .map(({ sourceTab: id }) =>
      id === activeTab ? [id, doc, session] : [id, parked.get(id)?.doc, parked.get(id)?.session]
    );
}
function checkLinked(old, versions = pageVersion()) {
  return versions.some(
    ([id, linked, token]) => !old.some(([k, v, t]) => k === id && v === linked && token === t)
  );
}
// Refresh visible pages after a source commit without switching tabs, rerunning
// Python, modifying history or saving an uncommitted preview.
function refreshVisiblePages() {
  for (const [key, item] of parked) {
    if (!item.doc.sheet || !item.session || item.refresh || !views.shown(key)) continue;
    const version = pageVersion(item.doc);
    if (!checkLinked(item.pageVersion, version)) continue;
    item.refresh = api(
      'render',
      {
        session: item.session,
        edits: item.doc.edits,
        width: renderWidth,
        meta: meta(item.doc),
      },
      { tab: key }
    )
      .then((result) => {
        if (parked.get(key) !== item) return;
        item.pageVersion = version;
        item.scene = item.lastGood.scene = result.scene;
        markDirty();
      })
      .catch((err) => {
        if (parked.get(key) === item) toast(item.doc.name + ' · ' + err.message, 'error');
      })
      .finally(() => {
        item.refresh = null;
        if (parked.get(key) === item && lastGood?.doc === doc && checkLinked(version, pageVersion(item.doc)))
          refreshVisiblePages();
      });
  }
}
async function switchTab(key, data = null, arrange = null) {
  if (pinJob) await pinJob;
  if (key === activeTab && !data && !arrange && !views.external) return;
  if (running || writing || closed || switching || converting) return;
  switching = true;
  leavingTab = true;
  ++styleRequest;
  try {
    if (pump) await settle();
    else cancelPreview();
    if (paper.active()) paper.close();
    cancelWheel();
    cameraActions.cancel();
    viewport.cancel();
    if (key === activeTab && !data) {
      const previous = viewport.viewState();
      views.activate(key, arrange?.());
      proof(grayProof);
      sync();
      viewport.restoreView(previous);
      return;
    }
    const past = collectTab();
    const target = parked.get(key);
    if (target?.refresh) await target.refresh;
    if (!target && !data) data = await api('bootstrap', undefined, { tab: key });
    const preferred = arrange?.();
    parked.set(activeTab, past);
    parked.delete(key);
    useTab(key);
    activeTab = key;
    leavingTab = false;
    quickStyles();
    views.activate(key, preferred);
    dock.show('');
    $('notices').replaceChildren();
    if (data?.tabs) tabRows = data.tabs;
    if (target) {
      ({
        doc,
        selection,
        drill,
        session,
        savedDoc,
        ambient,
        sourceDirty,
        unsavedDraft,
        sourceTitle,
        undo,
        redo,
        thumbnails,
        checkpoints,
        savedCheckpoints,
        lastGood,
        showSide,
        savedPaper,
        pickKind,
      } = target);
      currentInputs = target.inputs;
      plotKind = target.plotKind || '';
      paperState = target.paper;
      reviewImage = target.sourceView;
      revision++;
      previewRev++;
      newScene(target.scene);
      $('entry-label').textContent = target.entry;
      $('timing').textContent = target.timing;
      dock.restore(target.dock, currentInputs, ambient, scene?.bindings || []);
      toolSelect('select');
      proof(target.grayProof);
      setSide(showSide);
      sync();
      viewport.restoreView(target.view);
      $('props-scroll').scrollTop = target.scroll;
      if (doc.sheet && hasScene() && checkLinked(target.pageVersion)) {
        queueCommit('Refresh panels');
        await settle();
      }
    } else {
      paperState = { ...(data.project.paper || {}) };
      savedPaper = paperState;
      pickKind = 'all';
      reviewImage = data.savedView || '';
      adopt(data, { fresh: true });
      if (data.auto && !data.session) await runRequest('start', {}, true);
      else if (!data.scene) reviewProject(data.missing);
    }
  } finally {
    leavingTab = false;
    switching = false;
    controls();
  }
}
function splitTargets() {
  return scene?.nodes.filter(n => n.kind === 'axes' && n.parent === 'fig') || [];
}
function canSplitObjects() {
  const axes = splitTargets();
  return axes.length===1 && scene.nodes.filter(n=>n.parent===axes[0].id &&
    ['line','scatter','bar','patch','image','legend'].includes(n.kind) && !n.id.startsWith('new:')).length>1;
}
function currentSplit() {
  return tabRows.find(t=>t.splitOrigin && (t.id===activeTab || t.splitOrigin===activeTab || t.splitSources.includes(activeTab)));
}
async function openWindowed() {
  if (views.canRestore(activeTab)) return views.restoreClosed();
  const row = tabRows.find(t=>t.id===activeTab);
  if (row?.redoSplit) return redoSplit(row.redoSplit);
  const split = currentSplit() || tabRows.find(t=>t.splitOrigin===activeTab);
  if (split) {
    const sources = [...split.splitSources];
    if (sources.includes(activeTab)) sources.unshift(...sources.splice(sources.indexOf(activeTab),1));
    if (activeTab!==split.id) await switchTab(split.id);
    return openSplitPage(split.id,sources);
  }
  return splitAxes(false, true);
}
let rejoining = false;
async function closeSplit(merge) {
  const split = currentSplit();
  if (!split || rejoining || running || writing || switching) return;
  rejoining = true;
  try {
    await settle();
    const closedIds=[...split.splitSources,split.id];
    if (checkpointUsesSource(closedIds)) return;
    if (merge && closedIds.some(id=>id===activeTab ? sourceDirty || unsavedDraft :
        parked.get(id)?.sourceDirty || parked.get(id)?.unsavedDraft))
      throw Error('Run or save the source drafts before merging.');
    const root=split.splitOrigin;
    const prepared=merge ? await api('tabs/split-action',{page:split.id,action:'merge'}) : null;
    await switchTab(root);
    if (activeTab!==root) return;
    if (merge) {
      if (!hasScene()) {
        toast('Review and run the original figure, then rejoin from a split tab.');
        return;
      }
      const merged={...doc,...prepared.layout};
      change(merged,'Merge split edits',[]);
      await settle();
      if (!same(doc.edits,merged.edits) || !same(meta(doc),meta(merged))) return;
    }
    const data=await api('tabs/split-action',{page:split.id,action:'fold'});
    forgetHistorySources(closedIds);
    for (const key of closedIds) views.forget(key);
    tabRows=data.tabs;
    pendingPlacement=null;
    sync();
    toast(merge?'Combined edits in one figure':'Returned to the original figure','ok');
  } finally {
    rejoining=false;
  }
}
async function redoSplit(page) {
  if (running || writing || switching || rejoining) return;
  await settle();
  const restored = await api('tabs/split-action',{page,action:'redo'});
  tabRows=restored.tabs;
  await switchTab(page);
  await openSplitPage(page,restored.sourceTabs);
}
function splitMenu() {
  const row=tabRows.find(t=>t.id===activeTab);
  if (!currentSplit() && row?.redoSplit) return redoSplit(row.redoSplit);
  menu($('split-history'),[
    ['panels-top-left','Merge edits into one figure',safe(()=>closeSplit(true))],
    ['undo-2','Undo split',safe(()=>closeSplit(false))],
  ]);
}
async function splitAxes(selected = false, objects = false) {
  if (!session || running || writing || switching || currentSplit()) return;
  await settle();
  if (doc.sheet) {
    const sources = [...new Set(pageItems().map(p => p.source))];
    if (sources.length) await openSplitPage(activeTab, sources);
    return;
  }
  const targets = new Set(validSelected());
  const available = splitTargets();
  if (available.length < 2 && !(objects && canSplitObjects())) return;
  const ids = available.filter(n => !selected || targets.has(n.id)).map(n => n.id);
  if (!ids.length) return toast('Select a top-level axes first.');
  const plan = await splitAxesDialog(scene, doc, ids, expand, Math.max(0, 31-tabRows.length), objects && available.length===1);
  if (!plan) return;
  running = true;
  controls();
  loading(true, 'Splitting axes', 'Preparing ' + plan.groups.length + ' source tabs and a page', false);
  let result;
  try {
    result = await api('tabs/split', { session, plan });
  } catch (err) {
    if (err.status === 404) return toast('This server predates splitting. Save your work and open it in the updated editor.');
    throw err;
  } finally {
    running = false;
    loading(false);
    controls();
  }
  for (const id of result.retiredTabs || []) parked.delete(id);
  await switchTab(result.tab, result);
  await openSplitPage(result.tab, result.sourceTabs);
}
async function openSplitPage(page, sources) {
  if (!sources.length || activeTab !== page || !hasScene()) return;
  await switchTab(sources[0], null, () => views.axesPair(page, sources));
  toast(currentSplit()
    ? 'Edit on the left. Merge brings your edits back to the full original figure.'
    : 'Edit a source on the left. The page stays on the right.', 'ok');
}
async function closeAllTabs() {
  if (running || writing || closed || switching || rejoining) return;
  await settle();
  const choice=await modal('Close all tabs?',(body,actions,done)=>{
    body.append(el('p','', 'Close all '+tabRows.length+' tabs and their windows. The editor will stay open.'));
    actions.append(button('Cancel','btn secondary',()=>done(null)),
      button('Close without saving','btn danger',()=>done('discard')),
      button('Save all and close','btn primary',()=>done('save')));
  });
  if (!choice) return;
  if (choice==='save') {
    await save(true);
    if (!(await ask('Close saved tabs?', 'Check that the ZIP finished downloading. Cancel to keep all tabs open.', 'Close tabs'))) return;
  }
  if (running || writing || closed || switching) return;
  const fresh=await api('tabs/close-all',{tabs:tabRows.map(t=>t.id)});
  pendingPlacement=null;
  views.reset();
  parked.clear();
  await switchTab(fresh.tab,fresh,()=>views.pane);
  parked.clear();
  starter=null;
  sync();
}
async function newTab(kind, example) {
  if (booting || running || writing || switching || closed) return;
  const data = await api('tabs/new', { kind, example });
  await switchTab(data.tab, data);
  if (kind === 'blank') dock.focus();
}
function checkpointUsesSource(closing) {
  for (const tab of tabRows) {
    if (closing.includes(tab.id)) continue;
    const pins = tab.id === activeTab ? checkpoints : parked.get(tab.id)?.checkpoints;
    const linked = pins
      ? pins.some((p) => pageItems(p.edits).some((item) => closing.includes(item.source)))
      : tab.checkpointSources?.some((id) => closing.includes(id));
    if (!linked) continue;
    toast('A pinned checkpoint in ' + tab.name + ' still uses this source. Remove that checkpoint first.');
    return true;
  }
  return false;
}
function forgetHistorySources(ids) {
  const closedIds = new Set(ids);
  const valid = step => !Object.values(step.doc.edits).some(
    e => e.kind === 'panel' && closedIds.has(e.sourceTab));
  for (const [key, item] of parked) {
    if (closedIds.has(key)) continue; // Folded tabs retain their own Redo split history.
    item.undo = item.undo.filter(valid);
    item.redo = item.redo.filter(valid);
  }
  undo = undo.filter(valid);
  redo = redo.filter(valid);
}
async function closeTab(key) {
  if (running || switching || writing || booting) return;
  await settle();
  const row = listedTabs().find((t) => t.id === key);
  if (!row || checkpointUsesSource([key])) return;
  if (row?.dirty && !(await ask('Close ' + row.name + '?', 'Discard its unsaved changes?', 'Discard', true)))
    return;
  const last = tabRows.length === 1;
  if (last) {
    if (doc.sheet && !row.dirty && !Object.keys(doc.edits).length && !undo.length && !redo.length)
      return toast('This is an empty page. Open a file to begin.');
    await newTab('page');
    if (activeTab === key || !hasScene()) return;
  }
  const pos = tabRows.findIndex((t) => t.id === key);
  if (activeTab === key) await switchTab(tabRows[pos - 1]?.id || tabRows[pos + 1].id);
  const data = await api('tabs/close', { id: key });
  views.forget(key);
  parked.delete(key);
  tabRows = data.tabs;
  // History from which a source was explicitly closed cannot resurrect it.
  forgetHistorySources([key]);
  if (pendingPlacement?.sources.includes(key) || pendingPlacement?.page === key) pendingPlacement = null;
  sync();
  if (last) rememberStarter();
}
async function examples(transfer = false) {
  const id = await exampleDialog(config.demos, transfer === true, config.paperCount);
  if (!id) return;
  const previous = id.startsWith('paper:') ? untouchedStarter() : null;
  await newTab('example', id);
  if (hasScene()) await retireStarter(previous);
}
function reviewProject(missing = []) {
  dock.show(reviewImage && !missing.length ? '' : 'source');
  if (missing.length) {
    dock.log('Missing inputs', missing.join('\n'), 'warn');
    toast('Relink ' + missing.join(', '), '', { label: 'Data', action: () => dock.show('data') });
  }
}
async function importPlot(file, name, page = null, direct = false) {
  if (running || switching || writing || $('modal').open) return;
  await settle();
  const target = activeTab;
  const initial = !page && (file || name === config.plotFile) ? untouchedStarter() : null;
  const result = await plotDialog({
    file,
    name,
    tab: target,
    place: Boolean(page),
    attach: Boolean(file && !doc.sheet && !direct && !initial),
  });
  if (!result || target !== activeTab) return;
  if (result.attach) return dock.upload([file]);
  await switchTab(result.state.tab, result.state);
  if (!hasScene()) return;
  await retireStarter(initial);
  savedDoc = { ...doc, edits: null };
  markDirty();
  if (page) {
    pendingPlacement = { page, sources: [activeTab] };
    await finishPlacement();
  } else {
    toast('Created a new plot from ' + name, 'ok');
  }
  return true;
}
// Figures that a local assistant adds while this window is open. The server
// hands over each one once. A tab that arrives during typing stays in the bar.
let arrivals = [],
  receiving = false,
  showing = false,
  arrivalTimer = null,
  pointerHeld = false;
for (const [name, held] of [['pointerdown', true], ['pointerup', false], ['pointercancel', false]])
  window.addEventListener(name, () => (pointerHeld = held), true);
const isTyping = () =>
  document.hasFocus() &&
  Boolean(document.activeElement?.closest('input, textarea, select, [contenteditable=true]'));
async function showArrival(key) {
  const row = tabRows.find((t) => t.id === key);
  if (!row) return;
  const data = parked.has(key) ? null : await api('bootstrap', undefined, { tab: key });
  await switchTab(key, data);
  if (activeTab === key && data?.plotFile && !hasScene()) {
    const created = await importPlot(null, data.plotFile, null, true);
    if (created && activeTab !== key) await closeTab(key);
  }
}
// Keeps asking while a figure runs, so the server knows that the page is open.
async function receiveTabs() {
  if (receiving || closed) return;
  receiving = true;
  let wait = 1000;
  try {
    const { added } = await api('tabs/arrivals', {});
    for (const item of added) {
      const known = new Set(tabRows.map((t) => t.id));
      tabRows = [...tabRows, ...item.rows.filter((t) => !known.has(t.id))];
      arrivals.push(item.tab);
    }
    if (added.length) sync();
    safe(showArrivals)();
  } catch {
    wait = 5000; // The editor may have been closed from another window.
  } finally {
    receiving = false;
    clearTimeout(arrivalTimer);
    if (!closed) arrivalTimer = setTimeout(receiveTabs, wait);
  }
}
async function showArrivals() {
  if (showing) return;
  showing = true;
  try {
    while (arrivals.length) {
      if (booting || running || writing || switching || converting || rejoining || pointerHeld || $('modal').open)
        break;
      const key = arrivals.shift();
      const name = tabRows.find((t) => t.id === key)?.name;
      if (!name || key === activeTab) continue;
      if (isTyping()) toast('Added ' + name, '', { label: 'Show', action: safe(() => showArrival(key)) });
      else await showArrival(key);
    }
  } finally {
    showing = false;
  }
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && !booting) receiveTabs();
});

const projectNames = new Map();
function rememberProject(name, size, tab, keys) {
  projectNames.set(name + '|' + size, { tab, keys });
  if (projectNames.size > 60) projectNames.delete(projectNames.keys().next().value);
}
async function openFiles(all, place = false) {
  if (!all.length || running || writing || switching) return;
  if (all.length === 1 && /\.pyfig-layout\.json$/i.test(all[0].name)) return openLayout(all[0]);
  const page = place && doc.sheet ? activeTab : null;
  let primary = all.filter((file) => /\.(pyw?|ipynb|pyfig|pyfig\.json|zip)$/i.test(file.name));
  if (!primary.length && all.length === 1 && /\.json$/i.test(all[0].name) && (await isProject(all[0])))
    primary = [all[0]];
  const picture = (file) => /\.(png|jpe?g|webp|tiff?)$/i.test(file.name);
  if (!primary.length) primary = all.filter(picture);
  const others = all.filter((f) => !primary.includes(f));
  if (!primary.length) {
    if (!doc.sheet && all.every((f) => dock.expectsFile(f.name))) return dock.upload(all);
    if (all.every((file) => numericFile(file.name))) {
      for (const file of all) {
        const created = await importPlot(file, file.name, page);
        if (!created) break;
      }
      return;
    }
    if (doc.sheet) return toast('Open a source figure first.');
    return dock.upload(others);
  }
  const added = [];
  const initial = !page ? untouchedStarter() : null;
  for (const file of primary) {
    const isPy = /\.(?:pyw?|ipynb)$/i.test(file.name);
    if (isPy) {
      let code,
        filename = file.name;
      if (/\.ipynb$/i.test(file.name)) {
        const selection = await notebookDialog(file, others, Boolean(untouchedStarter()));
        if (!selection) continue;
        code = selection.text;
        filename = selection.filename;
      } else {
        if (file.size > 12 * 1024 ** 2) throw Error('Source file is too large.');
        const bytes = await file.arrayBuffer();
        try {
          code = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
        } catch {
          code = new TextDecoder('euc-kr', { fatal: true }).decode(bytes);
        }
      }
      await newTab('blank');
      sourceTitle = filename.replace(/\.pyw?$/i, '');
      dock.openText(code, filename);
      if (others.length) await dock.upload(others, { withSource: true });
      dock.show('source');
      updatePageUI();
      controls();
    } else {
      const isSaved = /\.pyfig\.zip$/i.test(file.name);
      const recent = isSaved && projectNames.get(file.name + '|' + file.size);
      if (!page && recent && recent.keys.some((id) => tabRows.some((t) => t.id === id))) {
        const action = await reopenDialog(
          file.name,
          tabRows.some((t) => t.id === recent.tab)
        );
        if (action === 'show') {
          await switchTab(recent.tab);
          continue;
        }
        if (action !== 'copy') continue;
      }
      const oldIds = new Set(tabRows.map((t) => t.id));
      const route = picture(file) ? 'tabs/image?name=' + encodeURIComponent(file.name) : 'tabs/open';
      const large = file.size >= 2 * 1024 ** 2;
      if (large) {
        running = true;
        controls();
        loading(true, 'Opening file', file.name + ' · ' + (file.size / 1024 ** 2).toFixed(1) + ' MiB', false);
      }
      let data;
      try {
        data = await api(route, file, { raw: true });
      } finally {
        if (large) {
          running = false;
          loading(false);
          controls();
        }
      }
      if (
        data.project?.name === 'Results' &&
        /\.zip$/i.test(file.name) &&
        !/\.pyfig\.zip$/i.test(file.name)
      ) {
        data.project.name = file.name.replace(/(?:_results)?\.zip$/i, '').slice(0, 100) || 'Results';
      }
      await switchTab(data.tab, data);
      if (isSaved)
        rememberProject(
          file.name,
          file.size,
          data.tab,
          data.tabs.map((t) => t.id).filter((id) => !oldIds.has(id))
        );
      if (!doc.sheet && others.length && primary.length === 1) await dock.upload(others);
    }
    if (!page && (isPy || hasScene() || doc.source)) await retireStarter(initial);
    if (page && activeTab !== page) added.push(activeTab);
  }
  if (added.length) {
    pendingPlacement = { page, sources: added };
    await finishPlacement();
  }
}
async function finishPlacement() {
  const p = pendingPlacement;
  if (!p) return;
  const missing = listedTabs().find((t) => p.sources.includes(t.id) && !t.ready);
  if (missing) {
    if (activeTab !== missing.id) await switchTab(missing.id);
    $('review-run').textContent = 'Run & place';
    return;
  }
  pendingPlacement = null;
  await switchTab(p.page);
  if (activeTab !== p.page) return;
  loading(true, 'Placing figure', 'Updating the linked page', false);
  try {
    for (const key of p.sources) {
      await placeTab(key);
      await settle();
      if (activeTab !== p.page) return;
    }
    if (p.sources.every((key) => pageItems().some((panel) => panel.source === key))) {
      viewport.fit();
      toast(
        p.sources.length === 1 ? 'Linked figure placed on page.' : 'Linked figures placed on page.',
        'ok'
      );
    }
  } finally {
    loading(false);
  }
}
async function addPageWith(key) {
  await newTab('page');
  if (doc.sheet) await placeTab(key);
}
function openPanelPicker() {
  const entries = listedTabs().filter((t) => t.id !== activeTab && (!t.sheet || t.ready));
  menu($('add-panel'), [
    ['folder-open', 'Import figure…', () => $('panel-input').click()],
    ...(entries.length
      ? [
          null,
          'Open tabs',
          ...entries.map((t) => [
            'chart-no-axes-combined',
            t.name,
              safe(() => (t.ready || t.lazyPanel ? placeTab(t.id) : reviewPanel(t.id))),
              t.sheet ? 'Group' : t.ready || t.lazyPanel ? '' : 'Review',
          ]),
        ]
      : []),
  ]);
}
async function reviewPanel(key) {
  pendingPlacement = { page: activeTab, sources: [key] };
  await switchTab(key);
}
function pageItems(edits = doc.edits) {
  return Object.entries(edits)
    .filter(([, p]) => p.kind === 'panel')
    .map(([id, p]) => ({
      id,
      ratio: p.ratio || 1.4,
      source: p.sourceTab,
    }));
}
function arrangePage(mode) {
  const list = pageItems(),
    fig = nodes.get('fig').props;
  if (!list.length) return;
  const fit = mode === 'fit';
  if (fit && (doc.locked.includes('fig') || list.some((p) => doc.locked.includes(p.id))))
    return toast('Unlock the page and panels first.');
  const plan = arrangePanels(list, fig.width, fit ? 'grid' : mode, fit ? null : fig.height);
  const updates = plan.boxes;
  for (const id of doc.locked) delete updates[id];
  if (fit) {
    updates.fig = { height: plan.height };
    for (const [id, s] of Object.entries(doc.edits))
      if (s.kind === 'note' && s.panel && updates[s.panel])
        updates[id] = { dy: ((s.dy || 0) * fig.height) / plan.height };
  }
  if (Object.keys(updates).length) patch(updates, 'Arrange panels');
}
function placeSheet(target, point) {
  const entries = Object.entries(target.doc.edits).filter(([id]) => id.startsWith('new:'));
  if (!entries.length) return toast('The selected page is empty.');
  const source = target.scene.nodes.find((n) => n.id === 'fig').props,
    dest = nodes.get('fig').props;
  const idMap = new Map(entries.map(([id]) => [id, uid('new:')]));
  const edits = { ...doc.edits };
  const empty = !point && !Object.keys(edits).length && !doc.locked.includes('fig');
  if (empty) edits.fig = { width: source.width, height: source.height };
  const scale = empty
    ? 1
    : Math.min((dest.width * 0.46) / source.width, (dest.height * 0.68) / source.height);
  const w = empty ? 1 : (scale * source.width) / dest.width,
    h = empty ? 1 : (scale * source.height) / dest.height;
  const x = empty ? 0 : Math.max(0, Math.min(1 - w, (point?.[0] ?? 0.74) - w / 2));
  const y = empty ? 0 : Math.max(0, Math.min(1 - h, (point?.[1] ?? 0.5) - h / 2));
  const names = { ...doc.names };
  for (const [old, p] of entries) {
    const id = idMap.get(old);
    const item = { ...p };
    if (item.panel) {
      item.panel = idMap.get(item.panel);
      if (!item.panel) throw Error('A placed label has no parent panel.');
    } else {
      if (item.x !== undefined) item.x = x + w * item.x;
      if (item.y !== undefined) item.y = y + h * item.y;
      if (item.w !== undefined) item.w = w * item.w;
      if (item.h !== undefined) item.h = h * item.h;
    }
    if (item.dx !== undefined) item.dx *= w;
    if (item.dy !== undefined) item.dy *= h;
    if (item.size !== undefined) item.size = Math.max(1, item.size * scale);
    if (item.linewidth !== undefined) item.linewidth = Math.max(0.1, item.linewidth * scale);
    edits[id] = item;
    if (target.doc.names?.[old]) names[id] = target.doc.names[old];
  }
  const id = uid('group:');
  const group = { id, name: target.doc.name, children: [...idMap.values()] };
  toolSelect('select');
  change({ ...doc, edits, names, groups: [...doc.groups, group] }, 'Place page · ' + target.doc.name, [id]);
  setSide('properties');
}
async function placeTab(key, point) {
  if (!doc.sheet || !hasScene() || running || writing || key === activeTab) return;
  let target = parked.get(key);
  if (!target?.scene) {
    let state = await api('bootstrap', undefined, { tab: key });
    if (!state.scene && state.auto && tabRows.find(t => t.id === key)?.lazyPanel) {
      running = true;
      controls();
      loading(true, 'Opening panel', state.project.name, false);
      try {
        state = await api('start', { width: renderWidth }, { tab: key });
        const row = tabRows.find(t => t.id === key);
        row.ready = true;
        row.lazyPanel = false;
        row.thumb = state.scene.image;
      } finally {
        running = false;
        loading(false);
        controls();
      }
    }
    if (!state.scene) return reviewPanel(key);
    target = { doc: state.project, scene: state.scene };
  }
  if (target.doc.sheet) return placeSheet(target, point);
  const fig = nodes.get('fig').props;
  const source = target.scene.nodes.find((n) => n.id === 'fig').props;
  const ratio = source.width / source.height;
  const edits = { ...doc.edits };
  const id = uid('new:');
  const prior = pageItems();
  const plan = arrangePanels(prior, fig.width);
  const follows = prior.length ? Math.abs(fig.height - plan.height) < 0.02 : !doc.edits.fig?.height;
  const previous = (follows ? plan : arrangePanels(prior, fig.width, 'grid', fig.height)).boxes;
  const moved = prior.some(
    (p) =>
      doc.locked.includes(p.id) ||
      ['x', 'y', 'w', 'h'].some((k) => Math.abs(previous[p.id][k] - edits[p.id][k]) > 1e-5)
  );
  const name = listedTabs().find((t) => t.id === key)?.name || target.doc.name;
  edits[id] = {
    kind: 'panel',
    panelName: name,
    sourceTab: key,
    ratio,
    visible: true,
    zorder: 1 + prior.length * 0.01,
  };
  const autoFit =
    follows &&
    !moved &&
    !point &&
    !doc.locked.includes('fig') &&
    !Object.values(doc.edits).some((e) => e.kind && e.kind !== 'panel' && !(e.kind === 'note' && e.panel));
  const { boxes: positions, height } = arrangePanels(
    pageItems(edits),
    fig.width,
    'grid',
    autoFit ? null : fig.height
  );
  if (autoFit) {
    edits.fig = { ...edits.fig, height };
    for (const [k, e] of Object.entries(edits))
      if (e.kind === 'note' && e.panel && positions[e.panel])
        edits[k] = { ...e, dy: ((e.dy || 0) * fig.height) / height };
  }
  for (const [k, values] of Object.entries(positions)) {
    if (k !== id && (moved || point)) continue;
    edits[k] = { ...edits[k], ...values };
  }
  if (point) {
    const p = edits[id];
    const scale = Math.min(1, 0.45 / p.w, 0.75 / p.h);
    p.w *= scale;
    p.h *= scale;
    p.x = Math.max(0, Math.min(1 - p.w, point[0] - p.w / 2));
    p.y = Math.max(0, Math.min(1 - p.h, point[1] - p.h / 2));
  }
  const mark = uid('new:');
  edits[mark] = {
    kind: 'note',
    panel: id,
    text: '(' + String.fromCharCode(97 + (prior.length % 26)) + ')',
    x: 0,
    y: 0,
    dx: -1.6 / fig.width,
    dy: -3.4 / height,
    size: 9,
    weight: 'bold',
    ha: 'left',
    va: 'center',
    family: 'Liberation Sans',
    color: '#161a20',
    visible: true,
    zorder: 20,
  };
  toolSelect('select');
  change({ ...doc, edits }, 'Place ' + name, [id]);
  setSide('properties');
}
function updatePageUI() {
  const page = !!doc.sheet;
  $('studio').classList.toggle('is-sheet', page);
  $('add-panel').hidden = $('arrange-panels').hidden = !page;
  $('page-start').hidden =
    !page || !scene || tool !== 'select' || Object.keys(doc.edits).some((k) => k.startsWith('new:'));
  $('saved-view').hidden = !!scene || !reviewImage || page;
  if (!$('saved-view').hidden && $('saved-view').getAttribute('src') !== reviewImage)
    $('saved-view').src = reviewImage;
  if (!reviewImage && $('saved-view').hasAttribute('src')) $('saved-view').removeAttribute('src');
  $('pending-review').hidden = !!scene || running || booting || page || (!doc.source && !sourceTitle);
  const needsReview = !$('pending-review').hidden;
  $('studio').classList.toggle('needs-review', needsReview);
  if (needsReview) {
    $('review-source').hidden = !reviewImage;
    $('review-add').hidden = !!reviewImage;
    $('review-files').hidden = !!reviewImage || !dock.hasFiles();
    $('pending-review').querySelector('span').textContent =
      (sourceTitle ? dock.sourceName() : doc.name) +
      (reviewImage
        ? ' · Preview only. Review the Python code and run it if you trust it.'
        : Object.keys(doc.edits || {}).length
          ? ' · Review and run to restore saved edits.'
          : ' · Review the source and run to edit.');
    $('need-run').hidden = false;
    $('need-run').textContent = 'Run to edit';
    const empty = $('viewport').querySelector('.pfe-vp-empty');
    if (empty) empty.textContent = 'Ready to run';
    const left = $('left').querySelector('.pfe-layers-empty span');
    if (left) left.textContent = 'Run to load layers';
    const title = $('properties').querySelector('.pi-empty p');
    if (title) {
      title.textContent = reviewImage ? 'Saved preview' : 'Ready to run';
      if (checkpoints.length) title.textContent += ' · ' + checkpoints.length + ' pinned in History';
      title.nextElementSibling.textContent = reviewImage
        ? 'The project includes Python code. Running it restores editable layers and enables export.'
        : 'Run the source to edit figure properties.';
    }
  }
  const placing = pendingPlacement?.sources.includes(activeTab);
  const shortcut = !placing && !reviewImage;
  $('review-run').classList.toggle('shortcut-hint', shortcut);
  $('review-run').textContent = placing
    ? 'Run & place'
    : shortcut
      ? /Mac/.test(navigator.platform)
        ? '⌘ Enter'
        : 'Ctrl Enter'
      : 'Run to edit';
  $('review-run').setAttribute('aria-label', placing ? 'Run & place' : 'Run reviewed source');
  const chosenPanels = validSelected()
    .map((id) => nodes.get(id))
    .filter((n) => n?.kind === 'panel' && tabRows.some((t) => t.id === n.props?.sourceTab));
  const chosen = chosenPanels.length === 1 ? chosenPanels[0] : null;
  const host = $('panel-link');
  host.hidden = !chosen;
  if (chosen) {
    host.replaceChildren(
      button(
        'Edit source · ' + chosen.name,
        'btn secondary',
        safe(() => switchTab(chosen.props.sourceTab)),
        'file-code'
      )
    );
  }
  $('panel-tray').hidden = !page;
  const linkedActions = $('linked-actions');
  linkedActions.hidden = true;
  linkedActions.replaceChildren();
  if (page) {
    const placed = new Set(pageItems().map((p) => p.source));
    const rows = listedTabs();
    fillPanelTray($('panel-tray'), rows, {
      placed,
      import: () => $('panel-input').click(),
      place: safe(placeTab),
      review: safe(reviewPanel),
    });
    const pending = rows.filter((t) => placed.has(t.id) && !t.ready);
    if (pending.length) {
      const runAll = button(
        'Run linked figures (' + pending.length + ')',
        'btn primary',
        safe(runLinked),
        'play'
      );
      runAll.title = 'Run trusted Python in ' + pending.map((t) => t.name).join(', ');
      linkedActions.append(runAll);
      linkedActions.hidden = false;
      $('panel-tray').prepend(el('p', 'note', 'Saved previews · run trusted sources to export.'));
    }
  }
}
async function runLinked() {
  if (!doc.sheet || running || switching || writing) return;
  await settle();
  pendingPlacement = null;
  const needed = new Set(pageItems().map((p) => p.source));
  const remaining = listedTabs().filter((t) => needed.has(t.id) && !t.ready);
  if (!remaining.length) return;
  running = true;
  controls();
  dock.setBusy(true);
  loading(true, 'Preparing panels', 'Opening linked figures', false);
  const failures = [];
  const prepare = async () => {
    while (remaining.length) {
      const row = remaining.shift();
      const options = { tab: row.id };
      try {
        const item = parked.get(row.id);
        const project = item ? parkedProject(item) : (await api('bootstrap', undefined, options)).project;
        const data = await api('run', { project, width: renderWidth }, options);
        parked.delete(row.id);
        const remote = tabRows.find((t) => t.id === row.id);
        if (remote) {
          remote.ready = true;
          remote.thumb = data.scene.image;
        }
        recordResult(data, 'Ready · ' + row.name);
      } catch (err) {
        failures.push(row.name + ' · ' + err.message);
      }
    }
  };
  try {
    // Bound concurrency. Keep the page visible and run only missing sources.
    await Promise.all([prepare(), prepare()]);
    queueCommit('Refresh panels');
    await settle();
  } finally {
    running = false;
    loading(false);
    dock.setBusy(false);
    sync();
  }
  if (failures.length) throw Error(failures.join(' / '));
}
function selectByType() {
  const options = [
    ['all', 'All objects'],
    ['labels', 'Panel labels only'],
    ['text', 'Text only'],
    ['panels', 'Panels only'],
  ];
  menu($('select-kind'), [
    'Drag selection',
    ...options.map(([kind, label]) => [
      pickKind === kind ? 'check' : null,
      label,
      () => {
        pickKind = kind;
        toolSelect('select');
        sync();
      },
    ]),
    null,
    ['type', 'Select panel labels', () => viewport.selectByKind('labels')],
    ['frame', 'Select all panels', () => viewport.selectByKind('panels')],
    ['type', 'Select all text', () => viewport.selectByKind('text')],
  ]);
}
async function isProject(file) {
  if (file.size > 12 * 1024 ** 2) return false;
  try {
    return JSON.parse(await file.text()).schema === 'pyfigedit/1';
  } catch {
    return false;
  }
}
async function writeJob(callback, title) {
  if (writing || running || closed) return;
  writing = true;
  try {
    await settle();
    controls();
    loading(true, title, 'Preparing export', false);
    await callback();
  } finally {
    writing = false;
    loading(false);
    controls();
  }
}
function linkedTabs(state) {
  const linked = new Set([activeTab]);
  for (const item of [state, ...undo, ...redo])
    for (const placement of pageItems(item.doc.edits)) linked.add(placement.source);
  for (const pin of state.checkpoints)
    for (const placement of pageItems(pin.edits)) linked.add(placement.source);
  return linked;
}
async function saveAs() {
  if (running || writing || switching || closed) return;
  await settle();
  const options = await saveAsDialog(sourceTitle || doc.name, listedTabs(), [...linkedTabs(collectTab())]);
  if (options) await save(options.all, options.name);
}
async function save(all = !separateReference(), filename = '') {
  if (pinJob) await pinJob;
  if (running || writing || switching || closed) return;
  await settle();
  const state = collectTab();
  const checkpoint = dock.draftFields();
  const linked = linkedTabs(state);
  const rows = tabRows
    .filter((t) => all || linked.has(t.id))
    .map(({ id }) => {
      const saved = id === activeTab ? state : parked.get(id);
      return saved ? { id, project: parkedProject(saved) } : { id };
    });
  const rename = filename && !all ? filename.replace(/\.pyfig\.zip$/i, '') : '';
  if (rename) rows.find((row) => row.id === activeTab).project.name = rename;
  await writeJob(async () => {
    const raw = await api('tabs/save', { tabs: rows, all }, { blob: true });
    const now = new Date(),
      pad = (n) => String(n).padStart(2, '0');
    const stamp =
      now.getFullYear() +
      pad(now.getMonth() + 1) +
      pad(now.getDate()) +
      '-' +
      pad(now.getHours()) +
      pad(now.getMinutes()) +
      pad(now.getSeconds());
    const name =
      filename ||
      stem(sourceTitle || doc.name) +
        (rows.length > 1 ? '-' + rows.length + 'tabs' : '') +
        '-' +
        stamp +
        '.pyfig.zip';
    download(raw, name);
    rememberProject(
      name,
      raw.size,
      activeTab,
      rows.map((row) => row.id)
    );
    if (rename && rename !== doc.name) {
      doc = { ...doc, name: rename };
      sourceTitle = '';
      if (lastGood) lastGood.doc = doc;
    }
    savedDoc = doc;
    savedCheckpoints = checkpoints;
    savedPaper = paperState;
    dock.markSaved(checkpoint);
    for (const row of rows) {
      const other = parked.get(row.id);
      if (other) {
        other.savedDoc = other.doc;
        other.savedCheckpoints = other.checkpoints;
        other.dirty = false;
        other.savedPaper = other.paper;
        other.dock.savedDraft = other.dock.draft;
      }
    }
    const notes = ['Project download · ' + name];
    if (rows.length === 1) {
      if (checkpoints.length) notes.push(checkpoints.length + ' pinned');
      if (undo.length || redo.length) notes.push('Includes edit history');
      if (!sourceDirty && hasScene() && scene.integrity?.checked && scene.integrity.complete !== false)
        notes.push('Plotted values unchanged');
    } else notes.push(rows.length + ' tabs');
    toast(notes.join(' · '), 'ok');
  }, 'Saving project');
}
async function openLayout(file) {
  if (!file || running || writing) return;
  if (!hasScene()) {
    toast('Run a figure first.');
    return;
  }
  if (file.size > 12 * 1024 ** 2) throw Error('Layouts may be up to 12 MiB.');
  await settle();
  const original = session,
    rev = revision;
  const layout = JSON.parse((await file.text()).replace(/^\uFEFF/, ''));
  const { settings, stale, unitChanges = [] } = await api('layout/open', { session, layout });
  if (session !== original || rev !== revision || writing || running) return;
  if (stale.length) {
    if (unitChanges.length) dock.log('Check units', unitChanges.join('\n'), 'warn');
    dock.log('Unmatched layout targets', stale.join('\n'), 'warn');
    toast(unitChanges[0] || stale.length + ' unmatched objects skipped.', '', {
      label: 'Show log',
      action: () => dock.show('log'),
    });
    if (
      !Object.keys(settings.edits).length &&
      !settings.groups.length &&
      !settings.locked.length &&
      !Object.keys(settings.names).length
    )
      return;
  }
  change({ ...doc, ...settings }, 'Load layout', []);
}
async function togglePaper() {
  if (paper.active()) {
    paper.close();
    return;
  }
  if (!hasScene() || running || writing) return;
  await settle();
  panel('right', true);
  const issues = [
    ...outsidePage(scene).map((node) => ({ node, description: 'Outside the page' })),
    ...labelOverlaps(scene).map((pair) => ({ node: pair[0] || pair.a, description: 'Possible overlap' })),
    ...printReport(scene, doc).issues,
  ];
  const preset = config.catalog.presets.find((p) => p.id === doc.preset);
  const width = nodes.get('fig')?.props.width;
  const defaults = {};
  if (preset && ['pnas', 'prl', 'nature', 'nature-communications'].includes(preset.id)) {
    defaults.journal = preset.id;
    if (Math.abs(width - preset.double) < 0.1) defaults.columns = 'double';
  }
  paper.show(scene, { ...defaults, ...paperState }, issues, config.catalog);
}
async function exportFigure(initial = 'figure', baseName = '') {
  if (!hasScene() || running || writing) return;
  await settle();
  if (doc.sheet && scene.integrity?.complete === false) {
    if (paper.active()) paper.close();
    $('linked-actions').querySelector('button')?.focus();
    return toast('Run the linked figures before export.');
  }
  const paperExample = tabRows.find((t) => t.id === activeTab)?.transfer;
  const exampleName =
    paperExample && /^(?:Original|Edited|Replay) · /.test(doc.name) ? doc.name.replace(/ · |\s+/g, '-') : '';
  const request = await exportDialog(
    baseName || exampleName ? { ...doc, name: baseName || exampleName } : doc,
    nodes.get('fig').props,
    sourceDirty,
    grayProof,
    () => api('export/measure', { session }),
    ['function', 'notebook'].includes(initial) ? initial : 'figure',
    scene.nodes.some((n) => ['line', 'scatter'].includes(n.kind)),
    plotKind,
    outsidePage(scene).some((n) => ['title', 'xlabel', 'ylabel', 'zlabel', 'ticks'].includes(n.kind))
  );
  if (!request) return;
  await writeJob(
    async () => {
      const blob = request.code
        ? await api('capture', { session, ...request.options }, { blob: true })
        : await renderArtwork(session, uid(''), request.options);
      if (!blob) return;
      download(blob, request.name);
      const origin = session;
      toast(
        'Exported ' + request.name,
        'ok',
        request.code
          ? undefined
          : {
              label: 'Also export Function + DB…',
              action: safe(() => {
                if (origin === session) return exportFigure('function', request.name.replace(/\.[^.]+$/, ''));
              }),
            }
      );
    },
    request.options.notebook
      ? 'Preparing notebook and verifying plots'
      : request.options.database
        ? 'Preparing SQLite database'
        : request.code
          ? 'Preparing function and database'
          : 'Exporting figure'
  );
}
async function quit() {
  if (
    !(await ask(
      'Quit editor',
      'Stop the local Python server and clear temporary files.' +
        (anyDirty() ? ' Unsaved changes will be lost.' : ''),
      'Quit',
      true
    ))
  )
    return;
  await settle();
  await api('quit', {});
  closed = true;
  views.closeWindows();
  try {
    sessionStorage.removeItem('pfe-token');
  } catch {}
  $('studio').inert = true;
  loading(true, 'Editor closed', 'You can close this tab.', false);
  $('loading').querySelector('.spinner').hidden = true;
  controls();
}
function filesMenu() {
  menu($('file-menu'), [
    ['plus', 'New blank page', safe(() => newTab('page'))],
    ['file-code', 'New Python figure', safe(() => newTab('blank'))],
    ['folder-open', 'Open…', () => $('open-input').click(), 'Ctrl O'],
    ['chart-no-axes-combined', 'Plot data…', () => $('plot-input').click()],
    ['layout-template', 'Examples', safe(examples)],
    null,
    ['plus', 'Pin checkpoint', safe(pinCheckpoint), 'Ctrl S', !hasScene() || running || writing],
    ...saveChoices(),
    ['file-down', 'Save as…', safe(saveAs)],
    ['x', 'Close all tabs…', safe(closeAllTabs)],
    ['download', 'Export…', safe(exportFigure), 'Ctrl E', !hasScene()],
    null,
    ['rotate-ccw', 'Reset edits', resetAll, null, !hasScene()],
    ['book-open', 'Help', () => helpDialog(config), '?'],
    ['power', 'Quit editor', safe(quit)],
  ]);
}
function panel(which, force) {
  const cls = 'hide-' + which;
  $('studio').classList.toggle(cls, force === undefined ? undefined : !force);
  if (innerWidth <= 620 && !$('studio').classList.contains(cls)) {
    $('studio').classList.add(which === 'left' ? 'hide-right' : 'hide-left');
  }
  for (const name of ['left', 'right'])
    setPressed($('toggle-' + name), !$('studio').classList.contains('hide-' + name));
}
function panelToggle(which) {
  panel(which, $('studio').classList.contains('hide-' + which));
}
function fitPanels() {
  panel('left', innerWidth > 1020);
  panel('right', innerWidth > 720);
}
function zoomMenu() {
  menu($('zoom'), [
    ['scan', 'Fit to screen', () => viewport.fit(), '0'],
    null,
    ...[0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4].map((value) => [
      Math.abs(view.zoom - value) < 0.002 ? 'check' : 'zoom-in',
      Math.round(value * 100) + '%',
      () => viewport.setZoom(value),
    ]),
  ]);
}

for (const [value, glyph, label, key] of TOOLS) {
  const node = button(label, 'icon-btn', () => toolSelect(value), glyph, 17);
  node.dataset.tool = value;
  node.title = value === 'camera' ? 'Camera · drag to rotate. Click again to move panels.' :
    label + '  ' + key + (value === 'pan' ? ' · Hold the middle mouse button and drag' : '');
  if (value === 'camera') node.hidden = true;
  if (value === 'segment') node.querySelector('svg').style.transform = 'rotate(-38deg)';
  $('tool-buttons').append(node);
  if (value === 'select') $('tool-buttons').append($('select-kind'));
}
toolSelect('select');
$('snap').onclick = snapToggle;
$('range-menu').onclick = rangeMenu;
$('annotation-menu').onclick = () => menu($('annotation-menu'), toolItems(annotationTools));
$('proof').onclick = () => proof(!grayProof, true);
$('proof-hint').onclick = () => proof(false);
$('panel-labels').onclick = panelLabelMenu;
$('properties-tab').onclick = () => setSide('properties');
$('style-tab').onclick = () => setSide('style');
$('undo').onclick = () => historyStep(true);
$('redo').onclick = () => historyStep(false);
$('run').onclick = safe(run);
$('save').onclick = safe(() => save());
$('save-scope').onclick = () =>
  menu($('save-scope'), [
    ...saveChoices(),
    ['file-down', 'Save as…', safe(saveAs)],
    ['code-xml', 'Export Function + DB…', safe(() => exportFigure('function')), null, !hasScene()],
    ['book-open', 'Export Notebook + DB…', safe(() => exportFigure('notebook')), null, !hasScene()],
    'Project · .pyfig.zip · Includes edit history',
    doc.sheet
      ? 'Includes linked source tabs'
      : 'Current tab · ' + (listedTabs().find((t) => t.id === activeTab)?.name || doc.name),
  ]);
$('plot-file').onclick = () => $('plot-input').click();
$('plot-input').onchange = safe((event) => {
  const file = event.target.files[0];
  event.target.value = '';
  if (file) return importPlot(file, file.name, doc.sheet ? activeTab : null, true);
});
$('export').onclick = safe(exportFigure);
$('help').onclick = () => helpDialog(config);
$('file-menu').onclick = filesMenu;
$('split-axes').onclick = safe(() => splitAxes(false, canSplitObjects()));
$('split-history').onclick = safe(splitMenu);
$('open-source').onclick = () => $('open-input').click();
$('open-input').onchange = safe((e) => {
  const files = [...e.target.files];
  e.target.value = '';
  return openFiles(files);
});
$('layout-input').onchange = safe((e) => {
  const file = e.target.files[0];
  e.target.value = '';
  return openLayout(file);
});
$('cancel-run').onclick = safe(async () => {
  if (cancelExport()) return;
  $('cancel-run').disabled = true;
  await api('cancel', {});
});
$('group-menu').onclick = () => menu($('group-menu'), groupItems());
$('align-menu').onclick = () => alignmentMenu();
$('new-page').onclick = safe(() => newTab('page'));
$('select-kind').onclick = selectByType;
$('preflight').onclick = safe(togglePaper);
$('place-first').onclick = openPanelPicker;
$('add-panel').onclick = openPanelPicker;
$('review-run').onclick = safe(run);
$('review-source').onclick = () => dock.show('source');
$('review-files').onclick = () => dock.show('data');
$('fit-labels').onclick = safe(async () => {
  await settle();
  const fitting = labelMargins(scene, [...doc.locked, ...expand(doc.locked)]);
  if (fitting) patch(fitting.patch, 'Fit labels inside page');
});
$('review-add').onclick = () => $('data-input').click();
$('arrange-panels').onclick = () =>
  menu($('arrange-panels'), [
    ['scan', 'Fit page to panels', () => arrangePage('fit')],
    ['grid-2x2', 'Grid', () => arrangePage('grid')],
    ['move-horizontal', 'Row', () => arrangePage('row')],
    ['move-vertical', 'Column', () => arrangePage('column')],
  ]);
$('panel-input').onchange = safe((event) => {
  const files = [...event.target.files];
  event.target.value = '';
  return openFiles(files, true);
});
$('zoom').onclick = () => (paper.active() ? paper.fit() : zoomMenu());
$('fit').onclick = () => (paper.active() ? paper.fit() : viewport.fit());
$('zoom-in').onclick = () => (paper.active() ? paper.zoom(1.25) : viewport.zoomBy(1.25));
$('zoom-out').onclick = () => (paper.active() ? paper.zoom(0.8) : viewport.zoomBy(0.8));
$('drill-out').onclick = () => {
  const previous = drill;
  setDrill(null);
  select(previous ? [previous] : []);
};
$('toggle-left').onclick = () => panelToggle('left');
$('toggle-right').onclick = () => panelToggle('right');
$('doc-name').addEventListener('input', measureName);
$('doc-name').onchange = () => {
  const name = $('doc-name').value.trim() || 'Untitled';
  if (hasScene()) change({ ...doc, name }, 'Rename project');
  else {
    doc = { ...doc, name };
    sourceTitle = '';
    controls();
  }
};
$('doc-name').onkeydown = (e) => {
  if (e.key === 'Escape') $('doc-name').value = doc.name;
  if (['Escape', 'Enter'].includes(e.key)) $('doc-name').blur();
};
let dragDepth = 0;
const hasFiles = (e) => Array.from(e.dataTransfer?.types || []).includes('Files');
window.addEventListener('dragenter', (e) => {
  if (hasFiles(e)) {
    e.preventDefault();
    dragDepth++;
    $('drop-overlay').hidden = false;
  }
});
window.addEventListener('dragover', (e) => {
  if (hasFiles(e)) {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
  }
});
window.addEventListener('dragleave', (e) => {
  if (hasFiles(e) && --dragDepth <= 0) {
    dragDepth = 0;
    $('drop-overlay').hidden = true;
  }
});
window.addEventListener(
  'drop',
  safe((e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    $('drop-overlay').hidden = true;
    if (!$('modal').open) return openFiles([...e.dataTransfer.files], !!doc.sheet);
  })
);

function nudgeKey(event) {
  if (!hasScene() || switching || running || writing || paper.active() || !selection.length || event.altKey)
    return false;
  const v = {
    ArrowUp: [0, -1, '↑'],
    ArrowDown: [0, 1, '↓'],
    ArrowLeft: [-1, 0, '←'],
    ArrowRight: [1, 0, '→'],
  }[event.key];
  if (!v) return false;
  const mm = event.ctrlKey || event.metaKey ? 0.01 : event.shiftKey ? 1 : 0.1;
  repeatingNudge = event.repeat;
  const changed = viewport.nudge(v[0] * mm, v[1] * mm);
  repeatingNudge = false;
  if (!changed) return false;
  event.preventDefault();
  event.stopPropagation();
  const badge = $('nudge-value');
  badge.textContent = v[2] + ' ' + mm + ' mm';
  clearTimeout(nudgeTimer);
  nudgeTimer = setTimeout(() => {
    badge.textContent = '';
  }, 1300);
  return true;
}
const dirtyWarning = (event) => {
  if (anyDirty() && !closed) {
    event.preventDefault();
    event.returnValue = '';
  }
};
window.addEventListener('beforeunload', dirtyWarning);
// Handle document commands before picker keyboard navigation, number fields
// and CodeMirror can consume them. Leave text editing shortcuts local.
function documentCommand(event) {
  if (
    event.defaultPrevented ||
    event.isComposing ||
    event.altKey ||
    !(event.ctrlKey || event.metaKey) ||
    !['s', 'e', 'o'].includes(event.key.toLowerCase())
  )
    return;
  if ($('modal').open || closed || booting) {
    event.preventDefault();
    return;
  }
  const field = event.target.closest?.('input,textarea,select');
  if (field?.matches('.pi-invalid,[aria-invalid=true]')) {
    event.preventDefault();
    toast('Check the highlighted value first.');
    return;
  }
  // Commit the last typed property before serialising the document.
  field?.blur();
  if (event.view && event.view !== window && event.key.toLowerCase() !== 's') window.focus();
  shortcuts(event);
  if (event.defaultPrevented) event.stopPropagation();
}
window.addEventListener('keydown', documentCommand, true);
window.addEventListener('keydown', shortcuts);
function shortcuts(event) {
  if (event.defaultPrevented || event.isComposing || $('modal').open || closed || booting) return;
  if (event.key === 'Escape' && cancelExport()) {
    event.preventDefault();
    return;
  }
  const mod = event.ctrlKey || event.metaKey,
    k = event.key.toLowerCase();
  const textField = event.target.closest?.('textarea,input,select,[contenteditable=true],.cm-editor');
  if (mod && k === 's') {
    event.preventDefault();
    if (!event.repeat) safe(event.shiftKey ? () => save(false) : pinCheckpoint)();
    return;
  }
  if (!textField && mod && event.shiftKey && k === 'a' && hasScene()) {
    event.preventDefault();
    alignmentMenu();
    return;
  }
  if (mod && k === 'e') {
    event.preventDefault();
    safe(exportFigure)();
    return;
  }
  if (mod && !textField && k === 'a') {
    event.preventDefault();
    viewport.selectByKind(pickKind);
    return;
  }
  if (paper.active() && !textField) {
    if (k === 'escape') paper.close();
    else if (k === 'b') proof(!grayProof);
    else if (k === '+' || k === '=') paper.zoom(1.2);
    else if (k === '-') paper.zoom(1 / 1.2);
    else if (k === '0') paper.fit();
    else return;
    event.preventDefault();
    return;
  }
  if (mod && k === 'enter') {
    event.preventDefault();
    safe(run)();
    return;
  }
  if (mod && k === 'o') {
    event.preventDefault();
    $('open-input').click();
    return;
  }
  if (mod && k === 'k') {
    event.preventDefault();
    dock.show(dock.active() === 'source' ? '' : 'source');
    if (dock.active()) dock.focus();
    return;
  }
  if (textField || running || writing) return;
  if (k === '?') {
    event.preventDefault();
    helpDialog(config);
    return;
  }
  if (k === '[' || k === ']') {
    event.preventDefault();
    panelToggle(k === '[' ? 'left' : 'right');
    return;
  }
  if (!hasScene()) return;
  if (k.startsWith('arrow') && nudgeKey(event)) return;
  if (mod) {
    if (k === 'z') historyStep(!event.shiftKey);
    else if (k === 'y') historyStep(false);
    else if (k === 'g') event.shiftKey ? ungroup() : group();
    else if (k === 'd') duplicate();
    else if (k === 'c' && event.altKey) copyStyle();
    else if (k === 'c' && !event.shiftKey && selection.length) {
      if (event.target.ownerDocument?.getSelection()?.toString()) return;
      safe(copySelectionPng)();
    } else if (k === 'v' && event.altKey) pasteStyle();
    else return;
  } else if (!event.altKey) {
    const next = [...TOOLS, ...dataTools].find((item) => item[3] && item[3].toLowerCase() === k);
    if (next && dimensions(rangeReference()).length === 3) {
      if (rangeTools.includes(next)) safe(() => openLimits())();
      else if (annotationTools.includes(next)) toast('Data annotations need a 2D panel.');
      else toolSelect(next[0]);
    } else if (next) toolSelect(next[0]);
    else if (k === 'b') proof(!grayProof, true);
    else if (k === 'd') safe(openLimits)();
    else if (k === 'c' && scaleTargets(nodes).length) safe(openColorLimits)();
    else if (k === 'f') safe(() => quickRange('data'))();
    else if (k === 'escape') {
      cancelWheel();
      if (tool !== 'select') toolSelect('select');
      else if (drill) {
        const previous = drill;
        setDrill(null);
        select([previous]);
      } else if (selection.length) select([]);
      else dock.show('');
    } else if (k === 'delete' || k === 'backspace') {
      if (selection.length) remove();
    } else if (k === 's') snapToggle();
    else if (k === '0') viewport.fit();
    else if (k === '+' || k === '=') viewport.zoomBy(1.25);
    else if (k === '-' || k === '_') viewport.zoomBy(0.8);
    else return;
  } else return;
  event.preventDefault();
}
fitPanels();
for (const query of ['(max-width:1020px)', '(max-width:720px)', '(max-width:620px)'])
  window.matchMedia(query).addEventListener('change', fitPanels);

async function boot() {
  controls();
  try {
    let data;
    if (requestedTab && /^tab-[a-f0-9]{16}$/.test(requestedTab)) {
      try {
        data = await api('bootstrap', undefined, { tab: requestedTab });
      } catch (err) {
        if (err.status !== 400) throw err;
      }
    }
    data ||= await api('bootstrap');
    const { project, scene: initial, files, session: active, ...rest } = data;
    config = rest;
    const channel = { work: '작업용', release: '배포용' }[config.channel];
    const brand = document.querySelector('.brand');
    if (channel && brand) {
      brand.dataset.channel = config.channel;
      brand.dataset.label = config.channel === 'work' ? 'Work' : 'Release';
      brand.title = [channel, config.build, location.host].filter(Boolean).join(' · ');
      document.documentElement.dataset.appTitle = ['PyFigEdit', channel, config.build]
        .filter(Boolean)
        .join(' · ');
    }
    activeTab = data.tab || 'main';
    tabRows = data.tabs || [];
    views.activate(activeTab);
    useTab(activeTab);
    reviewImage = data.savedView || '';
    paperState = data.project.paper || {};
    savedPaper = paperState;
    quickStyles();
    $('cwd').title = 'Working directory   ' + config.launchDir;
    adopt(data, { fresh: true });
    booting = false;
    receiveTabs();
    if (data.auto && !active) await runRequest('start', {}, true);
    else {
      loading(false);
      if (!initial && data.plotFile) dock.show('data');
      else if (!initial) reviewProject(data.missing);
      sync();
    }
    if (data.starter && hasScene()) rememberStarter();
    if (data.plotFile && !initial) {
      rememberStarter();
      await importPlot(null, data.plotFile, null, true);
    }
    if (showTransfer && !data.plotFile && !closed) safe(() => examples(true))();
  } catch (err) {
    booting = false;
    loading(true, 'Check your connection', err.message, false);
    $('loading').querySelector('.spinner').hidden = true;
    error(err);
  }
}
boot();
