"""Dependency-free local dashboard for the SDN runtime-state contract."""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SDN Campus Dashboard</title><style>
:root{font:14px system-ui,sans-serif;color:#172033;background:#f5f7fb}body{margin:0}header{background:#182a49;color:white;padding:16px 24px;display:flex;justify-content:space-between;align-items:center}main{padding:18px 24px;display:grid;gap:16px;grid-template-columns:2fr 1fr}.card{background:white;border:1px solid #dce2ec;border-radius:10px;padding:14px;box-shadow:0 1px 3px #1223  }.wide{grid-column:1/-1}h1,h2{margin:0 0 10px}h1{font-size:20px}h2{font-size:16px}.pill{padding:4px 9px;border-radius:999px;background:#e7edf7}.ok{color:#087443}.warn{color:#a85c00}.bad{color:#b42318}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:6px;border-bottom:1px solid #edf0f5;font-size:12px}.scroll{max-height:280px;overflow:auto}svg{width:100%;height:430px;background:#fbfcff;border-radius:8px}.link{stroke:#8b98ad;stroke-width:2}.link.congested{stroke:#e78c18;stroke-width:4}.link.severely_congested,.link.failed{stroke:#c52828;stroke-width:4}.switch{fill:#3569b8}.host{fill:#37a66d}.node{stroke:white;stroke-width:2}.label{font-size:11px;text-anchor:middle;fill:#172033}.legend{font-size:12px;color:#546174}
</style></head><body><header><h1>SDN Campus Network</h1><div>Policy: <strong id="policy">unknown</strong> <span id="health" class="pill">waiting</span></div></header>
<main><section class="card wide"><h2>Topology</h2><div class="legend">Blue: switch · Green: host · Orange/red: congestion or failure · utilization is shown on links</div><svg id="topology" viewBox="0 0 1000 430"></svg></section>
<section class="card"><h2>Network summary</h2><div id="summary">Loading…</div></section><section class="card"><h2>Active routes</h2><div class="scroll"><table><thead><tr><th>Source</th><th>Destination</th><th>Path</th><th>Cost</th></tr></thead><tbody id="routes"></tbody></table></div></section>
<section class="card wide"><h2>Link health and utilization</h2><div class="scroll"><table><thead><tr><th>Link</th><th>Capacity</th><th>Utilization</th><th>Health</th><th>Status</th></tr></thead><tbody id="links"></tbody></table></div></section></main>
<script>
const svg=document.getElementById('topology'); const ns='http://www.w3.org/2000/svg';
function esc(v){return String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))}
function render(s){const c=s.network?.counts||{}, policy=s.controller?.active_policy||'unknown'; document.getElementById('policy').textContent=policy[0].toUpperCase()+policy.slice(1); const h=document.getElementById('health'); h.textContent=s.controller?.healthy?'healthy':'unavailable'; h.className='pill '+(s.controller?.healthy?'ok':'bad'); document.getElementById('summary').innerHTML=`<p><b>Switches:</b> ${c.connected_switches??0}/8</p><p><b>Hosts discovered:</b> ${c.discovered_hosts??0}/15</p><p><b>Directed links:</b> ${c.discovered_directed_links??0}/26</p><p><b>Uptime:</b> ${Number(s.controller?.uptime_seconds||0).toFixed(1)} s</p>`; const routes=s.active_paths||[]; document.getElementById('routes').innerHTML=routes.map(r=>`<tr><td>${esc(r.source_ip)}</td><td>${esc(r.destination_ip)}</td><td>${esc(r.path.join(' → '))}</td><td>${Number(r.cost).toFixed(2)}</td></tr>`).join('')||'<tr><td colspan="4">No active routes</td></tr>'; const links=s.network?.links||[]; document.getElementById('links').innerHTML=links.map(l=>{const u=l.smoothed_utilization==null?'stale':(100*Number(l.smoothed_utilization)).toFixed(2)+'%';return `<tr><td>${l.source} → ${l.destination}</td><td>${l.bandwidth_mbps} Mbps</td><td>${u}</td><td>${esc(l.health||'unknown')}</td><td>${l.operational?'up':'down'}</td></tr>`}).join('')||'<tr><td colspan="5">No discovered links</td></tr>'; draw(links,s.network?.switches||[],s.network?.hosts||[])}
function draw(links,switches,hosts){while(svg.firstChild)svg.removeChild(svg.firstChild);const pos={1:[500,75],2:[720,140],3:[700,300],4:[290,140],5:[150,240],6:[280,330],7:[500,350],8:[820,230]};const hp={};hosts.forEach((h,i)=>{const d=h.dpid||4;const base=pos[d]||[500,200];hp[h.name]=[base[0]+(i%3-1)*34,base[1]+70+Math.floor(i/3)*22]}); const line=(x1,y1,x2,y2,cls,title)=>{const e=document.createElementNS(ns,'line');e.setAttribute('x1',x1);e.setAttribute('y1',y1);e.setAttribute('x2',x2);e.setAttribute('y2',y2);e.setAttribute('class',cls);e.setAttribute('title',title);svg.appendChild(e)};links.forEach(l=>{if(!pos[l.source]||!pos[l.destination])return;const u=Number(l.smoothed_utilization||0);const cls='link '+(l.health||'');line(...pos[l.source],...pos[l.destination],cls,`${(u*100).toFixed(1)}%`) });Object.entries(pos).forEach(([d,[x,y]])=>{const e=document.createElementNS(ns,'circle');e.setAttribute('cx',x);e.setAttribute('cy',y);e.setAttribute('r',20);e.setAttribute('class','node switch');svg.appendChild(e);const t=document.createElementNS(ns,'text');t.setAttribute('x',x);t.setAttribute('y',y+4);t.setAttribute('class','label');t.textContent='s'+d;svg.appendChild(t)});Object.entries(hp).forEach(([name,[x,y]])=>{const e=document.createElementNS(ns,'circle');e.setAttribute('cx',x);e.setAttribute('cy',y);e.setAttribute('r',8);e.setAttribute('class','node host');svg.appendChild(e);const t=document.createElementNS(ns,'text');t.setAttribute('x',x);t.setAttribute('y',y+20);t.setAttribute('class','label');t.textContent=name;svg.appendChild(t)})}
async function refresh(){try{const r=await fetch('/api/state?ts='+Date.now());render(await r.json())}catch(e){document.getElementById('health').textContent='state unavailable';document.getElementById('health').className='pill bad'}}refresh();setInterval(refresh,1000);
</script></body></html>"""


class DashboardHandler(BaseHTTPRequestHandler):
    state_path: Path

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/":
            payload, content_type = HTML.encode("utf-8"), "text/html; charset=utf-8"
        elif parsed.path == "/api/state":
            try:
                payload = self.state_path.read_bytes()
            except OSError:
                payload = b'{"controller":{"healthy":false},"network":{"counts":{}}}'
            content_type = "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        return


def serve(state_path: str | Path, host: str = "127.0.0.1", port: int = 8080) -> None:
    DashboardHandler.state_path = Path(state_path).expanduser().resolve()
    server = ThreadingHTTPServer((host, port), DashboardHandler)
    print(f"Dashboard listening at http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", default="results/runtime-state.json")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    serve(args.state, args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
