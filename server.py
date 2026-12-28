import argparse
import json
import math
import socket
import struct
import zlib
from pathlib import Path
from urllib.parse import quote

import qrcode
import qrcode.image.svg
import vgamepad as vg
from aiohttp import WSMsgType, web

BASE_DIR = Path(__file__).resolve().parent
LAYOUTS_FILE = BASE_DIR / "layouts.json"
MAX_X360 = 4

BUILTIN_META = [
    ("builtin:full", "Full Pad"),
    ("builtin:quad_kart", "4-Quad Kart"),
    ("builtin:joycon", "Switch / Kart"),
    ("builtin:smash", "Smash / Fight"),
]
BUILTIN_LABELS = dict(BUILTIN_META)

LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#162138"/>
      <stop offset="100%" stop-color="#090e18"/>
    </linearGradient>
    <radialGradient id="glow" cx="50%" cy="46%" r="48%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="180" height="180" rx="40" fill="url(#bg)"/>
  <rect width="180" height="180" rx="40" fill="url(#glow)"/>
  <path d="M74 58 A22 22 0 0 1 106 58" fill="none" stroke="#38bdf8" stroke-width="5.5" stroke-linecap="round"/>
  <path d="M62 47 A38 38 0 0 1 118 47" fill="none" stroke="#38bdf8" stroke-width="5.5" stroke-linecap="round" opacity="0.72"/>
  <path d="M56 72 H124 C135 72 143 80 146 92 L152 121 C154 132 145 141 135 139 C128 137 123 130 119 122 C116 116 111 113 105 113 H75 C69 113 64 116 61 122 C57 130 52 137 45 139 C35 141 26 132 28 121 L34 92 C37 80 45 72 56 72 Z" fill="#f1f5f9"/>
  <rect x="49" y="88" width="24" height="8" rx="3" fill="#0f172a"/>
  <rect x="57" y="80" width="8" height="24" rx="3" fill="#0f172a"/>
  <circle cx="119" cy="83" r="5" fill="#f59e0b"/>
  <circle cx="129" cy="92" r="5" fill="#22c55e"/>
  <circle cx="119" cy="101" r="5" fill="#ef4444"/>
  <circle cx="109" cy="92" r="5" fill="#3b82f6"/>
</svg>"""


def generate_icon_png(size=180):
    """Pure-Python anti-aliased 180x180 PNG icon for iOS Add to Home Screen."""
    px_step = 2.0 / size
    sin_a = math.sin(0.66)
    cos_a = math.cos(0.66)

    def clamp01(x):
        return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)

    def smooth(d):
        t = clamp01(0.5 - d / (px_step * 1.35))
        return t * t * (3.0 - 2.0 * t)

    def smin(a, b, k):
        h = max(k - abs(a - b), 0.0) / k
        return min(a, b) - h * h * k * 0.25

    def sd_rbox(px, py, bx, by, r):
        qx = abs(px) - bx + r
        qy = abs(py) - by + r
        return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r

    def sd_capsule(px, py, ax, ay, bx, by, r):
        pax, pay = px - ax, py - ay
        bax, bay = bx - ax, by - ay
        h = clamp01((pax * bax + pay * bay) / (bax * bax + bay * bay))
        return math.hypot(pax - bax * h, pay - bay * h) - r

    def sd_arc(px, py, cy, radius, thick):
        au = abs(px)
        dv = cy - py
        if cos_a * au > sin_a * dv:
            return math.hypot(au - radius * sin_a, dv - radius * cos_a) - thick
        return abs(math.hypot(au, dv) - radius) - thick

    buttons = (
        (0.32, -0.075, 245, 158, 11),
        (0.425, 0.025, 34, 197, 94),
        (0.32, 0.125, 239, 68, 68),
        (0.215, 0.025, 59, 130, 246),
    )

    rows = bytearray()
    for y in range(size):
        rows.append(0)
        v = ((y + 0.5) / size) * 2.0 - 1.0
        t_bg = (v + 1.0) * 0.5
        base_r = 22.0 + (9.0 - 22.0) * t_bg
        base_g = 33.0 + (14.0 - 33.0) * t_bg
        base_b = 56.0 + (24.0 - 56.0) * t_bg

        for x in range(size):
            u = ((x + 0.5) / size) * 2.0 - 1.0
            glow = clamp01(1.0 - math.hypot(u, v + 0.06) / 0.95)
            glow = glow * glow * 0.24
            r = base_r + (56.0 - base_r) * glow
            g = base_g + (189.0 - base_g) * glow
            b = base_b + (248.0 - base_b) * glow

            a1 = smooth(sd_arc(u, v, -0.22, 0.22, 0.030))
            a2 = smooth(sd_arc(u, v, -0.22, 0.37, 0.030)) * 0.72
            aw = max(a1, a2)
            if aw > 0.0:
                r += (56.0 - r) * aw
                g += (189.0 - g) * aw
                b += (248.0 - b) * aw

            d_mid = sd_rbox(u, v - 0.02, 0.48, 0.21, 0.14)
            d_lg = sd_capsule(u, v, -0.39, 0.04, -0.54, 0.39, 0.165)
            d_rg = sd_capsule(u, v, 0.39, 0.04, 0.54, 0.39, 0.165)
            d_body = smin(d_mid, min(d_lg, d_rg), 0.13)
            ab = smooth(d_body)
            if ab > 0.0:
                shade = 243.0 - max(0.0, v + 0.15) * 18.0
                r += (shade - r) * ab
                g += ((shade + 3.0) - g) * ab
                b += ((shade + 8.0) - b) * ab

                du, dv = u + 0.32, v - 0.025
                d_dp = min(sd_rbox(du, dv, 0.13, 0.042, 0.016), sd_rbox(du, dv, 0.042, 0.13, 0.016))
                ad = smooth(d_dp) * ab
                if ad > 0.0:
                    r += (15.0 - r) * ad
                    g += (23.0 - g) * ad
                    b += (42.0 - b) * ad

                for bx, by, cr, cg, cb in buttons:
                    af = smooth(math.hypot(u - bx, v - by) - 0.052) * ab
                    if af > 0.0:
                        r += (cr - r) * af
                        g += (cg - g) * af
                        b += (cb - b) * af

            rows.append(int(max(0, min(255, r))))
            rows.append(int(max(0, min(255, g))))
            rows.append(int(max(0, min(255, b))))

    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b"")


ICON_PNG_BYTES = generate_icon_png(180)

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


def load_pc_presets():
    if not LAYOUTS_FILE.exists():
        return {}
    try:
        data = json.loads(LAYOUTS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): v for k, v in data.items() if isinstance(v, list)}
    except (OSError, json.JSONDecodeError):
        pass
    return {}


def save_pc_presets(presets: dict):
    LAYOUTS_FILE.write_text(json.dumps(presets, indent=2), encoding="utf-8")


class SlotManager:
    def __init__(self, max_players=8, preallocate=0):
        self.max_players = max_players
        self.driver_mode = "ds4"
        self.slots = {}
        for i in range(min(preallocate, max_players)):
            self.slots[i] = {
                "pad": vg.VDS4Gamepad(),
                "mode": "ds4",
                "ws": None,
                "cid": "",
                "persistent": True,
                "name": "",
            }

    def x360_count(self):
        return sum(1 for entry in self.slots.values() if entry["mode"] == "x360")

    def _create_pad(self, mode):
        return vg.VDS4Gamepad() if mode == "ds4" else vg.VX360Gamepad()

    def set_driver_mode(self, mode):
        if mode not in ("ds4", "x360", "auto"):
            return []
        self.driver_mode = mode
        updated = []
        x_used = 0
        ordered = sorted(self.slots.keys(), key=lambda i: (0 if self.slots[i]["ws"] is not None else 1, i))
        for idx in ordered:
            entry = self.slots[idx]
            target = "ds4" if mode == "ds4" else ("x360" if x_used < MAX_X360 else "ds4")
            if target == "x360":
                x_used += 1
            if entry["mode"] != target:
                entry["pad"].reset()
                entry["pad"].update()
                del entry["pad"]
                entry["pad"] = self._create_pad(target)
                entry["mode"] = target
            if entry["ws"] is not None:
                updated.append((idx, entry))
        return updated

    def find_by_cid(self, cid, exclude_ws=None):
        if not cid:
            return None, None
        for idx, entry in list(self.slots.items()):
            if entry["cid"] == cid and entry["ws"] is not None and entry["ws"] is not exclude_ws:
                return idx, entry["ws"]
        return None, None

    def attach(self, ws, requested_slot=None, name="", cid=""):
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
        mode = self.driver_mode

        if mode == "auto":
            target_mode = "x360" if self.x360_count() < MAX_X360 else "ds4"
        elif mode == "x360":
            current_is_x360 = existing is not None and existing["mode"] == "x360"
            if self.x360_count() < MAX_X360 or current_is_x360:
                target_mode = "x360"
            else:
                target_mode = "ds4"
                fallback = True
        else:
            target_mode = "ds4"

        if existing is not None:
            if existing["mode"] != target_mode:
                existing["pad"].reset()
                existing["pad"].update()
                del existing["pad"]
                existing["pad"] = self._create_pad(target_mode)
                existing["mode"] = target_mode
            existing["ws"] = ws
            existing["cid"] = cid
            existing["name"] = name
            entry = existing
        else:
            entry = {
                "pad": self._create_pad(target_mode),
                "mode": target_mode,
                "ws": ws,
                "cid": cid,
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
        entry["cid"] = ""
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
        # DS4 HID Y-axis uses -1.0 = Up, +1.0 = Down (opposite of XInput)
        if mode == "ds4":
            pad.left_joystick_float(x_value_float=lx, y_value_float=-ly)
            pad.right_joystick_float(x_value_float=rx, y_value_float=-ry)
        else:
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
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" type="image/svg+xml" href="/logo.svg">
<title>PadBridge Host</title>
<style>
  * { box-sizing:border-box; }
  body { margin:0; padding:16px; background:#0d1117; color:#e6edf3; font-family:system-ui,sans-serif; }
  .wrap { max-width:960px; margin:0 auto; display:grid; grid-template-columns:245px 1fr; gap:16px; align-items:start; }
  @media (max-width:720px) { .wrap { grid-template-columns:1fr; } }
  .stack { display:flex; flex-direction:column; gap:14px; }
  .card { background:#161b22; border:1px solid #30363d; border-radius:14px; padding:14px; }
  .brand { display:flex; align-items:center; justify-content:center; gap:9px; margin-bottom:8px; }
  .brand img { width:30px; height:30px; border-radius:7px; }
  h1 { margin:0 0 6px; font-size:17px; display:flex; justify-content:space-between; align-items:center; gap:8px; }
  .sub { font-size:12px; color:#8b949e; line-height:1.35; }
  .url { font-family:monospace; font-size:12px; color:#58a6ff; word-break:break-all; }
  .qr { width:190px; height:190px; border-radius:10px; background:#fff; display:block; margin:10px auto; }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(145px,1fr)); gap:8px; margin-top:10px; }
  .slot { padding:10px; border-radius:10px; border:1px solid #262c36; background:#0d1117; }
  .slot.plugged:not(.on) { border-color:#38414e; background:#111720; }
  .slot.on { border-color:#2ea043; background:#0f2417; }
  .badge { font-size:11px; padding:3px 8px; border-radius:99px; background:#262c36; color:#c9d1d9; text-transform:uppercase; font-weight:700; }
  .on .badge { background:#238636; color:#fff; }
  .slot-foot { display:flex; justify-content:space-between; align-items:center; gap:6px; margin-top:6px; font-size:11px; color:#8b949e; }
  .row { display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; align-items:center; }
  .spacer { flex:1; }
  button {
    padding:7px 11px; border-radius:8px; border:1px solid #30363d;
    background:#21262d; color:#e6edf3; cursor:pointer; font-size:12px; font-weight:600;
  }
  button:hover { background:#30363d; }
  button.active { background:#1f6feb; border-color:#58a6ff; color:#fff; }
  button.del, button.danger { border-color:#f85149; color:#ff7b72; }
  button.del { padding:5px 8px; }
  button.kick { border-color:#f85149; color:#ff7b72; padding:2px 7px; font-size:10px; }
  .preset-item { display:inline-flex; align-items:center; gap:4px; }
  #msg { font-size:12px; color:#3fb950; min-height:16px; margin-top:8px; }
</style></head><body>
<div class="wrap">
  <div class="card" style="text-align:center">
    <div class="brand">
      <img src="/logo.svg" alt="PadBridge Logo">
      <strong style="font-size:18px">PadBridge</strong>
    </div>
    <img class="qr" src="/qr?data=__ENCODED_URL__" alt="Connect QR">
    <div class="url">__RAW_URL__</div>
  </div>
  <div class="stack">
    <div class="card">
      <h1><span>Quick Layout Switcher</span> <span class="badge" id="activeRoom">Full Pad</span></h1>
      <div class="sub">Clicking a console updates button labels live and auto-matches Xbox / DS4 drivers.</div>
      <div class="row" id="glyphBtns">
        <button data-g="nintendo">Nintendo</button>
        <button data-g="xbox">Xbox</button>
        <button data-g="ps">PlayStation</button>
      </div>
      <div class="row" id="quickPresets"></div>
      <div id="msg"></div>
    </div>
    <div class="card">
      <h1><span>Controllers</span> <span class="badge" id="countBadge">0 / __MAX_PLAYERS__</span></h1>
      <div class="row" style="margin-top:4px">
        <div id="driverBtns" style="display:flex;flex-wrap:wrap;gap:6px">
          <button data-d="ds4">DS4 (8P+)</button>
          <button data-d="x360">Xbox 360 (4P)</button>
          <button data-d="auto">Auto</button>
        </div>
        <div class="spacer"></div>
        <button onclick="prealloc()" title="Keep 8 virtual DS4 slots plugged in for emulators">Pre-plug 8</button>
        <button class="danger" onclick="unplugAll()" title="Disconnect phones and remove all virtual controllers">Unplug All</button>
      </div>
      <div id="slots" class="grid"></div>
    </div>
  </div>
</div>
<script>
const BUILTIN = __BUILTIN_JSON__;
let selectedGlyphs = "nintendo";
let selectedDriver = "ds4";
let currentRoomKey = "builtin:full";
let currentRoomLabel = "Full Pad";

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function note(text) {
  const el = document.getElementById('msg');
  el.textContent = text;
  setTimeout(() => { if (el.textContent === text) el.textContent = ''; }, 2400);
}
function renderGlyphBtns() {
  document.querySelectorAll('#glyphBtns button').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.g === selectedGlyphs);
  });
}
function renderDriverBtns() {
  document.querySelectorAll('#driverBtns button').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.d === selectedDriver);
  });
}

async function setDriverMode(mode, silent = false) {
  selectedDriver = mode;
  renderDriverBtns();
  const res = await fetch('/api/driver-mode', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode })
  });
  if (res.ok && !silent) {
    note('Virtual controller driver set to ' + mode.toUpperCase());
    refresh();
  }
}

document.querySelectorAll('#glyphBtns button').forEach(btn => {
  btn.onclick = async () => {
    selectedGlyphs = btn.dataset.g;
    renderGlyphBtns();
    const targetDriver = selectedGlyphs === 'xbox' ? 'x360' : 'ds4';
    await setDriverMode(targetDriver, true);
    await pushLayout(currentRoomKey, currentRoomLabel);
  };
});

document.querySelectorAll('#driverBtns button').forEach(btn => {
  btn.onclick = () => setDriverMode(btn.dataset.d, false);
});

async function pushLayout(key, label) {
  currentRoomKey = key;
  currentRoomLabel = label;
  const res = await fetch('/api/room-layout', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key, glyphs: selectedGlyphs, label })
  });
  if (res.ok) {
    note('Pushed "' + label + '" (' + selectedGlyphs.toUpperCase() + ') to all phones');
    refresh();
  }
}

async function kickPlayer(slotNum) {
  await fetch('/api/kick', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ slot: slotNum })
  });
  note('Cleared Player ' + slotNum);
  refresh();
}

async function deletePreset(name) {
  if (!confirm('Delete PC preset "' + name + '"?')) return;
  await fetch('/api/layouts?name=' + encodeURIComponent(name), { method: 'DELETE' });
  refresh();
}

async function prealloc() {
  await fetch('/api/preallocate', { method: 'POST' });
  note('Pre-plugged 8 DS4 slots for emulators');
  refresh();
}

async function unplugAll() {
  await fetch('/api/unplug-all', { method: 'POST' });
  note('Unplugged all virtual controllers');
  refresh();
}

async function refresh() {
  const res = await fetch('/api/status');
  const data = await res.json();
  const room = data.room || {};

  if (room.key) currentRoomKey = room.key;
  if (room.label) currentRoomLabel = room.label;
  if (room.glyphs) {
    selectedGlyphs = room.glyphs;
    renderGlyphBtns();
  }
  if (data.driver_mode) {
    selectedDriver = data.driver_mode;
    renderDriverBtns();
  }
  document.getElementById('activeRoom').textContent = (room.label || 'Full Pad') + ' · ' + (room.glyphs || 'nintendo');

  const connectedCount = data.slots.filter(s => s.connected).length;
  const badge = document.getElementById('countBadge');
  badge.textContent = connectedCount + ' / ' + data.max_players + ' Connected';
  badge.style.background = connectedCount > 0 ? '#238636' : '#262c36';
  badge.style.color = connectedCount > 0 ? '#fff' : '#c9d1d9';

  const slotsEl = document.getElementById('slots');
  slotsEl.innerHTML = data.slots.map(s => `
    <div class="slot ${s.connected ? 'on' : ''} ${s.plugged ? 'plugged' : ''}">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <strong>P${s.slot}</strong>
        <span class="badge">${esc(s.mode || 'empty')}</span>
      </div>
      <div class="slot-foot">
        <span>${s.connected ? esc(s.name || 'Connected') : (s.plugged ? 'Ready' : 'Unplugged')}</span>
        ${s.connected ? `<button class="kick" data-kick="${s.slot}">Kick</button>` : ''}
      </div>
    </div>`).join('');
  slotsEl.querySelectorAll('button.kick').forEach(b => {
    b.onclick = () => kickPlayer(parseInt(b.dataset.kick, 10));
  });

  const pcNames = data.preset_names || [];
  const qp = document.getElementById('quickPresets');
  const parts = [];
  for (const name of pcNames) {
    const key = 'pc:' + name;
    const cls = room.key === key ? 'active' : '';
    parts.push(`<span class="preset-item">
      <button class="push-btn ${cls}" data-key="${esc(key)}" data-label="${esc(name)}">★ ${esc(name)}</button>
      <button class="del" data-del="${esc(name)}" title="Delete PC preset">✕</button>
    </span>`);
  }
  for (const [key, label] of BUILTIN) {
    const cls = room.key === key ? 'active' : '';
    parts.push(`<button class="push-btn ${cls}" data-key="${esc(key)}" data-label="${esc(label)}">${esc(label)}</button>`);
  }
  qp.innerHTML = parts.join('');
  qp.querySelectorAll('.push-btn').forEach(b => {
    b.onclick = () => pushLayout(b.dataset.key, b.dataset.label);
  });
  qp.querySelectorAll('button.del').forEach(b => {
    b.onclick = () => deletePreset(b.dataset.del);
  });
}

renderGlyphBtns();
renderDriverBtns();
refresh();
setInterval(refresh, 1500);
</script></body></html>"""


def make_app(manager: SlotManager, pair_url: str):
    app = web.Application()
    connected_ws = set()
    room_state = {
        "pushed": False,
        "key": "builtin:full",
        "glyphs": "nintendo",
        "label": "Full Pad",
        "controls": None,
    }

    async def broadcast(payload: dict):
        for client in list(connected_ws):
            if client.closed:
                connected_ws.discard(client)
                continue
            try:
                await client.send_json(payload)
            except Exception:
                connected_ws.discard(client)

    async def broadcast_presets():
        await broadcast({"t": "presets", "presets": load_pc_presets()})

    async def index(_request):
        return web.FileResponse(BASE_DIR / "index.html")

    async def logo_svg(_request):
        return web.Response(text=LOGO_SVG, content_type="image/svg+xml")

    async def icon_png(_request):
        return web.Response(body=ICON_PNG_BYTES, content_type="image/png")

    async def manifest_json(_request):
        return web.json_response(
            {
                "name": "PadBridge",
                "short_name": "PadBridge",
                "start_url": "/",
                "display": "standalone",
                "background_color": "#0b0f14",
                "theme_color": "#0b0f14",
                "icons": [
                    {"src": "/icon.png", "sizes": "180x180", "type": "image/png"},
                    {"src": "/logo.svg", "sizes": "any", "type": "image/svg+xml"},
                ],
            }
        )

    async def host_page(_request):
        html = (
            HOST_HTML.replace("__RAW_URL__", pair_url)
            .replace("__ENCODED_URL__", quote(pair_url, safe=""))
            .replace("__MAX_PLAYERS__", str(manager.max_players))
            .replace("__BUILTIN_JSON__", json.dumps(BUILTIN_META))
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
        presets = load_pc_presets()
        return web.json_response(
            {
                "max_players": manager.max_players,
                "driver_mode": manager.driver_mode,
                "slots": manager.status_payload(),
                "preset_names": sorted(presets.keys(), key=str.lower),
                "room": {
                    "pushed": room_state["pushed"],
                    "key": room_state["key"],
                    "glyphs": room_state["glyphs"],
                    "label": room_state["label"],
                },
            }
        )

    async def api_driver_mode(request):
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

        mode = body.get("mode", "ds4")
        if mode not in ("ds4", "x360", "auto"):
            return web.json_response({"ok": False, "error": "Invalid driver mode"}, status=400)

        updated = manager.set_driver_mode(mode)
        print(f"[*] Virtual controller driver switched to: {mode.upper()}")
        for idx, entry in updated:
            try:
                await entry["ws"].send_json(
                    {
                        "t": "assigned",
                        "slot": idx,
                        "mode": entry["mode"],
                        "max_players": manager.max_players,
                        "fallback": False,
                    }
                )
            except Exception:
                pass
        return web.json_response({"ok": True, "driver_mode": manager.driver_mode})

    async def api_get_layouts(_request):
        return web.json_response({"presets": load_pc_presets()})

    async def api_save_layout(request):
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

        name = str(body.get("name", "")).strip()[:40]
        controls = body.get("controls")
        if not name:
            return web.json_response({"ok": False, "error": "Preset name is required"}, status=400)
        if not isinstance(controls, list) or not controls:
            return web.json_response({"ok": False, "error": "Controls list cannot be empty"}, status=400)

        presets = load_pc_presets()
        presets[name] = controls
        save_pc_presets(presets)
        print(f"[*] Saved PC preset: {name} ({len(controls)} controls)")
        await broadcast_presets()
        return web.json_response({"ok": True, "name": name, "presets": presets})

    async def api_delete_layout(request):
        name = request.query.get("name", "").strip()
        presets = load_pc_presets()
        if name not in presets:
            return web.json_response({"ok": False, "error": "Preset not found"}, status=404)
        del presets[name]
        save_pc_presets(presets)
        print(f"[*] Deleted PC preset: {name}")
        await broadcast_presets()
        return web.json_response({"ok": True, "presets": presets})

    async def api_set_room_layout(request):
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

        key = str(body.get("key", room_state["key"]))
        glyphs = body.get("glyphs", room_state["glyphs"])
        if glyphs not in ("nintendo", "xbox", "ps"):
            glyphs = "nintendo"

        controls = body.get("controls")
        if key in BUILTIN_LABELS:
            label = BUILTIN_LABELS[key]
            controls = None
        elif key.startswith("pc:"):
            label = key[3:]
            controls = None
        else:
            key = "local:custom"
            label = str(body.get("label", "Custom Layout")).strip()[:40] or "Custom Layout"
            if not isinstance(controls, list) or not controls:
                key = "builtin:full"
                label = BUILTIN_LABELS[key]
                controls = None

        room_state.update(
            {
                "pushed": True,
                "key": key,
                "glyphs": glyphs,
                "label": label,
                "controls": controls,
            }
        )
        print(f"[*] Room layout pushed: {label} ({glyphs})")
        await broadcast({"t": "room_layout", "initial": False, **room_state})
        return web.json_response({"ok": True, "room": {k: room_state[k] for k in ("pushed", "key", "glyphs", "label")}})

    async def api_kick(request):
        try:
            body = await request.json()
            slot_idx = int(body.get("slot")) - 1
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid slot"}, status=400)

        entry = manager.slots.get(slot_idx)
        if entry and entry["ws"] is not None:
            old_ws = entry["ws"]
            manager.detach(slot_idx, old_ws)
            try:
                await old_ws.send_json({"t": "kicked", "msg": "Removed by host"})
                await old_ws.close()
            except Exception:
                pass
            print(f"[x] Kicked Player {slot_idx + 1}")
        return web.json_response({"ok": True})

    async def api_unplug_all(_request):
        for idx in list(manager.slots.keys()):
            entry = manager.slots.get(idx)
            if not entry:
                continue
            old_ws = entry["ws"]
            entry["pad"].reset()
            entry["pad"].update()
            del manager.slots[idx]
            if old_ws is not None:
                try:
                    await old_ws.send_json({"t": "kicked", "msg": "All controllers unplugged"})
                    await old_ws.close()
                except Exception:
                    pass
        print("[x] Unplugged all virtual controllers")
        return web.json_response({"ok": True})

    async def api_preallocate(_request):
        manager.driver_mode = "ds4"
        for i in range(manager.max_players):
            if i not in manager.slots:
                manager.slots[i] = {
                    "pad": vg.VDS4Gamepad(),
                    "mode": "ds4",
                    "ws": None,
                    "cid": "",
                    "persistent": True,
                    "name": "",
                }
            else:
                manager.slots[i]["persistent"] = True
        return web.json_response({"ok": True})

    async def ws_handler(request):
        ws = web.WebSocketResponse(heartbeat=4)
        await ws.prepare(request)
        connected_ws.add(ws)
        assigned_slot = None
        try:
            await ws.send_json({"t": "presets", "presets": load_pc_presets()})
            await ws.send_json({"t": "room_layout", "initial": True, **room_state})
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
                    name = str(data.get("name", ""))[:24]
                    cid = str(data.get("cid", ""))[:48]

                    old_idx, old_ws = manager.find_by_cid(cid, exclude_ws=ws)
                    if old_ws is not None:
                        manager.detach(old_idx, old_ws)
                        try:
                            await old_ws.close()
                        except Exception:
                            pass
                        if req_slot is None:
                            req_slot = old_idx

                    slot_idx, actual_mode, fallback = manager.attach(ws, req_slot, name, cid)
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
            connected_ws.discard(ws)
            if assigned_slot is not None:
                print(f"[-] Player {assigned_slot + 1} disconnected")
                manager.detach(assigned_slot, ws)
        return ws

    app.router.add_get("/", index)
    app.router.add_get("/logo.svg", logo_svg)
    app.router.add_get("/icon.png", icon_png)
    app.router.add_get("/manifest.json", manifest_json)
    app.router.add_get("/host", host_page)
    app.router.add_get("/qr", qr_svg)
    app.router.add_get("/api/status", api_status)
    app.router.add_post("/api/driver-mode", api_driver_mode)
    app.router.add_get("/api/layouts", api_get_layouts)
    app.router.add_post("/api/layouts", api_save_layout)
    app.router.add_delete("/api/layouts", api_delete_layout)
    app.router.add_post("/api/room-layout", api_set_room_layout)
    app.router.add_post("/api/kick", api_kick)
    app.router.add_post("/api/unplug-all", api_unplug_all)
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
    print(f"Saved Presets:  {len(load_pc_presets())} loaded from {LAYOUTS_FILE.name}")
    print(f"Max Players:    {args.max_players} (Pre-allocated DS4: {args.preallocate})\n")

    qr = qrcode.QRCode(border=1)
    qr.add_data(pair_url)
    qr.print_ascii(invert=True)

    app = make_app(manager, pair_url)
    web.run_app(app, host="0.0.0.0", port=args.port, print=None)


if __name__ == "__main__":
    main()
