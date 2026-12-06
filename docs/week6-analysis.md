# Week 6: Results, Recovery and Reproducibility

## 1. Scope

This update brings together graphs G1–G7 and summary table T1. It adds analysis of outage recovery (S5a), server failure (S5b), packet impairments (S6), concurrent clients (S7) and selective retransmission (S8), alongside the existing S1–S4 results.

The experiment results already present in the repository are used for the main analysis. The fresh-clone checks described below are separate smoke tests; they do not replace the original experiment campaigns. Adaptive timeout (E2) was not implemented or tested.

## 2. Fresh-clone checks on Windows

The project was checked in a separate folder, `UDP_rft_week6_check`, using a new virtual environment with pytest, pandas and matplotlib installed.

| Check | Observed result |
| --- | --- |
| Automated suite | 132 passed, 2 skipped in 119.80 seconds |
| Direct transfer, window 32 | 1,000,000-byte file completed; client reported Verification: OK and zero DATA retransmissions |
| Independent hash display | Source and received files showed matching SHA-256 prefixes in PowerShell |
| Quick S1 campaign | Eight runs; every run reported status OK and hash_ok True |
| Plot generation | Completed successfully into results/week6_plots |

The two skipped tests were not executed and are not counted as passes. The screenshots do not establish their skip reasons. The full independent hash strings were truncated in the displayed PowerShell table; the client verification and experiment hash checks provide additional correctness evidence.

## 3. Data and statistics

The plotting script verified 32 S1 runs, 24 S2 runs, 30 S3 runs, 48 S4 runs, nine S6 runs and twelve S8 runs. It also checked the three S5a runs, three S5b runs, nine S7 records and the three outage event logs.

Plots use arithmetic means and sample standard deviations. Most configurations have three repetitions. T1 retains all S1–S3 configurations, including the single-run, non-standard S1 sizes; a sample standard deviation is undefined for a single run. The main S1 plot excludes those non-standard sizes.

Configured delay is a one-way proxy setting. Measured probe RTT is kept separately in the summaries. The measurements come from the local testbed and should not be treated as Internet performance predictions.

## 4. G1–G4: Delay, loss and sender window

### G1: Completion time versus delay

![G1: Completion time versus configured one-way delay](../results/week6_plots/g1_completion_vs_delay.png)

For the 1 MiB file at zero configured loss, completion time increases with delay for both modes. Stop-and-wait must wait for each chunk to be acknowledged, so the delay accumulates across the file. Go-Back-N with window 32 keeps several chunks in flight and completes much sooner as delay increases.

### G2: Goodput versus loss

![G2: Goodput versus loss](../results/week6_plots/g2_goodput_vs_loss.png)

The S3 comparison shows how configured packet loss changes useful delivered throughput. Retransmissions and timeout waits consume time without adding new file bytes. The results are specific to the tested delay and sender settings; S3 and S8 use different conditions and should not be compared as if loss were their only difference.

### G3: Retransmission ratio versus loss

![G3: Retransmission ratio versus loss](../results/week6_plots/g3_retransmissions_vs_loss.png)

The reference curve is `100 × [1 − (1 − p)^2]`, where p is the loss probability in each direction. It models the probability that a DATA/ACK exchange loses at least one packet under independent symmetric loss. It is an ideal stop-and-wait reference, not a prediction for Go-Back-N: one missing packet can cause a window of chunks to be retransmitted.

### G4: Goodput versus window size

![G4: Goodput versus sender window](../results/week6_plots/g4_goodput_vs_window.png)

With no configured loss, mean goodput rises from 0.066 Mbps at window 1 to 6.315 Mbps at window 128. With 2% loss per direction, the highest observed mean among the tested windows is 0.909 Mbps at window 64; it falls to 0.792 Mbps at window 128. Three repetitions do not establish a universal best window.

The ideal no-loss reference uses `min(W × L × 8 / RTT, configured link rate)`, with payload L in bytes and RTT in seconds. Protocol overhead, startup, finite file length and testbed scheduling can keep measured goodput below this reference. The configured rate limit is 10 Mbps in S4.

## 5. G5: Outage recovery and server failure

![G5: Sequence numbers and ACK progress around the outage](../results/week6_plots/g5_outage_sequence_timeline.png)

The graph uses actual SEND_DATA, RESEND_DATA, TIMEOUT_DATA and ACK_ADVANCE events from all three S5a logs. ACK progress stops during the outage and later resumes until the file completes. The shaded interval uses runner timing and is approximate relative to the client's elapsed-time clock.

| S5a measure | Mean ± sample SD, seconds |
| --- | --- |
| Completion time | 11.873 ± 0.012 |
| Reported recovery after nominal outage end | 2.699 ± 0.008 |

All three runs passed file verification and the four-second recovery criterion. Each recorded 160 DATA retransmissions. Recovery does not occur immediately at the nominal outage end: the sender may still be waiting for its next timeout/retry.

In S5b, the server was killed during transfer. The client aborted after 22.603 ± 0.025 seconds from the kill and 22.833 ± 0.025 seconds from its last ACK. All three runs met the 30-second criterion and exited with code 1 after ten consecutive DATA timeouts. Here, status OK means the expected failure behaviour was observed; it does not mean a file transfer completed.

## 6. S6: Duplicates, reordering and corruption

All nine S6 transfers reported status OK and hash_ok True. The 5% duplicate condition completed without DATA retransmissions. With 25% reordering, the Go-Back-N retransmission ratio was approximately 88–89%. With 1% corruption, retransmissions allowed the transfers to complete with correct file hashes.

The increased retransmission counts are consistent with Go-Back-N discarding chunks that arrive ahead of the next expected sequence number. These observations describe the tested cases and do not establish behaviour under every possible impairment pattern.

## 7. G6: Single versus concurrent clients

![G6: Per-file completion times](../results/week6_plots/g6_concurrent_completion.png)

| Run type | Mean completion ± sample SD, seconds |
| --- | --- |
| Single client A | 4.239 ± 0.106 |
| Concurrent client A | 4.306 ± 0.031 |
| Concurrent client B | 4.317 ± 0.005 |

All nine records passed file verification and recorded zero DATA retransmissions. Concurrent per-file mean times were about 1.6–1.8% higher than the single-client mean. Under these conditions, the server handled both clients with little additional completion time per file.

The concurrent A and B measurements belong to the same three paired trials. They are not six independent concurrency experiments. This test does not establish fairness or scaling to larger numbers of clients.

## 8. G7: Selective retransmission

![G7: Selective retransmission versus Go-Back-N](../results/week6_plots/g7_selective_comparison.png)

Each condition used a 1 MiB file, window 32 and three repetitions per mode. All twelve transfers passed file verification.

| Condition | Mode | Mean goodput, Mbps | Mean DATA retransmission ratio |
| --- | --- | --- | --- |
| 5% loss per direction; 50 ms one-way delay | Go-Back-N | 0.323 | 63.03% |
| Same condition | Selective | 0.705 | 4.89% |
| 25% reordering; 10 ms one-way delay | Go-Back-N | 0.118 | 87.04% |
| Same condition | Selective | 13.520 | 0.00% |

Selective mode produced about 2.18 times the mean goodput under loss and 114.90 times under reordering. Under reordering, retaining out-of-order chunks avoids repeatedly sending the Go-Back-N window. Zero retransmissions in these three selective runs does not guarantee zero retransmissions in every reordered transfer.

The graph uses separate panel scales. Adaptive versus fixed timeout is absent because E2 was not implemented or tested.

## 9. Outputs

All figures are saved in both PNG and PDF formats under `results/week6_plots`.

| Deliverable | Filename |
| --- | --- |
| T1 | t1_s1_s3_summary.csv |
| G1 | g1_completion_vs_delay.png / .pdf |
| G2 | g2_goodput_vs_loss.png / .pdf |
| G3 | g3_retransmissions_vs_loss.png / .pdf |
| G4 | g4_goodput_vs_window.png / .pdf |
| G5 | g5_outage_sequence_timeline.png / .pdf |
| G6 | g6_concurrent_completion.png / .pdf |
| G7 | g7_selective_comparison.png / .pdf |
| Graph-to-source mapping | graph_manifest.csv |
| G3 reference values | g3_theory.csv |

The folder also contains S1–S8 summary CSVs, separate S5a/S5b summaries, validated S5 records, S1 correctness results and the retained S1–S4 figures. Input experiment CSVs are not overwritten by plotting.

## 10. Reproduction on Windows

Run from the repository root. Create the environment once:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install pytest pandas matplotlib
```

Run the automated suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

For a direct-transfer smoke test, start the server in one terminal:

```powershell
.\.venv\Scripts\python.exe -m rft.server --port 5005 --outdir received
```

In another terminal at the same repository root:

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; import os; Path('week6_check.bin').write_bytes(os.urandom(1000000))"
.\.venv\Scripts\python.exe -m rft.client week6_check.bin --host 127.0.0.1 --port 5005 --window 32
Get-FileHash week6_check.bin, received\week6_check.bin -Algorithm SHA256 | Format-List Path, Hash
```

Stop the manually started server before running the experiment runner, which manages its own processes. Run the quick check and generate the main plots:

```powershell
.\.venv\Scripts\python.exe experiments\run_experiments.py --scenario s1 --quick --reps 1 --out results\week6_s1_quick.csv
.\.venv\Scripts\python.exe experiments\plot.py --out results\week6_plots
.\.venv\Scripts\python.exe -m py_compile experiments\plot.py
git diff --check
```

The quick campaign writes a separate CSV. The plotting command reads the existing main S1–S8 data, including S5a/S5b and `results/s5_logs/s5a_rep1.csv` through `s5a_rep3.csv`. It does not plot the quick-check CSV as a replacement for the main S1 campaign. Missing or invalid required inputs stop full graph generation. `--scope core` is available for the earlier S1–S4-only workflow.

## 11. Limits of the evidence

There are three repetitions per main configuration, so error bars describe the observed sample variation rather than confidence bounds. The quick campaign and direct transfer check basic reproducibility; they do not rerun every impairment scenario. Outage boundaries are approximate on the client clock. Blank packet-capture fields in the experiment CSVs do not provide an automatic packet-capture cross-check. The fresh-clone tests passed with two skips, and adaptive timeout remains untested.
