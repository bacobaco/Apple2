(function () {
  'use strict';

  const vscode = acquireVsCodeApi();

  const savedUi = vscode.getState() || {};
  const state = {
    disk: null,
    error: null,
    loading: true,
    activeTab: 'catalog',       // catalog | map | diag | info
    search: '',
    typeFilter: '',
    sortBy: 'disk',             // disk | name | type | sectors | addr
    sortDir: 1,
    showDeleted: document.body.dataset.showDeleted === '1',
    selectedIndex: null,
    preview: null,
    previewLoading: false,
    previewTab: 'primary',      // primary | disasm | hex | strings | hgr
    hgrMode: 'color',           // color | mono
    hgrScale: 2,
    hoverMapText: 'Survolez une case pour voir le detail ; cliquez pour selectionner le fichier.',
    layoutMode: savedUi.layoutMode || 'auto',       // auto | horizontal | vertical
    splitPctH: typeof savedUi.splitPctH === 'number' ? savedUi.splitPctH : 44,
    splitPctV: typeof savedUi.splitPctV === 'number' ? savedUi.splitPctV : 34,
    maximized: null,                                // null | left | right
    statsCollapsed: Boolean(savedUi.statsCollapsed),
    sectorsExpanded: Boolean(savedUi.sectorsExpanded)
  };

  function persistUi() {
    vscode.setState({
      layoutMode: state.layoutMode,
      splitPctH: state.splitPctH,
      splitPctV: state.splitPctV,
      statsCollapsed: state.statsCollapsed,
      sectorsExpanded: state.sectorsExpanded
    });
  }

  function effectiveLayout() {
    if (state.layoutMode === 'horizontal' || state.layoutMode === 'vertical') {
      return state.layoutMode;
    }
    return window.innerWidth < 820 ? 'vertical' : 'horizontal';
  }

  const app = document.getElementById('app');

  function esc(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtBytes(n) {
    if (n == null) return '-';
    if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(2)} Mo`;
    if (n >= 1024) return `${(n / 1024).toFixed(1)} Ko`;
    return `${n} o`;
  }

  function fmtInt(n) {
    return Number(n || 0).toLocaleString('fr-FR');
  }

  function typePillClass(t) {
    if (['A', 'BAS'].includes(t)) return 'type-A';
    if (['B', 'BIN', 'SYS'].includes(t)) return 'type-B';
    if (['T', 'TXT'].includes(t)) return 'type-T';
    if (['I', 'INT'].includes(t)) return 'type-I';
    if (t === 'DIR') return 'type-DIR';
    return 'type-OTHER';
  }

  function getFilteredEntries() {
    if (!state.disk) return [];
    const q = state.search.trim().toLowerCase();
    const list = state.disk.entries.filter((e) => {
      if (state.typeFilter && e.type !== state.typeFilter) return false;
      if (q && !e.name.toLowerCase().includes(q) && !e.type.toLowerCase().includes(q)) return false;
      return true;
    });
    const dir = state.sortDir;
    if (state.sortBy === 'name') {
      list.sort((a, b) => (a.deleted - b.deleted) || a.name.localeCompare(b.name) * dir);
    } else if (state.sortBy === 'type') {
      list.sort((a, b) => (a.deleted - b.deleted) || a.type.localeCompare(b.type) * dir || a.name.localeCompare(b.name));
    } else if (state.sortBy === 'sectors') {
      list.sort((a, b) => (a.deleted - b.deleted) || (a.sectors - b.sectors) * dir || a.name.localeCompare(b.name));
    } else if (state.sortBy === 'addr') {
      list.sort((a, b) => {
        if (a.deleted !== b.deleted) return a.deleted - b.deleted;
        const aa = a.load_addr_int ?? 0x100000;
        const bb = b.load_addr_int ?? 0x100000;
        return (aa - bb) * dir || a.name.localeCompare(b.name);
      });
    } else {
      list.sort((a, b) => (a.index - b.index) * dir);
    }
    return list;
  }

  function getAvailableTypes() {
    if (!state.disk) return [];
    const set = new Set(state.disk.entries.map((e) => e.type));
    return Array.from(set).sort();
  }

  function getDiagCounts() {
    if (!state.disk || !state.disk.check) return { errors: 0, warnings: 0 };
    const c = state.disk.check;
    const errors =
      (c.duplicate_catalog_names?.length || 0) +
      (c.overlapping_sectors?.length || 0) +
      (c.missing_vtoc_marks?.length || 0) +
      (c.orphaned_vtoc_sectors?.length || 0) +
      (c.ts_errors?.length || 0);
    const warnings = c.over_dos_9600_warnings?.length || 0;
    return { errors, warnings };
  }

  function selectFile(index, switchToCatalog) {
    state.selectedIndex = index;
    state.preview = null;
    state.previewLoading = true;
    state.previewTab = 'primary';
    if (switchToCatalog) {
      state.activeTab = 'catalog';
    }
    render();
    vscode.postMessage({ type: 'preview', index });
  }

  function renderHeader(d) {
    const { errors, warnings } = getDiagCounts();
    let statusBadge = `<span class="badge badge-ok">VTOC OK</span>`;
    if (errors > 0) {
      statusBadge = `<span class="badge badge-err">${errors} anomalie${errors > 1 ? 's' : ''}</span>`;
    } else if (warnings > 0) {
      statusBadge = `<span class="badge badge-warn">OK (${warnings} &gt;$9600)</span>`;
    }

    const volLabel = d.filesystem === 'ProDOS' ? `/${d.volume}` : `Vol #${d.volume}`;
    const orderHint = d.filesystem === 'ProDOS' ? (d.dos_order ? ' (ordre DOS)' : ' (ordre ProDOS)') : '';

    return `
      <div class="rainbow-bar"></div>
      <div class="header">
        <div class="header-left">
          <div class="disk-icon" title="Apple II Floppy">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
              <rect x="3" y="3" width="18" height="18" rx="2.5" stroke="#9aa0a6" stroke-width="1.6"/>
              <circle cx="12" cy="12" r="3.4" stroke="#4fc1ff" stroke-width="1.6"/>
              <rect x="11" y="16" width="2" height="5" rx="0.8" fill="#9aa0a6"/>
              <rect x="16" y="6" width="2.4" height="3.2" rx="0.6" fill="#f59e0b"/>
            </svg>
          </div>
          <div class="title-group">
            <div class="title-row">
              <span class="disk-title">${esc(d.disk)}</span>
              <span class="badge badge-fs">${esc(d.filesystem)}${esc(orderHint)}</span>
              <span class="badge badge-vol">${esc(volLabel)}</span>
              ${statusBadge}
            </div>
            <div class="disk-subtitle" title="${esc(d.path)}">${esc(d.path)} &bull; SHA-256: ${esc(d.sha256_short)}</div>
          </div>
        </div>
        <div class="header-actions">
          <button id="btn-toggle-stats" class="${state.statsCollapsed ? '' : 'active-toggle'}" title="Afficher ou masquer le bandeau de statistiques">Stats</button>
          <button id="btn-refresh" title="Reanalyser l'image disquette">Rafraichir</button>
          <button id="btn-json" title="Exporter le rapport complet en JSON">JSON</button>
          <button id="btn-reveal" title="Afficher le fichier dans l'Explorateur Windows">Dossier</button>
          <button id="btn-gui" title="Ouvrir dans l'interface graphique Tkinter (list_cat.py)">GUI Tkinter</button>
          <button id="btn-applewin" class="primary" ${d.appleWinConfigured ? '' : 'title="Configurez rpwa2.emulator.path ou apple2DskViewer.appleWinPath"'}>AppleWin</button>
        </div>
      </div>
    `;
  }

  function renderStats(d) {
    const pct = d.total_units > 0 ? Math.min(100, (d.used_units / d.total_units) * 100) : 0;
    const fillColor = pct >= 95 ? '#ef4444' : (pct >= 80 ? '#f59e0b' : '#22c55e');
    const geom = d.filesystem === 'ProDOS'
      ? `${d.total_units} blocs &times; 512 o`
      : `${d.tracks} pistes &times; ${d.sectors_per_track} sect.`;

    return `
      <div class="stats-strip ${state.statsCollapsed || state.maximized === 'right' ? 'collapsed' : ''}">
        <div class="stat-card">
          <div class="stat-label">Occupation (${esc(d.unit_label)})</div>
          <div class="stat-value">${fmtInt(d.used_units)} / ${fmtInt(d.total_units)} <span style="font-size:11px;font-weight:400;color:var(--fg-muted)">(${pct.toFixed(1)}%)</span></div>
          <div class="cap-bar"><div class="cap-fill" style="width:${pct.toFixed(1)}%;background:${fillColor}"></div></div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Espace libre</div>
          <div class="stat-value" style="color:${d.free_units > 0 ? '#4ade80' : '#f87171'}">${fmtInt(d.free_units)} ${esc(d.unit_label.toLowerCase())}</div>
          <div class="stat-sub">${fmtBytes(d.free_bytes)} / ${fmtBytes(d.total_bytes)}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Fichiers actifs</div>
          <div class="stat-value">${d.active_count}</div>
          <div class="stat-sub">${d.locked_count} verrouille${d.locked_count > 1 ? 's' : ''}${d.hgr_candidates.length ? ` &bull; ${d.hgr_candidates.length} HGR?` : ''}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Geometrie</div>
          <div class="stat-value" style="font-size:12.5px">${geom}</div>
          <div class="stat-sub">Taille fichier : ${fmtBytes(d.host_size)}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Alertes memoire</div>
          <div class="stat-value" style="color:${d.over_limit_count > 0 ? '#fbbf24' : '#4ade80'}">${d.over_limit_count} &gt;$9600</div>
          <div class="stat-sub">${d.boot_info.present ? `Boot detecte (${d.boot_info.nonzero_bytes} o)` : 'Boot vide'}</div>
        </div>
      </div>
    `;
  }

  function renderMainTabs(d) {
    const { errors, warnings } = getDiagCounts();
    const diagBadge = errors > 0
      ? `<span class="tab-count err">${errors}</span>`
      : (warnings > 0 ? `<span class="tab-count warn">${warnings}</span>` : '');

    return `
      <div class="main-tabs">
        <button class="main-tab ${state.activeTab === 'catalog' ? 'active' : ''}" data-tab="catalog">
          Catalogue &amp; Apercu <span class="tab-count">${d.active_count}</span>
        </button>
        <button class="main-tab ${state.activeTab === 'map' ? 'active' : ''}" data-tab="map">
          Carte VTOC / Bitmap
        </button>
        <button class="main-tab ${state.activeTab === 'diag' ? 'active' : ''}" data-tab="diag">
          Diagnostic &amp; Memoire ${diagBadge}
        </button>
        <button class="main-tab ${state.activeTab === 'info' ? 'active' : ''}" data-tab="info">
          Infos Techniques
        </button>
      </div>
    `;
  }

  function renderCatalogTab(d) {
    const entries = getFilteredEntries();
    const types = getAvailableTypes();
    const hgrSet = new Set(d.hgr_candidates || []);
    const sortArrow = (col) => state.sortBy === col ? (state.sortDir === 1 ? ' &#9650;' : ' &#9660;') : '';

    const rowsHtml = entries.map((e) => {
      const sel = e.index === state.selectedIndex ? 'selected' : '';
      const del = e.deleted ? 'deleted' : '';
      const lockMark = e.locked_bool ? '*' : '';
      const hgrMark = hgrSet.has(e.index) ? '<span class="flag-hgr">HGR?</span>' : '';
      const warnMark = e.over_dos_limit ? ' <span class="flag-warn" title="Depasse la limite DOS 3.3 $9600">!</span>' : '';
      const addrStr = e.load_addr ? `${e.load_addr}` : '-';
      const lenStr = e.byte_len != null ? `${fmtInt(e.byte_len)}` : '-';
      return `
        <tr class="${sel} ${del}" data-index="${e.index}">
          <td>${lockMark}</td>
          <td><span class="type-pill ${typePillClass(e.type)}">${esc(e.type)}</span></td>
          <td>${esc(e.name)}${hgrMark}${warnMark}</td>
          <td class="num">${e.sectors}</td>
          <td>${esc(e.ts)}</td>
          <td>${esc(addrStr)}</td>
          <td class="num">${lenStr}</td>
        </tr>
      `;
    }).join('');

    const layout = effectiveLayout();
    const pct = layout === 'vertical' ? state.splitPctV : state.splitPctH;
    const maxCls = state.maximized === 'left' ? 'max-left' : (state.maximized === 'right' ? 'max-right' : '');

    return `
      <div id="split-pane" class="split-pane layout-${layout} ${maxCls}" style="--split-pct:${pct.toFixed(1)}%">
        <div class="pane-left">
          <div class="toolbar">
            <input id="search-input" class="search-input" type="text" placeholder="Filtrer par nom ou type..." value="${esc(state.search)}" />
            <select id="type-filter">
              <option value="">Tous types</option>
              ${types.map((t) => `<option value="${esc(t)}" ${state.typeFilter === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}
            </select>
            <label class="checkbox-label" title="Inclure les entrees supprimees encore presentes dans le catalogue">
              <input id="chk-deleted" type="checkbox" ${state.showDeleted ? 'checked' : ''} />
              Supprimes
            </label>
            <button id="btn-toggle-layout" class="icon-btn" title="Basculer cote a cote / empile">${layout === 'vertical' ? '&#8644;' : '&#8645;'}</button>
            <button id="btn-max-left" class="icon-btn ${state.maximized === 'left' ? 'active-toggle' : ''}" title="${state.maximized === 'left' ? 'Restaurer les deux volets' : 'Agrandir le catalogue'}">${state.maximized === 'left' ? '&#10530;' : '&#10529;'}</button>
          </div>
          <div class="table-wrap">
            <table class="catalog">
              <thead>
                <tr>
                  <th style="width:20px" title="Verrouille">*</th>
                  <th data-sort="type">Type${sortArrow('type')}</th>
                  <th data-sort="name">Nom${sortArrow('name')}</th>
                  <th data-sort="sectors" style="text-align:right">${d.filesystem === 'ProDOS' ? 'Blocs' : 'Sect.'}${sortArrow('sectors')}</th>
                  <th data-sort="disk">${d.filesystem === 'ProDOS' ? 'Cle' : 'T/S'}${sortArrow('disk')}</th>
                  <th data-sort="addr">Adr.${sortArrow('addr')}</th>
                  <th style="text-align:right">Octets</th>
                </tr>
              </thead>
              <tbody>
                ${rowsHtml || `<tr><td colspan="7" style="text-align:center;color:var(--fg-muted);padding:20px;">Aucun fichier ne correspond au filtre.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
        <div id="split-resizer" class="split-resizer" title="Glisser pour redimensionner (double-clic pour reinitialiser)"></div>
        <div class="pane-right">
          ${renderPreviewPane()}
        </div>
      </div>
    `;
  }

  function renderPreviewPane() {
    if (state.selectedIndex === null) {
      return `
        <div class="empty-state">
          <div style="font-size:15px;font-weight:600;">Selectionnez un fichier dans le catalogue</div>
          <div>Apercu instantane : Applesoft BASIC, Integer BASIC, Source S-C Assembler, Texte Apple II, Desassemblage 6502, Hex Dump, Chaines ASCII et Images HGR (280&times;192).</div>
        </div>
      `;
    }
    if (state.previewLoading || !state.preview) {
      return `
        <div class="empty-state">
          <div class="spinner"></div>
          <div>Extraction et decodage du fichier...</div>
        </div>
      `;
    }

    const p = state.preview;
    const metaParts = [
      `Type: ${p.type}`,
      `${p.units} ${p.unit_label.toLowerCase()}`,
      `${fmtInt(p.byte_len)} octets`,
      p.ts
    ];
    if (p.load_addr) {
      metaParts.push(p.end_addr && p.end_addr !== p.load_addr ? `${p.load_addr}..${p.end_addr}` : p.load_addr);
    }
    if (p.locked) metaParts.push('Verrouille (*)');
    if (p.deleted) metaParts.push('SUPPRIME');

    const warnings = [...(p.warnings || [])];
    if (p.over_dos_limit) {
      warnings.push('Ce binaire depasse $9600 (zone tampon DOS 3.3). Verifiez HIMEM/buffers.');
    }

    const hasHgr = Boolean(p.hgr_b64);
    const tabs = [
      { id: 'primary', label: p.primary_label },
      ...(p.primary_mode !== 'disasm' ? [{ id: 'disasm', label: 'Desassemblage 6502' }] : []),
      { id: 'hex', label: 'Hex Dump' },
      { id: 'strings', label: 'Chaines ASCII' },
      ...(hasHgr ? [{ id: 'hgr', label: p.is_hgr_likely ? 'Image HGR ★' : 'Image HGR' }] : [])
    ];

    if (!tabs.some((t) => t.id === state.previewTab)) {
      state.previewTab = 'primary';
    }

    let bodyHtml = '';
    if (state.previewTab === 'hgr') {
      bodyHtml = `
        <div class="hgr-container">
          <div class="hgr-toolbar">
            <label>Mode :
              <select id="hgr-mode">
                <option value="color" ${state.hgrMode === 'color' ? 'selected' : ''}>Couleur NTSC (approx.)</option>
                <option value="mono" ${state.hgrMode === 'mono' ? 'selected' : ''}>Monochrome vert phosphore</option>
              </select>
            </label>
            <label>Zoom :
              <select id="hgr-scale">
                <option value="1" ${state.hgrScale === 1 ? 'selected' : ''}>1&times; (280&times;192)</option>
                <option value="2" ${state.hgrScale === 2 ? 'selected' : ''}>2&times; (560&times;384)</option>
                <option value="3" ${state.hgrScale === 3 ? 'selected' : ''}>3&times; (840&times;576)</option>
              </select>
            </label>
            <span style="font-size:11px;color:var(--fg-muted)">Donnees affichees depuis l'offset 0 (max 8 192 o)</span>
          </div>
          <canvas id="hgr-canvas" width="280" height="192"></canvas>
        </div>
      `;
    } else {
      const content =
        state.previewTab === 'disasm' ? p.disasm_text :
        state.previewTab === 'hex' ? p.hex_text :
        state.previewTab === 'strings' ? p.strings_text :
        p.primary_text;
      bodyHtml = `<pre class="code-view">${esc(content)}</pre>`;
    }

    const sectorFooter = p.sector_sample && p.sector_sample.length
      ? `
        <div class="sector-footer">
          <button id="btn-toggle-sectors" class="sector-toggle">
            <span>${p.sector_count_listed} secteurs utilises</span>
            <span>${state.sectorsExpanded ? '&#9662; Masquer' : '&#9656; Afficher'}</span>
          </button>
          ${state.sectorsExpanded ? `
            <div class="sector-chips">
              ${p.sector_sample.map((s) => `<span class="chip">${esc(s)}</span>`).join('')}
              ${p.sector_count_listed > p.sector_sample.length ? `<span class="chip">+${p.sector_count_listed - p.sector_sample.length} autres...</span>` : ''}
            </div>
          ` : ''}
        </div>
      `
      : '';

    const layout = effectiveLayout();
    const isMax = state.maximized === 'right';

    return `
      <div class="preview-header" id="preview-header" title="Double-cliquer pour agrandir / restaurer l'apercu">
        <div style="min-width:0">
          <div class="preview-title">${esc(p.name)}</div>
          <div class="preview-meta">${esc(metaParts.join(' • '))}</div>
        </div>
        <div class="preview-actions">
          <button id="btn-toggle-layout-pv" class="icon-btn" title="Basculer cote a cote / empile">${layout === 'vertical' ? '&#8644;' : '&#8645;'}</button>
          <button id="btn-max-right" class="icon-btn ${isMax ? 'active-toggle' : ''}" title="${isMax ? 'Restaurer les deux volets' : 'Agrandir l\'apercu plein ecran'}">${isMax ? '&#10530; Reduire' : '&#10529; Agrandir'}</button>
          <button id="btn-copy-preview" ${state.previewTab === 'hgr' ? 'disabled' : ''}>Copier</button>
          <button id="btn-export-txt">Export texte</button>
          <button id="btn-export-bin" class="primary">Export binaire</button>
        </div>
      </div>
      <div class="preview-tabs">
        ${tabs.map((t) => `<button class="pv-tab ${state.previewTab === t.id ? 'active' : ''}" data-pvtab="${t.id}">${esc(t.label)}</button>`).join('')}
      </div>
      ${warnings.length ? `<div class="warning-banner">${warnings.map((w) => `&#9888; ${esc(w)}`).join('<br/>')}</div>` : ''}
      <div class="preview-body">${bodyHtml}</div>
      ${sectorFooter}
    `;
  }

  function renderMapTab(d) {
    const selEntry = state.selectedIndex != null ? d.entries.find((e) => e.index === state.selectedIndex) : null;
    return `
      <div class="scroll-panel">
        <div class="section-card map-layout">
          <h3>Carte d'occupation ${d.filesystem === 'ProDOS' ? 'Bitmap ProDOS' : 'VTOC DOS 3.3'}</h3>
          <div class="map-legend">
            <span class="legend-item"><span class="swatch" style="background:#22c55e"></span>Libre</span>
            <span class="legend-item"><span class="swatch" style="background:#3b82f6"></span>Occupe (donnees)</span>
            <span class="legend-item"><span class="swatch" style="background:#64748b"></span>Boot / Systeme</span>
            <span class="legend-item"><span class="swatch" style="background:#f59e0b"></span>VTOC / Catalogue / Racine</span>
            <span class="legend-item"><span class="swatch" style="background:#ec4899"></span>Fichier selectionne (donnees)</span>
            <span class="legend-item"><span class="swatch" style="background:#facc15"></span>Fichier selectionne (liste T/S / index)</span>
          </div>
          <div class="map-status">
            <span id="map-hover-text">${esc(state.hoverMapText)}</span>
            ${selEntry ? `<span>Selection : <strong>${esc(selEntry.name)}</strong> <button id="btn-clear-sel" style="margin-left:6px;padding:1px 6px;font-size:11px">Effacer</button></span>` : ''}
          </div>
          <div class="map-canvas-wrap">
            <canvas id="vtoc-canvas"></canvas>
          </div>
        </div>
      </div>
    `;
  }

  function renderDiagTab(d) {
    const c = d.check || {};
    const groups = [
      { key: 'duplicate_catalog_names', label: 'Doublons dans le catalogue', cls: 'err' },
      { key: 'overlapping_sectors', label: 'Secteurs chevauchants (corrompus)', cls: 'err' },
      { key: 'missing_vtoc_marks', label: 'Secteurs utilises mais marques libres en VTOC', cls: 'err' },
      { key: 'orphaned_vtoc_sectors', label: 'Secteurs orphelins marques occupes en VTOC', cls: 'warn' },
      { key: 'ts_errors', label: 'Erreurs de chainage T/S list', cls: 'err' },
      { key: 'over_dos_9600_warnings', label: 'Binaires depassant la limite DOS 3.3 ($9600)', cls: 'warn' }
    ];

    const anyIssue = groups.some((g) => (c[g.key] || []).length > 0);
    const diagHtml = !anyIssue
      ? `<div class="diag-group ok"><strong>Aucune anomalie detectee.</strong> La coherence entre le catalogue et la VTOC/Bitmap est parfaite, et aucun binaire ne depasse $9600.</div>`
      : groups.map((g) => {
          const items = c[g.key] || [];
          if (!items.length) return '';
          return `
            <div class="diag-group ${g.cls}">
              <strong>${esc(g.label)} (${items.length})</strong>
              <ul class="diag-list">
                ${items.map((it) => `<li>${esc(it)}</li>`).join('')}
              </ul>
            </div>
          `;
        }).join('');

    // Carte memoire 64 Ko
    const dosLinePct = (0x9600 / 0x10000) * 100;
    const hgr1L = (0x2000 / 0x10000) * 100, hgr1W = (0x2000 / 0x10000) * 100;
    const hgr2L = (0x4000 / 0x10000) * 100, hgr2W = (0x2000 / 0x10000) * 100;
    const ioL = (0xC000 / 0x10000) * 100, ioW = (0x4000 / 0x10000) * 100;

    const segsHtml = (d.memory_segments || []).map((s) => {
      const left = Math.max(0, Math.min(100, (s.start / 0x10000) * 100));
      const width = Math.max(0.8, Math.min(100 - left, ((s.size || 1) / 0x10000) * 100));
      const color = s.over_dos_limit ? '#f59e0b' : (['A', 'BAS'].includes(s.type) ? '#22c55e' : '#3b82f6');
      return `
        <div class="mem-seg-row" data-mem-index="${s.index}" title="Cliquer pour inspecter ${esc(s.name)}">
          <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(s.name)}</div>
          <div class="mem-bar-track">
            <div class="mem-bar-fill" style="left:${left.toFixed(2)}%;width:${width.toFixed(2)}%;background:${color}"></div>
            <div class="mem-bar-dosline" style="left:${dosLinePct.toFixed(2)}%"></div>
          </div>
          <div style="text-align:right;color:${s.over_dos_limit ? '#fbbf24' : 'var(--fg-muted)'}">
            $${s.start.toString(16).toUpperCase().padStart(4, '0')}–$${s.end.toString(16).toUpperCase().padStart(4, '0')}
          </div>
        </div>
      `;
    }).join('');

    return `
      <div class="scroll-panel">
        <div class="section-card">
          <h3>Verification de coherence &amp; integrite</h3>
          ${diagHtml}
        </div>
        <div class="section-card">
          <h3>Carte memoire Apple II (64 Ko) — Zones de chargement</h3>
          <div class="map-legend" style="margin-bottom:8px">
            <span class="legend-item"><span class="swatch" style="background:rgba(236,72,153,0.45)"></span>HGR1 ($2000–$3FFF)</span>
            <span class="legend-item"><span class="swatch" style="background:rgba(168,85,247,0.45)"></span>HGR2 ($4000–$5FFF)</span>
            <span class="legend-item"><span class="swatch" style="background:#ef4444"></span>Limite DOS 3.3 ($9600)</span>
            <span class="legend-item"><span class="swatch" style="background:rgba(148,163,184,0.45)"></span>I/O &amp; ROM ($C000–$FFFF)</span>
          </div>
          <div class="mem-map">
            <div class="mem-zone" style="left:${hgr1L}%;width:${hgr1W}%;background:#ec4899" title="HGR Page 1 ($2000-$3FFF)"></div>
            <div class="mem-zone" style="left:${hgr2L}%;width:${hgr2W}%;background:#a855f7" title="HGR Page 2 ($4000-$5FFF)"></div>
            <div class="mem-zone" style="left:${ioL}%;width:${ioW}%;background:#94a3b8" title="I/O & ROM ($C000-$FFFF)"></div>
            <div class="mem-marker" style="left:${dosLinePct}%" title="Limite tampon DOS 3.3 ($9600)"></div>
          </div>
          <div style="display:flex;justify-content:space-between;font-family:var(--mono);font-size:10.5px;color:var(--fg-muted);margin-bottom:10px">
            <span>$0000</span><span>$2000</span><span>$4000</span><span>$8000</span><span style="color:#f87171">$9600</span><span>$C000</span><span>$FFFF</span>
          </div>
          ${segsHtml || `<div style="color:var(--fg-muted);font-size:12px;">Aucun programme avec adresse de chargement detectee.</div>`}
        </div>
      </div>
    `;
  }

  function renderInfoTab(d) {
    const maxUnits = Math.max(1, ...(d.type_counts || []).map((x) => x.units));
    const typesHtml = (d.type_counts || []).map((tc) => {
      const w = (tc.units / maxUnits) * 100;
      return `
        <div class="type-bar-row">
          <div><span class="type-pill ${typePillClass(tc.type)}">${esc(tc.type)}</span></div>
          <div class="type-bar-track"><div class="type-bar-fill" style="width:${w.toFixed(1)}%"></div></div>
          <div style="text-align:right;color:var(--fg-muted)">${tc.count} fich. &bull; ${tc.units} u.</div>
        </div>
      `;
    }).join('');

    const v = d.vtoc_meta;
    const vtocHtml = v ? `
      <div class="kv-grid">
        <div class="kv-row"><span class="kv-k">Numero de volume</span><span class="kv-v">${v.volume}</span></div>
        <div class="kv-row"><span class="kv-k">Version DOS</span><span class="kv-v">3.${v.dos_release}</span></div>
        <div class="kv-row"><span class="kv-k">1er secteur catalogue</span><span class="kv-v">${esc(v.first_catalog)}</span></div>
        <div class="kv-row"><span class="kv-k">Paires T/S max par secteur</span><span class="kv-v">${v.max_ts_pairs}</span></div>
        <div class="kv-row"><span class="kv-k">Derniere piste allouee</span><span class="kv-v">T${String(v.last_track_alloc).padStart(2, '0')}</span></div>
        <div class="kv-row"><span class="kv-k">Direction allocation</span><span class="kv-v">${esc(v.alloc_direction)}</span></div>
        <div class="kv-row"><span class="kv-k">Pistes &times; Secteurs</span><span class="kv-v">${v.tracks} &times; ${v.sectors_per_track}</span></div>
        <div class="kv-row"><span class="kv-k">Octets par secteur</span><span class="kv-v">${v.bytes_per_sector}</span></div>
      </div>
    ` : `
      <div class="kv-grid">
        <div class="kv-row"><span class="kv-k">Nom du volume</span><span class="kv-v">/${esc(d.volume)}</span></div>
        <div class="kv-row"><span class="kv-k">Ordre des secteurs</span><span class="kv-v">${d.dos_order ? 'DOS 3.3 (.dsk/.do)' : 'ProDOS (.po)'}</span></div>
        <div class="kv-row"><span class="kv-k">Blocs totaux</span><span class="kv-v">${d.total_units}</span></div>
        <div class="kv-row"><span class="kv-k">Taille de bloc</span><span class="kv-v">512 octets</span></div>
      </div>
    `;

    const b = d.boot_info;
    return `
      <div class="scroll-panel">
        <div class="section-card">
          <h3>Metadonnees ${d.filesystem === 'ProDOS' ? 'Volume ProDOS' : 'VTOC DOS 3.3'}</h3>
          ${vtocHtml}
        </div>
        <div class="section-card">
          <h3>Secteur de Boot — ${esc(b.label)}</h3>
          <div class="kv-grid" style="margin-bottom:8px">
            <div class="kv-row"><span class="kv-k">Etat</span><span class="kv-v">${b.present ? 'Present (non vide)' : 'Vide (zeros)'}</span></div>
            <div class="kv-row"><span class="kv-k">Premier octet</span><span class="kv-v">${esc(b.first_byte || '-')}</span></div>
            <div class="kv-row"><span class="kv-k">Octets non nuls</span><span class="kv-v">${b.nonzero_bytes ?? 0} / ${b.size ?? 0}</span></div>
          </div>
          ${b.hex_head ? `<div class="hex-box">${esc(b.hex_head)}</div>` : ''}
          ${b.strings && b.strings.length ? `<div style="margin-top:8px;font-size:11.5px;color:var(--fg-muted)">Chaines detectees : <span style="font-family:var(--mono);color:var(--fg)">${b.strings.map((s) => esc(s)).join(' &bull; ')}</span></div>` : ''}
        </div>
        <div class="section-card">
          <h3>Repartition par type de fichier</h3>
          ${typesHtml || '<div style="color:var(--fg-muted)">Aucun fichier actif.</div>'}
        </div>
      </div>
    `;
  }

  function drawHgrCanvas() {
    const canvas = document.getElementById('hgr-canvas');
    if (!canvas || !state.preview || !state.preview.hgr_b64) return;

    const rawStr = atob(state.preview.hgr_b64);
    const buf = new Uint8Array(8192);
    for (let i = 0; i < Math.min(8192, rawStr.length); i++) {
      buf[i] = rawStr.charCodeAt(i);
    }

    const scale = state.hgrScale || 2;
    const mono = state.hgrMode === 'mono';
    canvas.width = 280;
    canvas.height = 192;
    canvas.style.width = `${280 * scale}px`;
    canvas.style.height = `${192 * scale}px`;

    const ctx = canvas.getContext('2d');
    const img = ctx.createImageData(280, 192);
    const out = img.data;
    const bits = new Uint8Array(280);
    const hiBits = new Uint8Array(280);

    for (let y = 0; y < 192; y++) {
      const base = ((y & 7) << 10) | (((y >> 3) & 7) << 7) | ((y >> 6) * 40);
      for (let col = 0; col < 40; col++) {
        const b = buf[base + col];
        const hi = (b >> 7) & 1;
        const x0 = col * 7;
        for (let bit = 0; bit < 7; bit++) {
          bits[x0 + bit] = (b >> bit) & 1;
          hiBits[x0 + bit] = hi;
        }
      }
      const rowOff = y * 280 * 4;
      for (let x = 0; x < 280; x++) {
        const p = rowOff + x * 4;
        if (!bits[x]) {
          out[p] = 0; out[p + 1] = 0; out[p + 2] = 0; out[p + 3] = 255;
          continue;
        }
        if (mono) {
          out[p] = 34; out[p + 1] = 255; out[p + 2] = 85; out[p + 3] = 255;
          continue;
        }
        const prev = x > 0 ? bits[x - 1] : 0;
        const next = x < 279 ? bits[x + 1] : 0;
        if (prev || next) {
          out[p] = 255; out[p + 1] = 255; out[p + 2] = 255;
        } else if (hiBits[x]) {
          if ((x & 1) === 0) { out[p] = 255; out[p + 1] = 112; out[p + 2] = 32; }
          else { out[p] = 48; out[p + 1] = 144; out[p + 2] = 255; }
        } else {
          if ((x & 1) === 0) { out[p] = 192; out[p + 1] = 48; out[p + 2] = 255; }
          else { out[p] = 32; out[p + 1] = 224; out[p + 2] = 64; }
        }
        out[p + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
  }

  function drawVtocCanvas() {
    const canvas = document.getElementById('vtoc-canvas');
    const d = state.disk;
    if (!canvas || !d) return;

    const isProdos = d.filesystem === 'ProDOS';
    const rows = Math.max(1, d.track_maps.length);
    const cols = Math.max(1, d.sectors_per_track);
    const cellW = rows > 60 ? 12 : 20;
    const cellH = cols > 20 ? 12 : 18;
    const padL = 42;
    const padT = 24;
    const w = padL + rows * cellW + 12;
    const h = padT + cols * cellH + 12;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    canvas.style.width = `${w}px`;
    canvas.style.height = `${h}px`;

    const ctx = canvas.getContext('2d');
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);

    // Highlight du fichier selectionne
    const hlMap = new Map();
    if (state.selectedIndex != null && d.file_sectors) {
      const list = d.file_sectors[String(state.selectedIndex)] || [];
      for (const item of list) {
        if (isProdos) {
          hlMap.set(String(item[0]), item[1]);
        } else {
          hlMap.set(`${item[0]},${item[1]}`, item[2]);
        }
      }
    }

    ctx.font = '10px Consolas, monospace';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#9aa0a6';

    for (let s = 0; s < cols; s++) {
      if (cols <= 16 || s % 2 === 0) {
        ctx.textAlign = 'right';
        ctx.fillText(isProdos ? `+${String(s).padStart(2, '0')}` : `S${String(s).padStart(2, '0')}`, padL - 6, padT + s * cellH + cellH / 2);
      }
    }

    const step = rows > 50 ? 5 : 2;
    ctx.textAlign = 'center';
    for (let t = 0; t < rows; t++) {
      if (t % step === 0) {
        ctx.fillText(isProdos ? `${t * cols}` : `${String(t).padStart(2, '0')}`, padL + t * cellW + cellW / 2, padT - 10);
      }
      const mapRow = d.track_maps[t] || '';
      for (let s = 0; s < cols; s++) {
        if (s >= mapRow.length) continue;
        const ch = mapRow[s];
        const blkId = t * cols + s;
        const key = isProdos ? String(blkId) : `${t},${s}`;
        const hlRole = hlMap.get(key);

        let color;
        if (hlRole === 'ts' || hlRole === 'idx') {
          color = '#facc15';
        } else if (hlRole === 'data') {
          color = '#ec4899';
        } else if (ch === '.') {
          color = '#22c55e';
        } else if (!isProdos && t < 3) {
          color = '#64748b';
        } else if (!isProdos && t === 17) {
          color = '#f59e0b';
        } else if (isProdos && blkId < 2) {
          color = '#64748b';
        } else if (isProdos && blkId < 6) {
          color = '#f59e0b';
        } else {
          color = '#3b82f6';
        }

        const x = padL + t * cellW + 1;
        const y = padT + s * cellH + 1;
        ctx.fillStyle = color;
        ctx.fillRect(x, y, cellW - 2, cellH - 2);
      }
    }

    const hitTest = (ev) => {
      const rect = canvas.getBoundingClientRect();
      const mx = ev.clientX - rect.left;
      const my = ev.clientY - rect.top;
      const t = Math.floor((mx - padL) / cellW);
      const s = Math.floor((my - padT) / cellH);
      if (t < 0 || t >= rows || s < 0 || s >= cols) return null;
      const mapRow = d.track_maps[t] || '';
      if (s >= mapRow.length) return null;
      const blkId = t * cols + s;
      const key = isProdos ? String(blkId) : `${t},${s}`;
      const owner = d.sector_owners ? d.sector_owners[key] : null;
      const ch = mapRow[s];
      let label = ch === '.' ? 'Libre' : 'Occupe';
      if (ch !== '.') {
        if (!isProdos && t < 3) label = 'DOS 3.3 (Boot / Systeme)';
        else if (!isProdos && t === 17) label = 'VTOC / Catalogue';
        else if (isProdos && blkId < 2) label = 'Boot ProDOS';
        else if (isProdos && blkId < 6) label = 'Repertoire Racine';
      }
      const loc = isProdos ? `Bloc #${blkId}` : `T${String(t).padStart(2, '0')}/S${String(s).padStart(2, '0')}`;
      const roleTxt = owner ? ` (${owner.role === 'ts' || owner.role === 'idx' ? 'liste T/S / index' : 'donnees'})` : '';
      return {
        owner,
        text: owner ? `${loc} — ${owner.name}${roleTxt}` : `${loc} — ${label}`
      };
    };

    canvas.onmousemove = (ev) => {
      const hit = hitTest(ev);
      const txtEl = document.getElementById('map-hover-text');
      if (!txtEl) return;
      if (hit) {
        state.hoverMapText = hit.text;
        txtEl.textContent = hit.text;
        canvas.style.cursor = hit.owner ? 'pointer' : 'crosshair';
      }
    };

    canvas.onclick = (ev) => {
      const hit = hitTest(ev);
      if (hit && hit.owner) {
        selectFile(hit.owner.index, true);
      }
    };
  }

  function render() {
    if (state.error && !state.disk) {
      app.innerHTML = `
        <div class="rainbow-bar"></div>
        <div class="error-box">
          <div style="font-size:14px;font-weight:700;margin-bottom:8px;">Impossible de lire cette disquette Apple II</div>
          <div>${esc(state.error)}</div>
          <div style="margin-top:12px;"><button id="btn-refresh">Reessayer</button></div>
        </div>
      `;
      const btn = document.getElementById('btn-refresh');
      if (btn) btn.onclick = () => vscode.postMessage({ type: 'refresh' });
      return;
    }

    if (!state.disk) {
      app.innerHTML = `
        <div id="loading-overlay" class="loading-overlay">
          <div class="spinner"></div>
          <div>Analyse de la disquette Apple II...</div>
        </div>
      `;
      return;
    }

    const activeEl = document.activeElement;
    const keepSearchFocus = activeEl && activeEl.id === 'search-input';
    const selStart = keepSearchFocus ? activeEl.selectionStart : null;
    const selEnd = keepSearchFocus ? activeEl.selectionEnd : null;

    const d = state.disk;
    let tabHtml = '';
    if (state.activeTab === 'catalog') tabHtml = renderCatalogTab(d);
    else if (state.activeTab === 'map') tabHtml = renderMapTab(d);
    else if (state.activeTab === 'diag') tabHtml = renderDiagTab(d);
    else tabHtml = renderInfoTab(d);

    app.innerHTML = `
      ${renderHeader(d)}
      ${renderStats(d)}
      ${renderMainTabs(d)}
      <div class="workspace">${tabHtml}</div>
      ${state.error ? `<div class="warning-banner" style="background:rgba(239,68,68,0.16);color:#fca5a5;">Erreur : ${esc(state.error)}</div>` : ''}
      <div class="loading-overlay ${state.loading ? '' : 'hidden'}">
        <div class="spinner"></div>
        <div>Analyse de la disquette...</div>
      </div>
    `;

    bindEvents();

    if (keepSearchFocus) {
      const inp = document.getElementById('search-input');
      if (inp) {
        inp.focus();
        if (selStart != null && selEnd != null) {
          inp.setSelectionRange(selStart, selEnd);
        }
      }
    }

    if (state.activeTab === 'catalog' && state.previewTab === 'hgr') {
      drawHgrCanvas();
    }
    if (state.activeTab === 'map') {
      drawVtocCanvas();
    }
  }

  function bindEvents() {
    const bind = (id, ev, fn) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener(ev, fn);
    };

    bind('btn-toggle-stats', 'click', () => {
      state.statsCollapsed = !state.statsCollapsed;
      persistUi();
      render();
    });
    bind('btn-toggle-sectors', 'click', () => {
      state.sectorsExpanded = !state.sectorsExpanded;
      persistUi();
      render();
    });
    const toggleLayout = () => {
      const cur = effectiveLayout();
      state.layoutMode = cur === 'vertical' ? 'horizontal' : 'vertical';
      state.maximized = null;
      persistUi();
      render();
    };
    bind('btn-toggle-layout', 'click', toggleLayout);
    bind('btn-toggle-layout-pv', 'click', toggleLayout);
    bind('btn-max-left', 'click', () => {
      state.maximized = state.maximized === 'left' ? null : 'left';
      render();
    });
    bind('btn-max-right', 'click', () => {
      state.maximized = state.maximized === 'right' ? null : 'right';
      render();
    });
    const pvHeader = document.getElementById('preview-header');
    if (pvHeader) {
      pvHeader.addEventListener('dblclick', (ev) => {
        if (ev.target && ev.target.closest('button')) return;
        state.maximized = state.maximized === 'right' ? null : 'right';
        render();
      });
    }

    const resizer = document.getElementById('split-resizer');
    const splitPane = document.getElementById('split-pane');
    if (resizer && splitPane) {
      resizer.addEventListener('dblclick', () => {
        const layout = effectiveLayout();
        if (layout === 'vertical') state.splitPctV = 34;
        else state.splitPctH = 44;
        persistUi();
        splitPane.style.setProperty('--split-pct', `${layout === 'vertical' ? 34 : 44}%`);
      });

      resizer.addEventListener('pointerdown', (ev) => {
        ev.preventDefault();
        const layout = effectiveLayout();
        const rect = splitPane.getBoundingClientRect();
        resizer.classList.add('dragging');
        document.body.classList.add(layout === 'vertical' ? 'resizing-v' : 'resizing-h');

        const onMove = (me) => {
          let pct;
          if (layout === 'vertical') {
            pct = ((me.clientY - rect.top) / Math.max(1, rect.height)) * 100;
            pct = Math.max(12, Math.min(82, pct));
            state.splitPctV = pct;
          } else {
            pct = ((me.clientX - rect.left) / Math.max(1, rect.width)) * 100;
            pct = Math.max(18, Math.min(78, pct));
            state.splitPctH = pct;
          }
          splitPane.style.setProperty('--split-pct', `${pct.toFixed(1)}%`);
        };

        const onUp = () => {
          resizer.classList.remove('dragging');
          document.body.classList.remove('resizing-v', 'resizing-h');
          window.removeEventListener('pointermove', onMove);
          window.removeEventListener('pointerup', onUp);
          persistUi();
        };

        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
      });
    }

    bind('btn-refresh', 'click', () => {
      state.error = null;
      vscode.postMessage({ type: 'refresh', preserveIndex: state.selectedIndex });
    });
    bind('btn-json', 'click', () => vscode.postMessage({ type: 'exportJson' }));
    bind('btn-reveal', 'click', () => vscode.postMessage({ type: 'revealInExplorer' }));
    bind('btn-gui', 'click', () => vscode.postMessage({ type: 'openGui' }));
    bind('btn-applewin', 'click', () => vscode.postMessage({ type: 'openAppleWin' }));
    bind('btn-clear-sel', 'click', () => {
      state.selectedIndex = null;
      state.preview = null;
      render();
    });

    document.querySelectorAll('.main-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.activeTab = btn.dataset.tab;
        render();
      });
    });

    bind('search-input', 'input', (ev) => {
      state.search = ev.target.value;
      render();
    });

    bind('type-filter', 'change', (ev) => {
      state.typeFilter = ev.target.value;
      render();
    });

    bind('chk-deleted', 'change', (ev) => {
      state.showDeleted = ev.target.checked;
      state.selectedIndex = null;
      state.preview = null;
      vscode.postMessage({ type: 'toggleDeleted', value: state.showDeleted });
    });

    document.querySelectorAll('table.catalog thead th[data-sort]').forEach((th) => {
      th.addEventListener('click', () => {
        const col = th.dataset.sort;
        if (state.sortBy === col) state.sortDir *= -1;
        else { state.sortBy = col; state.sortDir = 1; }
        render();
      });
    });

    document.querySelectorAll('table.catalog tbody tr[data-index]').forEach((tr) => {
      tr.addEventListener('click', () => {
        selectFile(Number(tr.dataset.index), false);
      });
    });

    document.querySelectorAll('.pv-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.previewTab = btn.dataset.pvtab;
        render();
      });
    });

    bind('hgr-mode', 'change', (ev) => {
      state.hgrMode = ev.target.value;
      drawHgrCanvas();
    });

    bind('hgr-scale', 'change', (ev) => {
      state.hgrScale = Number(ev.target.value) || 2;
      drawHgrCanvas();
    });

    bind('btn-copy-preview', 'click', () => {
      if (!state.preview) return;
      const text =
        state.previewTab === 'disasm' ? state.preview.disasm_text :
        state.previewTab === 'hex' ? state.preview.hex_text :
        state.previewTab === 'strings' ? state.preview.strings_text :
        state.preview.primary_text;
      vscode.postMessage({ type: 'copyText', text });
    });

    bind('btn-export-bin', 'click', () => {
      if (!state.preview) return;
      vscode.postMessage({ type: 'exportFile', index: state.preview.index, name: state.preview.name, asText: false });
    });

    bind('btn-export-txt', 'click', () => {
      if (!state.preview) return;
      vscode.postMessage({ type: 'exportFile', index: state.preview.index, name: state.preview.name, asText: true });
    });

    document.querySelectorAll('[data-mem-index]').forEach((el) => {
      el.addEventListener('click', () => {
        selectFile(Number(el.dataset.memIndex), true);
      });
    });
  }

  window.addEventListener('message', (event) => {
    const msg = event.data;
    if (!msg) return;
    if (msg.type === 'loading') {
      state.loading = Boolean(msg.value);
      render();
    } else if (msg.type === 'error') {
      state.loading = false;
      state.previewLoading = false;
      state.error = msg.message || 'Erreur inconnue';
      render();
    } else if (msg.type === 'diskData') {
      state.error = null;
      state.loading = false;
      state.disk = msg.data;
      const preserve = msg.preserveIndex;
      if (preserve != null && state.disk.entries.some((e) => e.index === preserve)) {
        state.selectedIndex = preserve;
        state.previewLoading = true;
        vscode.postMessage({ type: 'preview', index: preserve });
      } else if (state.selectedIndex == null && state.disk.entries.length > 0) {
        const firstActive = state.disk.entries.find((e) => !e.deleted) || state.disk.entries[0];
        state.selectedIndex = firstActive.index;
        state.previewLoading = true;
        vscode.postMessage({ type: 'preview', index: firstActive.index });
      } else if (state.selectedIndex != null && !state.disk.entries.some((e) => e.index === state.selectedIndex)) {
        state.selectedIndex = null;
        state.preview = null;
      }
      render();
    } else if (msg.type === 'previewData') {
      if (msg.preview && msg.preview.index === state.selectedIndex) {
        state.preview = msg.preview;
        state.previewLoading = false;
        if (msg.preview.is_hgr_likely) {
          state.previewTab = 'hgr';
        }
        render();
      }
    }
  });

  let lastAutoLayout = effectiveLayout();
  window.addEventListener('resize', () => {
    if (state.layoutMode !== 'auto' || state.activeTab !== 'catalog') return;
    const next = effectiveLayout();
    if (next !== lastAutoLayout) {
      lastAutoLayout = next;
      render();
    }
  });

  render();
  vscode.postMessage({ type: 'ready' });
})();
