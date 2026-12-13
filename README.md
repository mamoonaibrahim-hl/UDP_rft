# Reliable File Transfer over UDP (Group 12)

EE-347 Computer Networks semester project, NUST SEECS, Fall 2026.

## 1. Overview

This project sends a file from a client to a server over UDP and makes the transfer
reliable at the application layer. UDP itself can lose, duplicate, reorder and corrupt
datagrams, so the protocol adds:

- a handshake (SYN / SYN-ACK) that carries the file name, size and chunk size;
- numbered DATA packets with a CRC-32 checksum on every packet;
- cumulative ACKs, timeouts with exponential backoff, and retransmission;
- stop-and-wait (window 1) and Go-Back-N (window 2 to 256) sending;
- extension E1: selective retransmission with a SACK bitmap (`--selective`);
- a final SHA-256 check (FIN / FIN-ACK) that proves the received file is identical;
- a server that handles several transfers at the same time.

Because the project has no Linux or `tc netem` test bed, bad network conditions are
created by a Python impairment proxy that sits between the client and the server
(delay, jitter, loss, duplication, corruption, reordering, rate limit, outage).

The full protocol description is in `docs/spec.md`.

## 2. Requirements

| What | For |
|---|---|
| Python 3.10 or newer | everything |
| Nothing else | the client, the server and the proxy use only the standard library |
| `pytest` | running the tests |
| `pandas`, `numpy`, `matplotlib` | the plotting script |
| Wireshark with the Npcap loopback adapter (optional) | checking retransmissions on the wire |

Install the optional packages with:

```
pip install pytest pandas numpy matplotlib
```

The project was developed and tested on Windows. Run all commands from the repository
root (the folder that contains `rft`, `tests` and `experiments`).

## 3. Quick start (three terminals)

**Terminal 1: server**

```
python -m rft.server --port 5005 --outdir received
```

**Terminal 2: impairment proxy** (leave this out for a clean network and send straight
to port 5005)

```
python testbed\impair_proxy.py --listen 127.0.0.1:5006 --target 127.0.0.1:5005 --loss 5 --delay 25
```

**Terminal 3: client**

```
python -m rft.client myfile.bin --host 127.0.0.1 --port 5006 --window 32
```

The client prints its progress and then a summary: verification result, completion time,
goodput, number of retransmissions and the path of the CSV event log. The received file
is saved as `received\myfile.bin`. The exit code is 0 on success and 1 on failure.

While a transfer is running the server writes `myfile.bin.part`. When the SHA-256 matches
it renames the file to `myfile.bin`. If it does not match, the file is kept as
`myfile.bin.bad`.

## 4. Client and server options

### Client: `python -m rft.client FILE --host HOST [options]`

| Option | Default | Meaning |
|---|---|---|
| `FILE` | required | file to send |
| `--host` | required | server address (or proxy address) |
| `--port` | 5005 | server (or proxy) port |
| `--window` | 1 | window size in chunks: 1 = stop-and-wait, 2 to 256 = Go-Back-N |
| `--chunk-size` | 1024 | bytes of file data per packet (1 to 1400) |
| `--selective` | off | selective retransmission (E1), used together with `--window` |
| `--log` | `logs\transfer_<id>.csv` | where to write the event log |

Examples:

```
python -m rft.client big.bin --host 127.0.0.1 --port 5005 --window 1
python -m rft.client big.bin --host 127.0.0.1 --port 5005 --window 32
python -m rft.client big.bin --host 127.0.0.1 --port 5005 --window 32 --selective
```

### Server: `python -m rft.server [options]`

| Option | Default | Meaning |
|---|---|---|
| `--host` | 127.0.0.1 | address to listen on (use `0.0.0.0` to accept other computers) |
| `--port` | 5005 | UDP port |
| `--outdir` | `received` | folder for received files |
| `--linger` | 6 s | how long a finished transfer is remembered so a lost FIN-ACK can be repeated |
| `--inactivity` | 30 s | a silent client is dropped after this time |
| `--stats-csv` | off | append one row per finished transfer to this CSV file |
| `-v`, `--verbose` | off | print more detail |

### Impairment proxy: `python testbed\impair_proxy.py [options]`

| Option | Default | Meaning |
|---|---|---|
| `--listen` | 127.0.0.1:5006 | address the client sends to |
| `--target` | 127.0.0.1:5005 | real server address |
| `--delay` | 0 | one-way delay in milliseconds (round trip is twice this) |
| `--jitter` | 0 | plus or minus jitter in milliseconds |
| `--loss` | 0 | loss in percent, applied separately to each direction |
| `--duplicate` | 0 | duplication in percent |
| `--corrupt` | 0 | corruption in percent |
| `--reorder` | 0 | reordering in percent (needs `--delay`) |
| `--rate-mbps` | 0 | link rate limit per direction, 0 = unlimited |
| `--outage` | off | `START,LEN` in seconds: all packets are dropped during this period |
| `--seed` | random | makes a run repeatable |

`testbed\probe.py` sends numbered datagrams through the proxy and reports loss, round
trip time, duplicates, reordering and corruption. It is used to check the test bed itself.

## 5. Running the tests

```
python -m pytest -q
```

The tests are in `tests\`:

| File | What it covers |
|---|---|
| `test_packet.py` | packet encoding and decoding, bad version, bad CRC, truncated and oversized packets |
| `test_receiver.py` | server: handshake and bad SYN, file sizes, hash check, duplicates, out-of-order chunks, safe file names |
| `test_sender.py` | client: stop-and-wait, Go-Back-N, lost DATA and ACKs, timeouts, backoff, retry limits, server errors |
| `test_selective.py` | selective retransmission and the SACK bitmap |
| `test_week3_f7_f12.py` | end to end through the proxy: loss, duplicates, reordering, corruption, two clients at once, outage recovery, missing file, no server, server dies |
| `test_impair_proxy.py` | the impairment proxy |
| `test_runner.py` | the experiment runner |

## 6. Running experiments and plots

The runner starts a server, a proxy and a client for every configuration, repeats it,
checks the SHA-256 and writes one CSV row per run.

```
python experiments\run_experiments.py --scenario s1 --dry-run
python experiments\run_experiments.py --scenario s1 --quick --reps 1
python experiments\run_experiments.py --scenario core --resume
```

`--dry-run` only prints the plan and a time estimate. `--quick` uses small files and a
smaller grid for a one-minute check. `--resume` continues an interrupted run.

| Scenario | What it measures |
|---|---|
| `s1` | normal operation, different file sizes |
| `s2` | window size against delay |
| `s3` | window size against delay and loss |
| `o2` | 5% loss, 10 repetitions |
| `s4` | rate-limited link (10 Mbit/s), window against loss |
| `s5a`, `s5b` | 5 s network outage and recovery; server killed and client abort time |
| `s6` | duplication, reordering and corruption |
| `s7` | two transfers at the same time |
| `s8`, `s8b` | extensions: selective retransmission (and adaptive timeout, when available) |
| `core` | `s1`, `s2`, `s3` and `o2` together |
| `week5` | `s5a`, `s5b` and `s7` together |

Results go to `results\<scenario>.csv`. `--merge` combines the CSV files into
`results\all_results.csv`.

To plot S1 to S3:

```
python experiments\plot.py
```

Plots are written to `results\plots\`. Findings and numbers so far are in
`docs/week4-analysis.md` and `docs/week5-analysis.md`.

## 7. Project layout

```
rft/                 protocol implementation
  packet.py            packet format, encode / decode, CRC-32
  client.py            sender: stop-and-wait, Go-Back-N, selective retransmission
  server.py            receiver: concurrent transfers, hash check
  sack.py              SACK bitmap helpers (extension E1)
  selective.py         selective-retransmission sender (extension E1)
testbed/             tools for creating bad network conditions
  impair_proxy.py      delay, loss, duplication, corruption, reordering, rate limit, outage
  probe.py             test-bed check: loss, RTT, reordering
  echo_server.py       echo server used by the probe
experiments/         experiment automation
  run_experiments.py   scenario runner
  plot.py              summary tables and plots
  pcap_check.py        retransmission count from a capture (needs tshark)
tests/               pytest test suite
docs/                specification, test-bed notes, weekly analysis
results/             CSV results, plots, S5 logs
```

## 8. Week 7 demo

Run the local Windows demo from the repository root:

```powershell
.\demo.ps1
```

The script creates a repeatable 1 MiB demo file, starts the server, runs the client
with a window of 32, verifies both SHA-256 hashes and stops the server. Optional
arguments are:

```powershell
.\demo.ps1 -FilePath .\myfile.bin -Window 32
.\demo.ps1 -Loss 5 -DelayMs 50
.\demo.ps1 -OutageSeconds 5 -OutageLengthSeconds 5
```

The script uses the Python impairment proxy for loss, delay and outage demonstrations;
the direct `--Loss 0 --DelayMs 0` default does not require `tc netem`.

To run an automated walkthrough for every planned week, including codec and
receiver tests, a short S1 campaign, graph generation, live transfers, loss
recovery and an outage, run:

```powershell
.\demo_all_weeks.ps1
```

The complete run includes the full pytest suite and can take several minutes.
Use `-SkipFullTests`, `-SkipNetworkDemo` or `-SkipFinalImpairmentDemo` to omit
those longer/live parts. Generated files and plots are kept in a unique folder
under `%TEMP%`; the script prints its location at the end.

For a clean backup or final delivery, use the checklist in
`docs/week7-delivery.md`. For the complete week-by-week presentation script
and commands, see `docs/week-by-week-demo.md`.

## 9. Known limitations

- **Test bed:** the network is simulated by a Python proxy on Windows loopback, not by
  `tc netem` on Linux. Windows timer resolution (1 to 15 ms) and Python overhead limit
  the results at zero delay, and loopback has no real bandwidth limit. Corruption is
  injected by the proxy, so the operating system never drops a corrupted packet before
  our CRC check.
- **Go-Back-N and reordering:** the receiver discards out-of-order chunks, so heavy
  reordering causes many retransmissions (88% in scenario S6 with 25% reordering).
  Selective retransmission (`--selective`) avoids this.
- **Fixed timeout:** the retransmission timeout starts at 0.3 s and doubles up to 3 s.
  It does not adapt to the measured round trip time, and there is no fast retransmit.
- **No congestion control:** the window is fixed by the user. On a rate-limited link
  large windows cause extra loss.
- **Window size:** at most 256 chunks, chunk size at most 1400 bytes.
- **One file per run:** the client sends one file per command.
- **Same file name:** a finished transfer replaces an existing file with the same name
  in the output folder.
- **No security:** no authentication or encryption. The SHA-256 detects accidental
  corruption only.
- **Capture check:** retransmission counts were compared with Wireshark by hand on a few
  runs. The automatic check (`pcap_check.py`) needs `tshark`, which was not available.
