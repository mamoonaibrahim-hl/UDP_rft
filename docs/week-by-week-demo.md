# Week-by-Week Project Demo and Presentation Script

This is the detailed group-project walkthrough for the final demonstration.
It follows the weekly plan in Submission 1 and distinguishes completed work
from planned or unavailable work. Allow about 15-20 minutes, including the
live transfer at the end.

For the runnable automated walkthrough, use the repository-root script:

```powershell
.\demo_all_weeks.ps1
```

It executes the codec and receiver tests, starts the Week 1 echo/proxy probe,
runs a short S1 campaign, generates graphs from the retained S1-S8 results,
and performs direct, lossy and outage file transfers. The full test suite is
included, so allow a few minutes. Generated files and plots are kept in a
unique `%TEMP%\udp_rft_all_weeks_*` folder. Optional skips:

```powershell
.\demo_all_weeks.ps1 -SkipFullTests
.\demo_all_weeks.ps1 -SkipNetworkDemo
.\demo_all_weeks.ps1 -SkipFinalImpairmentDemo
```

## Before the presentation

Open the repository root in VS Code and prepare these windows:

1. VS Code with `rft/`, `testbed/`, `experiments/`, `tests/`, `results/` and
   `docs/` visible.
2. PowerShell in the repository root.
3. Optional second PowerShell window for the receiver output.

Check that UDP ports 5005 and 5006 are not already in use. All commands below
run from the repository root. In this Windows project, the Python impairment
proxy is used instead of the planned Linux namespaces and `tc netem`.

## Opening: project purpose and roles (about 1 minute)

**Say:** “We built a reliable file upload protocol on top of UDP in Python.
UDP itself does not provide our file-level acknowledgements, ordered delivery,
retransmission or complete-file verification, so we implemented those in the
application protocol. Member A led the sender and analysis. As Member B, I led
the receiver and test bed, including the server, impairment experiments,
concurrency/recovery checks, documentation and demo.”

Point to `README.md` for the project layout and to `docs/spec.md` for the wire
protocol. Explain that stop-and-wait is window size 1, Go-Back-N is the
compulsory sliding-window implementation, and selective retransmission is the
optional E1 extension.

## Week 0: scope and feasibility planning (about 1 minute)

**Planned milestone:** write Submission 1, agree the protocol scope and check
that a Linux namespace/netem environment is feasible.

**Show:** the attached Submission 1 report (if available) and
`docs/spec.md`.

**Say:** “We fixed the requirements before implementation: a 16-byte header,
CRC32, SYN setup, numbered chunks, cumulative ACKs, retransmission, FIN/SHA-256
verification, concurrency, CSV metrics and automated tests. The plan called
for Linux netem. Our actual development host was Windows, so we used our own
Python impairment proxy instead and recorded that as a limitation rather than
claiming a Linux test bed.”

Do not claim the planned namespace feasibility checks were run on this Windows
host.

## Week 1: codec and test bed (about 2 minutes)

**Planned Member B milestone:** prepare the VM/network test bed, impairment
scripts and packet-capture setup. **Group milestone:** codec tests pass.

**Show:** `rft/packet.py`, then `testbed/impair_proxy.py` and
`tests/test_packet.py`.

**Say:** “The header is packed in network byte order with `!BBHIII`: version,
type, payload length, transfer ID, sequence number and CRC32. For CRC
calculation the CRC field is zeroed, then the header and payload are checksummed.
The decoder checks the version, type, maximum payload, exact payload length and
CRC before returning a packet. The proxy gives us reproducible delay, loss,
duplication, corruption, reordering and outage conditions on Windows loopback.”

**Run the codec checks:**

```powershell
python -m pytest tests\test_packet.py -v
```

The test output should show codec round-trip and malformed-packet rejection
cases passing.

**Demonstrate the Windows test bed in three terminals:**

```powershell
# Terminal 1: UDP echo endpoint
python testbed\echo_server.py --host 127.0.0.1 --port 5005
```

```powershell
# Terminal 2: impairment proxy in front of the echo endpoint
python testbed\impair_proxy.py --listen 127.0.0.1:5006 --target 127.0.0.1:5005 --delay 25 --loss 5 --seed 347
```

```powershell
# Terminal 3: send numbered probe datagrams through the proxy
python testbed\probe.py --host 127.0.0.1 --port 5006 --count 100
```

Point out the probe's sent/received/lost count and measured RTT. A 25 ms delay
per direction should produce an RTT around 50 ms plus local scheduling
overhead; random loss means the exact received count can vary. Stop the
processes with Ctrl+C. This verifies the user-space test bed, not a Linux
namespace or Wireshark capture.

## Week 2: session setup, receiver and first verified transfer (about 2 minutes)

**Planned Member B milestone:** implement server handshake, receive/write
chunks, SHA-256 verification and FIN-ACK. The milestone was the first correct
1 MiB stop-and-wait transfer.

**Show:** `rft/server.py`, especially `_on_syn`, `_on_data` and `_on_fin`.
Point out that a repeated SYN gets SYN-ACK for the existing session and does
not truncate the partial file again.

**Say:** “The server checks the SYN metadata, creates a per-transfer `.part`
file and tracks the expected sequence number. Once all data arrives, it checks
the byte count and SHA-256, renames a valid file into place, and returns a
status in FIN-ACK. It keeps a completed session during the linger period to
answer a retransmitted FIN.”

**Show evidence:** the S1 correctness summary and the received test files
under `received/`. The Week 4 analysis reports that the tested empty, one-byte,
1 KiB, 1 MiB and 10 MiB transfers had matching hashes in both modes.

## Week 3: sliding window, duplicate handling, concurrency and errors (about 2 minutes)

**Planned Member B milestone:** support receiver duplicate/out-of-order logic,
concurrent sessions and error handling; test F7-F12.

**Show:** the session table and `_on_data` in `rft/server.py`, then
`tests/test_week3_f7_f12.py`.

**Say:** “A session is identified by the peer address and transfer ID. The
receiver writes only the next expected chunk. An old sequence is counted as a
duplicate; a future sequence is counted as out of order and discarded; both
cause the current cumulative ACK to be sent again. This avoids writing a
chunk twice. Multiple clients can therefore use independent transfer state.”

**Run the focused receiver reliability tests:**

```powershell
python -m pytest tests\test_week3_f7_f12.py -q
```

Explain that the test module covers loss, duplicates, reordering, corruption,
two clients, outage recovery, missing files, no server and server failure. The
server-killed case is marked slow/skipped by default; the full run reports two
skips, so describe it as an optional slow test, not as executed in the default
test run.

## Week 4: experiment automation and S1-S3 (about 2 minutes)

**Planned Member B milestone:** experiment runner, proxy/netem automation and
capture support. Member A led plotting and analysis.

**Show:** `experiments/run_experiments.py`, `results/s1.csv`,
`results/s2.csv`, `results/s3.csv` and `docs/week4-analysis.md`.

**Say:** “The runner creates a reproducible source file, starts the server and
impairment proxy, runs the real client, verifies the received SHA-256
independently and records a CSV row. The first scenarios vary file size, delay
and loss. Every main setting uses three repetitions.”

**Evidence to highlight:** 86 total S1-S3 runs were reported as successful with
matching hashes. At 50 ms one-way delay and zero configured loss, the mean
goodput was about 0.065 Mbps for stop-and-wait and 1.945 Mbps for window 32:
about 29.9 times higher. Under 5% loss per direction, Go-Back-N retransmitted
more because a timeout resends outstanding chunks.

Show the report graphs in `results/plots/` rather than attempting to rerun the
entire campaign during the presentation. If you want to show the runner itself
without launching the full campaign, use its dry-run or short smoke-test mode:

```powershell
python experiments\run_experiments.py --scenario s1 --dry-run
python experiments\run_experiments.py --scenario s1 --quick --reps 1 --out results\week7_s1_smoke.csv
```

The smoke-test CSV is a new demonstration output; it is not the three-repetition
S1 evidence summarized in the report.

## Week 5: window sweep, recovery/concurrency and E1 (about 2 minutes)

**Planned Member B milestone:** E1 selective retransmission, S5-S7 outage,
server-failure and concurrency runs. Member A led S4 analysis and planned E2.

**Show:** `rft/selective.py`, `rft/sack.py`, `results/s4.csv`,
`results/s5a.csv`, `results/s5b.csv`, `results/s6.csv`, `results/s7.csv` and
`docs/week5-analysis.md`.

To show the extension tests without rerunning the longer S4/S5-S7 campaigns:

```powershell
python -m pytest tests\test_selective.py -q
```

**Say:** “S4 varies the window from 1 through 128 at a 10 Mbps rate limit. At
zero loss, measured goodput rose from about 0.066 Mbps at W=1 to 6.315 Mbps at
W=128. At 2% loss, W=64 had the highest measured mean in this sample; these
three repetitions do not prove it is always optimal. E1 adds a receiver buffer
and a selective-ACK bitmap so the sender can resend missing chunks rather
than the entire outstanding window.”

**Recovery/concurrency evidence:** show the S5a recovery and S5b abort tables,
then the S7 summary. The repository's Week 6 analysis reports three successful
outage recovery runs within the four-second criterion, client aborts within
30 seconds after server failure, and nine correct S7 records across the
single/concurrent comparisons.

Be precise: the week-by-week plan assigned S5-S7 to this phase, while the
validated consolidated analysis was added later.

## Week 6: validation, final results and reproducibility (about 2 minutes)

**Planned Member B milestone:** README/setup guide, clean-environment
reproducibility checks and final extension runs. Adaptive timeout E2 was in the
plan but did not make it into the implementation.

**Show:** `docs/week6-analysis.md` and `results/week6_plots/`. Briefly point at
G1-G7 and T1. Explain that S8 compares Go-Back-N with E1 selective mode; it
does not include adaptive RTO.

**Say:** “The Week 6 report validates the S5 recovery and failure measurements,
S6 impairment checks, S7 concurrency results and S8 selective comparison. It
reports all completed transfers with matching hashes. Selective mode reduced
retransmissions substantially in the tested loss and reordering cases. E2,
the SRTT/RTTVAR adaptive timeout with Karn's rule, was not implemented, so we
do not present an E2 result.”

Point out the reproducibility limitation: results were produced with the
Windows Python proxy; `tc netem` and a packet-capture retransmission cross-check
were not verified for this environment. Results are local testbed measurements,
not Internet-performance claims.

## Week 7: final package and full live demonstration (about 4-6 minutes)

**Planned milestone:** final report/slides, demo script, backup recording,
package check and viva rehearsal.

### A. Show test status

Run:

```powershell
python -m pytest -q
```

The verified full-suite result for this checkout was **132 passed, 2 skipped**.
If you rerun it before the presentation, report the output from that run.

### B. Show a direct successful transfer

Run:

```powershell
.\demo.ps1
```

Explain each visible step: server startup, client SYN/session acceptance,
progress, final FIN-ACK status, completion time, goodput and retransmission
count. The script compares the original and received SHA-256 hashes and cleans
up the server process. The default script creates a deterministic 1 MiB demo
file if one does not already exist.

### C. Show recovery on an impaired path

Run:

```powershell
.\demo.ps1 -FilePath .\week7_demo.bin -Loss 5 -DelayMs 50
```

Explain that 5% loss applies in both directions in the impairment proxy,
including acknowledgements. Retransmissions should increase; the final hash
must still match. This run may take longer than the direct demo.

Optional outage demonstration:

```powershell
.\demo.ps1 -FilePath .\week7_demo.bin -OutageSeconds 5 -OutageLengthSeconds 5
```

The outage is scheduled by the proxy after the transfer begins. Show that
progress stalls and then resumes, and that the final file still verifies.

### D. Close with the requirements

**Say:** “The compulsory reliability and evaluation features are implemented
and covered by the tests and results. The E1 selective-retransmission
extension is implemented. E2 adaptive timeout remains incomplete. The demo
shows both the normal transfer and recovery under impairment, with SHA-256 as
the final correctness check.”

Finish by showing `git status --short`, `docs/week7-delivery.md`, and the
source/results layout. Keep the screen recording and any backup copy outside
the repository's generated `results/work/` and `received/` directories.

## Week 8: buffer/final submission (not a completed development week yet)

The plan labels Week 8 as a buffer from 15 December for announced demo-date
changes and fixes. As of the current preparation date, do not claim that this
future buffer week is complete. If a final demo or instructor feedback changes
the package, record the change, rerun the relevant tests and update the
documentation before submission.

## Quick reference: show-this-first file map

| Demo topic | Repository evidence |
|---|---|
| Packet structure and CRC | `rft/packet.py`, `tests/test_packet.py` |
| Test-bed impairments | `testbed/impair_proxy.py`, `testbed/probe.py` |
| Receiver and session lifecycle | `rft/server.py` |
| Sender/window/retransmission | `rft/client.py` |
| Selective ACK extension | `rft/sack.py`, `rft/selective.py` |
| Automated scenarios | `experiments/run_experiments.py` |
| End-to-end tests | `tests/test_week3_f7_f12.py` |
| Week 4 findings | `docs/week4-analysis.md`, `results/plots/` |
| Week 5 findings | `docs/week5-analysis.md`, `results/plots/` |
| Week 6 findings and graphs | `docs/week6-analysis.md`, `results/week6_plots/` |
| Final demo entry point | `demo.ps1` |
