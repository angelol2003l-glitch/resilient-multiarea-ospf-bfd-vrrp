"""Generate an animated GIF comparing OSPF failover without BFD vs with BFD
directly from the real measured ping logs in ../evidence/.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "evidence"
OUT_GIF = ROOT / "docs" / "assets" / "failover-bfd.gif"


def parse_1pps_log(path: Path, total: int) -> list[float | None]:
    """Return list of RTT (ms) or None for each seq in [0, total)."""
    rtts: list[float | None] = [None] * total
    pat = re.compile(r"seq=(\d+).*?time=([\d.]+)\s*ms")
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = pat.search(line)
        if m:
            seq = int(m.group(1))
            if 0 <= seq < total:
                rtts[seq] = float(m.group(2))
    return rtts


def parse_10pps_log(path: Path, total: int) -> list[float | None]:
    """Return list of RTT (ms) or None for each icmp_seq in [1, total]."""
    rtts: list[float | None] = [None] * total
    pat = re.compile(r"icmp_seq=(\d+).*?time=([\d.]+)\s*ms")
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = pat.search(line)
        if m:
            seq = int(m.group(1)) - 1
            if 0 <= seq < total:
                rtts[seq] = float(m.group(2))
    return rtts


def make_frame(
    t_sec: int,
    no_bfd: list[float | None],
    with_bfd: list[float | None],
    with_bfd_10pps: list[float | None],
    cut_sec: int = 5,
) -> Image.Image:
    fig = plt.figure(figsize=(11, 5.6), dpi=100, facecolor="#0d1117")
    gs = fig.add_gridspec(
        2, 2, height_ratios=[1.15, 0.85], hspace=0.45, wspace=0.22,
        left=0.07, right=0.96, top=0.80, bottom=0.11,
    )

    fig.suptitle(
        "Corte de enlace R1-R2: OSPF puro vs OSPF + BFD (medicion real en GNS3)",
        color="#f0f6fc", fontsize=13.5, fontweight="bold", y=0.95,
    )
    status_txt = (
        f"t = {t_sec:02d}s  |  Estado: NORMAL (R1 -> R2 -> R3)"
        if t_sec < cut_sec
        else f"t = {t_sec:02d}s  |  EVENTO: Corte silencioso en R2 eth0 (iptables DROP) en t={cut_sec}s"
    )
    status_color = "#38bdf8" if t_sec < cut_sec else "#fb923c"
    fig.text(0.5, 0.885, status_txt, ha="center", color=status_color, fontsize=10.5, fontweight="bold")

    ax1 = fig.add_subplot(gs[0, 0], facecolor="#161b22")
    n_no = min(t_sec + 1, len(no_bfd))
    xs = list(range(n_no))
    colors = ["#22c55e" if no_bfd[i] is not None else "#ef4444" for i in xs]
    heights = [no_bfd[i] if no_bfd[i] is not None else 2.8 for i in xs]
    ax1.bar(xs, heights, color=colors, width=0.85, edgecolor="none")
    ax1.axvline(cut_sec + 0.5, color="#f59e0b", linestyle="--", linewidth=1.3)
    lost_no = sum(1 for i in xs if no_bfd[i] is None)
    ax1.set_xlim(-0.5, len(no_bfd) - 0.5)
    ax1.set_ylim(0, 3.2)
    ax1.set_title(
        f"SIN BFD (OSPF Dead Timer 40 s) - Perdidos: {lost_no} / {n_no}",
        color="#fca5a5" if lost_no > 0 else "#e2e8f0", fontsize=10.2, fontweight="bold",
    )
    ax1.set_ylabel("RTT (ms) / Drop", color="#cbd5e1", fontsize=9)
    ax1.set_xlabel("Tiempo (s)  [verde = OK, rojo = perdido]", color="#94a3b8", fontsize=8.5)
    ax1.tick_params(colors="#94a3b8", labelsize=8)
    for sp in ax1.spines.values():
        sp.set_color("#30363d")

    ax2 = fig.add_subplot(gs[0, 1], facecolor="#161b22")
    n_b = min(t_sec + 1, len(with_bfd))
    xs2 = list(range(n_b))
    colors2 = ["#22c55e" if with_bfd[i] is not None else "#ef4444" for i in xs2]
    heights2 = [with_bfd[i] if with_bfd[i] is not None else 2.8 for i in xs2]
    ax2.bar(xs2, heights2, color=colors2, width=0.85, edgecolor="none")
    ax2.axvline(cut_sec + 0.5, color="#f59e0b", linestyle="--", linewidth=1.3)
    lost_b = sum(1 for i in xs2 if with_bfd[i] is None)
    ax2.set_xlim(-0.5, len(with_bfd) - 0.5)
    ax2.set_ylim(0, 3.2)
    ax2.set_title(
        f"CON BFD (100 ms x 3 = 300 ms) - Perdidos: {lost_b} / {n_b}",
        color="#86efac", fontsize=10.2, fontweight="bold",
    )
    ax2.set_xlabel("Tiempo (s)  [verde = OK, rojo = perdido]", color="#94a3b8", fontsize=8.5)
    ax2.tick_params(colors="#94a3b8", labelsize=8)
    for sp in ax2.spines.values():
        sp.set_color("#30363d")

    ax3 = fig.add_subplot(gs[1, :], facecolor="#161b22")
    t10 = [i * 0.1 for i in range(len(with_bfd_10pps))]
    colors3 = ["#22c55e" if v is not None else "#ef4444" for v in with_bfd_10pps]
    heights3 = [v if v is not None else 2.0 for v in with_bfd_10pps]
    ax3.bar(t10, heights3, color=colors3, width=0.085, edgecolor="none")
    ax3.axvline(2.0, color="#f59e0b", linestyle="--", linewidth=1.3)
    ax3.annotate(
        "Solo 3 paquetes perdidos\n(icmp_seq 21-23, ~300 ms)",
        xy=(2.2, 2.0), xytext=(3.1, 1.75),
        color="#fde68a", fontsize=9, fontweight="bold",
        arrowprops=dict(arrowstyle="->", color="#fde68a", lw=1.2),
    )
    ax3.set_xlim(-0.1, 8.05)
    ax3.set_ylim(0, 2.35)
    ax3.set_title(
        "Zoom 10 pps - CON BFD (ping -i 0.1): 77/80 recibidos (3.75% perdida)",
        color="#e2e8f0", fontsize=10, fontweight="bold",
    )
    ax3.set_ylabel("RTT (ms)", color="#cbd5e1", fontsize=9)
    ax3.set_xlabel("Tiempo desde inicio de captura 10 pps (s)", color="#94a3b8", fontsize=8.5)
    ax3.tick_params(colors="#94a3b8", labelsize=8)
    for sp in ax3.spines.values():
        sp.set_color("#30363d")

    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return Image.open(buf).convert("P", palette=Image.ADAPTIVE)


def main() -> None:
    OUT_GIF.parent.mkdir(parents=True, exist_ok=True)
    no_bfd = parse_1pps_log(EVIDENCE / "ping_no_bfd.log", 60)
    with_bfd = parse_1pps_log(EVIDENCE / "ping_with_bfd.log", 25)
    with_bfd_10pps = parse_10pps_log(EVIDENCE / "ping_with_bfd_10pps.log", 80)

    frames: list[Image.Image] = []
    steps = list(range(0, 60, 2))
    if steps[-1] != 59:
        steps.append(59)
    for t in steps:
        frames.append(make_frame(t, no_bfd, with_bfd, with_bfd_10pps))
    durations = [160] * (len(frames) - 1) + [1800]

    frames[0].save(
        OUT_GIF,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    print(f"Saved {OUT_GIF} ({OUT_GIF.stat().st_size} bytes, {len(frames)} frames)")


if __name__ == "__main__":
    main()
