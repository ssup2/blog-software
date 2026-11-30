#!/usr/bin/env python3
"""Proxied Network 모드 제안 — netns/veth 관점 다이어그램 (hardening 노트용)."""
import os, subprocess

OUT = "/Users/ssup/workspace/git/blog-software/content/docs/theory-analysis/opensandbox-architecture/images/sandbox-netns-proxied.png"
FONT = "Helvetica, Arial, sans-serif"
FS = 17

def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

class D:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.el = []

    def box(self, x, y, w, h, lines, dashed=False, r=10, fs=FS, fill="white"):
        dash = ' stroke-dasharray="7,5"' if dashed else ""
        self.el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="black" stroke-width="1.6"{dash}/>')
        if lines:
            self._text_lines(x + w / 2, y + h / 2, lines, fs, "middle")
        return (x, y, w, h)

    def group_label(self, x, y, text, fs=FS, bold=False, anchor="start"):
        self._text_lines(x, y, [(text, bold)], fs, anchor, baseline="hanging")

    def _text_lines(self, cx, cy, lines, fs, anchor, baseline="middle"):
        norm = []
        for ln in lines:
            norm.append(ln if isinstance(ln, tuple) else (ln, False))
        n = len(norm)
        lh = fs + 5
        if baseline == "middle":
            y0 = cy - (n - 1) * lh / 2
        else:
            y0 = cy + fs
        for i, (txt, bold) in enumerate(norm):
            fw = ' font-weight="bold"' if bold else ""
            self.el.append(
                f'<text x="{cx}" y="{y0 + i * lh}" font-family="{FONT}" font-size="{fs}"'
                f' text-anchor="{anchor}" dominant-baseline="middle"{fw}>{esc(txt)}</text>')

    def text(self, x, y, txt, fs=FS, bold=False, anchor="middle"):
        self._text_lines(x, y, [(txt, bold)], fs, anchor)

    def arrow(self, pts, dashed=False, both=False, label=None, lx=None, ly=None, fs=FS-2):
        d = "M" + " L".join(f"{x},{y}" for x, y in pts)
        dash = ' stroke-dasharray="7,5"' if dashed else ""
        start = ' marker-start="url(#arr_s)"' if both else ""
        self.el.append(f'<path d="{d}" fill="none" stroke="black" stroke-width="1.6"{dash} marker-end="url(#arr)"{start}/>')
        if label:
            self.text(lx if lx is not None else (pts[0][0]+pts[-1][0])/2,
                      ly if ly is not None else (pts[0][1]+pts[-1][1])/2 - 12, label, fs=fs)

    def save(self, path, png_w=1390):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" '
               f'width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">'
               '<defs>'
               '<marker id="arr" markerWidth="11" markerHeight="11" refX="9" refY="4.5" orient="auto">'
               '<path d="M0,0 L9,4.5 L0,9 z" fill="black"/></marker>'
               '<marker id="arr_s" markerWidth="11" markerHeight="11" refX="0" refY="4.5" orient="auto">'
               '<path d="M9,0 L0,4.5 L9,9 z" fill="black"/></marker>'
               '</defs>'
               f'<rect width="{self.w}" height="{self.h}" fill="white"/>'
               + "".join(self.el) + "</svg>")
        svgp = path.replace(".png", ".svg")
        with open(svgp, "w") as f:
            f.write(svg)
        subprocess.run(["rsvg-convert", "-w", str(png_w), "-o", path, svgp], check=True)
        os.remove(svgp)
        print("generated", path)


d = D(1400, 660)

# Sandbox Pod = Pod netns (outer dashed)
d.box(40, 30, 1050, 600, None, dashed=True, r=14)
d.group_label(55, 40, "Sandbox Pod  =  Pod Network Namespace", bold=True)

# Inner netns (left, solid)
d.box(80, 110, 360, 440, None)
d.group_label(95, 120, "Inner Network Namespace (제안)", bold=True)
d.box(110, 170, 300, 110, ["User Process", "(신뢰 불가 Code)", "NET_ADMIN을 가져도", "inner netns에만 영향"])
d.box(160, 420, 200, 70, ["veth0", "(유일한 출구, default route)"])
d.arrow([(260, 280), (260, 420)], label="모든 Egress (강제 라우팅)", lx=262, ly=350)

# veth peer in pod netns
d.box(160, 540, 200, 60, ["veth1", "(Pod netns 측 Peer)"])
d.arrow([(260, 490), (260, 540)], both=True, label="veth pair", lx=310, ly=515)

# egress proxy in pod netns
d.box(560, 440, 280, 110, ["Egress / CV Proxy", "(OpenSandbox Sidecar)", "검사, MITM Header 주입", "내부 CIDR는 Passthrough"])
d.arrow([(360, 570), (700, 570), (700, 550)], label="FORWARD 경로 — Istio 미경유 (excludeInterfaces: veth1 전제)", lx=615, ly=592)

# istio envoy in pod netns
d.box(560, 170, 280, 110, ["Istio Envoy", "(Sidecar)", "OUTPUT Redirect로 캡처"])
d.arrow([(700, 440), (700, 280)], label="재발신 (Locally-Generated)", lx=702, ly=360)

# execd in pod netns
d.box(880, 440, 180, 110, ["execd", "(Init, PID 1)"])
d.arrow([(970, 440), (970, 400), (460, 400), (460, 330), (440, 330)], dashed=True,
        label="Inner netns + veth 생성 (Proxied Network 모드)", lx=700, ly=388)

# external targets
d.box(1170, 150, 190, 80, ["Internal Mesh", "Service (mTLS)"])
d.box(1170, 290, 190, 80, ["External", "(Allowlist 목적지)"])
d.arrow([(840, 200), (1170, 195)], label="내부 (mTLS)", lx=1000, ly=182)
d.arrow([(840, 530), (860, 530), (860, 585), (1120, 585), (1120, 330), (1170, 330)], label="외부 직행 (Istio 비경유 — 범위 분할)", lx=985, ly=570)

d.text(565, 645, "원칙: 경계의 User 쪽에는 집행 요소를 두지 않는다 — 검사/주입/차단은 모두 Pod netns 측에서 수행", fs=FS-2)

d.save(OUT)
