"""
webserver.py — Lightweight HTTP server + REST API for Pico LED Controller

Serves a control panel at / and accepts JSON commands at /api.
Designed for MicroPython on Raspberry Pi Pico W.

Memory-conscious: HTML is served as a small static string. API uses JSON.
"""

import socket
import json
import time
import gc

# ── HTML Control Panel (embedded to avoid file reads) ──────────────────────

HTML_PAGE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pico LED Controller</title>
<style>
*{box-sizing:border-box;font-family:sans-serif}
body{margin:0;padding:1rem;background:#111;color:#eee;max-width:480px;margin:auto}
h1{text-align:center;color:#0af}
.btn{width:100%;padding:0.8rem;margin:0.3rem 0;border:none;border-radius:6px;font-size:1rem;cursor:pointer;background:#222;color:#fff}
.btn:hover{background:#333}
.btn.on{background:#0af;color:#000}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:0.5rem;margin:0.5rem 0}
.cpick{width:100%;height:2.5rem;border:none;border-radius:6px}
input[type="range"]{width:100%}
label{display:block;margin-top:0.5rem;color:#aaa;font-size:0.85rem}
#status{text-align:center;color:#888;font-size:0.85rem;margin-top:1rem}
#matrix{display:grid;grid-template-columns:repeat(8,1fr);gap:2px;margin:1rem 0}
#matrix div{aspect-ratio:1;border-radius:3px;background:#222;cursor:pointer}
</style>
</head>
<body>
<h1>🎛️ Pico LED</h1>

<label>Pattern</label>
<div class="grid" id="patterns"></div>

<label>Color</label>
<input type="color" class="cpick" id="color" value="#ff0080">

<label>Brightness</label>
<input type="range" id="bright" min="0" max="100" value="30">

<div class="grid">
<button class="btn" onclick="send('fill')">FILL</button>
<button class="btn" onclick="send('clear')">CLEAR</button>
<button class="btn" onclick="send('show')">SHOW</button>
</div>

<label>Pixel Matrix (click to toggle)</label>
<div id="matrix"></div>

<p id="status">Ready</p>

<script>
const PATTERNS = ['pulse','rainbow','scanner','sparkle','plasma','comet','fire','wipe','chase','running'];
let pixelState = {};

// Build pattern buttons
const patDiv = document.getElementById('patterns');
PATTERNS.forEach(p => {
  const b = document.createElement('button');
  b.className = 'btn';
  b.textContent = p;
  b.onclick = () => api('pattern',{name:p});
  patDiv.appendChild(b);
});

// Build matrix grid
const mx = document.getElementById('matrix');
for(let y=0; y<8; y++){
  for(let x=0; x<8; x++){
    const d = document.createElement('div');
    d.dataset.x = x; d.dataset.y = y;
    d.onclick = () => togglePixel(x,y,d);
    mx.appendChild(d);
  }
}

function togglePixel(x,y,el){
  const key = x+','+y;
  const c = document.getElementById('color').value;
  const rgb = hexToRgb(c);
  if(pixelState[key]){
    delete pixelState[key];
    el.style.background = '#222';
    api('set',{x,y,r:0,g:0,b:0});
  } else {
    pixelState[key] = rgb;
    el.style.background = c;
    api('set',{x,y,r:rgb.r,g:rgb.g,b:rgb.b});
  }
}

function hexToRgb(hex){
  const n = parseInt(hex.slice(1),16);
  return {r:(n>>16)&255,g:(n>>8)&255,b:n&255};
}

function send(cmd){
  if(cmd === 'fill'){
    const c = hexToRgb(document.getElementById('color').value);
    api('fill',{r:c.r,g:c.g,b:c.b});
  } else if(cmd === 'clear'){
    api('clear',{});
    document.querySelectorAll('#matrix div').forEach(d=>d.style.background='#222');
    pixelState = {};
  } else if(cmd === 'show'){
    api('show',{});
  }
}

document.getElementById('bright').addEventListener('input', e => {
  api('brightness',{value: e.target.value / 100});
});

async function api(action, payload){
  payload.action = action;
  try{
    const r = await fetch('/api', {method:'POST', body:JSON.stringify(payload)});
    const j = await r.json();
    document.getElementById('status').textContent = j.ok ? 'OK: '+action : 'ERR: '+j.error;
  } catch(e){
    document.getElementById('status').textContent = 'ERR: '+e.message;
  }
}
</script>
</body>
</html>"""

# ── API Response Helpers ──────────────────────────────────────────────────

def _json_response(obj, status="200 OK"):
    body = json.dumps(obj)
    return (
        f"HTTP/1.1 {status}\r\n"
        f"Content-Type: application/json\r\n"
        f"Content-Length: {len(body)}\r\n"
        f"Connection: close\r\n\r\n"
        f"{body}"
    )

def _html_response(html, status="200 OK"):
    return (
        f"HTTP/1.1 {status}\r\n"
        f"Content-Type: text/html\r\n"
        f"Content-Length: {len(html)}\r\n"
        f"Connection: close\r\n\r\n"
        f"{html}"
    )

def _text_response(text, status="200 OK"):
    return (
        f"HTTP/1.1 {status}\r\n"
        f"Content-Type: text/plain\r\n"
        f"Content-Length: {len(text)}\r\n"
        f"Connection: close\r\n\r\n"
        f"{text}"
    )

# ── Server ────────────────────────────────────────────────────────────────

class LEDWebServer:
    """
    Simple cooperative HTTP server for MicroPython.
    Call handle_request() in your main loop, or use run_blocking().
    """

    def __init__(self, grid, port=80):
        self.grid = grid
        self.port = port
        self.sock = None
        self._running = False

    def start(self):
        """Bind and listen. Does not block."""
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("0.0.0.0", self.port))
        self.sock.listen(1)
        self.sock.setblocking(False)
        self._running = True
        print(f"Web server listening on port {self.port}")

    def stop(self):
        self._running = False
        if self.sock:
            self.sock.close()
            self.sock = None

    def handle_request(self, timeout_ms=10):
        """
        Non-blocking check for one HTTP request.
        Call this regularly from your main loop.
        Returns True if a request was handled.
        """
        if not self._running or not self.sock:
            return False

        self.sock.settimeout(timeout_ms / 1000.0)
        try:
            conn, addr = self.sock.accept()
        except OSError:
            return False

        try:
            conn.settimeout(2.0)
            data = conn.recv(1024)
            if not data:
                conn.close()
                return False

            request = data.decode("utf-8", "ignore")
            response = self._route(request)
            conn.sendall(response.encode("utf-8", "ignore"))
        except Exception as e:
            print("HTTP error:", e)
        finally:
            conn.close()
        return True

    def run_blocking(self):
        """Simple blocking loop — only use if nothing else needs the CPU."""
        self.start()
        while self._running:
            self.handle_request(timeout_ms=50)
            gc.collect()

    # ── Router ──────────────────────────────────────────────────────────────

    def _route(self, request):
        lines = request.split("\r\n")
        if not lines:
            return _text_response("Bad Request", "400 Bad Request")

        req_line = lines[0]
        parts = req_line.split()
        method = parts[0] if len(parts) > 0 else "GET"
        path = parts[1] if len(parts) > 1 else "/"

        # Parse body (for POST)
        body = ""
        if "\r\n\r\n" in request:
            body = request.split("\r\n\r\n", 1)[1]

        try:
            if method == "GET" and path == "/":
                return _html_response(HTML_PAGE)

            if method == "POST" and path == "/api":
                return self._api(body)

            if method == "GET" and path == "/api/status":
                return _json_response({
                    "ok": True,
                    "pixels": self.grid.num_pixels,
                    "width": self.grid.width,
                    "height": self.grid.height,
                    "brightness": self.grid.brightness,
                })

            return _text_response("Not Found", "404 Not Found")

        except Exception as e:
            return _json_response({"ok": False, "error": str(e)}, "500 Internal Server Error")

    # ── API Handlers ────────────────────────────────────────────────────────

    def _api(self, body):
        try:
            data = json.loads(body) if body else {}
        except Exception:
            return _json_response({"ok": False, "error": "Invalid JSON"}, "400 Bad Request")

        action = data.get("action", "")
        grid = self.grid

        # Pixel set
        if action == "set":
            x = int(data.get("x", 0))
            y = int(data.get("y", 0))
            r = int(data.get("r", 0))
            g = int(data.get("g", 0))
            b = int(data.get("b", 0))
            grid.set_pixel(x, y, (r, g, b))
            return _json_response({"ok": True})

        # Fill all
        if action == "fill":
            r = int(data.get("r", 0))
            g = int(data.get("g", 0))
            b = int(data.get("b", 0))
            grid.fill((r, g, b))
            return _json_response({"ok": True})

        # Clear
        if action == "clear":
            grid.clear()
            return _json_response({"ok": True})

        # Show
        if action == "show":
            grid.show()
            return _json_response({"ok": True})

        # Brightness
        if action == "brightness":
            v = float(data.get("value", 1.0))
            grid.set_brightness(v)
            return _json_response({"ok": True, "brightness": grid.brightness})

        # Pattern trigger (runs once, returns immediately)
        if action == "pattern":
            name = data.get("name", "").lower()
            from patterns import (
                pulse, rainbow_cycle, scanner, sparkle,
                plasma, fire_effect, comet, color_wipe,
                theater_chase, running_lights,
            )
            pat_map = {
                "pulse": pulse,
                "rainbow": rainbow_cycle,
                "scanner": scanner,
                "sparkle": sparkle,
                "plasma": plasma,
                "comet": comet,
                "fire": fire_effect,
                "wipe": color_wipe,
                "chase": theater_chase,
                "running": running_lights,
            }
            if name in pat_map:
                # Patterns are blocking; we can't return until done.
                # For a web API, we should probably not block.
                # But for simplicity on Pico, we run it.
                # Consider making patterns non-blocking in a real app.
                pat_map[name](grid)
                return _json_response({"ok": True, "pattern": name})
            return _json_response({"ok": False, "error": f"Unknown pattern: {name}"})

        return _json_response({"ok": False, "error": f"Unknown action: {action}"})
