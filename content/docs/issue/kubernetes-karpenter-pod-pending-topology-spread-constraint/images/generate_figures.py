#!/usr/bin/env python3
"""Generate figures for the Karpenter topology spread constraint issue doc.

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
# Issue scenario: pod targets a 2-zone NodePool, but the zone of the
# incompatible 3-zone NodePool is still counted and pins the minimum at 0.
def fig_issue_scenario():
    fig, ax = new_fig(1200, 560)

    box(ax, 40, 80, 300, 180, NAVY, [
        "replicas: 4",
        "nodeSelector:",
        "  pool: np-2az",
        "topologySpreadConstraints:",
        "  zone, maxSkew: 1",
        "  DoNotSchedule, Honor",
    ], title="Pod (Deployment)")

    box(ax, 450, 50, 300, 120, OLIVE, [
        "pool: np-2az",
        "zones: us-east-1a, us-east-1b",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
    ], title="NodePool np-2az")
    box(ax, 450, 220, 300, 120, RED, [
        "pool: np-3az",
        "zones: us-east-1a, 1b, 1c",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
    ], title="NodePool np-3az")

    arrow(ax, 340, 120, 450, 105, OLIVE, "schedulable", lpos=0.45, loff=(0, -16))
    arrow(ax, 340, 220, 450, 275, RED, "not schedulable", style="--", lpos=0.45,
          loff=(-10, 26))

    box(ax, 850, 100, 310, 150, NAVY, [
        "us-east-1a : 1",
        "us-east-1b : 1",
        "us-east-1c : 0",
    ], title="Topology Domain Counts", align="center")
    ax.text(1005, 290, "us-east-1c comes only from\nthe incompatible NodePool np-3az",
            color=RED, fontsize=FS, ha="center", va="top")

    arrow(ax, 740, 105, 850, 130, OLIVE)
    arrow(ax, 740, 275, 850, 220, RED)

    ax.text(600, 420,
            "skew = max(1) - min(0) = 1  >>  scheduling us-east-1a/1b again violates maxSkew: 1",
            color=RED, fontsize=FS + 1, ha="center", va="center")
    ax.text(600, 470,
            "=> unsatisfiable topology constraint, 2 of 4 Pods stay Pending",
            color=RED, fontsize=FS + 1, ha="center", va="center", fontweight="bold")
    save(fig, "issue-scenario.png")


# ---------------------------------------------------------------- Figure 3
# Topology pipeline overview: collection once per loop, then per-pod domain
# filtering and seeding, then count/skew bookkeeping on the TopologyGroup.
def fig_topology_pipeline():
    fig, ax = new_fig(1200, 400)

    box(ax, 40, 90, 250, 130, OLIVE, [
        "once per scheduling loop",
        "NodePool x InstanceType",
    ], title="buildDomainGroups()", align="center")
    box(ax, 340, 90, 250, 130, NAVY, [
        "map[domain] -> taints",
        "union of ALL NodePools",
    ], title="TopologyDomainGroup", align="center")
    box(ax, 640, 90, 270, 130, OLIVE, [
        "from NewTopologyGroup()",
        "per Pod constraint",
        "filter + f: seed count 0",
    ], title="ForEachDomain(pod, f)", align="center")
    box(ax, 960, 90, 200, 130, NAVY, [
        "map[domain] -> count",
        "skew = max - min",
    ], title="TopologyGroup", align="center", fs=FS - 1)

    arrow(ax, 290, 155, 340, 155, GRAY)
    arrow(ax, 590, 155, 640, 155, GRAY)
    arrow(ax, 910, 155, 960, 155, GRAY)

    ax.text(600, 310,
            "sections 2.1 - 2.4 walk these stages in order",
            color=GRAY, fontsize=FS + 1, ha="center")
    save(fig, "topology-pipeline.png")


# ---------------------------------------------------------------- Figure 4
# Collection result: every NodePool inserts its taints under every domain it
# can produce, so us-east-1c enters the map from the incompatible np-3az pool.
def fig_domain_collection():
    fig, ax = new_fig(1200, 580)

    box(ax, 40, 70, 360, 150, OLIVE, [
        "zones: us-east-1a, us-east-1b",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
        "taints: none",
    ], title="NodePool np-2az")
    box(ax, 40, 290, 360, 150, RED, [
        "zones: us-east-1a, 1b, 1c",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
        "taints: none",
    ], title="NodePool np-3az")

    box(ax, 620, 160, 530, 180, NAVY, [
        '"us-east-1a" -> [[]]',
        '"us-east-1b" -> [[]]',
        '"us-east-1c" -> [[]]',
    ], title="TopologyDomainGroup (zone)")

    arrow(ax, 400, 145, 620, 210, OLIVE, "Insert() x10", lpos=0.5,
          loff=(0, -24))
    arrow(ax, 400, 365, 620, 300, RED, "Insert() x15", lpos=0.5,
          loff=(0, 32))

    ax.text(600, 460,
            "Insert() runs per NodePool x InstanceType x zone = 25 calls, no Pod involved",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 500,
            "no taints -> every call stores the empty taint set, kept as a single [[]]",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 540,
            "us-east-1c enters the map although only NodePool np-3az can produce it",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "domain-collection.png")


# ---------------------------------------------------------------- Figure 6
# Domain seeding flow: ForEachDomain filters by taints only, and the callback
# f passed by NewTopologyGroup seeds every surviving domain with count 0.
def fig_domain_seeding():
    fig, ax = new_fig(1200, 560)

    box(ax, 40, 90, 380, 170, NAVY, [
        '"us-east-1a" -> [[]]',
        '"us-east-1b" -> [[]]',
        '"us-east-1c" -> [[]]',
    ], title="TopologyDomainGroup")

    box(ax, 490, 90, 320, 170, OLIVE, [
        "taint check only:",
        "the empty taint set is",
        "always tolerated -> all pass",
    ], title="ForEachDomain(pod, policy, f)", align="center")

    box(ax, 880, 90, 280, 170, NAVY, [
        "us-east-1a : 0",
        "us-east-1b : 0",
        "us-east-1c : 0",
    ], title="TopologyGroup domains", align="center")

    arrow(ax, 420, 175, 490, 175, GRAY, "each domain", lpos=0.5, loff=(0, -22))
    arrow(ax, 810, 175, 880, 175, GRAY, "f(domain)", lpos=0.5, loff=(0, -22))
    ax.text(1020, 295, "f: domains[domain] = 0", color=GRAY, fontsize=FS - 1,
            ha="center")

    ax.text(600, 400,
            "f seeds every passing domain with count 0 before any Pod is placed",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 450, "nodeSelector / NodeAffinity is never checked ->",
            color=RED, fontsize=FS + 1, ha="center")
    ax.text(600, 495,
            "unreachable us-east-1c is seeded too and pins the minimum at 0",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "domain-seeding.png")


# ---------------------------------------------------------------- Figure 8
# TopologyGroup count updates after seeding: reachable domains gain pods,
# the unreachable one stays at 0 and pins min, so maxSkew blocks placement.
def fig_topologygroup_skew():
    fig, ax = new_fig(1200, 540)

    box(ax, 60, 100, 300, 160, NAVY, [
        "us-east-1a : 0",
        "us-east-1b : 0",
        "us-east-1c : 0",
    ], title="TopologyGroup seeded by f", align="center")

    box(ax, 470, 100, 300, 160, NAVY, None, title="counts after 2 Pods")
    ax.text(620, 127, "us-east-1a : 1", color=NAVY, fontsize=FS, ha="center",
            va="center")
    ax.text(620, 180, "us-east-1b : 1", color=NAVY, fontsize=FS, ha="center",
            va="center")
    ax.text(620, 233, "us-east-1c : 0", color=RED, fontsize=FS, ha="center",
            va="center")

    box(ax, 880, 100, 280, 160, RED, [
        "max = 1, min = 0",
        "skew = 1",
        "+1 Pod -> skew = 2",
    ], title="skew = max - min", align="center")

    arrow(ax, 360, 180, 470, 180, GRAY, "Pod x2", lpos=0.5, loff=(0, -22))
    arrow(ax, 770, 180, 880, 180, GRAY)

    ax.text(600, 380, "counts increase only when a Pod is placed on the domain",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 425,
            "unreachable us-east-1c never receives a Pod -> min pinned at 0",
            color=RED, fontsize=FS + 1, ha="center")
    ax.text(600, 470,
            "any further placement violates maxSkew: 1 -> remaining Pods stay Pending",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "topologygroup-skew.png")


# ---------------------------------------------------------------- Figure 9
# Upstream main data structure: domains only track taint groups.
def fig_main_structure():
    fig, ax = new_fig(1200, 520)

    ax.text(300, 40, "TopologyDomainGroup (main branch)", color=NAVY,
            fontsize=FS + 2, ha="center", fontweight="bold")
    box(ax, 60, 70, 480, 170, NAVY, [
        "map[domain][][]Taint",
        '"us-east-1a" -> [[]]',
        '"us-east-1b" -> [[]]',
        '"us-east-1c" -> [[]]',
    ])

    box(ax, 680, 70, 460, 170, GRAY, [
        "Insert() per NodePool x InstanceType",
        "-> same taint group appended again",
        "ForEachDomain() re-walks every",
        "taint group for every Pod",
    ], title="Insert / ForEachDomain")
    arrow(ax, 540, 155, 680, 155, GRAY)

    ax.text(600, 330, "Taints only: NodeTaintsPolicy: Honor can filter domains,",
            color=RED, fontsize=FS + 1, ha="center")
    ax.text(600, 375,
            "but NodePool requirements are not tracked ->",
            color=RED, fontsize=FS + 1, ha="center")
    ax.text(600, 420,
            "NodeAffinityPolicy: Honor cannot exclude unreachable domains",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "main-structure.png")


# ---------------------------------------------------------------- Figure 5
# Duplicate accumulation: Insert() has no duplicate check, so the same taint
# set is appended once per NodePool x InstanceType call for the same domain.
def fig_taint_duplication():
    fig, ax = new_fig(1200, 680)

    box(ax, 40, 70, 360, 150, OLIVE, [
        "zones: us-east-1a, us-east-1b",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
        "taints: none",
    ], title="NodePool np-2az")
    box(ax, 40, 300, 360, 150, RED, [
        "zones: us-east-1a, 1b, 1c",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
        "taints: [t-1, t-2]  (assumed)",
    ], title="NodePool np-3az")

    box(ax, 540, 140, 620, 220, NAVY, [
        '"us-east-1a" -> [[]]',
        '"us-east-1b" -> [[]]',
        '"us-east-1c" ->',
        '   [[t-1,t-2],[t-1,t-2],[t-1,t-2],[t-1,t-2],[t-1,t-2]]',
    ], title="TopologyDomainGroup (main branch)", fs=FS - 1)

    arrow(ax, 400, 145, 540, 200, OLIVE, "Insert() x10",
          lpos=0.5, loff=(0, -26))
    arrow(ax, 400, 375, 540, 310, RED, "Insert(zone,\n[t-1,t-2]) x15",
          lpos=0.5, loff=(0, 46))

    ax.text(600, 490, "t-1, t-2 = two NoSchedule taints assumed on NodePool np-3az",
            color=GRAY, fontsize=FS, ha="center")
    ax.text(600, 532,
            "us-east-1a, 1b: taintless np-2az collapses the list to [[]] -> duplicates cannot pile up",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 574,
            "us-east-1c: only np-3az produces it -> the same [t-1,t-2] is appended once per InstanceType",
            color=RED, fontsize=FS + 1, ha="center")
    ax.text(600, 616,
            "ForEachDomain() re-checks the same [t-1,t-2] up to 5 times for every Pod",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "taint-duplication.png")


# ---------------------------------------------------------------- Figure 7
# ForEachDomain re-scan: eligibility needs one tolerated set (early break),
# ineligibility needs ALL sets to fail - 5 identical failures per pod.
def fig_foreachdomain_rescan():
    fig, ax = new_fig(1200, 640)

    ax.text(60, 70, "case 1: Pod tolerates t-1 and t-2", color=OLIVE,
            fontsize=FS + 1, fontweight="bold", ha="left")
    box(ax, 60, 90, 110, 60, NAVY, ["t-1,t-2"], align="center")
    ax.text(115, 180, "pass", color=OLIVE, fontsize=FS, ha="center")
    ax.text(190, 105, '"a tolerated set exists" is proven by the 1st element',
            color=OLIVE, fontsize=FS, ha="left")
    ax.text(190, 140, "-> break immediately: 1 check, domain eligible",
            color=OLIVE, fontsize=FS, ha="left")

    ax.text(60, 265, "case 2: Pod does not tolerate t-1, t-2 (us-east-1c)",
            color=RED, fontsize=FS + 1, fontweight="bold", ha="left")
    for i, x in enumerate((60, 190, 320, 450, 580)):
        box(ax, x, 285, 110, 60, NAVY, ["t-1,t-2"], align="center")
        ax.text(x + 55, 375, "fail", color=RED, fontsize=FS, ha="center")
        ax.text(x + 55, 405, f"#{i + 1}", color=GRAY, fontsize=FS - 2,
                ha="center")

    ax.text(730, 300, '"no tolerated set" requires',
            color=RED, fontsize=FS, ha="left")
    ax.text(730, 335, "checking ALL elements ->",
            color=RED, fontsize=FS, ha="left")
    ax.text(730, 370, "5 failures to exclude this domain",
            color=RED, fontsize=FS, ha="left")

    ax.text(600, 490,
            "element #2 is an independent slice - nothing marks it equal to #1,",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 535,
            "and comparing slices costs as much as the toleration check -> no shortcut",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 580, "this walk restarts from scratch for every Pod",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "foreachdomain-rescan.png")


# ---------------------------------------------------------------- Figure 10
# Timeline of the two reverted attempts and the current PR.
def fig_timeline():
    fig, ax = new_fig(1200, 460)

    y = 230
    ax.add_patch(FancyArrowPatch((60, y), (1150, y), arrowstyle="-|>",
                                 mutation_scale=20, linewidth=2.5, color=GRAY))

    events = [
        (130, "#2639 merged", "2025-12 (v1.8.4)", OLIVE, -1),
        (280, "memory 300MB -> 1.6GB\n(#2779)", "", RED, 1),
        (400, "revert #2797", "2026-01", RED, -1),
        (560, "#2671 merged", "2026-04 (v1.11.0)", OLIVE, -1),
        (700, "CPU 2x ~ 20x\n(#2954)", "", RED, 1),
        (810, "revert #2957", "2026-04", RED, -1),
        (1000, "#3181 open,\nin review", "2026-07 ~", NAVY, -1),
    ]
    for x, label, date, color, side in events:
        ax.plot([x, x], [y - 8, y + 8], color=color, linewidth=2.5)
        if side < 0:
            ax.text(x, y - 55, label, color=color, fontsize=FS, ha="center",
                    va="center", fontweight="bold")
            if date:
                ax.text(x, y - 105, date, color=GRAY, fontsize=FS - 1, ha="center")
        else:
            ax.text(x, y + 65, label, color=color, fontsize=FS, ha="center",
                    va="center")

    ax.text(600, 390, "Both attempts were correct but reverted for performance:"
            " per-domain NodePool metadata exploded at scale",
            color=GRAY, fontsize=FS + 1, ha="center")
    save(fig, "timeline.png")


# ---------------------------------------------------------------- Figure 11
# PR #2639: requirements deep-copied per Insert.
def fig_pr2639():
    fig, ax = new_fig(1200, 640)

    box(ax, 40, 80, 360, 130, OLIVE, [
        "requirements r-2, taints",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
    ], title="NodePool np-2az")
    box(ax, 40, 290, 360, 130, RED, [
        "requirements r-3, taints",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
    ], title="NodePool np-3az")

    box(ax, 560, 100, 600, 280, NAVY, [
        '"us-east-1a" -> { taints: [[]],',
        '   requirements: [r-2,r-2,r-2,r-2,r-2,r-3,r-3,r-3,r-3,r-3] }',
        '"us-east-1b" -> { taints: [[]],',
        '   requirements: [r-2,r-2,r-2,r-2,r-2,r-3,r-3,r-3,r-3,r-3] }',
        '"us-east-1c" -> { taints: [[]],',
        '   requirements: [r-3,r-3,r-3,r-3,r-3] }',
    ], title="TopologyDomainGroup (PR #2639)", fs=FS - 1)

    arrow(ax, 400, 145, 560, 180, OLIVE, "Insert() +\nClone() x10",
          lpos=0.5, loff=(0, -48))
    arrow(ax, 400, 345, 560, 320, RED, "Insert() +\nClone() x15",
          lpos=0.5, loff=(0, 52))

    ax.text(600, 460,
            "taints: same empty-set collapse as main, but requirements.Clone() runs on EVERY call",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 505,
            "clones = NodePool x InstanceType x zone = 25 with just 2 NodePools x 5 InstanceTypes",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 565, "memory regression: 300MB -> 1.6GB (#2779), reverted by #2797",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "pr2639-structure.png")


# ---------------------------------------------------------------- Figure 12
# PR #2671: shared requirements, but dedup serializes on every Insert.
def fig_pr2671():
    fig, ax = new_fig(1200, 640)

    box(ax, 40, 80, 360, 130, OLIVE, [
        "requirements r-2 (shared ref)",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
    ], title="NodePool np-2az")
    box(ax, 40, 290, 360, 130, RED, [
        "requirements r-3 (shared ref)",
        "instanceTypes:",
        "it-1, it-2, it-3, it-4, it-5",
    ], title="NodePool np-3az")

    box(ax, 560, 120, 600, 220, NAVY, [
        "domains: map[domain][]DomainSource",
        '  "us-east-1a" -> [{&r-2, taints}, {&r-3, taints}]',
        '  "us-east-1b" -> [{&r-2, taints}, {&r-3, taints}]',
        '  "us-east-1c" -> [{&r-3, taints}]',
    ], title="TopologyDomainGroup (PR #2671)", fs=FS - 1)

    arrow(ax, 400, 145, 560, 190, OLIVE, "Insert() x10",
          lpos=0.5, loff=(0, -34))
    arrow(ax, 400, 345, 560, 280, RED, "Insert() x15",
          lpos=0.5, loff=(0, 40))

    ax.text(600, 460,
            "only 2 sources stored per domain, but all 10 Insert() calls on us-east-1a",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 505,
            "serialize requirements.String() and scan the existing sources",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 565, "CPU regression: 2x ~ 20x, grows with NodePools (#2954), reverted by #2957",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "pr2671-structure.png")


# ---------------------------------------------------------------- Figure 13
# PR #3181: one topologyNodePool per NodePool shared by pointer + per-pod memo.
def fig_pr3181():
    fig, ax = new_fig(1200, 650)

    box(ax, 60, 80, 330, 110, OLIVE, [
        "requirements (+ nodepool label)",
        "taints",
    ], title="topologyNodePool np-2az")
    box(ax, 60, 290, 330, 110, RED, [
        "requirements (+ nodepool label)",
        "taints",
    ], title="topologyNodePool np-3az")
    ax.text(225, 450, "one per NodePool - not per InstanceType,\nbuilt once per scheduling loop",
            color=GRAY, fontsize=FS, ha="center", va="top")

    box(ax, 560, 110, 400, 220, NAVY, [
        "map[domain][]*topologyNodePool",
        '  "us-east-1a" -> [*np-2az, *np-3az]',
        '  "us-east-1b" -> [*np-2az, *np-3az]',
        '  "us-east-1c" -> [*np-3az]',
    ], title="TopologyDomainGroup (PR #3181)", fs=FS - 1)
    arrow(ax, 560, 170, 390, 130, OLIVE, "shared by pointer", lpos=0.5,
          loff=(0, -18))
    arrow(ax, 560, 290, 390, 345, RED)

    box(ax, 60, 500, 1080, 120, OLIVE, [
        "eligible := map[*topologyNodePool]bool   <- local per call = per Pod, no state shared across Pods",
        "one taint + requirements evaluation per NodePool, memoized across all domains",
        "pod with nodeSelector pool: np-2az -> *np-3az not eligible -> us-east-1c excluded",
    ], title="ForEachDomain(pod)")
    arrow(ax, 760, 330, 760, 490, NAVY)

    ax.text(1045, 400, "Insert dedup: compare with\nlast producer pointer, O(1)",
            color=GRAY, fontsize=FS - 1, ha="center", va="center")
    save(fig, "pr3181-structure.png")


# ---------------------------------------------------------------- Figure 2
# Object-level view before the fix: zones as domains, nodes inside zones,
# pods on nodes. us-east-1c has no reachable node but is still counted.
def fig_object_before():
    fig, ax = new_fig(1200, 640)

    def zone(x, title, color=NAVY):
        box(ax, x, 80, 320, 260, color, None, title=title)

    def node(x, y, pod, np="NodePool np-2az"):
        box(ax, x, y, 260, 150, OLIVE, None, title=None)
        ax.text(x + 130, y + 25, f"Node ({np})", color=OLIVE, fontsize=FS - 1,
                ha="center", va="center")
        box(ax, x + 35, y + 55, 190, 60, NAVY, [pod], align="center", fs=FS - 1)

    zone(50, "Zone us-east-1a (Domain)")
    node(80, 150, "Pod np-2az-app-1")
    zone(440, "Zone us-east-1b (Domain)")
    node(470, 150, "Pod np-2az-app-2")

    zone(830, "Zone us-east-1c (Domain)", color=RED)
    ax.text(990, 180, "no Node", color=GRAY, fontsize=FS, ha="center")
    ax.text(990, 225, "only NodePool np-3az can", color=GRAY, fontsize=FS - 1,
            ha="center")
    ax.text(990, 260, "produce this Zone", color=GRAY, fontsize=FS - 1,
            ha="center")
    ax.text(990, 310, "still counted: 0", color=RED, fontsize=FS,
            ha="center", fontweight="bold")

    box(ax, 150, 420, 260, 60, RED, ["Pod np-2az-app-3 (Pending)"],
        align="center", fs=FS - 1, ls="--")
    box(ax, 470, 420, 260, 60, RED, ["Pod np-2az-app-4 (Pending)"],
        align="center", fs=FS - 1, ls="--")

    ax.text(600, 540, "counts = us-east-1a: 1, us-east-1b: 1, us-east-1c: 0  ->  min = 0, maxSkew: 1 violated",
            color=RED, fontsize=FS + 1, ha="center")
    ax.text(600, 590, "=> Karpenter refuses to provision new Nodes, 2 Pods stay Pending",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "object-before.png")


# ---------------------------------------------------------------- Figure 14
# PR #3181 ForEachDomain execution trace for the Figure 1 pod: per-iteration
# values of domain / np / seen / evaluation / eligible map / f(domain).
def fig_foreachdomain_trace():
    fig, ax = new_fig(1200, 560)

    top, rh = 70, 75
    cols = [40, 85, 230, 330, 410, 610, 900, 1160]
    headers = ["#", "domain", "np", "seen", "np.eligible(pod)",
               "eligible Map", "f(domain)"]
    rows = [
        ("1", '"us-east-1a"', "*np-2az", "false", "evaluate -> true",
         "{*np-2az: true}", 'f("us-east-1a"), break', OLIVE),
        ("2", '"us-east-1b"', "*np-2az", "true", "skip, reuse ok=true",
         "{*np-2az: true}", 'f("us-east-1b"), break', OLIVE),
        ("3", '"us-east-1c"', "*np-3az", "false", "evaluate -> false",
         "{*np-2az: true, *np-3az: false}", "not called -> excluded", RED),
    ]

    for i in range(len(rows) + 2):
        y = top + i * rh
        ax.plot([cols[0], cols[-1]], [y, y], color=GRAY, linewidth=1)
    for x in cols:
        ax.plot([x, x], [top, top + (len(rows) + 1) * rh], color=GRAY,
                linewidth=1)

    for j, h in enumerate(headers):
        ax.text((cols[j] + cols[j + 1]) / 2, top + rh / 2, h, color=NAVY,
                fontsize=FS, ha="center", va="center", fontweight="bold")
    for i, row in enumerate(rows):
        color = row[-1]
        for j, val in enumerate(row[:-1]):
            ax.text((cols[j] + cols[j + 1]) / 2, top + (i + 1.5) * rh, val,
                    color=color, fontsize=FS - 1, ha="center", va="center")

    ax.text(600, 420,
            "walk order assumed us-east-1a -> 1b -> 1c (Go map iteration order is random)",
            color=GRAY, fontsize=FS, ha="center")
    ax.text(600, 460,
            "*np-3az is skipped at us-east-1a by the break -> first evaluated at us-east-1c",
            color=GRAY, fontsize=FS, ha="center")
    ax.text(600, 505,
            "3 domains walked, 2 evaluations; f never called for us-east-1c -> excluded",
            color=RED, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "foreachdomain-trace.png")


# ---------------------------------------------------------------- Figure 15
# eligible() two-gate check for the Figure 1 pod: both pools pass the taint
# gate (no taints), only *np-2az passes the affinity gate (pool: np-2az matches).
def fig_eligible_gates():
    fig, ax = new_fig(1200, 580)

    ax.text(600, 45, "eligible(pod, nodeFilter)  -  pod nodeSelector: pool: np-2az",
            color=NAVY, fontsize=FS + 2, ha="center", fontweight="bold")

    ax.text(90, 150, "*np-2az", color=OLIVE, fontsize=FS + 2, ha="center",
            va="center", fontweight="bold")
    box(ax, 160, 100, 320, 100, OLIVE, [
        "1. TaintPolicy gate",
        "taints: none -> tolerated",
    ], align="center")
    box(ax, 580, 100, 430, 100, OLIVE, [
        "2. AffinityPolicy gate",
        "pool: np-2az matches nodeSelector",
    ], align="center")
    arrow(ax, 480, 150, 580, 150, OLIVE, "pass", lpos=0.5, loff=(0, -16))
    arrow(ax, 1010, 150, 1080, 150, OLIVE)
    ax.text(1125, 150, "true", color=OLIVE, fontsize=FS + 2, ha="center",
            va="center", fontweight="bold")

    ax.text(90, 330, "*np-3az", color=RED, fontsize=FS + 2, ha="center",
            va="center", fontweight="bold")
    box(ax, 160, 280, 320, 100, RED, [
        "1. TaintPolicy gate",
        "taints: none -> tolerated",
    ], align="center")
    box(ax, 580, 280, 430, 100, RED, [
        "2. AffinityPolicy gate",
        "pool: np-3az conflicts with pool: np-2az",
    ], align="center")
    arrow(ax, 480, 330, 580, 330, RED, "pass", lpos=0.5, loff=(0, -16))
    arrow(ax, 1010, 330, 1080, 330, RED)
    ax.text(1125, 330, "false", color=RED, fontsize=FS + 2, ha="center",
            va="center", fontweight="bold")

    ax.text(600, 460,
            "a NodePool is eligible only if it passes BOTH gates - any failure returns false immediately",
            color=GRAY, fontsize=FS + 1, ha="center")
    ax.text(600, 505,
            "these verdicts are the values stored in the eligible map: {*np-2az: true, *np-3az: false}",
            color=NAVY, fontsize=FS + 1, ha="center")
    save(fig, "eligible-gates.png")


# ---------------------------------------------------------------- Figure 16
# Object-level view with PR #3181: us-east-1c is excluded from the domains,
# all 4 pods land 2:2 across the reachable zones (one pod per node).
def fig_object_after():
    fig, ax = new_fig(1200, 640)

    def node(x, y, pod):
        box(ax, x, y, 260, 130, OLIVE, None)
        ax.text(x + 130, y + 22, "Node (NodePool np-2az)", color=OLIVE,
                fontsize=FS - 2, ha="center", va="center")
        box(ax, x + 35, y + 45, 190, 60, NAVY, [pod], align="center", fs=FS - 1)

    box(ax, 50, 80, 320, 380, NAVY, None, title="Zone us-east-1a (Domain)")
    node(80, 120, "Pod np-2az-app-1")
    node(80, 290, "Pod np-2az-app-3")

    box(ax, 440, 80, 320, 380, NAVY, None, title="Zone us-east-1b (Domain)")
    node(470, 120, "Pod np-2az-app-2")
    node(470, 290, "Pod np-2az-app-4")

    box(ax, 830, 80, 320, 380, GRAY, None, title="Zone us-east-1c", ls="--")
    ax.text(990, 240, "excluded from Domains:", color=GRAY, fontsize=FS,
            ha="center")
    ax.text(990, 285, "produced only by the", color=GRAY, fontsize=FS - 1,
            ha="center")
    ax.text(990, 320, "incompatible NodePool np-3az", color=GRAY, fontsize=FS - 1,
            ha="center")

    ax.text(600, 540, "counts = us-east-1a: 2, us-east-1b: 2  ->  skew = 0",
            color=OLIVE, fontsize=FS + 1, ha="center")
    ax.text(600, 590, "=> all 4 Pods Running, spread 2:2 across reachable Zones",
            color=OLIVE, fontsize=FS + 1, ha="center", fontweight="bold")
    save(fig, "object-after.png")


if __name__ == "__main__":
    fig_issue_scenario()
    fig_object_before()
    fig_object_after()
    fig_topology_pipeline()
    fig_domain_collection()
    fig_domain_seeding()
    fig_topologygroup_skew()
    fig_main_structure()
    fig_taint_duplication()
    fig_foreachdomain_rescan()
    fig_timeline()
    fig_pr2639()
    fig_pr2671()
    fig_pr3181()
    fig_foreachdomain_trace()
    fig_eligible_gates()
