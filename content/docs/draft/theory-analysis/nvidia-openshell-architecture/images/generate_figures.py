#!/usr/bin/env python3
"""Generate figures for the NVIDIA OpenShell architecture doc.

Style follows the blog's PowerPoint-drawn figures (white background, solid
colored rectangle borders, colored labels, straight arrows).

Usage: python3 generate_figures.py
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle

RED = "#C00000"
NAVY = "#1F4E79"
OLIVE = "#4F6228"
GRAY = "#595959"
LW = 2.2
FS = 13


def new_fig(w, h):
    fig = plt.figure(figsize=(w / 100, h / 100), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.invert_yaxis()
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, color, lines, title=None, fs=FS, align="left", lw=LW,
        ls="-"):
    ax.add_patch(Rectangle((x, y), w, h, fill=False, edgecolor=color,
                           linewidth=lw, linestyle=ls))
    if title is not None:
        ax.text(x + w / 2, y - 10, title, color=color, fontsize=fs + 1,
                ha="center", va="bottom", fontweight="bold")
    if lines:
        tx = x + 12 if align == "left" else x + w / 2
        ha = "left" if align == "left" else "center"
        n = len(lines)
        for i, line in enumerate(lines):
            ty = y + h * (i + 0.5) / n
            ax.text(tx, ty, line, color=color, fontsize=fs, ha=ha, va="center")


def arrow(ax, x1, y1, x2, y2, color, label=None, style="-", fs=FS, lpos=0.5,
          loff=(0, -10), conn=None):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                 mutation_scale=18, linewidth=LW, color=color,
                                 linestyle=style, shrinkA=2, shrinkB=2,
                                 connectionstyle=conn))
    if label:
        lx, ly = x1 + (x2 - x1) * lpos + loff[0], y1 + (y2 - y1) * lpos + loff[1]
        ax.text(lx, ly, label, color=color, fontsize=fs, ha="center", va="center")


def save(fig, name):
    fig.savefig(name, facecolor="white")
    plt.close(fig)
    print(name)


# ---------------------------------------------------------------- Figure 1
# Overall architecture: CLI - Gateway - Supervisor - Workload with the trust
# boundary inside the sandbox and the supervisor-only path to the outside.
def fig_overall():
    fig, ax = new_fig(1240, 660)

    box(ax, 40, 270, 180, 90, GRAY, ["openshell CLI"], title="User",
        align="center")

    box(ax, 330, 160, 310, 300, NAVY, [
        "Sandbox Lifecycle",
        "Policy Store, Policy Prover",
        "Provider Credentials",
        "Compute Driver (kubernetes)",
        "State: sqlite on PVC",
    ], title="Gateway (Control Plane)")

    box(ax, 720, 70, 480, 410, GRAY, [], title="Sandbox")
    box(ax, 745, 140, 185, 230, OLIVE, [
        "OPA Policy Engine",
        "Policy DNS",
        "TLS MITM CA",
        "OCSF Audit Log",
    ], title="Supervisor (Trusted)")

    box(ax, 990, 140, 185, 310, RED, [], title="Workload (Untrusted)")
    box(ax, 1005, 175, 155, 110, RED, [
        "Sandbox Runtime",
        "seccomp Notify",
        "/proc Observe",
    ], align="center")
    box(ax, 1005, 340, 155, 80, RED, ["Agent", "(Child Process)"],
        align="center")
    arrow(ax, 1082, 285, 1082, 340, RED, "exec", loff=(38, 0))

    ax.plot([962, 962], [80, 470], color=GRAY, linewidth=1.6, linestyle="--")
    ax.text(962, 505, "Trust Boundary", color=GRAY, fontsize=FS - 1,
            ha="center", va="center")

    box(ax, 770, 560, 300, 70, GRAY, ["External Network (example.com:443)"],
        align="center")

    arrow(ax, 220, 315, 330, 315, NAVY, "mTLS gRPC", loff=(0, -16))
    arrow(ax, 640, 200, 720, 200, NAVY, "provision", loff=(0, -16))
    arrow(ax, 745, 320, 640, 320, OLIVE, "policy, logs", loff=(5, 28))
    arrow(ax, 1005, 240, 930, 240, RED, "mediate\n:5500", loff=(2, 32))
    arrow(ax, 840, 370, 890, 560, OLIVE, "real connection", lpos=0.55,
          loff=(-85, 30))
    arrow(ax, 1082, 450, 1010, 560, RED, "blocked\n(NetworkPolicy)",
          style="--", lpos=0.5, loff=(90, 10))

    save(fig, "overall-architecture.png")


# ---------------------------------------------------------------- Figure 2
# Kubernetes runtime: every resource one sandbox creates, plus the gateway's
# own resources and the agent-sandbox controller.
def fig_kubernetes_resources():
    fig, ax = new_fig(1400, 1130)

    box(ax, 70, 30, 240, 60, GRAY, ["openshell CLI"], title="User",
        align="center")

    box(ax, 40, 140, 1020, 840, GRAY, [], title="Namespace openshell", ls="--",
        lw=1.6)
    box(ax, 1080, 140, 280, 130, GRAY, [
        "Deployment",
        "agent-sandbox-controller",
    ], title="Namespace agent-sandbox-system", ls="--", lw=1.6,
        align="center", fs=FS - 1)

    # gateway column
    box(ax, 70, 190, 145, 70, GRAY, ["Service", "openshell", "8080, 9090"],
        align="center", fs=FS - 2)
    box(ax, 225, 190, 145, 70, GRAY, ["Service", "openshell-peer", "Headless"],
        align="center", fs=FS - 2)
    box(ax, 70, 310, 300, 90, NAVY, ["Gateway Container 0.1.13"],
        title="Pod openshell-0", align="center")
    ax.text(220, 422, "by StatefulSet openshell", color=NAVY,
            fontsize=FS - 2, ha="center", va="center")
    box(ax, 70, 450, 270, 50, GRAY, ["PVC openshell-data-... (sqlite)"],
        align="center", fs=FS - 1)
    box(ax, 70, 520, 270, 50, GRAY, [
        "ConfigMap openshell-config",
        "gateway.toml",
    ], align="center", fs=FS - 1)
    box(ax, 70, 590, 270, 50, GRAY, [
        "Secret openshell-server-tls",
        "Secret openshell-jwt-keys",
    ], align="center", fs=FS - 1)
    box(ax, 70, 660, 270, 50, GRAY, [
        "Secret openshell-client-tls",
        "CLI mTLS",
    ], align="center", fs=FS - 1)
    box(ax, 70, 730, 270, 50, GRAY, ["NetPol openshell-sandbox-ssh"],
        ls="--", align="center", fs=FS - 1)
    arrow(ax, 140, 90, 140, 190, GRAY, "create, delete\n(mTLS gRPC)",
          loff=(-60, 0))
    arrow(ax, 190, 90, 190, 190, NAVY, "① Ingress: exec, ssh",
          loff=(100, 15))
    arrow(ax, 130, 260, 130, 310, GRAY, None, style="--")
    arrow(ax, 300, 260, 300, 310, GRAY, None, style="--")
    arrow(ax, 130, 450, 130, 400, GRAY, None, style="--")
    arrow(ax, 340, 535, 352, 400, GRAY, None, style="--")
    arrow(ax, 340, 605, 362, 400, GRAY, None, style="--")
    arrow(ax, 340, 675, 368, 400, GRAY, None, style="--")

    # sandbox CR + workspace PVC + bootstrap secret
    box(ax, 460, 190, 300, 110, NAVY, [
        "agents.x-k8s.io/v1beta1",
        "podTemplate, volumeClaimTemplates",
    ], title="Sandbox default--demo", align="center")
    arrow(ax, 370, 330, 460, 260, NAVY, "create", loff=(0, 16))

    box(ax, 460, 325, 300, 50, GRAY, ["PVC workspace-default--demo (2Gi)"],
        align="center")
    box(ax, 790, 325, 240, 50, GRAY, ["Secret os-sandbox-<id>"],
        align="center")

    # pods and the NetworkPolicy boxes their traffic passes through
    box(ax, 410, 500, 230, 140, OLIVE, [
        "supervisor:0.1.13",
        "boundary-role=supervisor",
        "Egress: All",
    ], title="Pod os-supervisor-<id>", align="center")
    ax.text(525, 658, "by Gateway (owner: Sandbox)", color=OLIVE,
            fontsize=FS - 2, ha="center", va="center")

    box(ax, 780, 470, 260, 200, RED, [
        "Workload",
        "init bootstrap, workspace-init",
        "agent (ubuntu:24.04) :5500",
        "boundary-role=workload",
    ], title="Pod default--demo", align="center")
    ax.text(890, 690, "by Sandbox default--demo", color=RED,
            fontsize=FS - 2, ha="center", va="center")

    box(ax, 650, 470, 120, 200, RED, [], ls="--", lw=1.6)
    ax.text(710, 490, "NetPol", color=RED, fontsize=FS - 3, ha="center",
            va="center")
    ax.text(710, 510, "openshell-sandbox-", color=RED, fontsize=FS - 4,
            ha="center", va="center")
    ax.text(710, 528, "workloads", color=RED, fontsize=FS - 4, ha="center",
            va="center")
    ax.text(710, 546, "os-control-<id>", color=RED, fontsize=FS - 4,
            ha="center", va="center")

    box(ax, 260, 800, 140, 80, OLIVE, [], ls="--", lw=1.6)
    ax.text(330, 820, "NetPol", color=OLIVE, fontsize=FS - 3, ha="center",
            va="center")
    ax.text(330, 840, "openshell-sandbox-", color=OLIVE, fontsize=FS - 4,
            ha="center", va="center")
    ax.text(330, 858, "supervisors", color=OLIVE, fontsize=FS - 4,
            ha="center", va="center")

    arrow(ax, 1150, 270, 760, 250, GRAY, "watch", lpos=0.5, loff=(0, -14),
          style="--")
    arrow(ax, 755, 300, 815, 470, GRAY, "create", lpos=0.5, loff=(42, 10))
    arrow(ax, 575, 300, 575, 325, GRAY, None)
    arrow(ax, 610, 375, 800, 468, GRAY, None, style="--")
    arrow(ax, 910, 375, 1010, 470, GRAY, None, style="--")

    # client ingress relay and mediated traffic through the NetPol boxes
    arrow(ax, 370, 340, 412, 530, NAVY, "② exec, ssh relay", lpos=0.5,
          loff=(95, 0))
    arrow(ax, 640, 580, 780, 580, NAVY, "③ Ingress :5500", loff=(0, 18))
    arrow(ax, 780, 628, 640, 628, RED, "Egress :5500", loff=(0, 18))
    arrow(ax, 425, 640, 240, 1010, OLIVE, "real connection\n(Egress: All)",
          lpos=0.5, loff=(58, 90))

    # services for the pair
    box(ax, 410, 760, 230, 50, GRAY, ["Service os-supervisor-<id>"],
        align="center")
    box(ax, 780, 790, 260, 50, GRAY, ["Service os-boundary-<id>"],
        align="center")
    arrow(ax, 635, 760, 635, 640, GRAY, ":5500", style="--", loff=(36, 0))
    arrow(ax, 990, 790, 990, 670, GRAY, ":5500", style="--", loff=(38, 0))

    ax.text(720, 905, "by Gateway: Sandbox, Supervisor Pod, Service x2, "
                      "NetworkPolicy, Secret",
            color=GRAY, fontsize=FS - 1, ha="center", va="center")
    ax.text(720, 930, "by Controller: Workload Pod, workspace PVC",
            color=GRAY, fontsize=FS - 1, ha="center", va="center")

    box(ax, 70, 1010, 300, 80, GRAY, ["External Server", "(example.com:443)"],
        align="center")

    save(fig, "kubernetes-resources.png")


# ---------------------------------------------------------------- Figure 3
# Network mediation path: connect() -> seccomp -> runtime -> supervisor(OPA)
# -> real connection, with every other egress fenced off.
def fig_mediation_path():
    fig, ax = new_fig(1240, 550)

    box(ax, 40, 80, 470, 350, RED, [], title="Workload Pod (Untrusted)")
    box(ax, 70, 150, 150, 130, RED, [
        "Agent (bash)",
        "connect()",
        "DNS Query",
    ], align="center")
    box(ax, 320, 150, 160, 200, RED, [
        "Sandbox Runtime",
        "seccomp User",
        "Notification",
        "/proc Binary ID",
    ], align="center")
    arrow(ax, 220, 195, 320, 195, RED, "intercept", loff=(0, -16))
    arrow(ax, 320, 250, 220, 250, RED, "EPERM", style="--", loff=(0, 18))

    box(ax, 640, 80, 280, 350, OLIVE, [
        "Policy DNS (198.18.0.0/15)",
        "OPA Policy Judgement",
        "TLS MITM, Credential Inject",
        "OCSF Audit Log",
    ], title="Supervisor Pod (Trusted)", align="center")

    arrow(ax, 480, 240, 640, 240, OLIVE,
          "Sandbox Protocol\n:5500 (TLS + JWT)", loff=(0, -36))
    arrow(ax, 640, 310, 480, 310, RED, "DENIED", style="--", loff=(0, 18))

    box(ax, 1040, 180, 170, 100, GRAY, ["example.com", ":443"],
        align="center")
    arrow(ax, 920, 230, 1040, 230, OLIVE, "ALLOWED\nreal connection",
          loff=(-10, -38))

    arrow(ax, 275, 430, 275, 500, RED, None, style="--")
    ax.text(300, 475, "direct egress blocked by NetworkPolicy", color=RED,
            fontsize=FS, ha="left", va="center")

    save(fig, "mediation-path.png")


if __name__ == "__main__":
    fig_overall()
    fig_kubernetes_resources()
    fig_mediation_path()
