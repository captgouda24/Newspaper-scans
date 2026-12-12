# nd-worker: help transcribe the Dun Reference Books

The Mercantile Agency's Reference Books (R. G. Dun & Co., 1905 to 1924) list hundreds of thousands of American
businesses with their credit ratings. The Library of Congress has scanned them, and this project is turning the scans
into tables for economic research. You can help by lending your graphics card. It runs three small reading models and
sends back the table rows they produce.

## What it does
Your computer asks the project's server (https://nd.tteles.dev) for a few pages of work. It downloads those page scans
from the Library of Congress, reads them with the models on your graphics card, checks the results, and sends the rows
back. Then it asks for more, until you stop it.

## What you need
- **A graphics card with 8 GB of memory or more**, from AMD, NVIDIA or Intel, with a recent driver.
- One of these:
  - **Windows 10 or 11** (64-bit).
  - **Linux** (64-bit) that is recent enough: glibc 2.38 or newer. That means Ubuntu 24.04 or newer, or an equally recent
    distribution. On older systems, such as Ubuntu 22.04, the installer stops and says so. NVIDIA cards also need the
    system library libgomp (Ubuntu: `sudo apt install libgomp1`). Other cards need Vulkan (Ubuntu:
    `sudo apt install libvulkan1 mesa-vulkan-drivers`). The installer checks both and tells you if anything is missing.
- About **12 GB of free disk space**. The downloads are about 6 GB: the program, the reading models and the model
  runner (llama.cpp). When new reading models come out, old and new are on disk together for a few minutes.
- A **worker token** from the project. It is a long random string that identifies your computer.
- No administrator (root) rights are needed. Everything goes into one folder: `~/.nd-worker` on Linux and
  `%USERPROFILE%\.nd-worker` on Windows.

## Install (one command)
Linux:
```
curl -fsSL https://nd.tteles.dev/install.sh | sh -s -- YOUR-TOKEN
```
Windows (in PowerShell, not as administrator):
```
& ([scriptblock]::Create((irm https://nd.tteles.dev/install.ps1))) -Token YOUR-TOKEN
```
(The installer reads your card's memory size itself; `-VramGB 16` sets it by hand if that goes wrong.)

If the install stops partway, run the same command again. It picks up where it left off. Running it again later also
updates the worker.

When the project publishes improved reading models, you do not need to do anything. Between two pieces of work the
running worker downloads them (a few GB; an interrupted download continues where it stopped), checks them, restarts
its models and carries on. It then deletes the old models to save space. If the download fails, it keeps working with
the models it has and tries again later. (Workers older than version 0.5.0 cannot do this: run `nd-worker update` once.)

## Start and stop
Linux:
```
~/.nd-worker/nd-worker run      # start; leave the window open. The first start takes a few minutes.
~/.nd-worker/nd-worker stop     # stop (from another window), or press Ctrl-C in the worker's window
~/.nd-worker/nd-worker status   # is it running, and how much has it done
~/.nd-worker/nd-worker update   # get the newest version (stop it first)
```
Windows: the same commands with `%USERPROFILE%\.nd-worker\nd-worker.cmd` (for example
`%USERPROFILE%\.nd-worker\nd-worker.cmd run`).

Stopping is always safe. Any unfinished work goes back to the server for someone else to finish.

## How long, how hard
Each piece of work covers 10 scan pages in 5 tasks. A 12 GB RTX 3060 does a full task (about 3,000 rows) in roughly 10
to 13 minutes. On Windows the speed also depends on what else is using the graphics card: if other programs hold much of
its memory, the worker runs fewer requests at a time, and if the card runs out of its own memory it becomes very slow
(the worker warns you when that happens). While it runs, the graphics card is busy, so games or other GPU work will be
slow. You can stop and start whenever you like. The worker shows the rows and time of each task, and how many tasks an
hour it is managing.

The worker picks how many requests to run at a time from the card memory that is free when it starts. To change that,
add for example `"slots": 4` to `config.json` in the worker's folder (fewer slots means less memory and slower work).

## What is sent and downloaded
- **Sent to the project's server:** only the results: the table rows read from the pages (firm names, trades, ratings,
  towns), the list of lines the models were unsure about, a short check report, and timings. It also sends your card's
  name and memory size. Nothing else about your computer is sent, and none of your files.
- **Downloaded:** the worker program and the reading models from the project's server, the llama.cpp model runner from
  its official releases, and the page scans from the Library of Congress (tile.loc.gov). The scans are public. They are
  deleted once each piece of work is done.

## If something goes wrong
The worker explains what it needs in plain words. If three pieces of work fail in a row, it stops by itself. The logs
are in the `logs` folder inside the worker's folder. Please send them to the project if a problem keeps happening.

*For large NVIDIA cards (24 GB or more) there is also an optional vLLM setup: run the Linux install with
`ND_BACKEND=vllm` set (`curl -fsSL https://nd.tteles.dev/install.sh | ND_BACKEND=vllm sh -s -- YOUR-TOKEN`). It needs
more disk (25 GB) and a C compiler (gcc).*
