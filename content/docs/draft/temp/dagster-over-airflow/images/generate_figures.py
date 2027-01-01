#!/usr/bin/env python3
"""Generate draft figures for the Dagster-over-Airflow blog post.

Style follows the blog's PowerPoint-drawn figures (white background, solid
colored rectangle borders, colored labels, straight arrows). Labels are
short English keywords, not sentences.

Usage: python3 generate_figures.py
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle

plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Apple SD Gothic Neo", "AppleGothic",
                                   "Arial"]
plt.rcParams["axes.unicode_minus"] = False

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
# Airflow multi-tenant dilemma: shared Python environment on the left, one
# Airflow per team on the right.
def fig_airflow():
    fig, ax = new_fig(1240, 600)

    # left: shared python environment
    box(ax, 50, 90, 500, 420, NAVY, [], title="Shared Airflow")
    box(ax, 90, 125, 180, 60, NAVY, ["Scheduler"], align="center",
        fs=FS - 1)
    box(ax, 330, 125, 180, 60, NAVY, ["Worker"], align="center", fs=FS - 1)

    box(ax, 80, 255, 440, 165, GRAY, [], ls="--", lw=1.6)
    ax.text(300, 280, "Single Python Environment (one requirements.txt)",
            color=GRAY, fontsize=FS - 1, ha="center", va="center")
    box(ax, 100, 305, 120, 90, OLIVE, ["Project A DAG", "Deps A"],
        align="center", fs=FS - 1)
    box(ax, 240, 305, 120, 90, OLIVE, ["Project B DAG", "Deps B"],
        align="center", fs=FS - 1)
    box(ax, 380, 305, 120, 90, OLIVE, ["Project C DAG", "Deps C"],
        align="center", fs=FS - 1)

    arrow(ax, 180, 185, 180, 255, NAVY, None)
    arrow(ax, 420, 185, 420, 255, NAVY, None)
    ax.text(300, 220, "direct DAG Import", color=NAVY, fontsize=FS - 1,
            ha="center", va="center")

    ax.text(300, 448, "Dependency Conflicts between Projects", color=RED,
            fontsize=FS, ha="center", va="center")
    ax.text(300, 483, "No Isolation", color=RED, fontsize=FS + 1, ha="center",
            va="center", fontweight="bold")

    # right: one airflow per project
    box(ax, 680, 90, 500, 420, NAVY, [], title="Airflow per Project")
    box(ax, 710, 130, 440, 90, OLIVE, [
        "Airflow (Project A) — Scheduler, Worker, DB"], align="center",
        fs=FS - 1)
    box(ax, 710, 240, 440, 90, OLIVE, [
        "Airflow (Project B) — Scheduler, Worker, DB"], align="center",
        fs=FS - 1)
    box(ax, 710, 350, 440, 90, OLIVE, [
        "Airflow (Project C) — Scheduler, Worker, DB"], align="center",
        fs=FS - 1)
    ax.text(930, 475, "N Projects = N Airflows to Operate", color=RED,
            fontsize=FS + 1, ha="center", va="center", fontweight="bold")

    save(fig, "airflow-multi-tenant.png")


# ---------------------------------------------------------------- Figure 2
# Dagster: control plane and per-project code servers, gRPC only.
def fig_dagster():
    fig, ax = new_fig(1240, 560)

    box(ax, 60, 140, 320, 280, NAVY, [
        "Webserver (UI, API)",
        "Daemon (Scheduling)",
        "No Project Code Import",
    ], title="Dagster Control Plane", align="center")

    box(ax, 700, 80, 460, 110, OLIVE, [
        "Project A Code Server — own Image, own Deps",
    ], align="center", fs=FS - 1)
    box(ax, 700, 230, 460, 110, OLIVE, [
        "Project B Code Server — own Image, own Deps",
    ], align="center", fs=FS - 1)
    box(ax, 700, 380, 460, 110, OLIVE, [
        "Project C Code Server — own Image, own Deps",
    ], align="center", fs=FS - 1)

    arrow(ax, 380, 200, 700, 135, NAVY, None)
    arrow(ax, 380, 280, 700, 285, NAVY, "gRPC only", loff=(0, -18))
    arrow(ax, 380, 360, 700, 435, NAVY, None)

    ax.text(620, 530, "Independent Deps, Dagster Versions, Deploys"
                      " per Project",
            color=GRAY, fontsize=FS + 1, ha="center", va="center",
            fontweight="bold")

    save(fig, "dagster-code-server.png")


# ---------------------------------------------------------------- Figure 3
# EKS deployment: namespace separation, Kontrol, monitoring, DB.
def fig_eks():
    fig, ax = new_fig(1340, 800)

    box(ax, 40, 70, 920, 680, GRAY, [], title="EKS Cluster", ls="--", lw=1.6)

    # control plane namespace
    box(ax, 80, 120, 840, 160, NAVY, [], ls="--", lw=1.6)
    ax.text(500, 145, "Namespace: dagster (Control Plane)", color=NAVY,
            fontsize=FS, ha="center", va="center", fontweight="bold")
    box(ax, 120, 180, 220, 70, NAVY, ["Webserver Pod"], align="center",
        fs=FS - 1)
    box(ax, 390, 180, 220, 70, NAVY, ["Daemon Pod"], align="center",
        fs=FS - 1)

    # team namespaces
    box(ax, 80, 340, 400, 360, OLIVE, [], ls="--", lw=1.6)
    ax.text(280, 365, "Namespace: Project A", color=OLIVE, fontsize=FS,
            ha="center", va="center", fontweight="bold")
    box(ax, 120, 400, 320, 80, OLIVE, ["Code Server Pod"], align="center",
        fs=FS - 1)
    box(ax, 120, 530, 320, 120, OLIVE, ["Run Job Pod", "(per Run, ephemeral)"],
        align="center", fs=FS - 1)

    box(ax, 520, 340, 400, 360, OLIVE, [], ls="--", lw=1.6)
    ax.text(720, 365, "Namespace: Project B", color=OLIVE, fontsize=FS,
            ha="center", va="center", fontweight="bold")
    box(ax, 560, 400, 320, 80, OLIVE, ["Code Server Pod"], align="center",
        fs=FS - 1)
    box(ax, 560, 530, 320, 120, OLIVE, ["Run Job Pod", "(per Run, ephemeral)"],
        align="center", fs=FS - 1)

    arrow(ax, 280, 280, 280, 400, NAVY, "gRPC", lpos=0.4, loff=(32, 0))
    arrow(ax, 720, 280, 720, 400, NAVY, "gRPC", lpos=0.4, loff=(32, 0))
    arrow(ax, 500, 250, 330, 530, NAVY, "Run = K8s Job", lpos=0.5,
          loff=(150, 0))

    # external boxes
    box(ax, 1020, 100, 280, 80, GRAY, ["Dagster DB",
                                       "(Schedules, Run History)"],
        align="center", fs=FS - 1)
    arrow(ax, 920, 180, 1020, 140, GRAY, None, style="--")

    box(ax, 1020, 240, 280, 200, GRAY, [],
        title="Monitoring (Prometheus, Loki)", ls="--", lw=1.6)
    box(ax, 1040, 265, 240, 70, NAVY, [
        "Control Plane, DB:",
        "dedicated Monitoring",
    ], align="center", fs=FS - 2)
    box(ax, 1040, 350, 240, 70, GRAY, [
        "Run/Step Pods:",
        "shared Job Monitoring",
    ], align="center", fs=FS - 2)
    arrow(ax, 1040, 300, 960, 260, NAVY, None, style="--")
    arrow(ax, 1270, 240, 1270, 185, NAVY, None, style="--")
    arrow(ax, 1040, 385, 960, 530, GRAY, None, style="--")

    box(ax, 1020, 490, 280, 140, NAVY, [
        "App Permissions",
        "(S3, Database, BigQuery)",
        "Cost Management",
    ], title="Kontrol (Internal IDP)", align="center", fs=FS - 1)
    arrow(ax, 1020, 560, 960, 560, NAVY, None)

    box(ax, 1020, 670, 280, 70, NAVY, [
        "Code Server GitOps Deploy",
    ], title="ArgoCD", align="center", fs=FS - 1)
    arrow(ax, 1020, 705, 960, 705, NAVY, None)

    save(fig, "eks-architecture.png")


# ---------------------------------------------------------------- Figure 4
# Everything is a pod: always-on control plane + code server on top, per-run
# pods below split by executor choice.
def fig_pods_executors():
    fig, ax = new_fig(1240, 950)

    box(ax, 40, 60, 1160, 790, GRAY, [], title="K8s Cluster", ls="--", lw=1.6)

    box(ax, 390, 110, 460, 100, NAVY, [
        "Webserver Pod, Daemon Pod (always-on)",
    ], title="Control Plane", align="center", fs=FS - 1)

    box(ax, 80, 300, 300, 140, OLIVE, [
        "per-Project Pod (always-on)",
        "Pipeline Code",
    ], title="Code Server Pod", align="center", fs=FS - 1)

    arrow(ax, 450, 210, 300, 300, NAVY, "gRPC", lpos=0.5, loff=(40, 0))

    # run launch arrows into the two executor panels
    arrow(ax, 540, 210, 470, 515, NAVY, None)
    arrow(ax, 700, 210, 770, 515, NAVY, None)
    ax.text(620, 370, "Run = K8s Job\n(per Run, ephemeral)", color=NAVY,
            fontsize=FS, ha="center", va="center")

    # left panel: multiprocess executor
    box(ax, 80, 520, 520, 300, NAVY, [], title="Multiprocess Executor")
    box(ax, 110, 555, 460, 190, OLIVE, [], ls="-")
    ax.text(340, 582, "Run Pod (K8s Job)", color=OLIVE, fontsize=FS,
            ha="center", va="center", fontweight="bold")
    box(ax, 135, 612, 120, 105, GRAY, ["Step", "Process"], align="center",
        fs=FS - 1)
    box(ax, 275, 612, 120, 105, GRAY, ["Step", "Process"], align="center",
        fs=FS - 1)
    box(ax, 415, 612, 120, 105, GRAY, ["Step", "Process"], align="center",
        fs=FS - 1)
    ax.text(340, 785, "Steps as parallel Processes in one Run Pod",
            color=NAVY, fontsize=FS, ha="center", va="center")

    # right panel: k8s job executor
    box(ax, 640, 520, 520, 300, NAVY, [], title="K8s Job Executor")
    box(ax, 760, 550, 280, 60, OLIVE, ["Run Pod (K8s Job)"], align="center",
        fs=FS - 1)
    box(ax, 670, 650, 140, 105, OLIVE, ["Step Pod", "(K8s Job)"],
        align="center", fs=FS - 1)
    box(ax, 830, 650, 140, 105, OLIVE, ["Step Pod", "(K8s Job)"],
        align="center", fs=FS - 1)
    box(ax, 990, 650, 140, 105, OLIVE, ["Step Pod", "(K8s Job)"],
        align="center", fs=FS - 1)
    arrow(ax, 830, 610, 750, 650, OLIVE, None)
    arrow(ax, 900, 610, 900, 650, OLIVE, None)
    arrow(ax, 970, 610, 1050, 650, OLIVE, None)
    ax.text(900, 785, "One Pod per Step",
            color=NAVY, fontsize=FS, ha="center", va="center")

    ax.text(620, 900, "Always-on: Control Plane, Code Server —"
                      " Run, Step Pods: ephemeral",
            color=GRAY, fontsize=FS + 1, ha="center", va="center",
            fontweight="bold")

    save(fig, "dagster-pods-executors.png")


if __name__ == "__main__":
    fig_airflow()
    fig_dagster()
    fig_eks()
    fig_pods_executors()
