/**
 * Puente seguro entre la UI y Electron (contextIsolation activa).
 * Solo expone el cierre. Cualquier llamada apaga motor y API: no hay
 * diálogo ni opción de dejarlos encendidos.
 */
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('musica', {
  exit: (action) => ipcRenderer.invoke('musica:exit', action),
});

// `webContents` no emite 'unhandledrejection': se escucha donde ocurre y se
// manda al proceso principal solo para registrarlo (no recarga la ventana).
window.addEventListener('unhandledrejection', (event) => {
  const reason = event?.reason;
  ipcRenderer.send('musica:ui-error', {
    message: (reason && reason.message) || String(reason),
    stack: reason && reason.stack,
  });
});
