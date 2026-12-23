'use strict';

const vscode = require('vscode');
const path = require('path');
const fs = require('fs');
const cp = require('child_process');
const crypto = require('crypto');

const VIEW_TYPE = 'apple2DskViewer.editor';

function getPythonCommand() {
  const cfg = vscode.workspace.getConfiguration('apple2DskViewer');
  const configured = (cfg.get('pythonPath') || '').trim();
  return configured || 'python';
}

function getAppleWinPath() {
  const cfg = vscode.workspace.getConfiguration('apple2DskViewer');
  const direct = (cfg.get('appleWinPath') || '').trim();
  if (direct && fs.existsSync(direct)) return direct;
  const rpwa2 = vscode.workspace.getConfiguration('rpwa2');
  const rpwaPath = (rpwa2.get('emulator.path') || '').trim();
  if (rpwaPath && fs.existsSync(rpwaPath)) return rpwaPath;
  const applewinCfg = vscode.workspace.getConfiguration('applewin');
  const awPath = (applewinCfg.get('executablePath') || '').trim();
  if (awPath && fs.existsSync(awPath)) return awPath;
  const fallback = 'E:\\Emulateurs\\AppleWin\\AppleWin-x64.exe';
  return fs.existsSync(fallback) ? fallback : '';
}

function getBridgeScript(context) {
  return path.join(context.extensionPath, 'scripts', 'dsk_bridge.py');
}

function getListCatScript(context) {
  return path.join(context.extensionPath, 'scripts', 'list_cat.py');
}

function runBridge(context, args) {
  const configuredPy = getPythonCommand();
  const candidates = Array.from(new Set([
    configuredPy,
    'python',
    'py',
    'C:\\Users\\baco\\AppData\\Local\\Programs\\Python\\Python312\\python.exe',
  ].filter(Boolean)));
  const script = getBridgeScript(context);
  const fullArgs = [script, ...args];
  const opts = {
    maxBuffer: 64 * 1024 * 1024,
    windowsHide: true,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8' }
  };

  return new Promise((resolve, reject) => {
    const tryNext = (idx) => {
      const py = candidates[idx];
      cp.execFile(py, fullArgs, opts, (err, stdout, stderr) => {
        if (err && err.code === 'ENOENT' && idx + 1 < candidates.length) {
          return tryNext(idx + 1);
        }
        if (stdout && stdout.trim()) {
          try {
            const parsed = JSON.parse(stdout);
            if (!parsed.ok) {
              return reject(new Error(parsed.error || 'Erreur Python inconnue'));
            }
            return resolve(parsed);
          } catch (parseErr) {
            return reject(new Error(`Reponse JSON invalide (${parseErr.message}): ${stdout.slice(0, 300)}`));
          }
        }
        if (err) {
          return reject(new Error((stderr || err.message || '').trim() || 'Echec de lancement Python'));
        }
        return reject(new Error('Sortie vide du script dsk_bridge.py'));
      });
    };
    tryNext(0);
  });
}

function launchTkinterGui(context, filePath) {
  const py = getPythonCommand();
  const script = getListCatScript(context);
  const child = cp.spawn(py, [script, '--interface', filePath], {
    detached: true,
    stdio: 'ignore',
    windowsHide: false
  });
  child.on('error', (err) => {
    vscode.window.showErrorMessage(`Impossible de lancer list_cat GUI : ${err.message}`);
  });
  child.unref();
}

function launchAppleWin(filePath) {
  const emuPath = getAppleWinPath();
  if (!emuPath || !fs.existsSync(emuPath)) {
    vscode.window.showWarningMessage(
      'AppleWin introuvable. Configurez "apple2DskViewer.appleWinPath" ou "rpwa2.emulator.path".'
    );
    return;
  }
  const normalizedPath = path.resolve(filePath).replace(/^([a-z]):/, (_, d) => `${d.toUpperCase()}:`);
  if (!fs.existsSync(normalizedPath)) {
    vscode.window.showErrorMessage(`Image disquette introuvable : ${normalizedPath}`);
    return;
  }
  const emuDir = path.dirname(emuPath);
  const args = ['-d1', normalizedPath];
  const child = cp.spawn(emuPath, args, {
    cwd: emuDir,
    detached: true,
    stdio: 'ignore',
    windowsHide: false
  });
  child.on('error', (err) => {
    vscode.window.showErrorMessage(`Impossible de lancer AppleWin : ${err.message}`);
  });
  child.unref();
  vscode.window.setStatusBarMessage(`AppleWin : ${path.basename(normalizedPath)}`, 3000);
}

function buildHtml(webview, extensionUri, initialDeleted) {
  const nonce = crypto.randomBytes(16).toString('hex');
  const styleUri = webview.asWebviewUri(vscode.Uri.joinPath(extensionUri, 'media', 'webview.css'));
  const scriptUri = webview.asWebviewUri(vscode.Uri.joinPath(extensionUri, 'media', 'webview.js'));

  const csp = [
    "default-src 'none'",
    `style-src ${webview.cspSource} 'unsafe-inline'`,
    `script-src 'nonce-${nonce}'`,
    `img-src ${webview.cspSource} data:`
  ].join('; ');

  return `<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8" />
  <meta http-equiv="Content-Security-Policy" content="${csp}" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link rel="stylesheet" href="${styleUri}" />
  <title>Apple II DSK Inspector</title>
</head>
<body data-show-deleted="${initialDeleted ? '1' : '0'}">
  <div id="app">
    <div id="loading-overlay" class="loading-overlay">
      <div class="spinner"></div>
      <div>Analyse de la disquette Apple II...</div>
    </div>
  </div>
  <script nonce="${nonce}" src="${scriptUri}"></script>
</body>
</html>`;
}

class DskDocument {
  constructor(uri) {
    this.uri = uri;
  }
  dispose() {}
}

class Apple2DskEditorProvider {
  constructor(context) {
    this.context = context;
  }

  async openCustomDocument(uri) {
    return new DskDocument(uri);
  }

  async resolveCustomEditor(document, webviewPanel) {
    const filePath = document.uri.fsPath;
    const cfg = vscode.workspace.getConfiguration('apple2DskViewer');
    const initialDeleted = Boolean(cfg.get('showDeletedByDefault'));
    let showDeleted = initialDeleted;
    let isDisposed = false;

    webviewPanel.webview.options = {
      enableScripts: true,
      localResourceRoots: [vscode.Uri.joinPath(this.context.extensionUri, 'media')]
    };

    webviewPanel.webview.html = buildHtml(
      webviewPanel.webview,
      this.context.extensionUri,
      initialDeleted
    );

    const post = (msg) => {
      if (!isDisposed) {
        webviewPanel.webview.postMessage(msg);
      }
    };

    const sendInspect = async (preserveIndex) => {
      post({ type: 'loading', value: true });
      try {
        const args = ['inspect', filePath];
        if (showDeleted) args.push('--deleted');
        const data = await runBridge(this.context, args);
        data.appleWinConfigured = Boolean(getAppleWinPath());
        post({ type: 'diskData', data, preserveIndex: preserveIndex ?? null });
      } catch (err) {
        post({ type: 'error', message: err.message });
      } finally {
        post({ type: 'loading', value: false });
      }
    };

    // Surveille les modifications sur disque (ex: rebuild via make_ai_asm.py)
    const dirPattern = new vscode.RelativePattern(path.dirname(filePath), path.basename(filePath));
    const watcher = vscode.workspace.createFileSystemWatcher(dirPattern);
    let reloadTimer = null;
    const scheduleReload = () => {
      if (reloadTimer) clearTimeout(reloadTimer);
      reloadTimer = setTimeout(() => sendInspect(), 250);
    };
    watcher.onDidChange(scheduleReload);

    webviewPanel.onDidDispose(() => {
      isDisposed = true;
      if (reloadTimer) clearTimeout(reloadTimer);
      watcher.dispose();
    });

    webviewPanel.webview.onDidReceiveMessage(async (msg) => {
      if (!msg || !msg.type) return;
      try {
        switch (msg.type) {
          case 'ready':
          case 'refresh':
            await sendInspect(msg.preserveIndex);
            break;

          case 'toggleDeleted':
            showDeleted = Boolean(msg.value);
            await sendInspect(null);
            break;

          case 'preview': {
            const args = ['preview', filePath, String(msg.index)];
            if (showDeleted) args.push('--deleted');
            const preview = await runBridge(this.context, args);
            post({ type: 'previewData', preview });
            break;
          }

          case 'readUnit': {
            const track = Number(msg.track ?? 0);
            const sector = Number(msg.sector ?? 0);
            const args = ['unit', filePath, String(track), String(sector)];
            if (msg.block != null) {
              args.push('--block', String(Number(msg.block)));
            }
            if (msg.baseAddr) {
              args.push('--base', String(msg.baseAddr).replace('$', ''));
            }
            if (showDeleted) args.push('--deleted');
            const unit = await runBridge(this.context, args);
            post({ type: 'unitData', unit });
            break;
          }

          case 'searchDisk': {
            const query = String(msg.query || '');
            const args = ['search', filePath, query];
            if (msg.isHex) args.push('--hex');
            if (showDeleted) args.push('--deleted');
            const result = await runBridge(this.context, args);
            post({ type: 'searchData', result });
            break;
          }

          case 'exportFile': {
            const rawName = String(msg.name || 'export').replace(/[\\/:*?"<>|]/g, '_').trim() || 'export';
            const asText = Boolean(msg.asText);
            const ext = asText ? '.txt' : '.bin';
            const defaultFile = path.join(
              path.dirname(filePath),
              rawName.includes('.') ? rawName : `${rawName}${ext}`
            );
            const target = await vscode.window.showSaveDialog({
              title: asText ? 'Exporter le texte decode / desassemble' : 'Exporter le fichier binaire brut',
              defaultUri: vscode.Uri.file(defaultFile)
            });
            if (!target) return;
            const args = ['export', filePath, String(msg.index), target.fsPath];
            if (showDeleted) args.push('--deleted');
            if (asText) args.push('--text');
            const res = await runBridge(this.context, args);
            vscode.window.showInformationMessage(
              `Exporte (${res.bytes} octets) vers ${path.basename(res.path)}`
            );
            break;
          }

          case 'exportJson': {
            const defaultJson = path.join(
              path.dirname(filePath),
              `${path.basename(filePath, path.extname(filePath))}_catalog.json`
            );
            const target = await vscode.window.showSaveDialog({
              title: 'Exporter le rapport JSON de la disquette',
              defaultUri: vscode.Uri.file(defaultJson),
              filters: { JSON: ['json'] }
            });
            if (!target) return;
            const args = ['inspect', filePath];
            if (showDeleted) args.push('--deleted');
            const data = await runBridge(this.context, args);
            fs.writeFileSync(target.fsPath, JSON.stringify(data, null, 2), 'utf-8');
            vscode.window.showInformationMessage(`Rapport JSON enregistre : ${path.basename(target.fsPath)}`);
            break;
          }

          case 'copyText':
            if (typeof msg.text === 'string') {
              await vscode.env.clipboard.writeText(msg.text);
              vscode.window.setStatusBarMessage('Copie dans le presse-papiers', 2500);
            }
            break;

          case 'openGui':
            launchTkinterGui(this.context, filePath);
            break;

          case 'openAppleWin':
            launchAppleWin(filePath);
            break;

          case 'revealInExplorer':
            await vscode.commands.executeCommand('revealFileInOS', document.uri);
            break;

          default:
            break;
        }
      } catch (err) {
        post({ type: 'error', message: err.message });
      }
    });
  }
}

function resolveTargetUri(uri) {
  if (uri) return uri;
  const activeTab = vscode.window.tabGroups?.activeTabGroup?.activeTab;
  if (activeTab && activeTab.input && activeTab.input.uri) {
    return activeTab.input.uri;
  }
  return vscode.window.activeTextEditor?.document?.uri;
}

function activate(context) {
  const provider = new Apple2DskEditorProvider(context);
  context.subscriptions.push(
    vscode.window.registerCustomEditorProvider(VIEW_TYPE, provider, {
      webviewOptions: { retainContextWhenHidden: true },
      supportsMultipleEditorsPerDocument: false
    })
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('apple2DskViewer.openViewer', async (uri) => {
      const target = resolveTargetUri(uri);
      if (!target) {
        vscode.window.showWarningMessage('Selectionnez une image disquette Apple II.');
        return;
      }
      await vscode.commands.executeCommand('vscode.openWith', target, VIEW_TYPE);
    })
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('apple2DskViewer.openWithGui', (uri) => {
      const target = resolveTargetUri(uri);
      if (!target) return;
      launchTkinterGui(context, target.fsPath);
    })
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('apple2DskViewer.openInAppleWin', (uri) => {
      const target = resolveTargetUri(uri);
      if (!target) return;
      launchAppleWin(target.fsPath);
    })
  );
}

function deactivate() {}

module.exports = { activate, deactivate };
