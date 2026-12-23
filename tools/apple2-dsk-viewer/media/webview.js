(function () {
  'use strict';

  const vscode = acquireVsCodeApi();

  const savedUi = vscode.getState() || {};
  const state = {
    disk: null,
    error: null,
    loading: true,
    activeTab: 'catalog',       // catalog | map | explorer | diag | info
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
    hoverMapText: 'Survolez une case ; cliquez un fichier ou un secteur libre/systeme pour l\'inspecter.',
    mapSelectedUnit: null,      // { track, sector, block, loc, owner }
    layoutMode: savedUi.layoutMode || 'auto',       // auto | horizontal | vertical
    splitPctH: typeof savedUi.splitPctH === 'number' ? savedUi.splitPctH : 44,
    splitPctV: typeof savedUi.splitPctV === 'number' ? savedUi.splitPctV : 34,
    maximized: null,                                // null | left | right
    statsCollapsed: Boolean(savedUi.statsCollapsed),
    sectorsExpanded: Boolean(savedUi.sectorsExpanded),
    // Sector / Block Explorer state
    unitTrack: 0,
    unitSector: 0,
    unitBlock: 0,
    unitBaseAddr: '0800',
    unitViewTab: 'hex',         // structure | hex | disasm | text | strings
    unitData: null,
    unitLoading: false,
    diskQuery: '',
    diskQueryHex: false,
    diskSearchResult: null,
    diskSearching: false,
    bootTab: 'disasm',          // disasm | hex | strings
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

  function isBlockFs(d) {
    return d && (d.filesystem === 'ProDOS' || d.filesystem === 'Apple Pascal');
  }

  function typePillClass(t) {
    if (['A', 'BAS'].includes(t)) return 'type-A';
    if (['B', 'BIN', 'SYS', 'CODE', 'S16', 'CMD'].includes(t)) return 'type-B';
    if (['T', 'TXT', 'TEXT'].includes(t)) return 'type-T';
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
    const warnings = (c.over_dos_9600_warnings?.length || 0) + (state.disk.phantom_count || 0);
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

  function openUnitInExplorer(track, sector, block, switchToExplorer = true) {
    state.unitTrack = track ?? 0;
    state.unitSector = sector ?? 0;
    if (block != null) state.unitBlock = block;
    state.unitLoading = true;
    if (switchToExplorer) state.activeTab = 'explorer';
    render();
    vscode.postMessage({
      type: 'readUnit',
      track: state.unitTrack,
      sector: state.unitSector,
      block: isBlockFs(state.disk) ? (block ?? (state.unitTrack * state.disk.sectors_per_track + state.unitSector)) : null,
      baseAddr: state.unitBaseAddr,
    });
  }

  function renderHeader(d) {
    const { errors, warnings } = getDiagCounts();
    let statusBadge = `<span class="badge badge-ok">VTOC OK</span>`;
    if (errors > 0) {
      statusBadge = `<span class="badge badge-err">${errors} anomalie${errors > 1 ? 's' : ''}</span>`;
    } else if (warnings > 0) {
      statusBadge = `<span class="badge badge-warn">Alertes (${warnings})</span>`;
    }

    const volLabel = d.filesystem === 'ProDOS' ? `/${d.volume}` : (d.filesystem === 'Apple Pascal' ? `${d.volume}:` : `Vol #${d.volume}`);
    const orderHint = d.filesystem === 'ProDOS' ? (d.dos_order ? ' (ordre DOS)' : ' (ordre ProDOS)') : '';
    const contLabel = d.container_meta?.container || 'RAW';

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
              <span class="badge badge-fs">${esc(contLabel)}</span>
              <span class="badge badge-fs">${esc(d.filesystem)}${esc(orderHint)}</span>
              <span class="badge badge-vol">${esc(volLabel)}</span>
              ${statusBadge}
            </div>
            <div class="disk-subtitle" title="${esc(d.path)}">${esc(d.path)} &bull; CRC32: ${esc(d.crc32 || '')} &bull; SHA-256: ${esc(d.sha256_short)}</div>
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
    const geom = isBlockFs(d)
      ? `${d.total_units} blocs &times; 512 o`
      : `${d.tracks} pistes &times; ${d.sectors_per_track} sect.`;
    const bootStartup = d.dos_system?.startup_program ? ` • Boot: ${d.dos_system.startup_program}` : '';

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
          <div class="stat-sub">${d.locked_count} verr.${d.hgr_candidates.length ? ` &bull; ${d.hgr_candidates.length} HGR?` : ''}${esc(bootStartup)}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Geometrie &amp; Boot</div>
          <div class="stat-value" style="font-size:12.5px">${geom}</div>
          <div class="stat-sub">Fichier : ${fmtBytes(d.host_size)} &bull; ${d.boot_info.present ? `Boot ${d.boot_info.nonzero_bytes} o` : 'Boot vide'}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Caches &amp; Memoire</div>
          <div class="stat-value" style="color:${(d.over_limit_count + (d.phantom_count || 0)) > 0 ? '#fbbf24' : '#4ade80'}">${d.phantom_count || 0} fantomes &bull; ${d.over_limit_count} &gt;$9600</div>
          <div class="stat-sub">${d.dos_system ? esc(d.dos_system.dos_variant) : (d.prodos_meta?.creation ? `Cree: ${d.prodos_meta.creation}` : esc(d.filesystem))}</div>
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
        <button class="main-tab ${state.activeTab === 'explorer' ? 'active' : ''}" data-tab="explorer">
          Explorateur Secteurs / Recherche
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
                  <th data-sort="sectors" style="text-align:right">${isBlockFs(d) ? 'Blocs' : 'Sect.'}${sortArrow('sectors')}</th>
                  <th data-sort="disk">${isBlockFs(d) ? 'Cle/Bl' : 'T/S'}${sortArrow('disk')}</th>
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
          <div>Apercu instantane : Applesoft BASIC, Integer BASIC, Source S-C Assembler, Texte Apple II, Desassemblage 6502, Empreinte ROM/Hardware, Hex Dump, Chaines ASCII et Images HGR (280&times;192).</div>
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
      `${fmtInt(p.byte_len)} o (alloue ${fmtInt(p.alloc_bytes)} o, slack ${fmtInt(p.slack_bytes)} o)`,
      p.ts,
      `CRC32: ${p.crc32}`,
      `Entropie: ${p.entropy}`
    ];
    if (p.load_addr) {
      metaParts.push(p.end_addr && p.end_addr !== p.load_addr ? `${p.load_addr}..${p.end_addr}` : p.load_addr);
    }
    if (p.access) metaParts.push(`Acces: ${p.access}`);
    if (p.storage_label) metaParts.push(p.storage_label);
    if (p.created) metaParts.push(`Cree: ${p.created}`);
    if (p.modified) metaParts.push(`Mod: ${p.modified}`);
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

    const fpStrip = (p.apple2_hits && p.apple2_hits.length)
      ? `<div class="fp-strip">
           <span style="color:var(--fg-muted);font-weight:600">Appels Apple II :</span>
           ${p.apple2_hits.map((h) => `<span class="fp-tag cat-${esc(h.cat)}" title="${esc(h.addr)} (${h.count}x)">${esc(h.label)}${h.count > 1 ? ` &times;${h.count}` : ''}</span>`).join('')}
         </div>`
      : '';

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
            <span>${p.sector_count_listed} secteurs utilises (cliquer un chip pour inspecter)</span>
            <span>${state.sectorsExpanded ? '&#9662; Masquer' : '&#9656; Afficher'}</span>
          </button>
          ${state.sectorsExpanded ? `
            <div class="sector-chips">
              ${p.sector_sample.map((s) => `<span class="chip clickable" data-jump-ts="${esc(s)}">${esc(s)}</span>`).join('')}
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
      ${fpStrip}
      ${warnings.length ? `<div class="warning-banner">${warnings.map((w) => `&#9888; ${esc(w)}`).join('<br/>')}</div>` : ''}
      <div class="preview-body">${bodyHtml}</div>
      ${sectorFooter}
    `;
  }

  function renderMapTab(d) {
    const selEntry = state.selectedIndex != null ? d.entries.find((e) => e.index === state.selectedIndex) : null;
    const mu = state.mapSelectedUnit;
    return `
      <div class="scroll-panel">
        <div class="section-card map-layout">
          <h3>Carte d'occupation ${isBlockFs(d) ? `Bitmap ${d.filesystem}` : `VTOC ${d.filesystem}`}</h3>
          <div class="map-legend">
            <span class="legend-item"><span class="swatch" style="background:#22c55e"></span>Libre (vide)</span>
            <span class="legend-item"><span class="swatch" style="background:#a855f7"></span>Libre non-vide (fantome/cache!)</span>
            <span class="legend-item"><span class="swatch" style="background:#3b82f6"></span>Occupe (donnees)</span>
            <span class="legend-item"><span class="swatch" style="background:#64748b"></span>Boot / Systeme</span>
            <span class="legend-item"><span class="swatch" style="background:#f59e0b"></span>VTOC / Catalogue / Racine</span>
            <span class="legend-item"><span class="swatch" style="background:#ec4899"></span>Fichier selectionne (donnees)</span>
            <span class="legend-item"><span class="swatch" style="background:#facc15"></span>Fichier selectionne (liste T/S / index)</span>
          </div>
          <div class="map-status">
            <span id="map-hover-text">${esc(state.hoverMapText)}</span>
            <span style="display:flex;align-items:center;gap:6px">
              ${mu ? `<button id="btn-map-inspect-unit" class="primary" style="padding:2px 8px;font-size:11px">Inspecter ${esc(mu.loc)}</button>` : ''}
              ${selEntry ? `<span>Selection : <strong>${esc(selEntry.name)}</strong> <button id="btn-clear-sel" style="margin-left:4px;padding:1px 6px;font-size:11px">Effacer</button></span>` : ''}
            </span>
          </div>
          <div class="map-canvas-wrap">
            <canvas id="vtoc-canvas"></canvas>
          </div>
        </div>
      </div>
    `;
  }

  function renderExplorerTab(d) {
    const blkFs = isBlockFs(d);
    const u = state.unitData;
    const phantoms = d.phantom_sectors || [];
    const orphans = d.check?.orphaned_vtoc_sectors || [];
    const sr = state.diskSearchResult;

    const unitTabs = [
      ...(u && u.structure_text ? [{ id: 'structure', label: 'Structure Decodee' }] : []),
      { id: 'hex', label: 'Hex + ASCII' },
      { id: 'disasm', label: `Desassemblage 6502 ($${state.unitBaseAddr})` },
      { id: 'text', label: 'Texte Apple II' },
      { id: 'strings', label: 'Chaines' },
    ];
    if (!unitTabs.some((t) => t.id === state.unitViewTab)) {
      state.unitViewTab = (u && u.structure_text) ? 'structure' : 'hex';
    }

    let unitBody = `<div class="empty-state"><div>Selectionnez une piste/secteur ou un bloc, ou lancez une recherche globale sur la disquette.</div></div>`;
    if (state.unitLoading) {
      unitBody = `<div class="empty-state"><div class="spinner"></div><div>Lecture du secteur/bloc...</div></div>`;
    } else if (u) {
      const content =
        state.unitViewTab === 'structure' ? u.structure_text :
        state.unitViewTab === 'disasm' ? u.disasm_text :
        state.unitViewTab === 'text' ? u.apple_text :
        state.unitViewTab === 'strings' ? u.strings_text :
        u.hex_text;
      unitBody = `
        <div class="preview-header">
          <div>
            <div class="preview-title">${esc(u.loc)} &bull; ${u.nonzero}/${u.size} octets non nuls</div>
            <div class="preview-meta">
              Proprietaire : ${u.owner ? `${esc(u.owner.name)} (${esc(u.owner.role)})` : 'Aucun (Libre / Systeme / Cache)'}
              &bull; CRC32: ${esc(u.crc32)} &bull; Entropie: ${u.entropy} &bull; ASCII: ${u.ascii_pct}%
            </div>
          </div>
          <div class="preview-actions">
            <label style="font-size:11px;color:var(--fg-muted)">Base 6502 :
              <select id="unit-base-addr">
                ${['0800', '4000', '6000', '9D00', 'B800', '0000'].map((a) => `<option value="${a}" ${state.unitBaseAddr === a ? 'selected' : ''}>$${a}</option>`).join('')}
              </select>
            </label>
          </div>
        </div>
        <div class="preview-tabs">
          ${unitTabs.map((t) => `<button class="pv-tab ${state.unitViewTab === t.id ? 'active' : ''}" data-unittab="${t.id}">${esc(t.label)}</button>`).join('')}
        </div>
        <div class="preview-body"><pre class="code-view">${esc(content)}</pre></div>
      `;
    }

    const searchResultsHtml = state.diskSearching
      ? `<div style="padding:12px;color:var(--fg-muted)">Recherche sur toute la disquette...</div>`
      : (sr ? (
          sr.hits.length
            ? `<div style="margin-bottom:6px;font-size:11px;color:var(--fg-muted)">${sr.hits.length} resultat${sr.hits.length > 1 ? 's' : ''}${sr.truncated ? ' (limite a 150)' : ''}</div>` +
              sr.hits.map((h) => `
                <div class="search-hit" data-hit-t="${h.track}" data-hit-s="${h.sector}" data-hit-b="${h.block ?? ''}">
                  <div style="display:flex;justify-content:space-between;font-weight:700;color:var(--accent)">
                    <span>${esc(h.loc)} ${esc(h.offset)}</span>
                    <span style="color:var(--fg-muted);font-weight:400">${esc(h.owner)}</span>
                  </div>
                  <div style="color:var(--fg);margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(h.context)}</div>
                </div>
              `).join('')
            : `<div style="padding:10px;color:var(--fg-muted)">Aucune occurrence trouvee pour "${esc(sr.query)}".</div>`
        ) : `<div style="padding:8px;color:var(--fg-muted);font-size:11.5px">Saisissez une chaine (ex: CATALOG, COPYRIGHT, HGR) ou des octets hex (ex: 20 ED FD) pour scanner tous les secteurs.</div>`);

    return `
      <div class="explorer-layout">
        <div class="explorer-bar">
          ${blkFs ? `
            <label>Bloc : <input id="inp-unit-block" type="number" min="0" max="${Math.max(0, d.total_units - 1)}" value="${state.unitBlock}" /></label>
          ` : `
            <label>Piste (T) : <input id="inp-unit-track" type="number" min="0" max="${Math.max(0, d.tracks - 1)}" value="${state.unitTrack}" /></label>
            <label>Secteur (S) : <input id="inp-unit-sector" type="number" min="0" max="${Math.max(0, d.sectors_per_track - 1)}" value="${state.unitSector}" /></label>
          `}
          <button id="btn-unit-prev" title="Secteur / bloc precedent">&lt; Prec.</button>
          <button id="btn-unit-go" class="primary">Lire</button>
          <button id="btn-unit-next" title="Secteur / bloc suivant">Suiv. &gt;</button>
          <span style="border-left:1px solid var(--border);height:18px;margin:0 2px"></span>
          ${blkFs ? `
            <button class="unit-jump" data-jt="0" data-js="0" data-jb="0">Boot B0</button>
            <button class="unit-jump" data-jt="0" data-js="2" data-jb="2">Racine B2</button>
          ` : `
            <button class="unit-jump" data-jt="0" data-js="0">Boot T00/S00</button>
            <button class="unit-jump" data-jt="17" data-js="0">VTOC T17/S00</button>
            <button class="unit-jump" data-jt="17" data-js="15">Cat T17/S15</button>
            <button class="unit-jump" data-jt="3" data-js="0">Piste 3 T03/S00</button>
          `}
        </div>
        <div class="explorer-split">
          <div class="explorer-side">
            <div class="toolbar" style="flex-direction:column;align-items:stretch;gap:6px">
              <div style="display:flex;gap:6px">
                <input id="inp-disk-search" class="search-input" type="text" placeholder="Rechercher sur la disquette..." value="${esc(state.diskQuery)}" />
                <button id="btn-disk-search" class="primary">Chercher</button>
              </div>
              <label class="checkbox-label">
                <input id="chk-disk-hex" type="checkbox" ${state.diskQueryHex ? 'checked' : ''} />
                Sequence hexadecimale (ex: 20 ED FD)
              </label>
            </div>
            <div class="explorer-results">
              ${searchResultsHtml}
              ${phantoms.length ? `
                <div style="margin-top:10px;border-top:1px solid var(--border);padding-top:8px">
                  <div style="font-weight:700;color:#c084fc;margin-bottom:4px">Secteurs libres non-vides (${phantoms.length})</div>
                  <div style="display:flex;flex-wrap:wrap;gap:4px">
                    ${phantoms.slice(0, 60).map((ph) => `<span class="chip clickable unit-jump-chip" data-jt="${ph.track}" data-js="${ph.sector}" data-jb="${ph.block ?? ''}" title="${ph.nonzero}/${ph.size} o : ${esc(ph.preview)}">${esc(ph.loc)}</span>`).join('')}
                  </div>
                </div>
              ` : ''}
              ${orphans.length ? `
                <div style="margin-top:10px;border-top:1px solid var(--border);padding-top:8px">
                  <div style="font-weight:700;color:#fbbf24;margin-bottom:4px">Secteurs occupes orphelins (${orphans.length})</div>
                  <div style="display:flex;flex-wrap:wrap;gap:4px">
                    ${orphans.slice(0, 60).map((o) => {
                      const m = /^T(\d+)\/S(\d+)$/.exec(o);
                      return m ? `<span class="chip clickable unit-jump-chip" data-jt="${Number(m[1])}" data-js="${Number(m[2])}">${esc(o)}</span>` : `<span class="chip">${esc(o)}</span>`;
                    }).join('')}
                  </div>
                </div>
              ` : ''}
            </div>
          </div>
          <div class="explorer-main">${unitBody}</div>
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
      { key: 'orphaned_vtoc_sectors', label: 'Secteurs orphelins marques occupes en VTOC (donnees sans entree catalogue)', cls: 'warn', clickable: true },
      { key: 'ts_errors', label: 'Erreurs de chainage T/S list', cls: 'err' },
      { key: 'over_dos_9600_warnings', label: 'Binaires depassant la limite DOS 3.3 ($9600)', cls: 'warn' }
    ];

    const anyIssue = groups.some((g) => (c[g.key] || []).length > 0);
    const diagHtml = !anyIssue
      ? `<div class="diag-group ok"><strong>Aucune anomalie detectee.</strong> La coherence entre le catalogue et la VTOC/Bitmap est parfaite, et aucun binaire ne depasse $9600.</div>`
      : groups.map((g) => {
          const items = c[g.key] || [];
          if (!items.length) return '';
          if (g.clickable) {
            return `
              <div class="diag-group ${g.cls}">
                <strong>${esc(g.label)} (${items.length})</strong> — cliquer un secteur pour l'inspecter :
                <div class="sector-chips" style="padding:6px 0 0 0">
                  ${items.slice(0, 80).map((it) => {
                    const m = /^T(\d+)\/S(\d+)$/.exec(it);
                    return m ? `<span class="chip clickable unit-jump-chip" data-jt="${Number(m[1])}" data-js="${Number(m[2])}">${esc(it)}</span>` : `<span class="chip">${esc(it)}</span>`;
                  }).join('')}
                  ${items.length > 80 ? `<span class="chip">+${items.length - 80} autres</span>` : ''}
                </div>
              </div>
            `;
          }
          return `
            <div class="diag-group ${g.cls}">
              <strong>${esc(g.label)} (${items.length})</strong>
              <ul class="diag-list">
                ${items.map((it) => `<li>${esc(it)}</li>`).join('')}
              </ul>
            </div>
          `;
        }).join('');

    const phantoms = d.phantom_sectors || [];
    const phantomHtml = phantoms.length
      ? `<div class="diag-group warn">
           <strong>Secteurs / Blocs marques LIBRES mais contenant des donnees (${phantoms.length})</strong> — restes de fichiers supprimes ou donnees cachees :
           <div class="sector-chips" style="padding:6px 0 0 0">
             ${phantoms.slice(0, 80).map((ph) => `<span class="chip clickable unit-jump-chip" data-jt="${ph.track}" data-js="${ph.sector}" data-jb="${ph.block ?? ''}" title="${ph.nonzero}/${ph.size} o : ${esc(ph.preview)}">${esc(ph.loc)} (${ph.nonzero}o)</span>`).join('')}
           </div>
         </div>`
      : `<div class="diag-group ok"><strong>Secteurs libres propres.</strong> Aucune donnee fantome dans les zones marquees libres.</div>`;

    const ds = d.dos_system;
    const dosHtml = ds ? `
      <div class="section-card">
        <h3>Analyse systeme DOS (Pistes 0 a 2)</h3>
        <div class="kv-grid">
          <div class="kv-row"><span class="kv-k">Variante DOS detectee</span><span class="kv-v">${esc(ds.dos_variant)}</span></div>
          <div class="kv-row"><span class="kv-k">Programme lance au boot</span><span class="kv-v">${esc(ds.startup_program || 'Aucun / inconnu')}</span></div>
          <div class="kv-row"><span class="kv-k">Secteurs systemes non-nuls</span><span class="kv-v">${ds.boot_sectors_nonzero} / ${d.sectors_per_track * 3}</span></div>
          <div class="kv-row"><span class="kv-k">Commandes DOS standard</span><span class="kv-v">${ds.present_commands_count} / 28 presentes</span></div>
        </div>
        ${ds.missing_commands && ds.missing_commands.length ? `<div style="margin-top:8px;font-size:11.5px;color:#fbbf24">Commandes absentes / neutralisees : <span style="font-family:var(--mono)">${esc(ds.missing_commands.join(', '))}</span></div>` : ''}
      </div>
    ` : '';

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
          <h3>Verification de coherence &amp; donnees cachees</h3>
          ${diagHtml}
          ${phantomHtml}
        </div>
        ${dosHtml}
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

  function renderContainerSection(d) {
    const cm = d.container_meta || {};
    const rows = [
      ['Conteneur', cm.container || 'RAW'],
      ['Taille fichier hote', `${fmtInt(d.host_size)} octets (${fmtBytes(d.host_size)})`],
      ['CRC32', d.crc32 || '-'],
      ['MD5', d.md5 || '-'],
      ['SHA-256', d.sha256_full || d.sha256_short],
    ];
    if (cm.container === '2IMG') {
      rows.push(['Createur 2IMG', cm.creator || '-'], ['Format 2IMG', cm.image_format || '-'], ['Verrouille', cm.locked ? 'Oui' : 'Non']);
      if (cm.blocks_declared) rows.push(['Blocs declares', cm.blocks_declared]);
      if (cm.comment) rows.push(['Commentaire 2IMG', cm.comment]);
    } else if (cm.container && cm.container.startsWith('WOZ')) {
      const inf = cm.info || {};
      rows.push(
        ['CRC32 WOZ interne', cm.crc_valid ? 'Valide' : 'Invalide'],
        ['Chunks presents', (cm.chunks || []).join(', ')],
        ['Type support', inf.disk_type || '-'],
        ['Createur WOZ', inf.creator || '-'],
        ['Format boot declare', inf.boot_sector_format || '-'],
        ['Protection ecriture', inf.write_protected ? 'Oui' : 'Non'],
        ['Pistes synchronisees', inf.synchronized ? 'Oui' : 'Non'],
        ['Bit timing optimal', inf.optimal_bit_timing_ns ? `${inf.optimal_bit_timing_ns} ns` : '-'],
        ['Materiel compatible', (inf.compatible_hardware || []).join(', ') || '-'],
        ['RAM requise', inf.required_ram_kb ? `${inf.required_ram_kb} Ko` : '-'],
        ['Demi/quart de pistes', (cm.half_or_quarter_tracks || []).length ? cm.half_or_quarter_tracks.join(', ') : 'Aucun']
      );
    } else if (cm.container === 'DiskCopy 4.2') {
      rows.push(['Label DiskCopy', cm.dc_label || '-']);
    }

    const wozMetaHtml = (cm.meta && Object.keys(cm.meta).length)
      ? `<div style="margin-top:10px;border-top:1px solid var(--border);padding-top:8px">
           <div style="font-weight:700;font-size:12px;margin-bottom:6px">Metadonnees WOZ (META)</div>
           <div class="kv-grid">
             ${Object.entries(cm.meta).map(([k, v]) => `<div class="kv-row"><span class="kv-k">${esc(k)}</span><span class="kv-v">${esc(v)}</span></div>`).join('')}
           </div>
         </div>`
      : '';

    const gcrTracks = cm.gcr_tracks || [];
    const gcrHtml = gcrTracks.length
      ? `<div class="section-card">
           <h3>Decodage GCR physique par piste (${gcrTracks.length} pistes)</h3>
           <div style="max-height:240px;overflow:auto">
             <table class="gcr-table">
               <thead><tr><th>Piste</th><th>Format</th><th>Secteurs valides</th><th>En-tetes addr</th><th>CRC err</th><th>Nibbles</th><th>Prologues</th></tr></thead>
               <tbody>
                 ${gcrTracks.map((g) => `<tr><td>T${String(g.track).padStart(2, '0')}</td><td>${esc(g.kind)}</td><td>${g.valid_sectors}</td><td>${g.addr_headers}</td><td style="color:${g.bad_checksums ? '#f87171' : 'var(--fg-muted)'}">${g.bad_checksums}</td><td>${g.nibbles}</td><td>${esc((g.prologues || []).join(', '))}</td></tr>`).join('')}
               </tbody>
             </table>
           </div>
         </div>`
      : '';

    return `
      <div class="section-card">
        <h3>Conteneur &amp; Empreintes cryptographiques</h3>
        <div class="kv-grid">
          ${rows.map(([k, v]) => `<div class="kv-row"><span class="kv-k">${esc(k)}</span><span class="kv-v">${esc(v)}</span></div>`).join('')}
        </div>
        ${wozMetaHtml}
      </div>
      ${gcrHtml}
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
          <div style="text-align:right;color:var(--fg-muted)">${tc.count} fich. &bull; ${tc.units} u. (${fmtBytes(tc.bytes)})</div>
        </div>
      `;
    }).join('');

    const v = d.vtoc_meta;
    const pm = d.prodos_meta;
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
    ` : (d.filesystem === 'ProDOS' ? `
      <div class="kv-grid">
        <div class="kv-row"><span class="kv-k">Nom du volume</span><span class="kv-v">/${esc(d.volume)}</span></div>
        <div class="kv-row"><span class="kv-k">Ordre des secteurs</span><span class="kv-v">${d.dos_order ? 'DOS 3.3 (.dsk/.do)' : 'ProDOS (.po)'}</span></div>
        <div class="kv-row"><span class="kv-k">Blocs totaux</span><span class="kv-v">${d.total_units}</span></div>
        <div class="kv-row"><span class="kv-k">Taille de bloc</span><span class="kv-v">512 octets</span></div>
        ${pm ? `
          <div class="kv-row"><span class="kv-k">Date creation volume</span><span class="kv-v">${esc(pm.creation || '-')}</span></div>
          <div class="kv-row"><span class="kv-k">Permissions volume</span><span class="kv-v">${esc(pm.access || '-')}</span></div>
          <div class="kv-row"><span class="kv-k">Bloc Bitmap</span><span class="kv-v">B${String(pm.bitmap_block || 0).padStart(4, '0')}</span></div>
          <div class="kv-row"><span class="kv-k">Version ProDOS</span><span class="kv-v">${pm.version ?? '-'} (min ${pm.min_version ?? '-'})</span></div>
        ` : ''}
      </div>
    ` : `
      <div class="kv-grid">
        <div class="kv-row"><span class="kv-k">Systeme de fichiers</span><span class="kv-v">${esc(d.filesystem)}</span></div>
        <div class="kv-row"><span class="kv-k">Volume</span><span class="kv-v">${esc(d.volume)}</span></div>
        <div class="kv-row"><span class="kv-k">Unites</span><span class="kv-v">${d.total_units} &times; ${d.bytes_per_sector} o</span></div>
      </div>
    `);

    const b = d.boot_info;
    const bootContent =
      state.bootTab === 'hex' ? (b.hex_full || b.hex_head || '') :
      state.bootTab === 'strings' ? ((b.strings || []).join('\n') || '(aucune chaine)') :
      (b.disasm || '(vide)');

    return `
      <div class="scroll-panel">
        ${renderContainerSection(d)}
        <div class="section-card">
          <h3>Metadonnees ${esc(d.filesystem)}</h3>
          ${vtocHtml}
        </div>
        <div class="section-card">
          <h3>Secteur de Boot — ${esc(b.label)}</h3>
          <div class="kv-grid" style="margin-bottom:8px">
            <div class="kv-row"><span class="kv-k">Etat</span><span class="kv-v">${b.present ? 'Present (non vide)' : 'Vide (zeros)'}</span></div>
            <div class="kv-row"><span class="kv-k">Premier octet</span><span class="kv-v">${esc(b.first_byte || '-')}</span></div>
            <div class="kv-row"><span class="kv-k">Octets non nuls</span><span class="kv-v">${b.nonzero_bytes ?? 0} / ${b.size ?? 0}</span></div>
          </div>
          <div class="preview-tabs" style="margin-bottom:8px;border:1px solid var(--border);border-radius:4px">
            <button class="pv-tab ${state.bootTab === 'disasm' ? 'active' : ''}" data-boottab="disasm">Desassemblage 6502 ($0800)</button>
            <button class="pv-tab ${state.bootTab === 'hex' ? 'active' : ''}" data-boottab="hex">Hex complet (${b.size ?? 256} o)</button>
            <button class="pv-tab ${state.bootTab === 'strings' ? 'active' : ''}" data-boottab="strings">Chaines (${(b.strings || []).length})</button>
          </div>
          <div class="hex-box" style="max-height:280px;overflow:auto">${esc(bootContent)}</div>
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

    const blkFs = isBlockFs(d);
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

    const hlMap = new Map();
    if (state.selectedIndex != null && d.file_sectors) {
      const list = d.file_sectors[String(state.selectedIndex)] || [];
      for (const item of list) {
        if (blkFs) {
          hlMap.set(String(item[0]), item[1]);
        } else {
          hlMap.set(`${item[0]},${item[1]}`, item[2]);
        }
      }
    }

    const hiddenMap = d.hidden_map || {};

    ctx.font = '10px Consolas, monospace';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#9aa0a6';

    for (let s = 0; s < cols; s++) {
      if (cols <= 16 || s % 2 === 0) {
        ctx.textAlign = 'right';
        ctx.fillText(blkFs ? `+${String(s).padStart(2, '0')}` : `S${String(s).padStart(2, '0')}`, padL - 6, padT + s * cellH + cellH / 2);
      }
    }

    const step = rows > 50 ? 5 : 2;
    ctx.textAlign = 'center';
    for (let t = 0; t < rows; t++) {
      if (t % step === 0) {
        ctx.fillText(blkFs ? `${t * cols}` : `${String(t).padStart(2, '0')}`, padL + t * cellW + cellW / 2, padT - 10);
      }
      const mapRow = d.track_maps[t] || '';
      for (let s = 0; s < cols; s++) {
        if (s >= mapRow.length) continue;
        const ch = mapRow[s];
        const blkId = t * cols + s;
        const key = blkFs ? String(blkId) : `${t},${s}`;
        const hlRole = hlMap.get(key);
        const hiddenNz = hiddenMap[key] || 0;

        let color;
        if (hlRole === 'ts' || hlRole === 'idx') {
          color = '#facc15';
        } else if (hlRole === 'data') {
          color = '#ec4899';
        } else if (ch === '.') {
          color = hiddenNz > 0 ? '#a855f7' : '#22c55e';
        } else if (!blkFs && d.filesystem.startsWith('DOS 3.') && t < 3) {
          color = '#64748b';
        } else if (!blkFs && d.filesystem.startsWith('DOS 3.') && t === 17) {
          color = '#f59e0b';
        } else if (blkFs && blkId < 2) {
          color = '#64748b';
        } else if (blkFs && blkId < 6) {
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
      const key = blkFs ? String(blkId) : `${t},${s}`;
      const owner = d.sector_owners ? d.sector_owners[key] : null;
      const hiddenNz = hiddenMap[key] || 0;
      const ch = mapRow[s];
      let label = ch === '.' ? (hiddenNz > 0 ? `Libre NON-VIDE (${hiddenNz} o)` : 'Libre') : 'Occupe (orphelin/systeme)';
      if (ch !== '.') {
        if (!blkFs && d.filesystem.startsWith('DOS 3.') && t < 3) label = 'DOS (Boot / Systeme)';
        else if (!blkFs && d.filesystem.startsWith('DOS 3.') && t === 17) label = 'VTOC / Catalogue';
        else if (blkFs && blkId < 2) label = `Boot ${d.filesystem}`;
        else if (blkFs && blkId < 6) label = 'Repertoire Racine';
      }
      const loc = blkFs ? `Bloc #${blkId}` : `T${String(t).padStart(2, '0')}/S${String(s).padStart(2, '0')}`;
      const roleTxt = owner ? ` (${owner.role === 'ts' || owner.role === 'idx' ? 'liste T/S / index' : 'donnees'})` : '';
      return {
        track: t,
        sector: s,
        block: blkFs ? blkId : null,
        loc,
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
        canvas.style.cursor = 'pointer';
      }
    };

    canvas.onclick = (ev) => {
      const hit = hitTest(ev);
      if (!hit) return;
      state.mapSelectedUnit = { track: hit.track, sector: hit.sector, block: hit.block, loc: hit.loc, owner: hit.owner };
      if (hit.owner && !ev.ctrlKey && !ev.shiftKey) {
        selectFile(hit.owner.index, false);
      } else {
        openUnitInExplorer(hit.track, hit.sector, hit.block, true);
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
    const keepId = activeEl && (activeEl.id === 'search-input' || activeEl.id === 'inp-disk-search') ? activeEl.id : null;
    const selStart = keepId ? activeEl.selectionStart : null;
    const selEnd = keepId ? activeEl.selectionEnd : null;

    const d = state.disk;
    let tabHtml = '';
    if (state.activeTab === 'catalog') tabHtml = renderCatalogTab(d);
    else if (state.activeTab === 'map') tabHtml = renderMapTab(d);
    else if (state.activeTab === 'explorer') tabHtml = renderExplorerTab(d);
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

    if (keepId) {
      const inp = document.getElementById(keepId);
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
    bind('btn-map-inspect-unit', 'click', () => {
      if (!state.mapSelectedUnit) return;
      openUnitInExplorer(state.mapSelectedUnit.track, state.mapSelectedUnit.sector, state.mapSelectedUnit.block, true);
    });

    document.querySelectorAll('.main-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.activeTab = btn.dataset.tab;
        if (state.activeTab === 'explorer' && !state.unitData && !state.unitLoading && state.disk) {
          openUnitInExplorer(state.unitTrack, state.unitSector, isBlockFs(state.disk) ? state.unitBlock : null, false);
          return;
        }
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

    document.querySelectorAll('.pv-tab[data-pvtab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.previewTab = btn.dataset.pvtab;
        render();
      });
    });

    document.querySelectorAll('.pv-tab[data-boottab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.bootTab = btn.dataset.boottab;
        render();
      });
    });

    document.querySelectorAll('.pv-tab[data-unittab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.unitViewTab = btn.dataset.unittab;
        render();
      });
    });

    document.querySelectorAll('[data-jump-ts]').forEach((el) => {
      el.addEventListener('click', () => {
        const m = /^T(\d+)\/S(\d+)$/.exec(el.dataset.jumpTs || '');
        if (m) openUnitInExplorer(Number(m[1]), Number(m[2]), null, true);
      });
    });

    document.querySelectorAll('.unit-jump-chip').forEach((el) => {
      el.addEventListener('click', () => {
        const t = Number(el.dataset.jt || 0);
        const s = Number(el.dataset.js || 0);
        const b = el.dataset.jb !== '' && el.dataset.jb != null ? Number(el.dataset.jb) : null;
        openUnitInExplorer(t, s, b, true);
      });
    });

    document.querySelectorAll('.unit-jump').forEach((btn) => {
      btn.addEventListener('click', () => {
        const t = Number(btn.dataset.jt || 0);
        const s = Number(btn.dataset.js || 0);
        const b = btn.dataset.jb != null ? Number(btn.dataset.jb) : null;
        openUnitInExplorer(t, s, b, true);
      });
    });

    bind('btn-unit-go', 'click', () => {
      if (isBlockFs(state.disk)) {
        const b = Number(document.getElementById('inp-unit-block')?.value || 0);
        openUnitInExplorer(0, 0, Math.max(0, Math.min(state.disk.total_units - 1, b)), true);
      } else {
        const t = Number(document.getElementById('inp-unit-track')?.value || 0);
        const s = Number(document.getElementById('inp-unit-sector')?.value || 0);
        openUnitInExplorer(Math.max(0, Math.min(state.disk.tracks - 1, t)), Math.max(0, Math.min(state.disk.sectors_per_track - 1, s)), null, true);
      }
    });

    bind('btn-unit-prev', 'click', () => {
      if (!state.disk) return;
      if (isBlockFs(state.disk)) {
        const b = Math.max(0, state.unitBlock - 1);
        openUnitInExplorer(0, 0, b, true);
      } else {
        let t = state.unitTrack, s = state.unitSector - 1;
        if (s < 0) {
          if (t > 0) { t -= 1; s = state.disk.sectors_per_track - 1; }
          else s = 0;
        }
        openUnitInExplorer(t, s, null, true);
      }
    });

    bind('btn-unit-next', 'click', () => {
      if (!state.disk) return;
      if (isBlockFs(state.disk)) {
        const b = Math.min(state.disk.total_units - 1, state.unitBlock + 1);
        openUnitInExplorer(0, 0, b, true);
      } else {
        let t = state.unitTrack, s = state.unitSector + 1;
        if (s >= state.disk.sectors_per_track) {
          if (t + 1 < state.disk.tracks) { t += 1; s = 0; }
          else s = state.disk.sectors_per_track - 1;
        }
        openUnitInExplorer(t, s, null, true);
      }
    });

    bind('unit-base-addr', 'change', (ev) => {
      state.unitBaseAddr = ev.target.value || '0800';
      openUnitInExplorer(state.unitTrack, state.unitSector, isBlockFs(state.disk) ? state.unitBlock : null, true);
    });

    const triggerDiskSearch = () => {
      const inp = document.getElementById('inp-disk-search');
      state.diskQuery = inp ? inp.value : state.diskQuery;
      if (!state.diskQuery.trim()) return;
      state.diskSearching = true;
      render();
      vscode.postMessage({ type: 'searchDisk', query: state.diskQuery, isHex: state.diskQueryHex });
    };
    bind('inp-disk-search', 'input', (ev) => { state.diskQuery = ev.target.value; });
    bind('inp-disk-search', 'keydown', (ev) => { if (ev.key === 'Enter') triggerDiskSearch(); });
    bind('btn-disk-search', 'click', triggerDiskSearch);
    bind('chk-disk-hex', 'change', (ev) => { state.diskQueryHex = ev.target.checked; });

    document.querySelectorAll('.search-hit').forEach((el) => {
      el.addEventListener('click', () => {
        const t = Number(el.dataset.hitT || 0);
        const s = Number(el.dataset.hitS || 0);
        const b = el.dataset.hitB !== '' && el.dataset.hitB != null ? Number(el.dataset.hitB) : null;
        openUnitInExplorer(t, s, b, true);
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
      state.unitLoading = false;
      state.diskSearching = false;
      state.error = msg.message || 'Erreur inconnue';
      render();
    } else if (msg.type === 'diskData') {
      state.error = null;
      state.loading = false;
      state.disk = msg.data;
      state.unitData = null;
      state.diskSearchResult = null;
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
    } else if (msg.type === 'unitData') {
      state.unitData = msg.unit;
      state.unitLoading = false;
      render();
    } else if (msg.type === 'searchData') {
      state.diskSearchResult = msg.result;
      state.diskSearching = false;
      render();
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
