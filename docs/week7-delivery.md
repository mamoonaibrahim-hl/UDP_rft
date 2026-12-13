# Week 7 Delivery and Viva Checklist

This document covers the final Member B Week 7 responsibilities: final
packaging, README/setup guidance, demo script, backup recording and viva
readiness. The detailed group presentation script for Weeks 0-8 is in
`week-by-week-demo.md`.

## 1. Specification audit

| Scope | Status | Evidence |
|---|---|---|
| F1 packet format and codec | Complete | `rft/packet.py`; `tests/test_packet.py` |
| F2 session setup | Complete | `rft/server.py`; `tests/test_week3_f7_f12.py` |
| F3 segmentation | Complete | `rft/client.py`; `rft/server.py` |
| F4 stop-and-wait | Complete | `--window 1` path in `rft/client.py` |
| F5 sliding window | Complete | cumulative ACK/window logic in `rft/client.py` |
| F6 retransmission timer | Complete | 300 ms RTO, 3 s cap and ten DATA timeouts |
| F7 duplicate handling | Complete | receiver counters and re-ACK logic |
| F8 SHA-256 verification | Complete | client and server verification |
| F9 teardown and linger | Complete | FIN/FIN-ACK and 6-second linger |
| F10 concurrent transfers | Complete | session key `(address, transfer ID)` |
| F11 progress and statistics | Complete | live output and CSV event log |
| F12 error handling | Complete | missing file, `ERROR`, inactivity and retry-limit behaviour |
| F13 experiment automation | Complete | `experiments/run_experiments.py` and `plot.py` |
| F14 automated tests | Complete | 132 passing tests, 2 intentionally skipped |
| E1 selective retransmission | Complete as extension | `rft/selective.py`, `rft/sack.py` |
| E2 adaptive retransmission timeout | Not implemented | fixed-RTO code is explicit; no SRTT/RTTVAR/Karn implementation |

The project therefore satisfies the compulsory scope. E2 is not reported as
complete. Linux `tc/netem` was not used on this Windows test host; the
Python impairment proxy and proxy wrapper provide the reproducible fallback
documented in the README and proposal.

## 2. Final demo run

Before the viva, run:

```powershell
.\demo.ps1
.\demo.ps1 -Loss 5 -DelayMs 50
.\demo.ps1 -OutageSeconds 5 -OutageLengthSeconds 5
```

The direct demo should show:

1. Server starts on UDP port 5005.
2. Client starts and reports a 32-chunk window.
3. Progress is printed at least once per second.
4. Final status is `OK`.
5. Completion time, goodput and retransmission count are visible.
6. Source and received SHA-256 hashes match.

Keep a second terminal window with the README command or this checklist visible
in case the visual demo encounters a Windows port or firewall issue.

## 3. Backup recording

Record a short screen video that includes:

- repository root and project layout;
- server and client commands;
- successful direct transfer;
- loss or outage demo;
- final SHA-256 comparison;
- final summary and event log.

Save the recording outside `received/` and `results/work/`, for example in
`C:\CN_PROJECT_Backups\UDP_rft_week7_demo.mp4`. Do not add generated video
files or sensitive local data to the Git repository.

## 4. Clean package check

Run from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe experiments\plot.py --out results\week7_plots
git diff --check
git status --short
git branch --show-current
```

Use `git diff --check` before every final commit. Commit source, tests,
documentation and final figures; do not commit `.venv`, temporary partial
files, caches or experiment scratch logs.

## 5. Member B viva points

- The 16-byte header uses `!BBHIII` and network byte order.
- CRC32 is calculated with the CRC field zeroed over the header and payload.
- Sessions are keyed by client address, client UDP port and transfer ID.
- The receiver writes only the expected chunk and re-ACKs duplicate or
  out-of-order DATA.
- FIN has a 6-second server linger so a lost FIN-ACK can be answered without
  recreating the file.
- SHA-256 is the file-integrity proof; UDP and CRC detect/assist recovery but
  do not replace the full-file hash.
- Fixed RTO starts at 300 ms, doubles and stops at 3 s.
- Ten consecutive DATA timeouts cause a clean client abort.
- Selective retransmission uses a SACK bitmap; adaptive timeout remains optional
  and unimplemented.
- The experiment fallback uses a Python proxy because the required Linux
  `tc/netem` host was not available in this Windows environment.

