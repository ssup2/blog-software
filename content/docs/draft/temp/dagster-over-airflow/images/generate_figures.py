#!/usr/bin/env python3
"""Generate draft figures for the Dagster-over-Airflow blog post.

Style follows the blog's PowerPoint-drawn figures (white background, solid
colored rectangle borders, colored labels, straight arrows). Korean labels
use Apple SD Gothic Neo.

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
# Airflow multi-tenant dilemma: shared runtime on the left, one Airflow per
# team on the right.
def fig_airflow():
    fig, ax = new_fig(1240, 600)

    # left: shared runtime
    box(ax, 50, 90, 500, 420, NAVY, [], title="하나의 Airflow를 여러 팀이 공유")
    ax.text(300, 125, "Airflow (Scheduler, Worker)", color=NAVY, fontsize=FS,
            ha="center", va="center")
    box(ax, 80, 160, 440, 250, GRAY, [], ls="--", lw=1.6)
    ax.text(300, 185, "하나의 Python 런타임 (DAG 코드 직접 import)",
            color=GRAY, fontsize=FS - 1, ha="center", va="center")
    box(ax, 100, 220, 120, 110, OLIVE, ["팀 A DAG", "의존성 A"],
        align="center", fs=FS - 1)
    box(ax, 240, 220, 120, 110, OLIVE, ["팀 B DAG", "의존성 B"],
        align="center", fs=FS - 1)
    box(ax, 380, 220, 120, 110, OLIVE, ["팀 C DAG", "의존성 C"],
        align="center", fs=FS - 1)
    ax.text(300, 370, "팀 A의 패키지 업그레이드가", color=RED, fontsize=FS,
            ha="center", va="center")
    ax.text(300, 392, "팀 B, C 파이프라인을 깨뜨릴 수 있음", color=RED,
            fontsize=FS, ha="center", va="center")
    ax.text(300, 460, "격리 없음", color=RED, fontsize=FS + 1, ha="center",
            va="center", fontweight="bold")

    # right: one airflow per team
    box(ax, 680, 90, 500, 420, NAVY, [], title="팀마다 Airflow를 분리")
    box(ax, 710, 130, 440, 90, OLIVE, [
        "Airflow (팀 A) — Scheduler, Worker, DB"], align="center", fs=FS - 1)
    box(ax, 710, 240, 440, 90, OLIVE, [
        "Airflow (팀 B) — Scheduler, Worker, DB"], align="center", fs=FS - 1)
    box(ax, 710, 350, 440, 90, OLIVE, [
        "Airflow (팀 C) — Scheduler, Worker, DB"], align="center", fs=FS - 1)
    ax.text(930, 475, "운영해야 하는 Airflow가 팀 수만큼 증가", color=RED,
            fontsize=FS + 1, ha="center", va="center", fontweight="bold")

    save(fig, "airflow-multi-tenant.png")


# ---------------------------------------------------------------- Figure 2
# Dagster: control plane and per-team code servers, gRPC only.
def fig_dagster():
    fig, ax = new_fig(1240, 560)

    box(ax, 60, 140, 320, 280, NAVY, [
        "Webserver (UI)",
        "Daemon (스케줄링)",
        "팀 코드를 import하지 않음",
    ], title="Dagster Control Plane", align="center")

    box(ax, 700, 80, 460, 110, OLIVE, [
        "팀 A Code Server — 자체 이미지, 자체 의존성",
    ], align="center", fs=FS - 1)
    box(ax, 700, 230, 460, 110, OLIVE, [
        "팀 B Code Server — 자체 이미지, 자체 의존성",
    ], align="center", fs=FS - 1)
    box(ax, 700, 380, 460, 110, OLIVE, [
        "팀 C Code Server — 자체 이미지, 자체 의존성",
    ], align="center", fs=FS - 1)

    arrow(ax, 380, 200, 700, 135, NAVY, None)
    arrow(ax, 380, 280, 700, 285, NAVY, "gRPC로만 통신", loff=(0, -18))
    arrow(ax, 380, 360, 700, 435, NAVY, None)

    ax.text(620, 530, "팀별 의존성, Dagster 버전, 배포가 서로 독립",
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
    ax.text(280, 365, "Namespace: 프로젝트 A", color=OLIVE, fontsize=FS,
            ha="center", va="center", fontweight="bold")
    box(ax, 120, 400, 320, 80, OLIVE, ["Code Server Pod"], align="center",
        fs=FS - 1)
    box(ax, 120, 530, 320, 120, OLIVE, ["Run Job Pod", "(Run마다 생성, 종료)"],
        align="center", fs=FS - 1)

    box(ax, 520, 340, 400, 360, OLIVE, [], ls="--", lw=1.6)
    ax.text(720, 365, "Namespace: 프로젝트 B", color=OLIVE, fontsize=FS,
            ha="center", va="center", fontweight="bold")
    box(ax, 560, 400, 320, 80, OLIVE, ["Code Server Pod"], align="center",
        fs=FS - 1)
    box(ax, 560, 530, 320, 120, OLIVE, ["Run Job Pod", "(Run마다 생성, 종료)"],
        align="center", fs=FS - 1)

    arrow(ax, 280, 280, 280, 400, NAVY, "gRPC", lpos=0.4, loff=(32, 0))
    arrow(ax, 720, 280, 720, 400, NAVY, "gRPC", lpos=0.4, loff=(32, 0))
    arrow(ax, 500, 250, 330, 530, NAVY, "Run = K8s Job", lpos=0.5,
          loff=(150, 0))

    # external boxes
    box(ax, 1020, 100, 280, 80, GRAY, ["Dagster DB", "(스케줄, Run 이력)"],
        align="center", fs=FS - 1)
    arrow(ax, 920, 180, 1020, 140, GRAY, None, style="--")

    box(ax, 1020, 240, 280, 200, GRAY, [],
        title="모니터링 (Prometheus, Loki)", ls="--", lw=1.6)
    box(ax, 1040, 265, 240, 70, NAVY, [
        "Control Plane, DB",
        "별도 감시",
    ], align="center", fs=FS - 2)
    box(ax, 1040, 350, 240, 70, GRAY, [
        "Run/Step Pod는 기존",
        "Job 모니터링과 공통",
    ], align="center", fs=FS - 2)
    arrow(ax, 1040, 300, 960, 260, NAVY, None, style="--")
    arrow(ax, 1270, 240, 1270, 185, NAVY, None, style="--")
    arrow(ax, 1040, 385, 960, 530, GRAY, None, style="--")

    box(ax, 1020, 490, 280, 140, NAVY, [
        "App 권한 관리",
        "(S3, Database, BigQuery)",
        "비용 관리",
    ], title="Kontrol (사내 IDP)", align="center", fs=FS - 1)
    arrow(ax, 1020, 560, 960, 560, NAVY, None)

    box(ax, 1020, 670, 280, 70, NAVY, [
        "Code Server GitOps 배포",
    ], title="ArgoCD", align="center", fs=FS - 1)
    arrow(ax, 1020, 705, 960, 705, NAVY, None)

    save(fig, "eks-architecture.png")


# ---------------------------------------------------------------- Figure 4
# Everything is a pod: control plane -> code server -> run pod -> step pods.
def fig_all_pods():
    fig, ax = new_fig(1240, 660)

    box(ax, 40, 70, 1160, 500, GRAY, [], title="EKS Cluster", ls="--", lw=1.6)

    box(ax, 390, 120, 460, 110, NAVY, [
        "Webserver Pod, Daemon Pod",
    ], title="Control Plane", align="center")

    box(ax, 150, 360, 380, 170, OLIVE, [
        "팀별 Pod (상시 동작)",
        "파이프라인 코드 보유",
    ], title="Code Server Pod", align="center")

    box(ax, 710, 360, 380, 170, OLIVE, [
        "Run마다 생성됐다가",
        "끝나면 사라짐",
    ], title="Run Pod (K8s Job)", align="center")

    arrow(ax, 450, 230, 250, 360, NAVY, "gRPC", lpos=0.5, loff=(-45, 0))
    arrow(ax, 790, 230, 990, 360, NAVY, "Run = K8s Job", lpos=0.5,
          loff=(115, 0))

    ax.text(620, 615, "상시로 떠 있는 것은 Control Plane과 Code Server뿐 —"
                      " 실제 연산은 필요한 순간에만 생기는 Pod",
            color=GRAY, fontsize=FS + 1, ha="center", va="center",
            fontweight="bold")

    save(fig, "dagster-all-pods.png")


# ---------------------------------------------------------------- Figure 5
# Executor choice: steps as processes in one run pod vs one pod per step.
def fig_executors():
    fig, ax = new_fig(1240, 600)

    # left: multiprocess executor
    box(ax, 50, 90, 520, 400, NAVY, [], title="Multiprocess Executor")
    box(ax, 80, 130, 460, 280, OLIVE, [], ls="-")
    ax.text(310, 160, "Run Pod (K8s Job)", color=OLIVE, fontsize=FS,
            ha="center", va="center", fontweight="bold")
    box(ax, 110, 200, 120, 170, GRAY, ["Step", "프로세스"], align="center",
        fs=FS - 1)
    box(ax, 250, 200, 120, 170, GRAY, ["Step", "프로세스"], align="center",
        fs=FS - 1)
    box(ax, 390, 200, 120, 170, GRAY, ["Step", "프로세스"], align="center",
        fs=FS - 1)
    ax.text(310, 450, "하나의 Run Pod 안에서 프로세스로 병렬 실행",
            color=NAVY, fontsize=FS, ha="center", va="center")

    # right: k8s job executor
    box(ax, 670, 90, 520, 400, NAVY, [], title="K8s Job Executor")
    box(ax, 790, 130, 280, 70, OLIVE, ["Run Pod (K8s Job)"], align="center",
        fs=FS - 1)
    box(ax, 700, 290, 140, 120, OLIVE, ["Step Pod", "(K8s Job)"],
        align="center", fs=FS - 1)
    box(ax, 860, 290, 140, 120, OLIVE, ["Step Pod", "(K8s Job)"],
        align="center", fs=FS - 1)
    box(ax, 1020, 290, 140, 120, OLIVE, ["Step Pod", "(K8s Job)"],
        align="center", fs=FS - 1)
    arrow(ax, 850, 200, 775, 290, OLIVE, None)
    arrow(ax, 930, 200, 930, 290, OLIVE, None)
    arrow(ax, 1010, 200, 1085, 290, OLIVE, None)
    ax.text(930, 450, "Step마다 별도의 Pod를 생성해 실행",
            color=NAVY, fontsize=FS, ha="center", va="center")

    ax.text(620, 550, "두 방식 모두 Run이 끝나면 Pod도 함께 사라짐",
            color=GRAY, fontsize=FS + 1, ha="center", va="center",
            fontweight="bold")

    save(fig, "dagster-executors.png")


if __name__ == "__main__":
    fig_airflow()
    fig_dagster()
    fig_eks()
    fig_all_pods()
    fig_executors()
