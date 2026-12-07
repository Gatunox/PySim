# PySim

An ISO 8583 simulator for the terminal. PySim builds, sends, receives and validates card payment messages, as the acquirer or as the issuer, from templates and test sequences you define. It needs nothing but the Python standard library.

## Features

- **Message templates.** Each template has a wire format, an MTI and the data elements (DEs) it carries.
- **Wire formats.**
  - `ISO`: ASCII.
  - `MDS` and `BNET`: Mastercard, in EBCDIC with binary bitmaps.
  - `VISA`: VTS, with a 22-byte header, packed BCD and binary lengths.
- **Test messages** say how each DE is filled:
  - `FIXED`: a set value.
  - `CALCULATED`: worked out when the message is sent (date and time, STAN, DE-55).
  - `COPY`: taken from the request.
  - `INCREMENT`: the request's value plus one.
  - `RANDOM`: a random value.
  - From a card: PAN, track 2, expiry and so on.
  - `SUBFIELDS`: for DE-48, DE-63 and DE-126, pick one of the DE's layouts (positional, bitmap or BASE24 / custom tokens) and fill each subfield.
- **Test sequences** chain test messages into request/response exchanges:
  - Responses are checked against what was expected: Pass, Warning (missing or extra DEs) or Fail (different MTI or values).
  - A sequence can be run up to 10 times in a row.
- **EMV.** For chip entry modes (DE-22 `05x` or `07x`), DE-55 carries an ARQC calculated from the card's IMK-AC:
  - Visa CVN 10 and 18/22;
  - M/Chip CVN 10, 11, 14 and 15.
- **Crypto.** DES/3DES is written in the project: PIN block format 0, KCV, ARQC.
- **Definitions per network.** `lib/iso_definitions.py` defines every DE, its allowed contents, validations, code tables and subfield layouts. `lib/visa_definitions.py`, `lib/mds_definitions.py` and `lib/bnet_definitions.py` declare only what differs for that network; everything else comes from ISO.
- **Logs.** Every exchange is logged side by side, request and response, with subfields broken out.

## Requirements

Python 3.10 or later. There are no packages to install.

## Getting started

```bash
python3 -m venv venv
./venv/bin/python pysim.py
```

The main menu has four options:

| Option | What it does |
|---|---|
| 1. Execute Tests | Pick a sequence, see its steps, choose the role (acquirer or issuer) and timeout, then run it with `R`, or `R <n>` to repeat it up to 10 times |
| 2. Configure Messages/Tests | Banks, prefixes (BINs), keys (ZPKs), cards, message templates, test messages and test sequences |
| 3. Connections | Connect as a client to a host, or listen as a server |
| 4. Settings | Screen size (15–50 rows, 80–200 columns), STAN, timeout, log level |

Everything is set up in three layers:

1. **Template:** the format, the MTI and which DEs the message includes.
2. **Test message:** how each DE of a template is filled.
3. **Sequence:** which test messages run, and in what order.

Sequences are named `group.subgroup.name`, and Execute browses them by group and subgroup.

## Trying it with the host simulator

`iso_host_simulator.py` is a small host for testing PySim on one machine. It listens or connects on `localhost:2234`.

```bash
./venv/bin/python iso_host_simulator.py
```

- **Server mode (`1`):** it answers each request with the same fields plus DE-39 `00`. In PySim, connect to `Localhost` and run a sequence as the acquirer.
- **Client mode (`2`):** it sends its own 0100 and 0200 requests. In PySim, listen on `Local Server` and run a sequence as the issuer.

The host simulator only speaks the `ISO` format.

## Project layout

| Path | Contents |
|---|---|
| `pysim.py` | Entry point |
| `cli/` | The screens, one state per menu |
| `core/` | Application context, data models, data managers, network |
| `lib/` | Message building, validation, subfields, EMV, DES, logging |
| `lib/*_definitions.py` | Field definitions and subfield layouts: ISO, plus the VISA, MDS and BNET overrides |
| `lib/formats/` | Wire formats (`ISO`, `MDS`, `BNET`, `VISA`) |
| `data/` | Configuration and test data as JSON (the keys and cards are test values) |
| `tests/` | Unit tests |
| `logs/` | Transaction logs, one folder per sequence |

## Tests

```bash
./venv/bin/python -m unittest discover -s tests -t .
```

## License

[MIT](LICENSE)
