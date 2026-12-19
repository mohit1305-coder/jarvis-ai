const { app, BrowserWindow, globalShortcut, Menu, Tray, ipcMain, nativeImage } = require("electron");
const path = require("path");
const { spawn } = require("child_process");
const http = require("http");

const FRONTEND_URL = process.env.JARVIS_FRONTEND_URL || "http://localhost:3000";
const BACKEND_URL = process.env.JARVIS_BACKEND_URL || "http://127.0.0.1:8000";

let mainWindow = null;
let tray = null;
let bridgeProcess = null;

function startDesktopBridge() {
  const pythonExe = path.resolve(__dirname, "../../backend/.venv/Scripts/python.exe");
  const bridgeScript = path.resolve(__dirname, "../automation/bridge_server.py");
  try {
    bridgeProcess = spawn(pythonExe, [bridgeScript], {
      windowsHide: true,
      stdio: "ignore",
    });
  } catch (err) {
    console.error("Failed to start desktop bridge:", err.message);
  }
}

function sendEmergencyStop() {
  try {
    const req = http.request(`${BACKEND_URL}/api/jarvis/stop`, { method: "POST" });
    req.on("error", () => {});
    req.end();
  } catch (_) {}
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1024,
    minHeight: 680,
    backgroundColor: "#030712",
    title: "JARVIS AI",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  mainWindow.loadURL(FRONTEND_URL).catch(() => {
    mainWindow.loadURL(
      `data:text/html,<body style="background:%23030712;color:%23e2e8f0;font-family:system-ui;padding:48px"><h2>JARVIS AI Backend/Frontend Not Running</h2><p>Run <code>start-jarvis.bat</code> first, then relaunch this desktop window.</p><p>Expected frontend: ${FRONTEND_URL}</p></body>`
    );
  });

  mainWindow.on("close", (ev) => {
    if (!app.isQuitting) {
      ev.preventDefault();
      mainWindow.hide();
    }
  });
}

function createTray() {
  const icon = nativeImage.createEmpty();
  tray = new Tray(icon);
  tray.setToolTip("JARVIS AI — Personal Assistant");
  const menu = Menu.buildFromTemplate([
    {
      label: "Open JARVIS Dashboard",
      click: () => {
        if (mainWindow) {
          mainWindow.show();
          mainWindow.focus();
        }
      },
    },
    {
      label: "EMERGENCY STOP (Ctrl+Shift+Esc)",
      click: () => sendEmergencyStop(),
    },
    { type: "separator" },
    {
      label: "Quit JARVIS",
      click: () => {
        app.isQuitting = true;
        app.quit();
      },
    },
  ]);
  tray.setContextMenu(menu);
  tray.on("click", () => {
    if (!mainWindow) return;
    if (mainWindow.isVisible()) mainWindow.focus();
    else mainWindow.show();
  });
}

ipcMain.handle("jarvis:emergency-stop", () => {
  sendEmergencyStop();
  return { ok: true };
});

ipcMain.handle("jarvis:status", () => ({
  desktop: true,
  bridgeRunning: Boolean(bridgeProcess && !bridgeProcess.killed),
  frontendUrl: FRONTEND_URL,
}));

app.whenReady().then(() => {
  startDesktopBridge();
  createWindow();
  createTray();

  globalShortcut.register("CommandOrControl+Shift+J", () => {
    if (!mainWindow) return;
    mainWindow.show();
    mainWindow.focus();
  });

  globalShortcut.register("CommandOrControl+Shift+Escape", () => {
    sendEmergencyStop();
  });
});

app.on("before-quit", () => {
  app.isQuitting = true;
  globalShortcut.unregisterAll();
  if (bridgeProcess) {
    try {
      bridgeProcess.kill();
    } catch (_) {}
  }
});
