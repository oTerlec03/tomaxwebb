#!/usr/bin/env python3

import asyncio
import json
import sys

import websockets

RELAY_URL = "ws://127.0.0.1:8765"


class PanelInjectorClient:
    def __init__(self, url: str = RELAY_URL):
        self.url = url
        self.ws = None
        self._cmd_id = 0
        self._pending = {}
        self._event_handlers = []

    async def connect(self):
        self.ws = await websockets.connect(self.url)
        await self.ws.send(json.dumps({"type": "hello", "role": "agent"}))

        self._reader = asyncio.create_task(self._read_loop())

    async def _read_loop(self):
        try:
            async for raw in self.ws:
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue
                mtype = msg.get("type")
                if mtype == "result":
                    fut = self._pending.pop(msg.get("id"), None)
                    if fut and not fut.done():
                        if "error" in msg:
                            fut.set_exception(RuntimeError(msg["error"]))
                        else:
                            fut.set_result(msg.get("result"))
                elif mtype == "event":
                    method = msg.get("method", "")
                    params = msg.get("params", {})
                    for filt, cb in self._event_handlers:
                        if filt is None or filt in method:
                            try:
                                cb(method, params)
                            except Exception:
                                pass
                elif mtype == "attached":
                    print(f"[injector] Sekmeye bağlandı: {msg.get('url')}")
                elif mtype == "detached":
                    print(f"[injector] Sekme kapandı: {msg.get('tabId')}")
        except websockets.ConnectionClosed:
            pass

    async def send_command(self, method: str, params: dict | None = None, timeout: float = 30.0):
        self._cmd_id += 1
        cid = self._cmd_id
        fut = asyncio.get_event_loop().create_future()
        self._pending[cid] = fut
        await self.ws.send(json.dumps({
            "type": "command",
            "id": cid,
            "method": method,
            "params": params or {},
        }))
        return await asyncio.wait_for(fut, timeout)

    def on_event(self, method_filter: str | None, callback):
        self._event_handlers.append((method_filter, callback))


    async def evaluate(self, expression: str, await_promise: bool = False):
        r = await self.send_command("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": await_promise,
        })
        return r.get("result", {}).get("value")

    async def get_url(self) -> str:
        return await self.evaluate("location.href")

    async def get_title(self) -> str:
        return await self.evaluate("document.title")

    async def get_dom(self) -> dict:

        expr = """
        (() => {
            const txt = (e) => (e.innerText || e.textContent || '').trim().replace(/\\s+/g,' ').slice(0,80);
            const links = [...document.querySelectorAll('a[href]')].map(e => ({text: txt(e), href: e.href})).filter(x => x.text);
            const buttons = [...document.querySelectorAll('button, [role=button], input[type=submit]')].map(e => ({text: txt(e) || e.value || ''})).filter(x => x.text);
            const nav = [...document.querySelectorAll('nav a, aside a, header a, [class*=menu] a, [class*=sidebar] a')].map(e => ({text: txt(e), href: e.href})).filter(x => x.text);
            const forms = [...document.querySelectorAll('form')].map(e => ({action: e.action||'', method: e.method||'', inputs: [...e.querySelectorAll('input,select,textarea')].map(i => ({name: i.name||'', type: i.type||i.tagName.toLowerCase(), placeholder: i.placeholder||''}))}));
            return {url: location.href, title: document.title, links, buttons, nav, forms};
        })()
        """
        return await self.evaluate(expr)

    async def close(self):
        try:
            self._reader.cancel()
        except Exception:
            pass
        try:
            await self.ws.close()
        except Exception:
            pass


async def _cli():
    if len(sys.argv) < 2:
        print("Kullanım: python client.py <komut> [arg]")
        print("  eval <js>   : JS ifadesi çalıştır")
        print("  url         : mevcut URL")
        print("  title       : sayfa başlığı")
        print("  dom         : DOM yapısı (link/buton/nav/form)")
        return

    cmd = sys.argv[1]
    c = PanelInjectorClient()
    await c.connect()

    if cmd == "eval":
        expr = sys.argv[2] if len(sys.argv) > 2 else "document.title"
        print(await c.evaluate(expr))
    elif cmd == "url":
        print(await c.get_url())
    elif cmd == "title":
        print(await c.get_title())
    elif cmd == "dom":
        dom = await c.get_dom()
        print(json.dumps(dom, ensure_ascii=False, indent=2))
    else:
        print(f"Bilinmeyen komut: {cmd}")

    await c.close()


if __name__ == "__main__":
    asyncio.run(_cli())
