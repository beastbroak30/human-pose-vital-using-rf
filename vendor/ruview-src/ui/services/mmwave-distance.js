/**
 * Module distance readout — one small element shared by every RuView web UI
 * (index dashboard, viz, pose-fusion; the observatory has its own richer HUD).
 *
 * Shows the room-level mmWave distance from the radar MODULES (ADR-063 fused
 * packets, room aggregate from the sensing server), e.g. "1.15 m · LD6002".
 * Works with ZERO CSI nodes and no model inference: the server derives the
 * aggregate on demand from the freshest per-node module packets.
 *
 * Data sources, in priority order:
 *   1. `rv-mmwave` CustomEvent pushes (pages that already parse the WS
 *      `edge_fused_vitals` message can forward its additive `room_fusion`
 *      field here for instant updates).
 *   2. Polling `GET /api/v1/mmwave` every 2 s (same aggregate over REST).
 *
 * Never invents a value: with no fresh module packet the element reads
 * "-- · no module". Repository rule: no synthetic measurements.
 */

const POLL_MS = 2000;
/** Stop polling when the host element is gone (SPA teardown). */
let pollTimer = null;

function fmtDistance(cm) {
  const v = Number(cm);
  if (!Number.isFinite(v) || v <= 0) return null;
  return v >= 100 ? `${(v / 100).toFixed(2)} m` : `${v.toFixed(1)} cm`;
}

/**
 * Render a room-fusion aggregate (as served by GET /api/v1/mmwave or the
 * additive `room_fusion` field of the WS `edge_fused_vitals` message).
 */
export function renderModuleDistance(room) {
  const el = document.getElementById('rv-module-distance');
  if (!el || !room) return;
  const dist = room.distance || null;
  const per = Array.isArray(dist && dist.per_source) ? dist.per_source : [];
  const value = fmtDistance(dist && dist.distance_cm);
  const src = dist && dist.source ? String(dist.source).toUpperCase() : null;
  const valueEl = el.querySelector('.rv-md-value');
  const srcEl = el.querySelector('.rv-md-src');
  if (valueEl) valueEl.textContent = value || '--';
  if (srcEl) srcEl.textContent = value && src ? ` · ${src}` : ' · no module';
  // Tooltip: every fresh module's own range, e.g. "LD2450 120.5 cm · LD6002 114.8 cm".
  const tip = per
    .map((s) => `${String(s.sensor || 'mmwave').toUpperCase()} ${Number(s.distance_cm).toFixed(1)} cm`)
    .join(' · ');
  el.title = tip || (value ? `${dist.distance_cm.toFixed(1)} cm` : 'no fresh module packet');
  el.classList.toggle('rv-md-live', Boolean(value));

  // Person count is owned by the LD2450 tracker (other module next, CSI last).
  const pc = Number(room.person_count);
  if (Number.isFinite(pc)) {
    document.querySelectorAll('.person-count').forEach((node) => {
      node.textContent = String(pc);
    });
    const legacy = document.getElementById('personCount');
    if (legacy) legacy.textContent = String(pc);
    const src = document.getElementById('persons-src-index');
    if (src) {
      src.textContent = room.person_source
        ? `· ${String(room.person_source).toUpperCase()}`
        : '';
    }
  }
}

/** Push a WS-derived room aggregate (call from a WS message handler). */
export function pushModuleDistance(roomFusion) {
  if (roomFusion && typeof roomFusion === 'object') renderModuleDistance(roomFusion);
}

async function pollOnce() {
  try {
    const resp = await fetch('/api/v1/mmwave', { cache: 'no-store' });
    if (!resp.ok) return;
    const room = await resp.json();
    renderModuleDistance(room);
  } catch {
    /* server unreachable — keep the last honest reading, retry next tick */
  }
}

function injectStyles() {
  if (document.getElementById('rv-module-distance-style')) return;
  const style = document.createElement('style');
  style.id = 'rv-module-distance-style';
  style.textContent = `
    .rv-module-distance {
      display: inline-flex; align-items: baseline; gap: 2px;
      font: 600 12px/1.4 ui-monospace, Consolas, monospace;
      padding: 4px 10px; border-radius: 999px;
      background: rgba(127, 127, 127, 0.15);
      border: 1px solid rgba(127, 127, 127, 0.3);
      color: #9aa0a6; white-space: nowrap; vertical-align: middle;
    }
    .rv-module-distance.rv-md-live {
      color: #4ade80; border-color: rgba(74, 222, 128, 0.45);
      background: rgba(74, 222, 128, 0.08);
    }
    .rv-module-distance .rv-md-src { font-weight: 400; font-size: 10px; letter-spacing: 0.5px; }
  `;
  document.head.appendChild(style);
}

/** Auto-init: render into #rv-module-distance if the page has one. */
function autoInit() {
  const el = document.getElementById('rv-module-distance');
  if (!el) return;
  if (!el.querySelector('.rv-md-value')) {
    el.innerHTML = '<span class="rv-md-value">--</span><span class="rv-md-src"> · no module</span>';
  }
  injectStyles();
  window.addEventListener('rv-mmwave', (evt) => renderModuleDistance(evt.detail));
  void pollOnce();
  if (!pollTimer) pollTimer = setInterval(pollOnce, POLL_MS);
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', autoInit, { once: true });
  } else {
    autoInit();
  }
}
