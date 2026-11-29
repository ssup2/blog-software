#!/usr/bin/env python3
"""OpenSandbox 시리즈 다이어그램 초안 생성기 — ssup2 블로그 흑백 스타일."""
import os, subprocess

BASE = "/Users/ssup/workspace/git/blog-software/content/docs/theory-analysis"
FONT = "Helvetica, Arial, sans-serif"
FS = 17  # base font size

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

    def line(self, pts, dashed=True):
        d = "M" + " L".join(f"{x},{y}" for x, y in pts)
        dash = ' stroke-dasharray="9,7"' if dashed else ""
        self.el.append(f'<path d="{d}" fill="none" stroke="black" stroke-width="1.8"{dash}/>')

    def user(self, cx, cy, label="User"):
        self.el.append(f'<circle cx="{cx}" cy="{cy}" r="13" fill="white" stroke="black" stroke-width="2"/>')
        self.el.append(f'<path d="M{cx-20},{cy+42} Q{cx},{cy+12} {cx+20},{cy+42}" fill="white" stroke="black" stroke-width="2"/>')
        self.text(cx, cy + 58, label)

    def save(self, path, png_w=1390):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">'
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


# ---------------------------------------------------------------- 1. architecture
d = D(1400, 780)
d.user(70, 60)
d.box(30, 150, 110, 60, ["Client", "(SDK)"])
# control plane ns
d.box(200, 30, 640, 700, None, dashed=True, r=14)
d.group_label(215, 40, "Control Plane Namespace", bold=True)
d.box(240, 120, 180, 70, ["OpenSandbox", ("Server Deploy", True)])
d.box(240, 260, 180, 70, ["OpenSandbox", ("Controller Deploy", True)])
d.box(240, 420, 180, 70, ["Ingress", ("Gateway Deploy", True)])
d.box(240, 560, 180, 70, ["Node Agent", ("DaemonSet", True)])
d.box(530, 120, 230, 70, ["config.toml", ("ConfigMap", True)])
d.box(530, 260, 230, 70, ["BatchSandbox / Pool", ("Custom Resource", True)])
d.box(530, 420, 230, 110, ["Fast Sandbox", "Control Plane", "(FastPath gRPC)"])
d.box(530, 625, 230, 60, ["OpenSandbox CRD,", "RBAC (base)"])
# workload ns
d.box(880, 30, 490, 700, None, dashed=True, r=14)
d.group_label(895, 40, "Sandbox Workload Namespace", bold=True)
sp = d.box(920, 120, 410, 260, None)
d.group_label(935, 130, "Sandbox Pod", bold=True)
d.box(950, 170, 150, 60, ["execd", "(Init, PID 1)"])
d.box(1140, 170, 160, 60, ["User", "Container"])
d.box(950, 280, 350, 70, ["Egress Sidecar", "(DNS Proxy + nftables)"])
d.box(920, 480, 410, 90, ["Sandbox Pod ...", "(BatchSandbox 단위로 생성)"], dashed=False)
# arrows
d.arrow([(140, 180), (240, 165)], label="REST API", ly=158)
d.arrow([(420, 155), (530, 155)])
d.arrow([(330, 190), (330, 230), (460, 230), (460, 278), (530, 278)], label="CR 생성", lx=398, ly=218)
d.arrow([(420, 312), (530, 312)], both=True)
d.text(475, 348, "Watch/Reconcile", fs=FS-2)
d.arrow([(760, 295), (920, 295)], label="Create Pod", ly=282)
d.arrow([(420, 175), (500, 175), (500, 445), (530, 445)], label="templateId", lx=500, ly=392)
d.arrow([(140, 200), (170, 200), (170, 455), (240, 455)])
d.arrow([(420, 470), (465, 470), (465, 555), (860, 555), (860, 200), (950, 200)], label="Exec/File API", lx=662, ly=542)
d.arrow([(420, 440), (460, 440), (460, 408), (1352, 408), (1352, 200), (1300, 200)], label="Endpoint 접근 (User HTTP Server)", lx=930, ly=396)
d.arrow([(420, 595), (880, 595)], label="Container Log 수집", lx=650, ly=582, dashed=True)
d.save(f"{BASE}/opensandbox-architecture/images/opensandbox-architecture.png")

# ---------------------------------------------------------------- 2. execution paths
d = D(1400, 700)
d.box(40, 280, 170, 90, ["OpenSandbox", ("Server", True)])
d.text(125, 395, "경로 선택", fs=15)
d.text(125, 417, "workload_provider /", fs=14)
d.text(125, 436, "templateId", fs=14)
# path 1
d.box(330, 40, 1020, 180, None, dashed=True)
d.group_label(345, 50, "BatchSandbox Provider (기본)", bold=True)
d.box(380, 100, 210, 70, ["BatchSandbox", ("Custom Resource", True)])
d.box(670, 100, 210, 70, ["OpenSandbox", ("Controller", True)])
d.box(960, 100, 300, 70, ["Sandbox Pod", "(execd + Egress Sidecar)"])
d.arrow([(590, 135), (670, 135)])
d.arrow([(880, 135), (960, 135)])
# path 2
d.box(330, 250, 1020, 180, None, dashed=True)
d.group_label(345, 260, "agent-sandbox Provider", bold=True)
d.box(380, 310, 210, 70, ["Sandbox", "(agents.x-k8s.io)", ("Custom Resource", True)])
d.box(670, 310, 210, 70, ["agent-sandbox", ("Controller", True)])
d.box(960, 310, 300, 70, ["Sandbox Pod"])
d.arrow([(590, 345), (670, 345)])
d.arrow([(880, 345), (960, 345)])
# path 3
d.box(330, 460, 1020, 200, None, dashed=True)
d.group_label(345, 470, "Fast Sandbox (Provider와 병행)", bold=True)
d.box(380, 530, 210, 80, ["FastPath", "(gRPC)"])
fl = d.box(670, 515, 590, 120, None)
d.group_label(685, 525, "Fastlet Pod (KVM Node)", bold=True)
d.box(700, 560, 150, 55, ["MicroVM A"])
d.box(880, 560, 150, 55, ["MicroVM B"])
d.box(1060, 560, 150, 55, ["MicroVM ..."])
d.arrow([(590, 570), (670, 570)])
d.text(485, 635, "Snapshot 복원", fs=14)
# selection arrows
d.arrow([(210, 300), (280, 300), (280, 135), (380, 135)])
d.text(245, 78, "workload_provider =", fs=14)
d.text(245, 97, '"batchsandbox"', fs=14)
d.arrow([(210, 325), (305, 325), (305, 345), (380, 345)])
d.text(248, 236, '"agent-sandbox"', fs=14)
d.text(248, 300, "(Server당 하나, 배타)", fs=12)
d.arrow([(210, 350), (255, 350), (255, 570), (380, 570)], label="templateId 요청", lx=258, ly=492)
d.save(f"{BASE}/opensandbox-architecture/images/opensandbox-execution-paths.png")

# ---------------------------------------------------------------- 3. ingress
d = D(1400, 620)
d.user(80, 70)
d.box(300, 60, 220, 80, ["OpenSandbox", ("Server", True)])
d.box(620, 60, 240, 80, ["HMAC Key Ring", ("Secret", True)])
d.box(300, 330, 220, 90, ["Ingress", ("Gateway", True), "(Route Token 검증)"])
d.box(760, 300, 560, 220, None, dashed=True)
d.group_label(775, 310, "Sandbox Workload Namespace", bold=True)
d.box(820, 360, 200, 70, ["Sandbox Pod A"])
d.box(1070, 360, 200, 70, ["Sandbox Pod B"])
d.arrow([(130, 90), (300, 90)], label="1. Create Sandbox", ly=70)
d.arrow([(300, 115), (190, 115), (145, 115)], label="2. Endpoint 반환", lx=212, ly=140)
d.text(218, 160, "(Gateway 주소 + 서명된 Route Token)", fs=13)
d.arrow([(520, 85), (620, 85)], both=True, label="서명 (OSEP-0011)", ly=112)
d.arrow([(740, 140), (740, 230), (410, 230), (410, 330)], label="Key 공유 (검증용)", lx=590, ly=212)
d.arrow([(110, 128), (110, 375), (300, 375)], label="3. 요청 (Token 포함)", lx=115, ly=255)
d.arrow([(520, 390), (820, 390)], label="4. Header/URI Route로 중계", ly=372)
d.arrow([(110, 440), (110, 560), (920, 560), (920, 430)], dashed=True,
        label="direct Mode: Sandbox 주소를 직접 반환", lx=515, ly=545)
d.save(f"{BASE}/opensandbox-architecture/images/opensandbox-ingress.png")

# ---------------------------------------------------------------- 4. egress
d = D(1400, 660)
pod = d.box(60, 60, 820, 540, None)
d.group_label(75, 70, "Sandbox Pod", bold=True)
d.box(100, 130, 240, 80, ["egress-init", ("Init Container", True)])
d.box(470, 130, 370, 80, ["Default-Deny", "nftables Fence"])
sc = d.box(100, 300, 740, 150, None)
d.group_label(115, 310, "Egress Sidecar (DNS Proxy + nftables)", bold=True)
d.box(370, 345, 440, 80, ["선언된 Policy", "(Domain Allow/Deny + IP/CIDR Rule)"])
d.box(100, 500, 240, 80, ["User Container", "(신뢰할 수 없는 Code)"])
d.box(1000, 280, 340, 80, ["외부 목적지", "(허용된 Domain/IP)"])
d.box(1000, 460, 340, 80, ["그 외 목적지"])
d.arrow([(340, 170), (470, 170)], label="1. Workload 시작 전 설치", ly=152)
d.arrow([(655, 300), (655, 210)], label="2. 초기화 완료 후 원자적 교체", lx=655, ly=252)
d.arrow([(220, 500), (220, 450)], label="DNS / TCP", lx=272, ly=476)
d.arrow([(840, 340), (920, 340), (1000, 320)], label="3. Allow", lx=935, ly=312)
d.arrow([(840, 410), (920, 410), (920, 500), (1000, 500)], label="Deny (차단)", lx=930, ly=545)
d.el.append('<line x1="950" y1="470" x2="990" y2="530" stroke="black" stroke-width="3"/>')
d.el.append('<line x1="950" y1="530" x2="990" y2="470" stroke="black" stroke-width="3"/>')
d.text(470, 635, "Bootstrap 순서: Fence 선설치 → Sidecar 초기화 → 교체 (초기화 이전 시간 틈새 차단)", fs=15)
d.save(f"{BASE}/opensandbox-architecture/images/opensandbox-egress.png")

# ---------------------------------------------------------------- 5. batchsandbox flow
d = D(1400, 720)
d.user(70, 60)
d.box(200, 50, 200, 80, ["OpenSandbox", ("Server", True)])
d.box(200, 230, 200, 80, ["BatchSandbox", ("Template", True), ("ConfigMap", True)])
d.box(530, 50, 230, 80, ["BatchSandbox", ("Custom Resource", True)])
d.box(530, 230, 230, 80, ["OpenSandbox", ("Controller", True)])
pod = d.box(880, 50, 470, 560, None)
d.group_label(895, 60, "Sandbox Pod", bold=True)
d.box(920, 110, 180, 70, ["execd", "(Init, PID 1)"])
d.box(1140, 110, 180, 70, ["User", "Container"])
d.box(920, 230, 400, 70, ["egress-init → Egress Sidecar", "(networkPolicy 선언시)"])
d.box(920, 350, 400, 90, ["opensandbox.io/id,", "tenant, expires-at ...", ("Label", True)])
d.box(920, 490, 400, 90, ["PVC Mount", "(volumes 선언시)"])
d.arrow([(120, 80), (200, 80)], label="Create 요청", ly=62)
d.arrow([(400, 90), (530, 90)], label="생성", ly=72)
d.text(462, 110, "(요청을 Template", fs=13)
d.text(462, 128, "위에 Merge)", fs=13)
d.arrow([(300, 230), (300, 130)], label="Pod 골격", lx=350, ly=180)
d.arrow([(645, 130), (645, 230)], both=True, label="Reconcile", lx=700, ly=180)
d.arrow([(760, 270), (880, 270)], label="Pod 생성", ly=252)
d.arrow([(120, 100), (150, 100), (150, 660), (1010, 660), (1010, 610)], dashed=True,
        label="Exec / File API (execd가 처리)", lx=580, ly=645)
d.save(f"{BASE}/opensandbox-batch-sandbox/images/batchsandbox-flow.png")

# ---------------------------------------------------------------- 6. batchsandbox snapshot
d = D(1400, 700)
d.line([(700, 20), (700, 640)])
d.text(360, 45, "Pause", fs=20, bold=True)
d.text(1050, 45, "Resume", fs=20, bold=True)
# pause side
d.box(40, 90, 180, 70, ["Pause API", "요청"])
d.box(300, 90, 180, 70, ["OpenSandbox", ("Controller", True)])
d.box(300, 230, 180, 70, ["SandboxSnapshot", ("Custom Resource", True)])
d.box(40, 370, 440, 120, ["Commit Job (image-committer)", "Rootfs를 OCI Image로 Commit", "(nerdctl)"])
d.box(540, 300, 120, 260, ["OCI", "Registry"])
d.box(40, 560, 440, 70, ["Sandbox Pod 제거 (Compute 반납)"])
d.arrow([(220, 125), (300, 125)])
d.arrow([(390, 160), (390, 230)])
d.arrow([(390, 300), (390, 370)], label="Commit Job 생성", lx=480, ly=335)
d.arrow([(480, 430), (540, 430)], label="Push", ly=412)
d.arrow([(260, 490), (260, 560)])
# resume side
d.box(760, 90, 180, 70, ["Resume API", "요청"])
d.box(1020, 90, 180, 70, ["OpenSandbox", ("Controller", True)])
d.box(760, 250, 440, 90, ["BatchSandbox Template을", "Snapshot Image로 재작성"])
d.box(760, 420, 440, 120, ["Sandbox Pod 재생성", "(sandboxId 유지,", "Filesystem 복원 / Process 재시작)"])
d.arrow([(940, 125), (1020, 125)])
d.arrow([(1110, 160), (1110, 250)])
d.arrow([(980, 340), (980, 420)])
d.arrow([(660, 480), (760, 480)], label="Image Pull", ly=462)
d.text(360, 668, "runc: Rootfs만 / gVisor: 409 거부 / Kata-QEMU: VM Memory 포함", fs=15)
d.save(f"{BASE}/opensandbox-batch-sandbox/images/batchsandbox-snapshot.png")

# ---------------------------------------------------------------- 7. fast-sandbox architecture
d = D(1400, 760)
d.box(40, 60, 190, 80, ["OpenSandbox", ("Server", True)])
d.box(330, 40, 330, 180, None, dashed=True)
d.group_label(345, 50, "Fast Sandbox Control Plane", bold=True)
d.box(360, 90, 270, 110, ["Controller", "+ FastPath (gRPC)", "Reconciler"])
d.box(760, 60, 280, 80, ["SandboxPool / Template /", "Sandbox (sandbox.fast.io)", ("Custom Resource", True)])
# kvm node
nd = d.box(330, 280, 1020, 440, None, dashed=True)
d.group_label(345, 290, "KVM Node  (fast-sandbox.io/firecracker-node=true — Runtime이 자가 라벨링)", bold=True)
d.box(370, 340, 330, 150, ["Firecracker Runtime", ("DaemonSet", True), "(UDS 관리 API /", "Node Readiness Loop)"])
d.box(370, 540, 150, 70, ["DART", "(P2P)"])
d.box(550, 540, 150, 70, ["Janitor"])
fl = d.box(790, 340, 520, 270, None)
d.group_label(805, 350, "Fastlet Pod", bold=True)
d.box(820, 390, 210, 90, ["MicroVM A", "(Firecracker)"])
d.box(1070, 390, 210, 90, ["MicroVM B", "(Firecracker)"])
d.box(820, 510, 460, 70, ["Firecracker Driver → Runtime UDS Socket"])
d.box(790, 650, 520, 50, ["StateRoot (Node Local Cache / Checkpoint)"])
d.arrow([(230, 100), (330, 100)], label="templateId 요청", ly=82)
d.text(272, 120, "(FastPath gRPC)", fs=13)
d.arrow([(660, 100), (760, 100)], both=True, label="Reconcile", ly=82)
d.arrow([(495, 220), (495, 280)], label="Fastlet 스케줄", lx=580, ly=250)
d.arrow([(700, 545), (820, 545)], both=True)
d.arrow([(535, 490), (535, 540)])
d.arrow([(1050, 610), (1050, 650)], both=True)
d.save(f"{BASE}/opensandbox-fast-sandbox/images/fast-sandbox-architecture.png")

# ---------------------------------------------------------------- 8. golden image
d = D(1400, 760)
d.text(320, 40, "Template Build (1회)", fs=19, bold=True)
d.text(1020, 40, "Sandbox 생성 (반복)", fs=19, bold=True)
d.line([(700, 20), (700, 500)])
d.box(40, 80, 220, 80, ["SandboxTemplate", ("Custom Resource", True)])
d.box(40, 230, 280, 150, ["Builder Pod (KVM Node)", "Base Image로 VM 부팅", "→ execd Bake", "→ Snapshot 생성"])
d.box(430, 250, 220, 110, ["Artifact Store", "(S3 호환)", "Snapfiles + Manifest"])
d.arrow([(150, 160), (150, 230)], label="Controller가 생성", lx=250, ly=195)
d.arrow([(320, 305), (430, 305)], label="Publish", ly=287)
# right side
d.box(780, 80, 200, 80, ["Create 요청", "(templateId)"])
d.box(1060, 80, 280, 80, ["Cache 인지 스케줄링", "(Cache 보유 Fastlet 우선)"])
d.box(1060, 230, 280, 100, ["Fastlet StateRoot", "(Node Local Cache)"])
d.box(1060, 400, 280, 80, ["MicroVM 복원 (ms)"])
d.arrow([(980, 120), (1060, 120)])
d.arrow([(1200, 160), (1200, 230)])
d.arrow([(1200, 330), (1200, 400)], label="Local 복원", lx=1268, ly=365)
d.arrow([(650, 280), (1060, 280)], label="Warm Image 선예열 (Fastlet 기동시)", ly=262)
# dart
d.box(40, 560, 1300, 150, None, dashed=True)
d.group_label(55, 570, "DART P2P — Node 추가시 Artifact Store 대신 이웃 Node에서 Block 수신", bold=True)
d.box(120, 610, 300, 70, ["Node A StateRoot", "(Cache 보유)"])
d.box(760, 610, 300, 70, ["Node B StateRoot", "(신규 Node)"])
d.arrow([(420, 645), (760, 645)], label="P2P Block 전송 (DNS Seeding으로 Peer 탐색)", ly=627)
d.save(f"{BASE}/opensandbox-fast-sandbox/images/fast-sandbox-golden-image.png")

# ---------------------------------------------------------------- 9. idle pause wake
d = D(1400, 740)
d.user(70, 60)
d.box(250, 60, 230, 90, ["Ingress", ("Gateway", True), "(Activity 기록 / Wake)"])
d.box(620, 60, 170, 80, ["Redis", "(Activity Key)"])
d.box(880, 60, 230, 80, ["Server Sweeper", "[automation.idle_pause]"])
d.box(880, 260, 230, 80, ["FastPath", "PauseSandbox"])
sb = d.box(250, 420, 860, 150, None)
d.group_label(265, 430, "Fastlet Pod", bold=True)
d.box(290, 470, 330, 80, ["Sandbox MicroVM", "(idlePolicy Opt-In)"])
d.box(700, 470, 380, 80, ["Checkpoint", "(Spill → StateRoot, Node Local)"])
d.box(1180, 420, 180, 150, ["Paused", "(Memory", "보존)"])
d.arrow([(125, 85), (250, 85)], label="요청", ly=67)
d.arrow([(365, 150), (365, 420), (365, 470)], both=True, label="Active: Traffic 중계", lx=372, ly=290)
d.arrow([(480, 95), (620, 95)], label="Activity 기록", ly=77)
d.arrow([(790, 100), (880, 100)], label="주기 확인 (15s)", lx=835, ly=135, fs=13)
d.arrow([(995, 140), (995, 260)], label="Idle Timeout 초과", lx=1090, ly=200)
d.arrow([(995, 340), (995, 420)])
d.arrow([(620, 510), (700, 510)])
d.arrow([(1080, 510), (1180, 510)])
d.arrow([(1270, 570), (1270, 660), (480, 660), (480, 150)], dashed=True,
        label="Wake: 다음 요청 도착 → Gateway가 Parking (기본 5초) + Resume → 복원 후 전달", lx=760, ly=645)
d.save(f"{BASE}/opensandbox-fast-sandbox/images/fast-sandbox-idle-pause-wake.png")

print("done")
