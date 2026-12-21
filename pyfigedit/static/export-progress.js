/** Progress is scoped to one print copy. The tab's interpreter stays alive. */
import { $, api, toast } from './ui.js';

let stopActive = null;
export function cancelExport() {
  if (!stopActive) return false;
  stopActive();
  return true;
}

export async function renderArtwork(session, job, options) {
  const began = performance.now();
  const card = $('loading');
  const label = card.querySelector('strong');
  const detail = card.querySelector('div span');
  const stop = $('cancel-run');
  const holder = card.parentNode;
  const kind = options.format.toUpperCase();
  const id = { session, job };
  let state = {},
    canceled = false,
    polling = false,
    finished = false;
  if ($('dock').classList.contains('expanded')) {
    document.body.append(card);
    card.classList.add('print-dialog');
  }
  function show() {
    if (finished) return;
    const seconds = ((performance.now() - began) / 1000).toFixed(1);
    label.textContent = (canceled ? 'Stopping ' : 'Exporting ') + kind + ' · ' + seconds + ' s';
    if (canceled) {
      detail.textContent = 'Stopping at the next drawing step. Your edits will stay open.';
      return;
    }
    const phase = {
      measuring: 'Measuring labels and bounds',
      drawing: 'Drawing artwork',
      finishing: 'Preparing download',
    };
    const parts = [phase[state.phase] || 'Preparing the figure'];
    if (state.tex) parts.push('LaTeX');
    if (state.labels) parts.push(state.labels + (state.labels === 1 ? ' label drawn' : ' labels drawn'));
    if (state.panels) parts.push(state.panels + (state.panels === 1 ? ' panel drawn' : ' panels drawn'));
    detail.textContent = parts.join(' · ');
  }
  async function update(cancel = false) {
    if (finished || (polling && !cancel)) return;
    polling = true;
    try {
      state = await api('export/status', { ...id, cancel });
      show();
    } catch {
      // The export itself reports errors. Status is advisory.
    } finally {
      polling = false;
    }
  }
  stop.textContent = 'Cancel export';
  stop.hidden = stop.disabled = false;
  stopActive = () => {
    if (canceled) return;
    canceled = stop.disabled = true;
    show();
    update(true);
  };
  show();
  const timer = setInterval(() => {
    show();
    update(canceled && !state.stopping);
  }, 500);
  try {
    const blob = await api('export', { ...id, ...options }, { blob: true });
    if (!canceled) return blob;
  } catch (err) {
    if (!canceled) throw err;
  } finally {
    clearInterval(timer);
    finished = true;
    stopActive = null;
    stop.hidden = true;
    stop.disabled = false;
    stop.textContent = 'Stop';
    if (card.parentNode !== holder) {
      holder.append(card);
      card.classList.remove('print-dialog');
    }
  }
  toast('Export canceled. Your edits are unchanged.');
  return null;
}
