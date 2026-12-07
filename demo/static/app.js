/**
 * Agartha Intelligence Platform - OpenClaw Cloud Interactive Demo
 * Client application handling Agent Chat, Neptune Knowledge Graph Visualizer,
 * SQS/Lambda Pipeline Live Runner, and Alert Operations.
 */

// Application State
const state = {
  activeTab: 'agent',
  graphData: { nodes: [], edges: [] },
  alerts: [],
  intel: [],
  logs: [],
  selectedNode: null,
  samples: [],
  canvasTransform: { x: 0, y: 0, scale: 1 },
  isDragging: false,
  dragTarget: null,
  dragStart: { x: 0, y: 0 },
  hoveredNode: null,
  searchQuery: ''
};

// DOM Elements
const elements = {
  tabs: document.querySelectorAll('.nav-tab'),
  tabPanes: document.querySelectorAll('.tab-pane'),
  chatContainer: document.getElementById('chat-messages-container'),
  chatForm: document.getElementById('agent-chat-form'),
  chatInput: document.getElementById('agent-chat-input'),
  btnSendChat: document.getElementById('btn-send-chat'),
  btnRefresh: document.getElementById('btn-refresh-data'),
  btnQuickIngest: document.getElementById('btn-quick-ingest'),
  canvas: document.getElementById('neptune-canvas'),
  canvasContainer: document.getElementById('canvas-container'),
  graphSearchInput: document.getElementById('graph-search-input'),
  btnGraphReset: document.getElementById('btn-graph-reset'),
  btnZoomIn: document.getElementById('btn-zoom-in'),
  btnZoomOut: document.getElementById('btn-zoom-out'),
  btnRecenter: document.getElementById('btn-recenter'),
  dossierName: document.getElementById('dossier-entity-name'),
  dossierType: document.getElementById('dossier-entity-type'),
  dossierBadge: document.getElementById('dossier-confidence-badge'),
  dossierContent: document.getElementById('dossier-content-area'),
  pipelineForm: document.getElementById('pipeline-ingest-form'),
  samplesContainer: document.getElementById('sample-bulletins-buttons'),
  pipelineStatus: document.getElementById('pipeline-exec-status'),
  ingestOutputPanel: document.getElementById('ingestion-result-panel'),
  ingestOutputDetails: document.getElementById('ingest-output-details'),
  alertsContainer: document.getElementById('alerts-table-container'),
  alertCountTelemetry: document.getElementById('telemetry-alert-count'),
  graphStatsTelemetry: document.getElementById('telemetry-graph-stats'),
  auditLogContainer: document.getElementById('audit-log-container'),
  recentIntelStream: document.getElementById('recent-intel-stream')
};

// Initialization
document.addEventListener('DOMContentLoaded', () => {
  initTabs();
  initChat();
  initCanvas();
  initPipeline();
  initControls();
  fetchInitialData();
  
  // Auto-refresh logs & telemetry every 10 seconds
  setInterval(fetchLogsAndTelemetry, 10000);
});

// Tab Management
function initTabs() {
  elements.tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const targetId = tab.getAttribute('aria-controls');
      elements.tabs.forEach(t => {
        t.classList.remove('active');
        t.setAttribute('aria-selected', 'false');
      });
      elements.tabPanes.forEach(p => p.classList.remove('active'));

      tab.classList.add('active');
      tab.setAttribute('aria-selected', 'true');
      const pane = document.getElementById(targetId);
      if (pane) pane.classList.add('active');

      if (targetId === 'view-graph') {
        resizeCanvas();
        startGraphSimulation();
      }
    });
  });

  if (elements.btnQuickIngest) {
    elements.btnQuickIngest.addEventListener('click', () => {
      document.getElementById('tab-btn-pipeline').click();
    });
  }

  if (elements.btnRefresh) {
    elements.btnRefresh.addEventListener('click', () => {
      fetchInitialData();
    });
  }
}

// Data Fetching
async function fetchInitialData() {
  try {
    const [graphRes, alertsRes, intelRes, samplesRes, logsRes] = await Promise.all([
      fetch('/v1/ontology/graph').then(r => r.json()),
      fetch('/v1/alerts').then(r => r.json()),
      fetch('/v1/intel/recent').then(r => r.json()),
      fetch('/v1/pipeline/samples').then(r => r.json()),
      fetch('/v1/telemetry/logs').then(r => r.json())
    ]);

    state.graphData = processGraphData(graphRes);
    state.alerts = alertsRes.alerts || [];
    state.intel = intelRes.intel || [];
    state.samples = samplesRes.samples || [];
    state.logs = logsRes.logs || [];

    updateTelemetry();
    renderAlerts();
    renderRecentIntel();
    renderAuditLogs();
    renderSampleButtons();
    startGraphSimulation();
  } catch (err) {
    console.error('Failed to load Agartha state:', err);
  }
}

async function fetchLogsAndTelemetry() {
  try {
    const [logsRes, alertsRes] = await Promise.all([
      fetch('/v1/telemetry/logs').then(r => r.json()),
      fetch('/v1/alerts').then(r => r.json())
    ]);
    state.logs = logsRes.logs || [];
    state.alerts = alertsRes.alerts || [];
    renderAuditLogs();
    updateTelemetry();
  } catch (err) {
    console.warn('Telemetry polling error:', err);
  }
}

function updateTelemetry() {
  const highAlerts = state.alerts.filter(a => a.severity === 'high' && a.status === 'new').length;
  if (elements.alertCountTelemetry) {
    elements.alertCountTelemetry.textContent = `${highAlerts} 🔴 High`;
  }
  if (elements.graphStatsTelemetry && state.graphData) {
    elements.graphStatsTelemetry.textContent = `${state.graphData.nodes.length} Nodes / ${state.graphData.edges.length} Edges`;
  }
  const summaryBadge = document.getElementById('alert-summary-badge');
  if (summaryBadge) {
    summaryBadge.textContent = `${state.alerts.length} Total`;
  }
}

// OpenClaw Agent Chat
async function sendChatMessage(queryText) {
  const query = (queryText || elements.chatInput.value || '').trim();
  if (!query) return;

  appendChatMessage('user', query);
  elements.chatInput.value = '';
  if (elements.btnSendChat) elements.btnSendChat.disabled = true;

  // Loading indicator
  const loadingId = appendChatLoading();

  try {
    const res = await fetch('/v1/agent/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: query })
    });
    const data = await res.json();
    removeChatLoading(loadingId);
    appendChatMessage('agent', data.reply);
    fetchLogsAndTelemetry();
  } catch (err) {
    removeChatLoading(loadingId);
    appendChatMessage('agent', `[Error communicating with OpenClaw Gateway]: ${err.message}`);
  } finally {
    if (elements.btnSendChat) elements.btnSendChat.disabled = false;
    if (elements.chatInput) elements.chatInput.focus();
  }
}

function initChat() {
  if (elements.chatForm) {
    elements.chatForm.addEventListener('submit', (e) => {
      e.preventDefault();
      sendChatMessage();
    });
  }

  // Suggested prompt chips
  document.querySelectorAll('.chip-prompt').forEach(chip => {
    chip.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      const promptText = chip.getAttribute('data-query');
      if (promptText) {
        sendChatMessage(promptText);
      }
    });
  });
}

function appendChatMessage(sender, text) {
  const isAgent = sender === 'agent';
  const now = new Date().toLocaleTimeString();

  const msgDiv = document.createElement('div');
  msgDiv.className = `msg ${isAgent ? 'msg-agent' : 'msg-user'}`;

  const formattedBody = formatMarkdown(text);

  msgDiv.innerHTML = `
    <div class="msg-avatar">${isAgent ? '🦅' : '👤'}</div>
    <div class="msg-content">
      <div class="msg-meta">
        <span class="agent-name">${isAgent ? 'Agartha Agent' : 'Operator'}</span>
        <span class="msg-time">${now}</span>
      </div>
      <div class="msg-body">${formattedBody}</div>
    </div>
  `;

  elements.chatContainer.appendChild(msgDiv);
  elements.chatContainer.scrollTop = elements.chatContainer.scrollHeight;
}

function appendChatLoading() {
  const id = `loading-${Date.now()}`;
  const msgDiv = document.createElement('div');
  msgDiv.id = id;
  msgDiv.className = 'msg msg-agent';
  msgDiv.innerHTML = `
    <div class="msg-avatar">🦅</div>
    <div class="msg-content">
      <div class="msg-meta">
        <span class="agent-name">Agartha Agent</span>
        <span class="msg-time">Invoking skill...</span>
      </div>
      <div class="msg-body"><span class="pulse-indicator"></span> Querying Neptune & OpenSearch...</div>
    </div>
  `;
  elements.chatContainer.appendChild(msgDiv);
  elements.chatContainer.scrollTop = elements.chatContainer.scrollHeight;
  return id;
}

function removeChatLoading(id) {
  const el = document.getElementById(id);
  if (el) el.remove();
}

function formatMarkdown(text) {
  let html = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');

  // Bold
  html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
  // Inline Code
  html = html.replace(/`(.*?)`/g, '<code>$1</code>');
  // Skill badges
  html = html.replace(/\[Skill: (.*?)\]/g, '<span class="badge badge-cyan">[Skill: $1]</span>');

  // Convert bullet lines
  const lines = html.split('\n');
  let inList = false;
  let out = [];

  for (let line of lines) {
    if (line.trim().startsWith('• ')) {
      if (!inList) { out.push('<ul>'); inList = true; }
      out.push(`<li>${line.trim().substring(2)}</li>`);
    } else {
      if (inList) { out.push('</ul>'); inList = false; }
      if (line.trim()) {
        out.push(`<p>${line}</p>`);
      }
    }
  }
  if (inList) out.push('</ul>');
  return out.join('');
}

// Neptune Knowledge Graph Visualizer
const nodeColors = {
  person: '#38bdf8',
  organization: '#f43f5e',
  asset: '#a855f7',
  location: '#10b981',
  event: '#f59e0b',
  document: '#94a3b8'
};

function processGraphData(data) {
  const nodes = (data.nodes || []).map((n, i) => {
    // Arrange in a soft circular orbit initially
    const angle = (i / data.nodes.length) * Math.PI * 2;
    const radius = 180 + (i % 2) * 60;
    return {
      ...n,
      x: 600 + Math.cos(angle) * radius,
      y: 350 + Math.sin(angle) * radius,
      vx: 0,
      vy: 0,
      radius: n.type === 'organization' ? 22 : (n.type === 'event' ? 20 : 16)
    };
  });

  const edges = (data.edges || []).map(e => ({
    ...e,
    source: nodes.find(n => n.id === e.from_id) || e.from_id,
    target: nodes.find(n => n.id === e.to_id) || e.to_id
  }));

  return { nodes, edges };
}

let animFrameId = null;

function initCanvas() {
  const canvas = elements.canvas;
  if (!canvas) return;

  window.addEventListener('resize', resizeCanvas);
  resizeCanvas();

  // Mouse Interaction
  canvas.addEventListener('mousedown', handleMouseDown);
  canvas.addEventListener('mousemove', handleMouseMove);
  canvas.addEventListener('mouseup', handleMouseUp);
  canvas.addEventListener('wheel', handleWheel, { passive: false });

  // Toolbar & Controls
  if (elements.btnZoomIn) {
    elements.btnZoomIn.addEventListener('click', () => {
      state.canvasTransform.scale = Math.min(2.5, state.canvasTransform.scale * 1.2);
    });
  }
  if (elements.btnZoomOut) {
    elements.btnZoomOut.addEventListener('click', () => {
      state.canvasTransform.scale = Math.max(0.4, state.canvasTransform.scale / 1.2);
    });
  }
  if (elements.btnRecenter) {
    elements.btnRecenter.addEventListener('click', () => {
      state.canvasTransform = { x: 0, y: 0, scale: 1 };
    });
  }
  if (elements.btnGraphReset) {
    elements.btnGraphReset.addEventListener('click', () => {
      state.canvasTransform = { x: 0, y: 0, scale: 1 };
      state.selectedNode = null;
      state.searchQuery = '';
      if (elements.graphSearchInput) elements.graphSearchInput.value = '';
      renderDossier(null);
    });
  }
  if (elements.graphSearchInput) {
    elements.graphSearchInput.addEventListener('input', (e) => {
      state.searchQuery = e.target.value.toLowerCase().trim();
    });
  }
}

function resizeCanvas() {
  const container = elements.canvasContainer;
  const canvas = elements.canvas;
  if (!container || !canvas) return;

  const rect = container.getBoundingClientRect();
  canvas.width = rect.width * window.devicePixelRatio;
  canvas.height = rect.height * window.devicePixelRatio;
  canvas.style.width = `${rect.width}px`;
  canvas.style.height = `${rect.height}px`;
}

function startGraphSimulation() {
  if (animFrameId) cancelAnimationFrame(animFrameId);

  function loop() {
    updatePhysics();
    drawGraph();
    animFrameId = requestAnimationFrame(loop);
  }
  loop();
}

function updatePhysics() {
  const nodes = state.graphData.nodes;
  const edges = state.graphData.edges;
  if (!nodes || nodes.length === 0) return;

  // Spring forces on edges
  edges.forEach(edge => {
    const s = edge.source;
    const t = edge.target;
    if (!s || !t || typeof s !== 'object' || typeof t !== 'object') return;

    const dx = t.x - s.x;
    const dy = t.y - s.y;
    const dist = Math.sqrt(dx * dx + dy * dy) || 1;
    const targetDist = 140;
    const force = (dist - targetDist) * 0.008;

    const fx = (dx / dist) * force;
    const fy = (dy / dist) * force;

    if (!s.isFixed) { s.vx += fx; s.vy += fy; }
    if (!t.isFixed) { t.vx -= fx; t.vy -= fy; }
  });

  // Repulsion between nodes
  for (let i = 0; i < nodes.length; i++) {
    for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i];
      const b = nodes[j];
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      if (dist < 260) {
        const rep = (260 - dist) / dist * 0.45;
        if (!a.isFixed) { a.vx -= (dx / dist) * rep; a.vy -= (dy / dist) * rep; }
        if (!b.isFixed) { b.vx += (dx / dist) * rep; b.vy += (dy / dist) * rep; }
      }
    }
  }

  // Centering & damping
  const cx = (elements.canvas.width / window.devicePixelRatio) / 2;
  const cy = (elements.canvas.height / window.devicePixelRatio) / 2;

  nodes.forEach(node => {
    if (node === state.dragTarget) return;

    node.vx += (cx - node.x) * 0.0015;
    node.vy += (cy - node.y) * 0.0015;

    node.vx *= 0.88;
    node.vy *= 0.88;

    node.x += node.vx;
    node.y += node.vy;
  });
}

function drawGraph() {
  const canvas = elements.canvas;
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const dpr = window.devicePixelRatio || 1;

  ctx.clearRect(0, 0, canvas.width, canvas.height);

  ctx.save();
  ctx.scale(dpr, dpr);
  ctx.translate(state.canvasTransform.x, state.canvasTransform.y);
  ctx.scale(state.canvasTransform.scale, state.canvasTransform.scale);

  const { nodes, edges } = state.graphData;
  if (!nodes || !edges) { ctx.restore(); return; }

  // Draw Edges
  edges.forEach(edge => {
    const s = edge.source;
    const t = edge.target;
    if (!s || !t || typeof s !== 'object' || typeof t !== 'object') return;

    const isConnected = state.selectedNode && (s.id === state.selectedNode.id || t.id === state.selectedNode.id);

    ctx.beginPath();
    ctx.moveTo(s.x, s.y);
    ctx.lineTo(t.x, t.y);
    ctx.strokeStyle = isConnected ? 'rgba(56, 189, 248, 0.8)' : 'rgba(255, 255, 255, 0.12)';
    ctx.lineWidth = isConnected ? 2 : 1;
    ctx.stroke();

    // Edge Label
    const midX = (s.x + t.x) / 2;
    const midY = (s.y + t.y) / 2;

    ctx.font = '9px "JetBrains Mono"';
    ctx.fillStyle = isConnected ? '#38bdf8' : 'rgba(148, 163, 184, 0.6)';
    ctx.textAlign = 'center';
    ctx.fillText(edge.label, midX, midY - 4);
  });

  // Draw Nodes
  nodes.forEach(node => {
    const isSelected = state.selectedNode && state.selectedNode.id === node.id;
    const isHovered = state.hoveredNode && state.hoveredNode.id === node.id;
    const isMatched = state.searchQuery && (node.name.toLowerCase().includes(state.searchQuery) || (node.aliases || []).some(a => a.toLowerCase().includes(state.searchQuery)));

    const color = nodeColors[node.type] || '#38bdf8';

    // Selection Glow
    if (isSelected || isMatched) {
      ctx.beginPath();
      ctx.arc(node.x, node.y, node.radius + 8, 0, Math.PI * 2);
      ctx.fillStyle = isMatched ? 'rgba(245, 158, 11, 0.25)' : 'rgba(56, 189, 248, 0.25)';
      ctx.fill();
    }

    // Node Circle
    ctx.beginPath();
    ctx.arc(node.x, node.y, node.radius, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.strokeStyle = isSelected ? '#ffffff' : 'rgba(0, 0, 0, 0.6)';
    ctx.lineWidth = isSelected ? 3 : 1.5;
    ctx.stroke();

    // Node Label
    ctx.font = `${isSelected ? '600' : '500'} 11px Inter, sans-serif`;
    ctx.fillStyle = isSelected ? '#ffffff' : '#e2e8f0';
    ctx.textAlign = 'center';
    ctx.fillText(node.name, node.x, node.y + node.radius + 14);

    // Entity Type Subtext
    ctx.font = '9px "JetBrains Mono"';
    ctx.fillStyle = 'rgba(148, 163, 184, 0.8)';
    ctx.fillText(node.type.toUpperCase(), node.x, node.y + node.radius + 25);
  });

  ctx.restore();
}

function getTransformedMousePos(e) {
  const rect = elements.canvas.getBoundingClientRect();
  const rawX = e.clientX - rect.left;
  const rawY = e.clientY - rect.top;

  const x = (rawX - state.canvasTransform.x) / state.canvasTransform.scale;
  const y = (rawY - state.canvasTransform.y) / state.canvasTransform.scale;
  return { x, y, rawX, rawY };
}

function getNodeAt(x, y) {
  const nodes = state.graphData.nodes || [];
  for (let i = nodes.length - 1; i >= 0; i--) {
    const n = nodes[i];
    const dx = x - n.x;
    const dy = y - n.y;
    if (Math.sqrt(dx * dx + dy * dy) <= n.radius + 5) {
      return n;
    }
  }
  return null;
}

function handleMouseDown(e) {
  const { x, y, rawX, rawY } = getTransformedMousePos(e);
  const node = getNodeAt(x, y);

  if (node) {
    state.dragTarget = node;
    node.isFixed = true;
    state.selectedNode = node;
    renderDossier(node);
  } else {
    state.isDragging = true;
    state.dragStart = { x: rawX - state.canvasTransform.x, y: rawY - state.canvasTransform.y };
  }
}

function handleMouseMove(e) {
  const { x, y, rawX, rawY } = getTransformedMousePos(e);

  if (state.dragTarget) {
    state.dragTarget.x = x;
    state.dragTarget.y = y;
  } else if (state.isDragging) {
    state.canvasTransform.x = rawX - state.dragStart.x;
    state.canvasTransform.y = rawY - state.dragStart.y;
  } else {
    const node = getNodeAt(x, y);
    state.hoveredNode = node;
    elements.canvas.style.cursor = node ? 'pointer' : 'grab';
  }
}

function handleMouseUp() {
  if (state.dragTarget) {
    state.dragTarget.isFixed = false;
    state.dragTarget = null;
  }
  state.isDragging = false;
}

function handleWheel(e) {
  e.preventDefault();
  const zoomFactor = e.deltaY < 0 ? 1.1 : 0.9;
  state.canvasTransform.scale = Math.min(3, Math.max(0.3, state.canvasTransform.scale * zoomFactor));
}

function renderDossier(node) {
  if (!node) {
    elements.dossierName.textContent = 'Select an Entity';
    elements.dossierType.textContent = 'Click any node on the graph to inspect dossier';
    elements.dossierBadge.textContent = 'Confidence: --';
    elements.dossierBadge.className = 'badge';
    elements.dossierContent.innerHTML = `<p class="empty-state-text">Click on any node in the Neptune graph above to see full intelligence records, aliases, source telemetry, and connected entities.</p>`;
    return;
  }

  elements.dossierName.textContent = node.name;
  elements.dossierType.textContent = `${node.type.toUpperCase()} • ID: ${node.id}`;
  elements.dossierBadge.textContent = `Confidence: ${(node.confidence * 100).toFixed(0)}%`;
  elements.dossierBadge.className = 'badge badge-emerald';

  // Find relationships
  const connectedEdges = (state.graphData.edges || []).filter(e => e.from_id === node.id || e.to_id === node.id);

  const relHtml = connectedEdges.map(e => {
    const isOut = e.from_id === node.id;
    const otherId = isOut ? e.to_id : e.from_id;
    const otherNode = state.graphData.nodes.find(n => n.id === otherId);
    const otherName = otherNode ? otherNode.name : otherId;

    return `
      <div class="rel-badge">
        <span class="rel-label">${isOut ? '→ ' + e.label : '← ' + e.label}</span>
        <span class="rel-target">${otherName}</span>
      </div>
    `;
  }).join('');

  elements.dossierContent.innerHTML = `
    <div class="dossier-field-group">
      <span class="field-label">Known Aliases</span>
      <span class="field-val">${(node.aliases && node.aliases.length > 0) ? node.aliases.join(', ') : 'None recorded'}</span>
    </div>

    <div class="dossier-field-group">
      <span class="field-label">Last Seen Telemetry</span>
      <span class="field-val">${node.last_seen || 'Recent'}</span>
    </div>

    <div class="dossier-field-group">
      <span class="field-label">Source Document</span>
      <span class="field-val"><code>${node.source_url || 'Internal classified feed'}</code></span>
    </div>

    <div class="dossier-field-group">
      <span class="field-label">Analyst Assessment</span>
      <span class="field-val">${node.notes || 'Under active observation.'}</span>
    </div>

    <div class="dossier-field-group">
      <span class="field-label">Neptune Graph Edges (${connectedEdges.length})</span>
      <div class="rel-list">${relHtml || '<span class="field-val">No direct edges</span>'}</div>
    </div>

    <button class="btn btn-secondary btn-sm" onclick="askAgentAboutEntity('${node.name}')" style="margin-top: 10px;">
      Ask OpenClaw Agent About ${node.name}
    </button>
  `;
}

window.askAgentAboutEntity = function(name) {
  const tabBtn = document.getElementById('tab-btn-agent');
  if (tabBtn) tabBtn.click();
  sendChatMessage(`What do we know about ${name}?`);
};

// Pipeline Live Runner
function initPipeline() {
  elements.pipelineForm.addEventListener('submit', async (e) => {
    e.preventDefault();

    const title = document.getElementById('ingest-title').value;
    const source_url = document.getElementById('ingest-source').value;
    const feed_id = document.getElementById('ingest-feed-type').value;
    const body = document.getElementById('ingest-body').value;

    const payload = { title, source_url, feed_id, body };

    await runPipelineStepAnimation(payload);
  });
}

function renderSampleButtons() {
  if (!elements.samplesContainer) return;
  elements.samplesContainer.innerHTML = '';

  state.samples.forEach((sample, i) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn-sample';
    btn.innerHTML = `<strong>${sample.title}</strong>`;
    btn.addEventListener('click', () => {
      document.getElementById('ingest-title').value = sample.title;
      document.getElementById('ingest-source').value = sample.source_url;
      document.getElementById('ingest-feed-type').value = sample.feed_id;
      document.getElementById('ingest-body').value = sample.body;
    });
    elements.samplesContainer.appendChild(btn);
  });
}

async function runPipelineStepAnimation(payload) {
  elements.pipelineStatus.textContent = 'EXECUTING';
  elements.pipelineStatus.className = 'badge badge-cyan';
  elements.ingestOutputPanel.style.display = 'none';

  // Reset steps
  for (let i = 1; i <= 6; i++) {
    const card = document.getElementById(`step-card-${i}`);
    const status = document.getElementById(`step-status-${i}`);
    if (card) { card.className = 'step-card'; }
    if (status) { status.textContent = '⚪ WAITING'; }
  }

  // Execute in backend
  const postPromise = fetch('/v1/pipeline/ingest', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  }).then(r => r.json());

  // Step-by-step visual progression
  const stageDetails = [
    "Enqueuing in SQS FIFO: agartha-ingestion-queue.fifo...",
    "Hashing payload with SHA256 & running duplicate detection...",
    "Calculating keyword & heuristic relevance score...",
    "Executing AWS Bedrock NLP entity & relationship extraction...",
    "Upserting Neptune property graph & indexing OpenSearch vector...",
    "Matching watch conditions & dispatching EventBridge alerts..."
  ];

  for (let i = 1; i <= 6; i++) {
    const card = document.getElementById(`step-card-${i}`);
    const status = document.getElementById(`step-status-${i}`);
    const desc = document.getElementById(`step-desc-${i}`);

    if (card) card.classList.add('active');
    if (status) status.textContent = '⏳ RUNNING';
    if (desc) desc.textContent = stageDetails[i - 1];

    await new Promise(r => setTimeout(r, 450));

    if (card) {
      card.classList.remove('active');
      card.classList.add('pass');
    }
    if (status) status.textContent = '✓ PASS';
  }

  const result = await postPromise;

  elements.pipelineStatus.textContent = 'COMPLETED';
  elements.pipelineStatus.className = 'badge badge-emerald';

  // Display outputs
  elements.ingestOutputPanel.style.display = 'block';
  elements.ingestOutputDetails.innerHTML = `
    <p><strong>Item ID:</strong> <code>${result.item_id}</code> | <strong>SHA256:</strong> <code>${result.content_hash.substring(0, 24)}...</code></p>
    <p><strong>Relevance Score:</strong> ${result.score} | <strong>SQS Msg:</strong> <code>${result.sqs_message_id}</code></p>
    <p><strong>Extracted Named Entities:</strong> ${result.extracted_entities.map(e => `<span class="tag-entity">${e.name} (${e.type})</span>`).join(' ') || 'None'}</p>
    <p><strong>Triggered Alerts:</strong> ${result.triggered_alerts.length > 0 ? `<span class="badge badge-red">${result.triggered_alerts[0].title}</span>` : '<span class="badge badge-emerald">No Watchlist Triggers</span>'}</p>
  `;

  // Refresh entire state so Graph & Alerts update immediately
  await fetchInitialData();
}

// Alerts & Operations
function renderAlerts() {
  if (!elements.alertsContainer) return;
  elements.alertsContainer.innerHTML = '';

  state.alerts.forEach(alert => {
    const entry = document.createElement('div');
    entry.className = `alert-entry severity-${alert.severity}`;

    const tagsHtml = (alert.entities || []).map(ent => `<span class="tag-entity">${ent}</span>`).join('');

    entry.innerHTML = `
      <div class="alert-top">
        <span class="alert-title">${alert.title}</span>
        <span class="badge ${alert.severity === 'high' ? 'badge-red' : (alert.severity === 'medium' ? 'badge-amber' : 'badge-emerald')}">
          ${alert.severity.toUpperCase()}
        </span>
      </div>
      <div class="alert-summary">${alert.summary}</div>
      <div class="alert-tags">${tagsHtml}</div>
      <div class="alert-actions">
        <span class="alert-time">${alert.timestamp ? new Date(alert.timestamp).toLocaleTimeString() : 'Recent'} • Score: ${alert.score} • Status: <strong>${alert.status}</strong></span>
        ${alert.status === 'new' ? `
          <button class="btn btn-secondary btn-xs" onclick="acknowledgeAlert('${alert.id}')">
            Acknowledge
          </button>
        ` : '<span class="badge badge-cyan">ACKNOWLEDGED</span>'}
      </div>
    `;

    elements.alertsContainer.appendChild(entry);
  });
}

window.acknowledgeAlert = async function(id) {
  try {
    const res = await fetch(`/v1/alerts/${id}/ack`, { method: 'POST' });
    if (res.ok) {
      await fetchInitialData();
    }
  } catch (err) {
    console.error('Failed to ack alert:', err);
  }
};

window.triggerPlaybook = async function(name) {
  try {
    const res = await fetch('/v1/playbooks/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ playbook: name })
    });
    const data = await res.json();
    alert(`⚡ Playbook Executed: ${data.playbook}\n\nActions:\n• ${data.steps.join('\n• ')}`);
    await fetchInitialData();
  } catch (err) {
    alert(`Playbook error: ${err.message}`);
  }
};

// Stream & Audit Logs
function renderRecentIntel() {
  if (!elements.recentIntelStream) return;
  elements.recentIntelStream.innerHTML = '';

  state.intel.forEach(item => {
    const div = document.createElement('div');
    div.className = 'stream-item';
    div.innerHTML = `
      <div class="stream-title">${item.title}</div>
      <div class="stream-meta">
        <span>${item.feed_id}</span>
        <span>Score: ${item.score}</span>
      </div>
    `;
    elements.recentIntelStream.appendChild(div);
  });
}

function renderAuditLogs() {
  if (!elements.auditLogContainer) return;
  elements.auditLogContainer.innerHTML = '';

  state.logs.forEach(log => {
    const line = document.createElement('div');
    line.className = 'log-line';
    line.innerHTML = `
      <span class="log-time">[${log.time}]</span>
      <span class="log-badge log-badge-${log.type}">[${log.type}]</span>
      <span class="log-msg">${log.msg}</span>
    `;
    elements.auditLogContainer.appendChild(line);
  });
}

function initControls() {
  // Any extra handlers
}
