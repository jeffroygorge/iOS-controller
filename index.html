import argparse
import asyncio
import json
import socket
from pathlib import Path
from urllib.parse import quote

import qrcode
import qrcode.image.svg
import vgamepad as vg
from aiohttp import WSMsgType, web

BASE_DIR = Path(__file__).resolve().parent
MAX_X360 = 4

X360_BUTTONS = {
    "a": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
    "b": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
    "x": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
    "y": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
    "lb": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
    "rb": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
    "start": vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
    "back": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
    "guide": vg.XUSB_BUTTON.XUSB_GAMEPAD_GUIDE,
    "l3": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
    "r3": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
    "up": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
    "down": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
    "left": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
    "right": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
}

DS4_BUTTONS = {
    "a": vg.DS4_BUTTONS.DS4_BUTTON_CROSS,
    "b": vg.DS4_BUTTONS.DS4_BUTTON_CIRCLE,
    "x": vg.DS4_BUTTONS.DS4_BUTTON_SQUARE,
    "y": vg.DS4_BUTTONS.DS4_BUTTON_TRIANGLE,
    "lb": vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_LEFT,
    "rb": vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_RIGHT,
    "start": vg.DS4_BUTTONS.DS4_BUTTON_OPTIONS,
    "back": vg.DS4_BUTTONS.DS4_BUTTON_SHARE,
    "l3": vg.DS4_BUTTONS.DS4_BUTTON_THUMB_LEFT,
    "r3": vg.DS4_BUTTONS.DS4_BUTTON_THUMB_RIGHT,
}

DS4_SPECIAL = {
    "guide": vg.DS4_SPECIAL_BUTTONS.DS4_SPECIAL_BUTTON_PS,
    "touchpad": vg.DS4_SPECIAL_BUTTONS.DS4_SPECIAL_BUTTON_TOUCHPAD,
}

DS4_DPAD_LOOKUP = {
    (0, 1): vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_NORTH,
    (1, 1): vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_NORTHEAST,
    (1, 0): vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_EAST,
    (1, -1): vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_SOUTHEAST,
    (0, -1): vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_SOUTH,
    (-1, -1): vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_SOUTHWEST,
    (-1, 0): vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_WEST,
    (-1, 1): vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_NORTHWEST,
    (0, 0): vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_NONE,
}


def clamp(v, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 0.0
    return max(lo, min(hi, v))


def get_lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class SlotManager:
    def __init__(self, max_players=8, preallocate=0):
        self.max_players = max_players
        self.slots = {}
        for i in range(min(preallocate, max_players)):
            self.slots[i] = {
                "pad": vg.VDS4Gamepad(),
                "mode": "ds4",
                "ws": None,
                "persistent": True,
                "name": "",
            }

    def x360_count(self):
        return sum(1 for entry in self.slots.values() if entry["mode"] == "x360")

    def _create_pad(self, mode):
        return vg.VDS4Gamepad() if mode == "ds4" else vg.VX360Gamepad()

    def attach(self, ws, requested_mode="ds4", requested_slot=None, name=""):
        requested_mode = requested_mode if requested_mode in ("ds4", "x360", "auto") else "ds4"

        # Build slot candidate list
        candidates = []
        if isinstance(requested_slot, int) and 0 <= requested_slot < self.max_players:
            candidates.append(requested_slot)
        candidates.extend(i for i in range(self.max_players) if i not in candidates)

        chosen = None
        for idx in candidates:
            entry = self.slots.get(idx)
            if entry is None or entry["ws"] is None:
                chosen = idx
                break

        if chosen is None:
            return None, None, False

        existing = self.slots.get(chosen)
        fallback = False

        # Determine actual mode (enforce 4-pad XInput ceiling)
        if requested_mode == "auto":
            target_mode = "x360" if self.x360_count() < MAX_X360 else "ds4"
        elif requested_mode == "x360":
            current_is_x360 = existing is not None and existing["mode"] == "x360"
            if self.x360_count() < MAX_X360 or current_is_x360:
                target_mode = "x360"
            else:
                target_mode = "ds4"
                fallback = True
        else:
            target_mode = "ds4"

        if existing is not None:
            # Reuse pre-allocated pad if mode matches; otherwise swap device
            if existing["mode"] != target_mode:
                existing["pad"].reset()
                existing["pad"].update()
                del existing["pad"]
                existing["pad"] = self._create_pad(target_mode)
                existing["mode"] = target_mode
            existing["ws"] = ws
            existing["name"] = name
            entry = existing
        else:
            entry = {
                "pad": self._create_pad(target_mode),
                "mode": target_mode,
                "ws": ws,
                "persistent": False,
                "name": name,
            }
            self.slots[chosen] = entry

        entry["pad"].reset()
        entry["pad"].update()
        return chosen, entry["mode"], fallback

    def detach(self, slot_idx, ws):
        entry = self.slots.get(slot_idx)
        if not entry or entry["ws"] is not ws:
            return
        entry["pad"].reset()
        entry["pad"].update()
        entry["ws"] = None
        entry["name"] = ""
        if not entry["persistent"]:
            del self.slots[slot_idx]

    def apply_state(self, slot_idx, msg):
        entry = self.slots.get(slot_idx)
        if not entry:
            return
        pad = entry["pad"]
        mode = entry["mode"]

        buttons = set(msg.get("b", []))
        axes = msg.get("a", [0, 0, 0, 0, 0, 0])
        if len(axes) < 6:
            axes = list(axes) + [0.0] * (6 - len(axes))

        lx = clamp(axes[0], -1.0, 1.0)
        ly = clamp(axes[1], -1.0, 1.0)
        rx = clamp(axes[2], -1.0, 1.0)
        ry = clamp(axes[3], -1.0, 1.0)
        lt = clamp(axes[4], 0.0, 1.0)
        rt = clamp(axes[5], 0.0, 1.0)

        if "lt" in buttons:
            lt = 1.0
        if "rt" in buttons:
            rt = 1.0

        pad.reset()
        pad.left_joystick_float(x_value_float=lx, y_value_float=ly)
        pad.right_joystick_float(x_value_float=rx, y_value_float=ry)
        pad.left_trigger_float(value_float=lt)
        pad.right_trigger_float(value_float=rt)

        if mode == "ds4":
            for b in buttons:
                if b in DS4_BUTTONS:
                    pad.press_button(DS4_BUTTONS[b])
                elif b in DS4_SPECIAL:
                    pad.press_special_button(DS4_SPECIAL[b])
            if lt > 0.1:
                pad.press_button(vg.DS4_BUTTONS.DS4_BUTTON_TRIGGER_LEFT)
            if rt > 0.1:
                pad.press_button(vg.DS4_BUTTONS.DS4_BUTTON_TRIGGER_RIGHT)

            dx = (1 if "right" in buttons else 0) - (1 if "left" in buttons else 0)
            dy = (1 if "up" in buttons else 0) - (1 if "down" in buttons else 0)
            pad.directional_pad(DS4_DPAD_LOOKUP[(dx, dy)])
        else:
            for b in buttons:
                if b in X360_BUTTONS:
                    pad.press_button(X360_BUTTONS[b])

        pad.update()

    def status_payload(self):
        out = []
        for i in range(self.max_players):
            e = self.slots.get(i)
            out.append(
                {
                    "slot": i + 1,
                    "connected": bool(e and e["ws"] is not None),
                    "plugged": e is not None,
                    "persistent": bool(e and e["persistent"]),
                    "mode": e["mode"] if e else None,
                    "name": e["name"] if e else "",
                }
            )
        return out


HOST_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>PadBridge Host</title>
<style>
  body { margin:0; padding:28px; background:#0d1117; color:#e6edf3; font-family:system-ui,sans-serif; }
  .wrap { max-width:920px; margin:0 auto; display:grid; grid-template-columns:280px 1fr; gap:24px; align-items:start; }
  .card { background:#161b22; border:1px solid #30363d; border-radius:14px; padding:18px; }
  h1 { margin:0 0 8px; font-size:22px; }
  .url { font-family:monospace; font-size:13px; color:#58a6ff; word-break:break-all; }
  .qr { width:240px; height:240px; border-radius:10px; background:#fff; display:block; margin:12px auto; }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(170px,1fr)); gap:10px; margin-top:12px; }
  .slot { padding:12px; border-radius:10px; border:1px solid #30363d; background:#0d1117; }
  .slot.on { border-color:#2ea043; background:#0f2417; }
  .slot.plugged:not(.on) { border-color:#9e6a03; }
  .badge { font-size:11px; padding:2px 7px; border-radius:99px; background:#30363d; text-transform:uppercase; }
  .on .badge { background:#238636; }
  button { margin-top:10px; padding:8px 12px; border-radius:8px; border:1px solid #30363d; background:#21262d; color:#e6edf3; cursor:pointer; }
  button:hover { background:#30363d; }
</style></head><body>
<div class="wrap">
  <div class="card" style="text-align:center">
    <h1>Scan to Play</h1>
    <img class="qr" src="/qr?data=__ENCODED_URL__" alt="Connect QR">
    <div class="url">__RAW_URL__</div>
    <button onclick="prealloc()">Pre-plug All DS4 Slots</button>
  </div>
  <div class="card">
    <h1>Controllers (<span id="count">0</span> / __MAX_PLAYERS__)</h1>
    <div style="font-size:13px;color:#8b949e">DS4 mode supports 8+ controllers simultaneously in Switch emulators &amp; SDL games. Xbox 360 is capped at 4 by Windows XInput.</div>
    <div id="slots" class="grid"></div>
  </div>
</div>
<script>
async function refresh() {
  const res = await fetch('/api/status');
  const data = await res.json();
  document.getElementById('count').textContent = data.slots.filter(s => s.connected).length;
  document.getElementById('slots').innerHTML = data.slots.map(s => `
    <div class="slot ${s.connected ? 'on' : ''} ${s.plugged ? 'plugged' : ''}">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <strong>Player ${s.slot}</strong>
        <span class="badge">${s.mode || 'free'}</span>
      </div>
      <div style="font-size:12px;color:#8b949e;margin-top:6px">
        ${s.connected ? (s.name || 'Phone Connected') : (s.plugged ? 'Virtual Pad Ready' : 'Empty Slot')}
      </div>
    </div>`).join('');
}
async function prealloc() {
  await fetch('/api/preallocate', { method: 'POST' });
  refresh();
}
refresh();
setInterval(refresh, 1000);
</script></body></html>"""


def make_app(manager: SlotManager, pair_url: str):
    app = web.Application()

    async def index(_request):
        return web.FileResponse(BASE_DIR / "index.html")

    async def host_page(_request):
        html = (
            HOST_HTML.replace("__RAW_URL__", pair_url)
            .replace("__ENCODED_URL__", quote(pair_url, safe=""))
            .replace("__MAX_PLAYERS__", str(manager.max_players))
        )
        return web.Response(text=html, content_type="text/html")

    async def qr_svg(request):
        data = request.query.get("data", pair_url)
        qr = qrcode.QRCode(
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=8,
            border=2,
            image_factory=qrcode.image.svg.SvgPathFillImage,
        )
        qr.add_data(data)
        qr.make(fit=True)
        svg_bytes = qr.make_image().to_string()
        return web.Response(body=svg_bytes, content_type="image/svg+xml")

    async def api_status(_request):
        return web.json_response({"max_players": manager.max_players, "slots": manager.status_payload()})

    async def api_preallocate(_request):
        for i in range(manager.max_players):
            if i not in manager.slots:
                manager.slots[i] = {
                    "pad": vg.VDS4Gamepad(),
                    "mode": "ds4",
                    "ws": None,
                    "persistent": True,
                    "name": "",
                }
            else:
                manager.slots[i]["persistent"] = True
        return web.json_response({"ok": True})

    async def ws_handler(request):
        ws = web.WebSocketResponse(heartbeat=15)
        await ws.prepare(request)
        assigned_slot = None
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(msg.data)
                except json.JSONDecodeError:
                    continue

                t = data.get("t")
                if t == "s" and assigned_slot is not None:
                    manager.apply_state(assigned_slot, data)
                elif t == "hello":
                    if assigned_slot is not None:
                        manager.detach(assigned_slot, ws)
                        assigned_slot = None
                    req_slot = data.get("slot")
                    req_mode = data.get("mode", "ds4")
                    name = str(data.get("name", ""))[:24]
                    slot_idx, actual_mode, fallback = manager.attach(ws, req_mode, req_slot, name)
                    if slot_idx is None:
                        await ws.send_json({"t": "err", "msg": "All controller slots are full"})
                    else:
                        assigned_slot = slot_idx
                        print(f"[+] Player {slot_idx + 1} connected ({actual_mode.upper()})")
                        await ws.send_json(
                            {
                                "t": "assigned",
                                "slot": slot_idx,
                                "mode": actual_mode,
                                "max_players": manager.max_players,
                                "fallback": fallback,
                            }
                        )
        finally:
            if assigned_slot is not None:
                print(f"[-] Player {assigned_slot + 1} disconnected")
                manager.detach(assigned_slot, ws)
        return ws

    app.router.add_get("/", index)
    app.router.add_get("/host", host_page)
    app.router.add_get("/qr", qr_svg)
    app.router.add_get("/api/status", api_status)
    app.router.add_post("/api/preallocate", api_preallocate)
    app.router.add_get("/ws", ws_handler)
    return app


def main():
    parser = argparse.ArgumentParser(description="PadBridge multi-controller server")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--ip", type=str, default="", help="Override LAN IP shown in QR")
    parser.add_argument("--max-players", type=int, default=8, help="Max simultaneous controllers (default: 8)")
    parser.add_argument("--preallocate", type=int, default=0, help="Pre-plug N virtual DS4 pads on startup")
    args = parser.parse_args()

    lan_ip = args.ip or get_lan_ip()
    pair_url = f"http://{lan_ip}:{args.port}/"
    manager = SlotManager(max_players=args.max_players, preallocate=args.preallocate)

    print("\n=== PadBridge Running ===")
    print(f"Phone URL:      {pair_url}")
    print(f"PC Host Screen: http://localhost:{args.port}/host")
    print(f"Max Players:    {args.max_players} (Pre-allocated DS4: {args.preallocate})\n")

    qr = qrcode.QRCode(border=1)
    qr.add_data(pair_url)
    qr.print_ascii(invert=True)

    app = make_app(manager, pair_url)
    web.run_app(app, host="0.0.0.0", port=args.port, print=None)


if __name__ == "__main__":
    main()
