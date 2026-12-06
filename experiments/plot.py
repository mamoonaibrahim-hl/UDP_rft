"""Validate experiment results and generate the proposal graphs G1-G7."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent

CONFIG = [
    "scenario",
    "mode",
    "window",
    "file_size",
    "delay_ms",
    "jitter_ms",
    "loss_pct",
    "duplicate_pct",
    "corrupt_pct",
    "reorder_pct",
    "rate_mbps",
]

METRICS = [
    "completion_s",
    "goodput_mbps",
    "retransmissions",
    "retrans_ratio_pct",
    "probe_rtt_ms",
]

LABELS = {
    1: "Stop-and-wait (W=1)",
    32: "Go-Back-N (W=32)",
}

COLORS = {
    1: "#2563eb",
    32: "#d97706",
}

STANDARD_S1_SIZES = [0, 1, 1024, 1048576, 10485760]


def load_results(folder, scenario):
    path = folder / f"{scenario}.csv"
    data = pd.read_csv(path)
    if "jitter_ms" not in data.columns:
        data["jitter_ms"] = 0  # Older runner schema had no jitter setting.

    required = CONFIG + METRICS + ["rep", "status", "hash_ok"]
    missing = sorted(set(required) - set(data.columns))

    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}")

    if data.empty:
        raise ValueError(f"{path.name}: no results")

    numeric = [
        column
        for column in required
        if column not in ("scenario", "mode", "status", "hash_ok")
    ]

    for column in numeric:
        data[column] = pd.to_numeric(data[column], errors="raise")

    values = data[numeric].to_numpy(dtype=float)

    if not np.isfinite(values).all():
        raise ValueError(f"{path.name}: missing or non-finite numbers")

    if (values < 0).any():
        raise ValueError(f"{path.name}: negative measurement or setting")

    if (data["completion_s"] <= 0).any():
        raise ValueError(f"{path.name}: completion time must be positive")

    for column in ("window", "file_size", "rep"):
        if (data[column] % 1 != 0).any():
            raise ValueError(f"{path.name}: {column} must be an integer")

    if not data["window"].between(1, 256).all():
        raise ValueError(f"{path.name}: invalid window size")

    if (data["rep"] < 1).any():
        raise ValueError(f"{path.name}: repetition must start at 1")

    percentages = [
        "loss_pct",
        "duplicate_pct",
        "corrupt_pct",
        "reorder_pct",
        "retrans_ratio_pct",
    ]

    for column in percentages:
        if not data[column].between(0, 100).all():
            raise ValueError(f"{path.name}: invalid {column}")

    if not data["scenario"].astype(str).eq(scenario).all():
        raise ValueError(f"{path.name}: unexpected scenario")

    hash_ok = (
        data["hash_ok"]
        .astype(str)
        .str.strip()
        .str.lower()
        .eq("true")
    )

    status_ok = data["status"].astype(str).str.strip().eq("OK")

    if not (hash_ok & status_ok).all():
        bad = data.loc[
            ~(hash_ok & status_ok),
            ["mode", "window", "file_size", "rep", "status", "hash_ok"],
        ]
        raise ValueError(
            f"{path.name}: unsuccessful or unverified runs:\n"
            f"{bad.to_string(index=False)}"
        )

    if data.duplicated(CONFIG + ["rep"]).any():
        raise ValueError(f"{path.name}: duplicate configuration/repetition")

    expected_modes = data["window"].map(
        lambda window: "stop-and-wait" if window == 1 else "sliding"
    )

    valid_modes = data["mode"].eq(expected_modes)
    if scenario == "s8":
        valid_modes |= data["mode"].eq("selective") & data["window"].gt(1)
    if not valid_modes.all():
        raise ValueError(f"{path.name}: mode and window do not agree")

    data["hash_ok"] = hash_ok

    print(f"{scenario.upper()}: {len(data)} verified runs")
    return data


def make_summary(data):
    grouped = data.groupby(CONFIG, dropna=False, sort=True)

    counts = grouped.size().rename("runs")
    stats = grouped[METRICS].agg(["mean", "std"])
    stats.columns = [
        f"{metric}_{stat}" for metric, stat in stats.columns
    ]

    summary = counts.to_frame().join(stats).reset_index()

    # Standard deviation stays blank for single-run configurations.
    return summary


def select_main_results(summary, scenario):
    clean_extras = (
        summary["jitter_ms"].eq(0)
        & summary["duplicate_pct"].eq(0)
        & summary["corrupt_pct"].eq(0)
        & summary["reorder_pct"].eq(0)
        & summary["rate_mbps"].eq(0)
    )

    selected = summary.loc[
        clean_extras & summary["window"].isin([1, 32])
    ].copy()

    if scenario == "s1":
        selected = selected.loc[
            selected["delay_ms"].eq(0)
            & selected["loss_pct"].eq(0)
            & selected["file_size"].isin(STANDARD_S1_SIZES)
        ]
        expected_x = STANDARD_S1_SIZES
        x = "file_size"

    elif scenario == "s2":
        selected = selected.loc[
            selected["file_size"].eq(1048576)
            & selected["loss_pct"].eq(0)
        ]
        expected_x = [0, 25, 50, 100]
        x = "delay_ms"

    else:
        selected = selected.loc[
            selected["file_size"].eq(1048576)
            & selected["delay_ms"].eq(50)
        ]
        expected_x = [0, 1, 2, 5, 10]
        x = "loss_pct"

    for window in (1, 32):
        part = selected.loc[selected["window"].eq(window)]

        if (
            len(part) != len(expected_x)
            or set(part[x]) != set(expected_x)
        ):
            raise ValueError(
                f"{scenario.upper()}: incomplete or ambiguous "
                f"main configuration grid for W={window}"
            )

        if (part["runs"] < 3).any():
            raise ValueError(
                f"{scenario.upper()}: main plots require at least "
                f"three runs per configuration for W={window}"
            )

    return selected


def save_figure(fig, folder, name):
    fig.savefig(folder / f"{name}.png", dpi=200)
    fig.savefig(folder / f"{name}.pdf")
    plt.close(fig)
    print(f"Saved {name}.png and {name}.pdf")


def plot_s1(summary, folder):
    fig, ax = plt.subplots(figsize=(9, 5.5), layout="constrained")
    positions = np.arange(len(STANDARD_S1_SIZES))

    for window, offset in ((1, -0.06), (32, 0.06)):
        part = (
            summary.loc[summary["window"].eq(window)]
            .set_index("file_size")
            .loc[STANDARD_S1_SIZES]
        )

        # Points avoid implying a continuous file-size relationship.
        ax.errorbar(
            positions + offset,
            part["completion_s_mean"].to_numpy(),
            yerr=part["completion_s_std"].to_numpy(),
            fmt="o",
            capsize=4,
            color=COLORS[window],
            label=LABELS[window],
        )

    ax.set_xticks(
        positions,
        ["0 B", "1 B", "1 KiB", "1 MiB", "10 MiB"],
    )
    ax.set_yscale("log")
    ax.set_xlabel("File size (categorical spacing)")
    ax.set_ylabel("Completion time (seconds, log scale)")
    ax.set_title("S1: Completion time by file size")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    fig.supxlabel(
        "Mean ± sample standard deviation; at least 3 runs per point.",
        fontsize=9,
    )

    save_figure(fig, folder, "s1_completion_by_size")


def plot_lines(summary, x, metric, title, xlabel, ylabel, name, folder):
    fig, ax = plt.subplots(figsize=(9, 5.5), layout="constrained")

    for window in (1, 32):
        part = summary.loc[
            summary["window"].eq(window)
        ].sort_values(x)

        ax.errorbar(
            part[x].to_numpy(),
            part[f"{metric}_mean"].to_numpy(),
            yerr=part[f"{metric}_std"].to_numpy(),
            marker="o",
            capsize=4,
            linewidth=1.8,
            color=COLORS[window],
            label=LABELS[window],
        )

    if metric == "retrans_ratio_pct" and x == "loss_pct":
        loss = np.linspace(summary[x].min(), summary[x].max(), 201)
        ax.plot(loss, (1 - (1 - loss / 100) ** 2) * 100, "--",
                color="#374151", label="Stop-and-wait expectation: 1 - (1-p)^2")

    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_xticks(sorted(summary[x].unique()))
    if name == "s2_goodput_vs_delay":
        ax.set_yscale("log")
        ax.set_ylabel("Goodput (Mbps, log scale)")
    else:
        ax.set_ylim(bottom=0)
    ax.grid(alpha=0.25)
    ax.legend()

    fig.supxlabel(
        "Mean ± sample standard deviation; at least 3 runs per point.",
        fontsize=9,
    )

    save_figure(fig, folder, name)
def plot_s4(results_folder, output_folder):
    """Summarise S4 and compare measured goodput with an ideal rate."""
    data = load_results(results_folder, "s4")

    windows = [1, 2, 4, 8, 16, 32, 64, 128]

    expected_settings = {
        "file_size": 1048576,
        "jitter_ms": 0,
        "delay_ms": 50,
        "duplicate_pct": 0,
        "corrupt_pct": 0,
        "reorder_pct": 0,
        "rate_mbps": 10,
    }

    for column, expected in expected_settings.items():
        if not data[column].eq(expected).all():
            raise ValueError(f"S4: unexpected {column}")

    if set(data["loss_pct"]) != {0, 2}:
        raise ValueError("S4: expected 0% and 2% loss")

    for loss in (0, 2):
        part = data.loc[data["loss_pct"].eq(loss)]

        if set(part["window"]) != set(windows):
            raise ValueError(f"S4: missing window sizes at {loss}% loss")

        for window in windows:
            runs = part.loc[part["window"].eq(window)]

            if len(runs) != 3 or set(runs["rep"]) != {1, 2, 3}:
                raise ValueError(
                    f"S4: expected repetitions 1, 2, 3 "
                    f"for W={window}, loss={loss}%"
                )

    if not data["probe_rtt_ms"].gt(0).all():
        raise ValueError("S4: measured RTT must be positive")

    # Ideal reference: min(W * payload bits / measured RTT, link rate).
    # Chunk size is 1024 bytes in these experiments.
    data["ideal_goodput_mbps"] = np.minimum(
        data["window"] * 1024 * 8
        / (data["probe_rtt_ms"] / 1000)
        / 1_000_000,
        data["rate_mbps"],
    )

    summary = make_summary(data)

    ideal = (
        data.groupby(CONFIG, dropna=False)["ideal_goodput_mbps"]
        .mean()
        .rename("ideal_goodput_mbps_mean")
        .reset_index()
    )

    summary = summary.merge(
        ideal,
        on=CONFIG,
        validate="one_to_one",
    )

    summary.to_csv(
        output_folder / "s4_summary.csv",
        index=False,
    )

    charts = [
        (
            "goodput_mbps",
            "Goodput (Mbps)",
            "S4: Goodput versus window size",
            "s4_goodput_vs_window",
        ),
        (
            "retrans_ratio_pct",
            "DATA retransmission ratio (%)",
            "S4: Retransmissions versus window size",
            "s4_retransmissions_vs_window",
        ),
    ]

    for metric, ylabel, title, filename in charts:
        fig, ax = plt.subplots(
            figsize=(9, 5.5),
            layout="constrained",
        )

        for loss, color in ((0, "#2563eb"), (2, "#d97706")):
            part = summary.loc[
                summary["loss_pct"].eq(loss)
            ].sort_values("window")

            ax.errorbar(
                part["window"].to_numpy(),
                part[f"{metric}_mean"].to_numpy(),
                yerr=part[f"{metric}_std"].to_numpy(),
                marker="o",
                capsize=4,
                color=color,
                label=f"{loss}% loss per direction",
            )

        if metric == "goodput_mbps":
            reference = summary.loc[
                summary["loss_pct"].eq(0)
            ].sort_values("window")

            ax.plot(
                reference["window"].to_numpy(),
                reference["ideal_goodput_mbps_mean"].to_numpy(),
                "--",
                color="#374151",
                label="Ideal no-loss reference using measured probe RTT",
            )

            ax.axhline(
                10,
                color="#6b7280",
                linestyle=":",
                label="Configured rate limit: 10 Mbps",
            )

        ax.set_xscale("log", base=2)
        ax.set_xticks(windows)
        ax.set_xticklabels([str(w) for w in windows])
        ax.set_ylim(bottom=0)
        ax.set_xlabel("Sender window size (chunks)")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.grid(alpha=0.25)
        ax.legend(fontsize=9)

        fig.supxlabel(
            "1 MiB file; 50 ms configured one-way delay; "
            "mean ± sample SD from 3 runs.",
            fontsize=9,
        )

        save_figure(fig, output_folder, filename)

    print("\nS4 summary:")
    print(
        summary[
            [
                "window",
                "loss_pct",
                "runs",
                "goodput_mbps_mean",
                "goodput_mbps_std",
                "retrans_ratio_pct_mean",
                "probe_rtt_ms_mean",
            ]
        ].to_string(index=False)
    )

def read_special(folder, name, numeric, flags, keys):
    """Validate scenario-specific CSVs without treating expected aborts as transfers."""
    data = pd.read_csv(folder / f"{name}.csv")
    required = set(numeric + flags + keys + ["scenario", "status"])
    if data.empty or not required.issubset(data.columns):
        raise ValueError(f"{name}: empty file or missing columns {sorted(required-set(data.columns))}")
    if not data["scenario"].eq(name).all() or not data["status"].eq("OK").all():
        raise ValueError(f"{name}: unexpected scenario or failed run")
    for column in numeric:
        data[column] = pd.to_numeric(data[column], errors="raise")
        if not np.isfinite(data[column]).all() or (data[column] < 0).any():
            raise ValueError(f"{name}: invalid {column}")
    for column in flags:
        value = data[column].astype(str).str.lower().str.strip()
        if not value.eq("true").all():
            raise ValueError(f"{name}: {column} is not True on every run")
        data[column] = True
    if data.duplicated(keys).any():
        raise ValueError(f"{name}: duplicate run keys")
    if set(data["rep"]) != {1, 2, 3}:
        raise ValueError(f"{name}: expected repetitions 1, 2, 3")
    for column, expected in (("file_size", 1048576), ("window", 32), ("delay_ms", 50)):
        if not data[column].eq(expected).all():
            raise ValueError(f"{name}: unexpected {column}")
    return data


def validate_week6(folder):
    """Check all additional inputs before generating graphs."""
    outage = read_special(
        folder, "s5a",
        ["rep", "file_size", "window", "delay_ms", "baseline_s", "outage_start_s",
         "outage_len_s", "completion_s", "first_ack_after_s", "recovery_s", "retransmissions"],
        ["hash_ok", "recovery_ok_4s"], ["rep"],
    )
    if not outage["outage_len_s"].eq(5).all() or not outage["recovery_s"].le(4).all():
        raise ValueError("S5a: expected five-second outage and recovery within four seconds")
    calculated = outage["first_ack_after_s"] - outage["outage_start_s"] - outage["outage_len_s"]
    if not np.allclose(calculated, outage["recovery_s"], atol=0.002, rtol=0):
        raise ValueError("S5a: inconsistent reported recovery times")
    stopped = read_special(
        folder, "s5b",
        ["rep", "file_size", "window", "delay_ms", "killed_at_s", "abort_after_kill_s",
         "abort_after_last_ack_s", "exit_code"], ["within_30s"], ["rep"],
    )
    if not stopped["exit_code"].eq(1).all() or not stopped["abort_after_kill_s"].le(30).all():
        raise ValueError("S5b: expected error exit within thirty seconds")
    concurrent = read_special(
        folder, "s7",
        ["rep", "file_size", "window", "delay_ms", "completion_s", "goodput_mbps", "retransmissions"],
        ["hash_ok"], ["rep", "run", "client"],
    )
    expected = {("single", "A"), ("concurrent", "A"), ("concurrent", "B")}
    for rep, group in concurrent.groupby("rep"):
        if set(zip(group["run"], group["client"])) != expected:
            raise ValueError(f"S7: incomplete single/concurrent comparison for repetition {rep}")
    if not concurrent["completion_s"].gt(0).all():
        raise ValueError("S7: non-positive completion time")
    extension = load_results(folder, "s8")
    grouped = extension.groupby(CONFIG, dropna=False)
    expected_conditions = {(50, 5, 0), (10, 0, 25)}
    if len(grouped) != 4 or set(extension["mode"]) != {"sliding", "selective"}:
        raise ValueError("S8: expected four configurations with both modes")
    for mode, group in extension.groupby("mode"):
        if set(zip(group.delay_ms, group.loss_pct, group.reorder_pct)) != expected_conditions:
            raise ValueError(f"S8: unexpected conditions for {mode}")
    for _, group in grouped:
        if len(group) != 3 or set(group["rep"]) != {1, 2, 3}:
            raise ValueError("S8: expected three repetitions per configuration")
    for column, expected_value in (("file_size",1048576), ("window",32),
                                   ("duplicate_pct",0), ("corrupt_pct",0),
                                   ("rate_mbps",0), ("jitter_ms",0)):
        if not extension[column].eq(expected_value).all():
            raise ValueError(f"S8: unexpected {column}")
    robustness = load_results(folder, "s6")
    if len(robustness.groupby(CONFIG)) != 3:
        raise ValueError("S6: expected three impairment configurations")
    for _, group in robustness.groupby(CONFIG):
        if len(group) != 3 or set(group["rep"]) != {1,2,3}:
            raise ValueError("S6: expected three repetitions per configuration")
    logs = {}
    required = ["elapsed_seconds", "sequence", "base", "next_seq", "data_retransmissions"]
    for rep in (1, 2, 3):
        path = folder / "s5_logs" / f"s5a_rep{rep}.csv"
        log = pd.read_csv(path)
        if log.empty or not set(required + ["event"]).issubset(log.columns):
            raise ValueError(f"{path.name}: missing event columns")
        for column in required:
            log[column] = pd.to_numeric(log[column], errors="raise")
            if not np.isfinite(log[column]).all() or (log[column] < 0).any():
                raise ValueError(f"{path.name}: invalid {column}")
        if not log.elapsed_seconds.is_monotonic_increasing:
            raise ValueError(f"{path.name}: timestamps are not ordered")
        if not {"SEND_DATA", "RESEND_DATA", "ACK_ADVANCE", "TIMEOUT_DATA", "FINISH_OK"}.issubset(set(log.event)):
            raise ValueError(f"{path.name}: missing outage/recovery events")
        row = outage.loc[outage.rep.eq(rep)].iloc[0]
        if int(log.loc[log.event.eq("ACK_ADVANCE"), "sequence"].max()) != 1024:
            raise ValueError(f"{path.name}: final cumulative ACK does not confirm the file")
        if int(log.event.eq("RESEND_DATA").sum()) != row.retransmissions:
            raise ValueError(f"{path.name}: retransmission count disagrees with summary")
        resumed = log.loc[log.event.eq("ACK_ADVANCE") &
                          log.elapsed_seconds.gt(row.outage_start_s + row.outage_len_s)]
        if resumed.empty or abs(resumed.elapsed_seconds.iloc[0] - row.first_ack_after_s) > 0.002:
            raise ValueError(f"{path.name}: recovery ACK disagrees with summary")
        logs[rep] = log
    return outage, stopped, concurrent, extension, robustness, logs


def export_group_summary(data, keys, metrics, path):
    grouped = data.groupby(keys, dropna=False, sort=True)
    summary = grouped[metrics].agg(["mean", "std"])
    summary.columns = [f"{metric}_{stat}" for metric, stat in summary.columns]
    summary = grouped.size().rename("runs").to_frame().join(summary).reset_index()
    summary.to_csv(path, index=False)
    return summary


def plot_week6(datasets, summaries, extra, folder):
    """Generate the proposal's G1-G7 figures and source-backed tables."""
    import shutil

    outage, stopped, concurrent, extension, robustness, logs = extra
    plot_lines(
        summaries["s2"], "delay_ms", "completion_s",
        "G1: Completion time versus delay (1 MiB, 0% loss)",
        "Configured one-way delay (ms)", "Completion time (seconds)",
        "g1_completion_vs_delay", folder,
    )
    # Preserve the existing output filenames while providing explicit G IDs.
    for old, new in (("s3_goodput_vs_loss", "g2_goodput_vs_loss"),
                     ("s3_retransmissions_vs_loss", "g3_retransmissions_vs_loss"),
                     ("s4_goodput_vs_window", "g4_goodput_vs_window")):
        for suffix in ("png", "pdf"):
            shutil.copyfile(folder / f"{old}.{suffix}", folder / f"{new}.{suffix}")

    # T1 includes every observed S1-S3 configuration, including single-run extras.
    combined = pd.concat([make_summary(datasets[s]) for s in ("s1", "s2", "s3")], ignore_index=True)
    combined.to_csv(folder / "t1_s1_s3_summary.csv", index=False)
    curve = summaries["s3"][["loss_pct"]].drop_duplicates().sort_values("loss_pct")
    curve["stop_and_wait_expectation_pct"] = (1 - (1 - curve.loss_pct / 100) ** 2) * 100
    curve.to_csv(folder / "g3_theory.csv", index=False)

    # Plot real packet events for every outage repetition, not a constructed trace.
    fig, axes = plt.subplots(3, 1, figsize=(11, 10), sharex=True, sharey=True)
    for ax, rep in zip(axes, (1, 2, 3)):
        row = outage.loc[outage.rep.eq(rep)].iloc[0]
        log = logs[rep]
        for event, marker, color, label in (
            ("SEND_DATA", ".", "#2563eb", "First DATA send"),
            ("RESEND_DATA", "x", "#d97706", "DATA retransmission"),
            ("TIMEOUT_DATA", "*", "#dc2626", "Oldest-chunk timeout"),
        ):
            part = log.loc[log.event.eq(event)]
            ax.scatter(part.elapsed_seconds, part.sequence, s=14 if marker != "*" else 65,
                       marker=marker, color=color, label=label, alpha=0.8)
        acks = log.loc[log.event.eq("ACK_ADVANCE")]
        ax.step(acks.elapsed_seconds, acks.sequence, where="post", color="#15803d",
                linewidth=1.1, label="Cumulative ACK: next expected chunk")
        end = row.outage_start_s + row.outage_len_s
        ax.axvspan(row.outage_start_s, end, color="#9ca3af", alpha=0.22, label="Nominal outage interval")
        ax.axvline(row.first_ack_after_s, color="#7e22ce", linestyle="--", linewidth=1,
                   label="First advancing ACK after nominal outage")
        ax.set_title(f"Repetition {rep}: reported recovery {row.recovery_s:.3f} s")
        ax.set_ylabel("Chunk index / ACK number")
        ax.grid(alpha=0.2)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.95), ncol=2, fontsize=9)
    axes[-1].set_xlabel("Client elapsed time (seconds)")
    fig.suptitle("G5: Sequence numbers and recovery around a five-second outage", fontsize=13, y=0.99)
    fig.supxlabel("Actual client events; shaded boundaries use runner timing and are approximate on the client clock.", fontsize=9)
    fig.tight_layout(rect=(0, 0.04, 1, 0.86))
    save_figure(fig, folder, "g5_outage_sequence_timeline")
    outage.to_csv(folder / "s5a_validated.csv", index=False)
    stopped.to_csv(folder / "s5b_validated.csv", index=False)
    export_group_summary(outage, ["scenario"], ["completion_s", "recovery_s", "retransmissions"], folder / "s5a_summary.csv")
    export_group_summary(stopped, ["scenario"], ["abort_after_kill_s", "abort_after_last_ack_s"], folder / "s5b_summary.csv")

    concurrency = export_group_summary(
        concurrent, ["run", "client"], ["completion_s", "goodput_mbps", "retransmissions"], folder / "s7_summary.csv")
    fig, ax = plt.subplots(figsize=(9, 5.5), layout="constrained")
    groups = [("single", "A"), ("concurrent", "A"), ("concurrent", "B")]
    for index, (run, client) in enumerate(groups):
        row = concurrency.loc[concurrency.run.eq(run) & concurrency.client.eq(client)].iloc[0]
        ax.bar(index, row.completion_s_mean, yerr=row.completion_s_std, capsize=5,
               color=["#2563eb", "#d97706", "#15803d"][index], width=0.6)
        ax.scatter(np.full(3, index) + np.linspace(-0.09, 0.09, 3),
                   concurrent.loc[concurrent.run.eq(run) & concurrent.client.eq(client), "completion_s"],
                   color="#111827", s=18, zorder=3)
    ax.set_xticks(range(3), ["Single client A", "Concurrent client A", "Concurrent client B"])
    ax.set_ylabel("Per-file completion time (seconds)")
    ax.set_title("G6: Single versus concurrent transfers")
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", alpha=0.2)
    fig.supxlabel("1 MiB per client; W=32; 50 ms one-way delay; mean ± sample SD, 3 runs per bar.\nDots are individual runs; concurrent clients belong to the same three paired trials.", fontsize=9)
    save_figure(fig, folder, "g6_concurrent_completion")

    extension_summary = make_summary(extension)
    extension_summary.to_csv(folder / "s8_summary.csv", index=False)
    make_summary(robustness).to_csv(folder / "s6_summary.csv", index=False)
    fig, axes = plt.subplots(2, 2, figsize=(11, 8), layout="constrained")
    contexts = [(50, 5, 0, "5% loss per direction; 50 ms delay"),
                (10, 0, 25, "25% reordering; 10 ms delay")]
    for row_index, (delay, loss, reorder, title) in enumerate(contexts):
        for col_index, (metric, ylabel) in enumerate(
            [("goodput_mbps", "Goodput (Mbps)"), ("retrans_ratio_pct", "DATA retransmission ratio (%)")]):
            ax = axes[row_index, col_index]
            for index, mode in enumerate(("sliding", "selective")):
                row = extension_summary.loc[
                    extension_summary.delay_ms.eq(delay) & extension_summary.loss_pct.eq(loss) &
                    extension_summary.reorder_pct.eq(reorder) & extension_summary["mode"].eq(mode)].iloc[0]
                ax.bar(index, row[f"{metric}_mean"], yerr=row[f"{metric}_std"], capsize=5,
                       width=0.6, color=["#2563eb", "#d97706"][index])
            ax.set_xticks([0,1], ["Go-Back-N", "Selective"])
            ax.set_ylabel(ylabel)
            ax.set_title(title, fontsize=11)
            ax.set_ylim(bottom=0)
            ax.grid(axis="y", alpha=0.2)
    fig.suptitle("G7: Selective retransmission versus Go-Back-N", fontsize=14)
    fig.supxlabel("1 MiB; W=32; mean ± sample SD from 3 runs per mode/condition.\nSeparate panel scales; adaptive timeout was not implemented or tested.", fontsize=9)
    save_figure(fig, folder, "g7_selective_comparison")

    names = ["g1_completion_vs_delay", "g2_goodput_vs_loss", "g3_retransmissions_vs_loss",
             "g4_goodput_vs_window", "g5_outage_sequence_timeline", "g6_concurrent_completion", "g7_selective_comparison"]
    sources = ["s2.csv", "s3.csv", "s3.csv", "s4.csv", "s5a.csv + s5_logs/s5a_rep1..3.csv", "s7.csv", "s8.csv"]
    pd.DataFrame({"graph": [f"G{i}" for i in range(1,8)], "filename_stem": names,
                  "source": sources}).to_csv(folder / "graph_manifest.csv", index=False)
    print("G1-G7 and T1 generated. G7 covers selective retransmission only; E2 is unavailable.")



def main():
    parser = argparse.ArgumentParser(
        description="Validate and plot S1-S4 or the full G1-G7 results."
    )
    parser.add_argument(
        "--results",
        type=Path,
        default=ROOT / "results",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "results" / "plots",
    )
    parser.add_argument("--scope", choices=["all", "core"], default="all",
                        help="all: G1-G7; core: legacy S1-S4 plots only")
    args = parser.parse_args()
    extra = validate_week6(args.results) if args.scope == "all" else None

    datasets = {}
    summaries = {}
    main_results = {}

    # Validate every input before creating output files.
    for scenario in ("s1", "s2", "s3"):
        data = load_results(args.results, scenario)
        summary = make_summary(data)

        datasets[scenario] = data
        summaries[scenario] = summary
        main_results[scenario] = select_main_results(
            summary, scenario
        )

    args.out.mkdir(parents=True, exist_ok=True)

    plt.rcParams.update({
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
    })

    for scenario, summary in summaries.items():
        summary.to_csv(
            args.out / f"{scenario}_summary.csv",
            index=False,
        )

    # Include every S1 size in the correctness table,
    # including the two single-run 64 KiB configurations.
    correctness = (
        datasets["s1"]
        .groupby(CONFIG, dropna=False)
        .agg(
            runs=("hash_ok", "size"),
            matching_hashes=("hash_ok", "sum"),
        )
        .reset_index()
    )
    correctness["success_pct"] = (
        correctness["matching_hashes"]
        / correctness["runs"]
        * 100
    )
    correctness.to_csv(
        args.out / "s1_correctness.csv",
        index=False,
    )

    plot_s1(main_results["s1"], args.out)

    plot_lines(
        main_results["s2"],
        x="delay_ms",
        metric="goodput_mbps",
        title="S2: Goodput versus delay (1 MiB, 0% loss)",
        xlabel="Configured one-way delay (ms)",
        ylabel="Goodput (Mbps)",
        name="s2_goodput_vs_delay",
        folder=args.out,
    )

    plot_lines(
        main_results["s3"],
        x="loss_pct",
        metric="goodput_mbps",
        title="S3: Goodput versus loss (1 MiB, 50 ms one-way delay)",
        xlabel="Configured packet loss per direction (%)",
        ylabel="Goodput (Mbps)",
        name="s3_goodput_vs_loss",
        folder=args.out,
    )

    plot_lines(
        main_results["s3"],
        x="loss_pct",
        metric="retrans_ratio_pct",
        title="S3: Retransmissions versus loss (1 MiB, 50 ms delay)",
        xlabel="Configured packet loss per direction (%)",
        ylabel="DATA retransmission ratio (%)",
        name="s3_retransmissions_vs_loss",
        folder=args.out,
    )
    plot_s4(args.results, args.out)
    if extra is not None:
        plot_week6(datasets, main_results, extra, args.out)
    print(f"\nOutputs saved in: {args.out.resolve()}")
    print(
        "S1 non-standard sizes remain in the summary and "
        "correctness tables but are excluded from its main plot."
    )
    print(
        "Configured delay is used on the S2 axis. "
        "Measured RTT is retained in the summary CSVs."
    )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        raise SystemExit(f"Cannot generate plots: {error}")
