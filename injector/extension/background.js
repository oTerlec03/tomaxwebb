const RELAY_URL = "ws://127.0.0.1:8765";

let ws = null;
let attachedTabId = null;
let cmdId = 0;

function connect() {
  try {
    ws = new WebSocket(RELAY_URL);
  } catch (e) {
    setTimeout(connect, 2000);
    return;
  }

  ws.onopen = () => {
    console.log("[PanelInjector] Relay'e bağlandı");
    ws.send(JSON.stringify({ type: "hello", role: "extension" }));
  };

  ws.onmessage = (e) => {
    let msg;
    try {
      msg = JSON.parse(e.data);
    } catch {
      return;
    }
    if (msg.type === "command" && attachedTabId !== null) {
      const id = msg.id;
      chrome.debugger.sendCommand(
        { tabId: attachedTabId },
        msg.method,
        msg.params || {},
        (result) => {
          if (chrome.runtime.lastError) {
            ws.send(JSON.stringify({
              type: "result",
              id,
              error: chrome.runtime.lastError.message,
            }));
          } else {
            ws.send(JSON.stringify({ type: "result", id, result }));
          }
        }
      );
    }
  };

  ws.onclose = () => {
    console.log("[PanelInjector] Relay bağlantısı koptu, yeniden deneniyor...");
    setTimeout(connect, 2000);
  };

  ws.onerror = () => {
    try { ws.close(); } catch {}
  };
}

chrome.action.onClicked.addListener((tab) => {
  attachedTabId = tab.id;
  chrome.debugger.attach({ tabId: tab.id }, "1.3", () => {
    if (chrome.runtime.lastError) {
      console.error("[PanelInjector] Attach hatası:", chrome.runtime.lastError.message);
      return;
    }
    console.log("[PanelInjector] Sekmeye bağlandı:", tab.id, tab.url);
    chrome.debugger.sendCommand({ tabId: tab.id }, "Network.enable", {});
    chrome.debugger.sendCommand({ tabId: tab.id }, "Runtime.enable", {});
    chrome.debugger.sendCommand({ tabId: tab.id }, "Page.enable", {});
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "attached", tabId: tab.id, url: tab.url }));
    }
  });
});

chrome.debugger.onEvent.addListener((source, method, params) => {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "event", method, params }));
  }
});

chrome.tabs.onRemoved.addListener((tabId) => {
  if (tabId === attachedTabId) {
    attachedTabId = null;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "detached", tabId }));
    }
  }
});

connect();
