const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("jarvisDesktop", {
  getStatus: () => ipcRenderer.invoke("jarvis:status"),
  emergencyStop: () => ipcRenderer.invoke("jarvis:emergency-stop"),
});
