#!/usr/bin/env python3

import asyncio
import json
import sys

import websockets

HOST = "127.0.0.1"
PORT = 8765


def _origin(websocket):

    try:
        req = getattr(websocket, "request", None)
        basliklar = getattr(req, "headers", None)
        if basliklar is None:
            basliklar = getattr(websocket, "request_headers", None)
        return (basliklar or {}).get("Origin")
    except Exception:
        return None


extension = None
agents = set()


async def relay(websocket):
    global extension
    role = None
    try:
        async for raw in websocket:
            try:
                msg = json.loads(raw)
            except Exception:
                continue

            mtype = msg.get("type")


            if role is None and mtype == "hello":
                istenen = msg.get("role")
                origin = _origin(websocket)
                if istenen == "extension" and not str(origin or "").startswith("chrome-extension://"):
                    print(f"[relay] REDDEDİLDİ: extension rolü, origin={origin}")
                    await websocket.close(code=4403, reason="origin")
                    return
                if istenen == "agent" and origin is not None:
                    print(f"[relay] REDDEDİLDİ: agent rolü tarayıcı kökeninden ({origin})")
                    await websocket.close(code=4403, reason="origin")
                    return
                role = istenen
                if role == "extension":
                    extension = websocket
                    print(f"[relay] Extension bağlandı")
                elif role == "agent":
                    agents.add(websocket)
                    print(f"[relay] Agent bağlandı ({len(agents)} agent)")
                continue


            if role == "agent":

                if extension is not None:
                    await extension.send(raw)
            elif role == "extension":

                for a in list(agents):
                    try:
                        await a.send(raw)
                    except Exception:
                        agents.discard(a)
    except websockets.ConnectionClosed:
        pass
    finally:
        if role == "extension":
            extension = None
            print("[relay] Extension ayrıldı")
        elif role == "agent":
            agents.discard(websocket)
            print(f"[relay] Agent ayrıldı ({len(agents)} agent)")


async def main():
    print(f"[relay] Panel Injector relay başladı: ws://{HOST}:{PORT}")
    print("[relay] Extension'ı Chrome'a yükle, sonra agent bağlanır.")
    async with websockets.serve(relay, HOST, PORT):
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[relay] Kapatıldı.")
        sys.exit(0)
