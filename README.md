# PySim

An ISO 8583 simulator for the terminal. PySim builds, sends, receives and validates card payment messages, as the acquirer (it sends requests) or as the issuer (it answers them), from templates and test sequences you define. Sequences run from its screens, or from a script or CI job with `pysim.py run`, which returns an exit code. It needs nothing but the Python standard library.

<br>

## Screenshots

A purchase and its reversal, run against the [host simulator](#the-host-simulator).

**The main menu.**

![The main menu](docs/images/main-menu.png)

**A sequence that ran**, each response checked against the test message, with a 2-second pause before the reversal.

![A finished sequence in Execute: each step Sent or Pass, and a Delay step Done](docs/images/execute.png)

**`/view 1`** shows the message that step 1 sent, element by element.

![The request of step 1, element by element](docs/images/view-step.png)

**Message templates** of each format; `/format` lists only one format.

![The message templates, ISO and VISA, with the /Format action](docs/images/templates.png)

**Modifying or copying a template** starts at its format, so a copy can be made for another network.

![The format step of a template being modified, with the current format](docs/images/template-format.png)

**Test messages filtered** by format (`/format`) and tags (`/tags`) together; the title shows both filters.

![The test messages of the ISO format that carry the tag TEMP](docs/images/test-message-filter.png)

**A test message**: where each element takes its value from (fixed, from the card, or calculated when it is sent).

![The elements of a test message and where each value comes from](docs/images/test-message.png)

**Subfield layouts**, made per network and DE in Configure: how a DE such as DE-48 or DE-126 is split (positional, bitmap or tokens).

![The subfield layouts of each network and DE](docs/images/subfield-layouts.png)

**A DE built from subfields**: each subfield takes its value like a DE, here a random terminal type, the merchant reference copied from the request and a fixed channel.

![The subfields of DE-48 in a response test message, with RANDOM, COPY and FIXED contents](docs/images/subfields.png)

<br>

## Quick start

You need Python 3.10 or later. There is nothing to install.

```bash
git clone https://github.com/Gatunox/PySim.git
cd PySim
python3 pysim.py
```

The repository comes with sample templates, test messages, cards and sequences, so you can run a test right away against the host simulator below.

<br>

## Your first test, step by step

PySim needs a host to talk to. `iso_host_simulator.py` is a small one that runs on the same machine, on `localhost:2234`. Open two terminals in the `PySim` folder.

**Terminal 1, the host:**

```bash
python3 iso_host_simulator.py
```

Choose `1` (server mode), then `I` (answer immediately), then `A` (all messages). It now answers every request with the same fields plus DE-39 `00` (approved).

**Terminal 2, PySim:**

```bash
python3 pysim.py
```

1. In the main menu, choose `3` (Connections), then `1` (Connect), then the `Localhost` connection. The top line should say you are connected. Press `B` to go back.
2. Choose `1` (Execute Tests) and open the group `develop`, then a subgroup such as `initial_test`, then a sequence.
3. The screen lists the sequence's role and steps (the sample sequences are `Acquirer`). Type `/run` to run it, or `/run 5` to run it 5 times.
4. Each step shows Pass, Warning or Fail, and `/view <step>` shows its message on screen. The full exchange, request and response side by side, is written under `logs/`.

To try the other direction, start the host in client mode (`2`) and in PySim connect to `Local Server`, then run a sequence whose role is `Issuer` (`/role` in the sequence editor, Configure -> Test Sequences -> `/modify`, switches it).

<br>

## How it works

```
 Template          Test message                 Sequence
 format, MTI,  ->  how each DE is filled   ->   which test messages run,   ->  send / receive  ->  Pass / Warning / Fail
 which DEs         (fixed, from card, ...)      in what order                  over TCP            + log
```

Everything is set up in three layers, from **2. Configure Messages/Tests**:

1. **Template:** the wire format, the MTI and which DEs the message includes.
2. **Test message:** how each DE of a template is filled.
3. **Sequence:** which test messages run, and in what order. A request step is followed by the response it expects.

When a sequence runs as the acquirer, PySim builds each request, sends it, and compares the response it gets with the one the sequence expects. As the issuer, it waits for requests and answers them.

<br>

## Configuration guide

Everything is saved as JSON in `data/` as soon as you confirm it. A file that cannot be read (not JSON, or not the list of items it should hold) is renamed to `<name>.corrupt` (the main menu says so) instead of being written over, and a save cut halfway never leaves a broken file. A save that fails (a read-only folder, a full disk) says so on the next screen: `banks.json NOT saved: Permission denied`.

### Moving around the screens

Every screen takes three kinds of input:

- **Numbers** pick an option of a menu or an item of a list.
- **Actions** start with `/` and act on what the screen shows: `/new`, `/modify`, `/delete`, `/run`... The line above the footer lists them (`Actions: /New /Modify /Delete`). Upper or lower case, and the first letter is enough (`/n`, `/m`, `/d`).
- **Commands** move you around: the footer lists them; type the key shown bold and underlined, the first letter (`B` for Back). Without colors (`NO_COLOR`, or output that is not a terminal) the key is shown in brackets, as in `[B]ack`. `B` always goes back. Long lists and long screens have pages: the footer shows `< Page 1/3 >`, and `>` and `<` turn them, everywhere.

The screens of each kind work the same way:

- **Banks, prefixes, keys, cards and connections:** a list; type an item's number to modify it. `/new`, `/modify <n>` and `/delete <n>` (without the number, they ask for it).
- **Templates, test messages and sequences:** a list; type an item's number to view it, and `/modify` there to change it. `/new`, `/modify`, `/copy`, `/delete`.
- **Editors:** these are wizards, one step per screen. `P` goes to the previous step, `N` to the next one, `D` finishes, and `B` cancels without saving. Each editor ends on a review screen: `Y` saves, `N` discards.
- **Deleting** always asks first: `Y` deletes, `N` cancels.
- **Renaming and deleting:** test messages name their template and their card, and sequences name their test messages. When you rename a template, a card or a test message, whatever uses it follows the new name, and the notice says how many were updated. Deleting one of them first lists what still uses it.

### Order to set things up

What each item needs first:

```
Bank ---------> Prefixes (BINs), Keys (ZPKs)       (by the bank's FIID)
Template -----> Test message ---> Sequence
Card ---------^                                    (optional: fills DE-2, 14, 35... and DE-52, 55)
Subfield layout ^                                  (optional: for DEs built from subfields)
```

The repository already has one of each, so you can copy an existing item with `/copy` and change it instead of starting from scratch.

### 1. Banks

**Configure Messages/Tests -> 1. Banks.** A bank has a unique name and a 4-digit FIID. Prefixes and keys are attached to a bank by its FIID.

### 2. Prefixes (BINs)

**2. Prefixes (BINs).** Choose a bank's FIID, then add its BINs with `/add` and remove them with `/delete`. Each bank has one prefix list.

### 3. Keys (ZPKs)

**3. Keys (ZPKs).** Choose a bank's FIID and enter a 32-hex-character ZPK. DE-52 is encrypted with the last one added for the FIID. The screen shows its KCV, so you can check it against the one you were given. It also warns you if the key is really single DES (both halves equal).

### 4. Cards

**4. Cards.** The editor asks for one field per screen:

| Field | Notes |
|---|---|
| Card Name | Unique; this is how test messages refer to the card |
| Card Brand | Chosen from a list |
| PAN | 13 to 19 digits |
| Expiry | `YYMM`; a past date is accepted, to test expired cards: the editor warns and the list shows the card as expired |
| CVV | Optional (`S` skips it) |
| Service Code | 3 digits. If it starts with `2` or `6` (chip card), the EMV fields below are asked as well |
| Discretionary Data | Optional, digits only; its maximum length depends on the PAN |
| EMV: ATC, Cryptogram Version, Issuer App Data, iCVV, AC / SMI / SMC keys | Used to calculate DE-55. The ATC goes up by one every time a cryptogram is generated |

Track 2 (DE-35) is built from the PAN, expiry, service code and discretionary data.

### 5. Message templates

A template says **what** a message carries. **5. Message Templates -> `/new`** has four steps:

1. **Format:** `ISO`, `MDS`, `BNET` or `VISA`. This decides how the message is encoded on the wire, and which network definitions apply.
2. **Name:** unique, for example `0200 purchase`.
3. **MTI:** type it (`0200`), or `/select` to pick one from the list of valid MTIs.
4. **Data elements:** type a DE number to add it (2–128), `/delete` to remove one, `D` when the list is complete.

The bitmap is worked out from the DEs, so you never enter it.

`/modify` and `/copy` go through the same four steps, starting from the template: `N` keeps each value, so a copy can be made for another format. When a template's format changes, its test messages use the new format's DEs and subfield layouts. `/format` lists only the templates of one format; Enter on an empty line shows them all again.

### 6. Test messages

A test message says **how each DE of a template is filled**. **6. Test Messages -> `/new`** has three steps:

1. **Template:** pick one. The test message gets its DEs.
2. **Name:** unique, for example `purchase 100.00 request`.
3. **Data elements:** type a DE number to set its content. `/add` and `/delete` add a DE that is not in the template or remove one. `/tags` sets the test message's tags.

**Tags** describe what a test message tests, for example `COMPRA`, `INTERNACIONAL`, `NO PRESENCIAL`, `EMV`. `/tags` opens the tags screen, which shows the test message's tags and the other tags in use, so you reuse them as they are spelled. When the other tags do not fit on the screen, the last ones are summed up as `+N tags`, and `/view` (or `/v`) lists every tag in use in alphabetical order, page by page. Type tags separated by commas to add them, and put `-` before a tag to remove it: `EMV, -DEMO` adds `EMV` and removes `DEMO`. `-1` removes the last tag added, and a `-` on its own removes them all. Tags are saved in upper case. `B` or an empty line goes back to the data elements. They are what you search sequences by.

Lists show each test message's and each sequence's tags after its name, on up to three lines; the ones that do not fit are summed up as `+N tags`. A sequence's tags are those of its test messages.

In the test message list, `/tags` filters it: only the test messages with all the tags typed are listed, and the title shows the filter. The filter stays while you modify messages, and Enter on an empty line shows every test message again. It also applies when you pick a test message to add to a sequence. `/format` filters by the format of each message's template (`ISO`, `MDS`, `BNET` or `VISA`), alone or together with the tags; Enter on an empty line shows every format again.

In each DE's screen, `/Content` chooses where the value comes from. A DE only offers the contents allowed for it:

| Content | The value is | Typical DEs |
|---|---|---|
| `FIXED` | what you type, checked against the DE's type and length | 3, 4, 18, 22, 41, 49 |
| `CALCULATED` | worked out when the message is sent | 7 (date/time), 11 (STAN), 12, 13, 52 (PIN block), 55 (EMV) |
| `COPY` | taken from the request; for response test messages | 2, 3, 4, 11, 37, 41 |
| `INCREMENT` | the request's value plus one | |
| `RANDOM` | a random number of the DE's length | 37 |
| `CARD` | from the card picked for DE-2 | 2, 14, 35, 40, 45, 36 |
| `SUBFIELDS` | built from subfields, with one of the DE's layouts (section 8) | 48, 63, 126 |
| `ZEROS` | all zeros (`000000`) | 4, 37, 41 |
| `BLANKS` | all spaces | 41, 43 |
| `SEQUENCE` | `1234567890...` in numeric DEs, `ABCDEF...` in the rest | 4, 37, 43 |

- **CARD:** choosing a card for DE-2 (`/Select`) fills every card DE the template has. If the template has DE-55 and the card is a chip card, DE-55 is set to `CALCULATED`, and if it has DE-52 and the card has a PIN, so is DE-52.
- **DE-52 (PIN block):** `CALCULATED` puts the card's PIN in an ISO format 0 PIN block, encrypted under a ZPK. The ZPK is found from the PAN: the prefix with the longest BIN the PAN starts with gives the FIID, and that FIID's last ZPK added in Keys is used. A card without a PIN, or a PAN with no BIN or ZPK, stops the step with an error that says which one is missing. As `FIXED`, DE-52 takes 16 hex digits.
- **ZEROS, BLANKS, SEQUENCE:** they fill the DE's whole length, and a variable DE up to its maximum. A DE only offers the ones its type takes: numeric DEs take no blanks, and DE-35 (track 2) takes none. They are not offered for the bitmap, DE-52 or DE-55.
- **SUBFIELDS:** `/Layout` picks one of the layouts made for that DE and network in **8. Subfield Layouts**, then `/Subfields` (or `/sf`) lists the subfields. A number opens a subfield, like a DE: type its value, or `/Content` picks `FIXED`, `COPY` (in a response, the same subfield of the request), `RANDOM` (numeric subfields), `ZEROS`, `BLANKS` or `SEQUENCE`, as its data type allows. `/Clear` empties it, and only the subfields with a value travel. In a response, a `RANDOM` subfield is only checked to be there.

For a **response** test message, the values are what you expect to receive. When a sequence runs, `FIXED`, `CARD`, `COPY`, `INCREMENT`, `SUBFIELDS`, `ZEROS`, `BLANKS` and `SEQUENCE` values are compared one by one. `CALCULATED` and `RANDOM` values are only checked to be there.

### 7. Test sequences

**7. Test Sequences** are kept in groups and subgroups, and the full name is `group.subgroup.name`. Create or pick a group, then a subgroup, then `/new` for a sequence:

1. **Name:** the last part of the name, for example `purchase_approved`.
2. **Steps:** `/add` picks a test message, `/delete` removes a step by its number, `/role` switches the role, `D` finishes.

The **role** belongs to the sequence, because it decides who sends first:

- **Acquirer** sends the requests and receives the responses.
- **Issuer** receives the requests and sends the responses.

PySim pairs the steps by their MTI, and each step shows `←` when PySim sends it (the arrow leaves the message) and `→` when it receives it (the arrow points at the message):

- a request (`0100`, `0200`, `0400`, ...) followed by a response (`0110`, `0210`, `0410`, ...) is one exchange. The acquirer sends the request, then waits for the response and checks it. The issuer waits for the request, checks it, and answers with the response, filling `COPY` values from the request it received;
- a request with no response after it runs alone, with no wait: the acquirer sends it and goes on at once, so three `0200` in a row go out one right after the other. The issuer checks it and sends no answer;
- the same test message can appear several times.

**Wildcards** go right after a request step and stand for its response. The screen offers them only when the last step is a request:

| Wildcard | Role | What it does |
|---|---|---|
| `/any` (Any response) | Acquirer | Waits for the response and accepts it without checking its fields |
| `/approve` (Approve) | Issuer | Answers with the request itself: the response MTI, DE-39 `00`, a new DE-38 authorization code, and DE-7 set to now |
| `/decline` (Decline) | Issuer | The same, with DE-39 `05` and no DE-38 |

**Delays.** `/delay 5` (or `/delay`, which asks for the seconds) adds a step `* Delay 5s`: the run pauses there for 1 to 3600 seconds, for either role. `S` stops the run during the pause. Echo requests (0800) that arrive meanwhile are answered; any other message waits for the steps after the pause. Put a delay after an exchange, not between a request and its response, or the response step is skipped.

A response must carry its request's STAN (DE-11), so DE-11 is always compared.

**Finding sequences by tags.** With many sequences, `/tags` on the groups screen asks for tags, separated by commas, and lists the sequences whose test messages carry **all** of them, by full name. For example, `COMPRA, EMV` lists only the sequences that have both. The tags can come from different steps of the sequence. From the list you can view a sequence and modify it, or `/tags` again for a new search. A sequence's tags appear when you view it.

### 8. Subfield layouts

**8. Subfield Layouts** says how a DE is split into subfields. Each layout belongs to one network and one DE: a VISA test message only offers the VISA layouts of that DE. `/new` makes one in five steps, and `/copy` starts from another one, of any network, to make it for another network:

1. **Network:** `ISO`, `MDS`, `BNET` or `VISA`.
2. **Data element:** the DE it splits, for example `48`. A DE with layouts offers `SUBFIELDS`.
3. **Name:** unique for that network and DE.
4. **Type:**
   - `positional`: the subfields one after another, in order.
   - `bitmap`: a hex bitmap of 8 to 64 bits, then only the subfields whose bit is set. The ids are bit numbers.
   - `token` (BASE24): a `& ` header, then `! ` + id(2) + length(5) + ` ` + data per token.
   - `token` (custom): prefix + id + length + separator + data; you set the prefix, the id length, the length digits and the separator.
5. **Subfields:** `/add` opens a subfield's form: id, name, data type, length type (`fixed`, `.`, `..`, `...`) and length; in a bitmap or token layout, **Leading** makes it travel first, by position, before the bitmap or the tokens (Mastercard's transaction category code in DE-48). A number modifies a subfield, `/delete <n>` removes it and `/up <n>` moves it up.

Renaming a layout updates the test messages that use it. Deleting one lists them first.

### Connections

**Main menu -> 3. Connections -> 2. Configure** adds, changes or deletes connections, in five steps:

1. Name.
2. Type: **Client** connects to a host; **Server** listens for one.
3. IP address: the host's address, or the address to listen on (`0.0.0.0` for all).
4. Port.
5. Message length header: 2 bytes (standard) or 4 bytes, big- or little-endian.

Then **1. Connect** with it. Only one connection is open at a time, and the top line of every screen shows its status.

### Running a sequence

**1. Execute Tests**, then pick the group, subgroup and sequence, or `/tags` to find it by its tags, as in Test sequences. The screen shows the sequence's role, its tags and its steps. Before running you can set the **timeout** (`/timeout`): how long to wait for each response: default (30 s, or what Settings sets), custom, or none.

Steps are numbered `#1`, `#2`… `/run` runs it, and `/run <n>` runs it `n` times (up to 10). If you are not connected yet, `/connect` opens Connect and comes back to the same sequence. Each step ends as:

- **Pass:** everything matches.
- **Warning:** DEs are missing or extra, but none differs.
- **Fail:** a different MTI or value.
- **Failed: Timeout:** no answer before the timeout.

While a step waits, only its own message is taken. As acquirer, that is a response that carries the request's STAN (DE-11). As issuer, it is a request, not a network management one (08xx) unless the step is one. Any other message, such as a late reply, is set aside: the wait line counts it, and `pysim.log` names it.

**Echo requests.** An 0800 from the host that no step waits for is answered with an 0810: its own fields, with DE-39 `00`. During a run it is answered in the format of the sequence running, and the wait line counts it. Between runs it is answered in the format of the last sequence run on that connection. Before the first run there is no format yet, so it waits and is answered when the run starts. `pysim.log` notes each answer.

When the run ends, `/view <step>` (for example `/view 2`) shows the message of that step: its MTI and DEs, with subfields broken out. On a validated step, a DE whose value differs is red, with the expected value under it, and a missing or extra DE is yellow. After `/run <n>`, type a run's number to see that run.

To run several sequences in a row, enter `/all` in a list: on the sub-groups of a group it runs every sequence of the group, on the sequences of a sub-group every sequence of the sub-group, and on the sequences found by `/tags` every one found. The preparation screen lists them with their roles; set the timeout and type `/run`. Each sequence runs once with its own role, in name order. `S` stops the batch, and the sequences after it are left *Not run*. When the batch ends, a summary shows each sequence's result: Pass, Warning, Fail, or the step that failed (`Failed: Timeout`). Enter a sequence's number to open its results, where `/view <step>` also works.

The log of each exchange is written under `logs/<group>/<subgroup>/`. It shows the request and the response side by side, with subfields broken out.

### Running without screens

`pysim.py run` runs sequences from a script or a CI job, without screens, and prints one line per sequence:

```bash
python3 pysim.py run develop.initial_test --connection Localhost --timeout 10
python3 pysim.py run --tags EMV,COMPRA --connection Localhost
```

Give a sequence's name, a group or a `group.subgroup` to run all its sequences, or `--tags` for every sequence that has all of them. `--timeout` is the seconds to wait for each message; without it, the one in Settings applies. A server connection waits that long for its client. A failed sequence also lists the steps that failed. The exit code is `0` when every sequence passed (a Warning passes), `1` when one failed or was not run, and `2` when the arguments are wrong, nothing matches or there is no connection.

### Settings

**4. Settings** sets:
- the screen size (rows and columns);
- the next STAN (it starts over at 000001 each day);
- the default timeout, the one Execute uses unless a run sets another (kept in `data/config.json`);
- the log level (`trace`, `debug`, `info`, `warning`, `error`, `critical`; `info` until you set one);
- whether the logs mask card data (on until you turn it off). When on, the logs under `logs/` show the PAN as `456612******0001`, the tracks (DE-35, DE-45) with that PAN, the expiry date and service code, and the name and discretionary data as `*`, and the PIN block (DE-52) as `*`; `pysim.log` leaves out the message in hex. The screens still show the values.

It also shows where to report bugs and the app version (the checkout's last commit).

<br>

## Features

- **Message templates.** Each template has a wire format, an MTI and the data elements (DEs) it carries.
- **Wire formats.**
  - `ISO`: ASCII.
  - `MDS` and `BNET`: Mastercard, in EBCDIC with binary bitmaps.
  - `VISA`: VTS, with a 22-byte header, packed BCD and binary lengths.
- **Test messages** say how each DE is filled:
  - `FIXED`: a set value.
  - `CALCULATED`: worked out when the message is sent (date and time, STAN, DE-52 PIN block, DE-55).
  - `COPY`: taken from the request.
  - `INCREMENT`: the request's value plus one.
  - `RANDOM`: a random value.
  - `ZEROS`, `BLANKS`, `SEQUENCE`: all zeros, all spaces, or `1234567890...` / `ABCDEF...`, the DE's whole length.
  - From a card: PAN, track 2, expiry and so on.
  - `SUBFIELDS`: pick one of the DE's layouts (positional, bitmap or BASE24 / custom tokens, made in Configure) and set each subfield like a DE.
- **Tags.** Test messages carry tags (`COMPRA`, `EMV`, `NO PRESENCIAL`...), and both test messages and sequences can be filtered by them.
- **Colors.** Tags show in blue; step statuses in gray (Pending, Skipped, Not run), cyan (Sent, Waiting), yellow (Cancelled) or red (Failed), and their results in green (Pass), yellow (Warning) or red (Fail); the connection status in green (connected), yellow (listening or connecting) or red (disconnected or failed); error messages in red and notices (`DE-7 added.`, `Bank saved.`) in green, on the screen itself, or on the next one when a screen closes; screen titles in bold cyan; option numbers (`1.`), commands (`[B]ack`, `[N]ext Step`) and `/actions` in yellow; the step arrows `←` (sent) and `→` (received) in bold green, and step names in Execute in bold white. Colors are off when the output is not a terminal or the `NO_COLOR` environment variable is set.
- **Test sequences** chain test messages into request/response exchanges:
  - Responses are checked against what was expected: Pass, Warning (missing or extra DEs) or Fail (different MTI or values).
  - A sequence can be run up to 10 times in a row.
  - `/all` runs every sequence of a group, a sub-group or a tag search, with a summary.
- **Running without screens.** `pysim.py run <sequence|group|group.subgroup>` or `--tags`, for scripts and CI. It prints one line per sequence and exits with `0` (all passed), `1` (one failed) or `2` (wrong arguments or no connection).
- **Echo requests.** An 0800 from the host is answered with an 0810, during a run and between runs.
- **EMV.** For chip entry modes (DE-22 `05x` or `07x`), DE-55 carries an ARQC calculated from the card's IMK-AC:
  - Visa CVN 10 and 18/22;
  - M/Chip CVN 10, 11, 14 and 15.
- **Crypto.** DES/3DES is written in the project: PIN block format 0, KCV, ARQC.
- **Definitions per network.** `lib/iso_definitions.py` defines every DE, its allowed contents, validations and code tables. `lib/visa_definitions.py`, `lib/mds_definitions.py` and `lib/bnet_definitions.py` declare only what differs for that network; everything else comes from ISO.
- **Logs.** Every exchange is logged side by side, request and response, with subfields broken out.

<br>

## The main menu

| Option | What it does |
|---|---|
| 1. Execute Tests | Pick a sequence, see its steps, choose the timeout, then run it with `/run`, or `/run <n>` to repeat it up to 10 times; `/all` runs a whole group, sub-group or tag search |
| 2. Configure Messages/Tests | Banks, prefixes (BINs), keys (ZPKs), cards, message templates, test messages, test sequences and subfield layouts |
| 3. Connections | Connect as a client to a host, or listen as a server; add your own hosts under Configure |
| 4. Settings | Screen size (16–50 rows, 80–200 columns), STAN, timeout, log level, card data masking |

Sequences are named `group.subgroup.name`, and Execute browses them by group and subgroup.

<br>

## The host simulator

`iso_host_simulator.py` listens or connects on `localhost:2234`:

- **Server mode (`1`):** it answers each request with the same fields plus DE-39 `00`. Use it with PySim as the acquirer.
- **Client mode (`2`):** it sends its own 0100 and 0200 requests. Use it with PySim as the issuer.

It reads and writes messages with PySim's own `ISO` definitions (`lib/iso_definitions.py`), so both always agree on every field. It only speaks the `ISO` format. To test the `VISA`, `MDS` or `BNET` formats, connect PySim to a host that speaks them.

<br>

## Project layout

| Path | Contents |
|---|---|
| `pysim.py` | Entry point |
| `cli/` | The screens, one state per menu; `cli/State.py` draws the frame every screen shares |
| `core/` | Application context, data models, data managers, network |
| `lib/` | Message building, validation, subfields, EMV, DES, logging |
| `lib/*_definitions.py` | Field definitions: ISO, plus the VISA, MDS and BNET overrides |
| `lib/formats/` | Wire formats (`ISO`, `MDS`, `BNET`, `VISA`) |
| `data/` | Configuration and test data as JSON (the keys and cards are test values); `stan.json` and `config.json` are local to each install and created when missing |
| `tests/` | Unit tests |
| `logs/` | Transaction logs, one folder per sequence |
| `pysim.log` | The application log, cleared at each start |

These files are always in PySim's own folder, whatever folder you start it from.

<br>

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

<br>

## License

[MIT](LICENSE)
