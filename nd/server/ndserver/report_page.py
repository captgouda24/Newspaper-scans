"""Public write-up (/report): what the small-model Dun pipeline is, how it was trained and checked, what it costs.
Static text; the two counts at the top come from the database. Images are in data/pages/report/."""

CSS = """
:root{--bg:#fbfaf7;--fg:#1f1d1a;--mut:#6a655d;--line:#dcd7cc;--box:#f1eee6;--acc:#8a4b12}
@media (prefers-color-scheme:dark){:root{--bg:#17161a;--fg:#ece9e2;--mut:#a39d91;--line:#34323a;--box:#211f25;--acc:#e0a56a}}
*{box-sizing:border-box}
body{font:17px/1.55 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0}
main{max-width:50rem;margin:0 auto;padding:28px 16px 80px}
h1{font-size:1.7rem;line-height:1.2;margin:0 0 .4em}
h2{font-size:1.25rem;margin:2.2em 0 .5em;padding-top:.9em;border-top:1px solid var(--line)}
h3{font-size:1rem;margin:1.5em 0 .3em}
p,ul,ol{margin:.6em 0}
li{margin:.25em 0}
a{color:var(--acc)}
.mut{color:var(--mut)}
.lede{font-size:1.08rem}
.scroll{overflow-x:auto;margin:.8em 0}
table{border-collapse:collapse;font-size:.9rem;line-height:1.35;width:100%}
th,td{text-align:left;padding:5px 12px 5px 0;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mut);font-weight:600}
td.n,th.n{text-align:right;white-space:nowrap}
pre{background:var(--box);padding:10px 12px;overflow-x:auto;font-size:.875rem;line-height:1.4;border-radius:4px}
code{font-size:.9em}
figure{margin:1.2em 0;padding:12px;background:var(--box);border-radius:4px}
figure img{width:100%;height:auto;display:block;background:#fff}
figcaption{font-size:.9rem;margin-top:8px}
figcaption b{font-weight:600}
.nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(10rem,1fr));gap:10px;margin:1em 0}
.nums div{background:var(--box);padding:10px 12px;border-radius:4px;font-size:.88rem;color:var(--mut)}
.nums b{display:block;font-size:1.35rem;color:var(--fg);font-weight:650}
ol.flow{list-style:none;padding:0;counter-reset:s}
ol.flow li{counter-increment:s;background:var(--box);border-radius:4px;padding:8px 12px 8px 44px;position:relative;margin:6px 0}
ol.flow li::before{content:counter(s);position:absolute;left:14px;top:8px;font-weight:700;color:var(--acc)}
nav{font-size:.9rem;margin:1em 0}
nav a{display:inline-block;padding:10px 12px 10px 0;min-height:44px;white-space:nowrap}
"""

BODY = r"""
<h1>Reading the Dun Reference Books with two small models</h1>
<p class="lede">A research write-up. The question was whether the <code>dun_refbook_pages</code> task, done so far by
Claude Opus workers reading page crops, can be done by small open models on ordinary graphics cards. For the editions
tested, it can: 98–99% of rows come out identical to the Opus rows, at roughly a thousandth of the cost.</p>

<div class="nums">
<div><b>__DONE__</b>tasks transcribed so far (1905 and 1910 editions)</div>
<div><b>__ROWS__</b>rows written</div>
<div><b>98–99%</b>of full rows identical to the Opus rows on held-out pages</div>
<div><b>$0.002</b>GPU rent per task, against about $4.30 of Opus</div>
</div>

<p class="mut">Status: research on a local branch. Nothing here has been submitted to the project queue or pushed.
The rows are unreviewed first readings. <a href="/results">Random strips with their rows, for spot checks</a>.</p>

<nav><a href="#pipeline">Pipeline</a><a href="#training">Fine-tuning</a><a href="#check">Checking</a>
<a href="#editions">New editions</a><a href="#coord">Coordinator</a><a href="#join">Joining</a><a href="#gpus">GPUs</a>
<a href="#run">The run</a><a href="#failed">What did not work</a><a href="#limits">Limits</a></nav>

<h2 id="pipeline">The pipeline</h2>
<p>A task is two scan images (four printed pages) of one volume: about 3,000 firms, each with a name, a line of trade,
a capital rating letter, a credit rating number, sometimes a small trade symbol in the left margin, all listed under
town headings. The project's existing scripts cut each spread into 30 column strips and turn transcribed lines into
rows. Only the reading step was replaced.</p>
<ol class="flow">
<li><b>Crops.</b> The spread's archive image is fetched once from the Library of Congress and cut into the same 30
strips the project's <code>crops.py</code> makes (positions agree within 2 pixels).</li>
<li><b>Reader A: GLM-OCR</b> (0.9B parameters, MIT licence), fine-tuned. Each strip is cut in two at a gap between
lines, with about eight lines of overlap, and read.</li>
<li><b>Reader B: OvisOCR3</b> (0.8B, Apache-2.0), fine-tuned on the same data. It reads whole strips.</li>
<li><b>Merge, line by line.</b> Where the readers agree the line is taken. Where they differ, the reading the model
was more confident of (from token probabilities) is kept, the other is recorded in a note, and the line goes on the
review list. A reader that loops or writes malformed lines on a strip is dropped for that strip.</li>
<li><b>Towns from the page layout.</b> Full-width city headings are found on a small overview of the spread; the town
at the top of each column and at each heading is then worked out from the order the columns are read in, and carried
across pages. No model guesses a town it cannot see.</li>
<li><b>Rows and checks.</b> The project's own <code>build_rows.py</code>, unchanged, writes the rows and its hard
errors; these also go on the review list.</li>
</ol>
<p>Both readers write the project's line format directly, so nothing has to parse free OCR text:</p>
<pre>T|SEBEKA|||||cont
F|*|Rice John J. &amp; Son|G S|J|3½|
F||Schenemann Albert|Meat|M||
F|P|Sebeka Creamery Association||H|3|</pre>

<h2 id="training">Fine-tuning the two readers</h2>
<p>The training target is Opus's own work. Collaborators' finished tasks hold, for every strip, the transcription a
Claude Opus worker wrote in the line format above. Each (strip image, transcription) pair is one training example:
the model is shown the strip with the prompt it was released with ("Text Recognition:") and trained to write exactly
that text. So the small models are taught to imitate Opus on this one layout, not to read documents in general.</p>
<ul>
<li><b>Data, first round:</b> 1,294 strips with 63,383 firm lines from 25 finished tasks of the January 1905 and
January 1910 editions. Two whole tasks were held out and never trained on, including the one with the project's
hand-checked gold page. Reviewer notes were removed from the targets, and a town continued from an earlier column was
replaced by a placeholder, because a model that sees one strip cannot know it.</li>
<li><b>Method:</b> a plain full fine-tune of all weights (<code>scripts/smallmodel/ft_train.py</code>, about 80 lines):
one strip per step with gradients accumulated over 4, AdamW, learning rate 2e-5 with warm-up and cosine decay, 3
passes, 16-bit mixed precision, loss on the answer only. About 2 hours per model on one NVIDIA GB10 machine; no
adapters, no changes to the model.</li>
<li><b>Same recipe for both models.</b> OvisOCR3 is poor on this print as released and as good as GLM-OCR once
fine-tuned. Its mistakes fall on different lines, which is why it is the second reader.</li>
</ul>

<h3>The project's calibration page (280 hand-checked lines)</h3>
<div class="scroll"><table>
<tr><th>Reader</th><th class="n">Lines found</th><th class="n">Firm name</th><th class="n">Capital</th><th class="n">Credit</th><th>Passes</th></tr>
<tr><td>Pass bar</td><td class="n">97%</td><td class="n">95%</td><td class="n">97%</td><td class="n">95%</td><td></td></tr>
<tr><td>Collaborator's finished task (Opus)</td><td class="n">100%</td><td class="n">99.6%</td><td class="n">99.6%</td><td class="n">100%</td><td>yes</td></tr>
<tr><td>GLM-OCR fine-tuned</td><td class="n">99.6%</td><td class="n">98.9%</td><td class="n">99.3%</td><td class="n">98.6%</td><td>yes</td></tr>
<tr><td>OvisOCR3 fine-tuned</td><td class="n">100%</td><td class="n">99.6%</td><td class="n">100%</td><td class="n">100%</td><td>yes</td></tr>
<tr><td>GLM-OCR as released, with a rule parser</td><td class="n">96.8%</td><td class="n">95.4%</td><td class="n">96.8%</td><td class="n">95.7%</td><td>no</td></tr>
<tr><td>OvisOCR3 as released, with a rule parser</td><td class="n">95.4%</td><td class="n">85.4%</td><td class="n">81.1%</td><td class="n">84.6%</td><td>no</td></tr>
<tr><td>PP-OCR engines (TurboOCR, RapidOCR)</td><td class="n">94–96%</td><td class="n">80%</td><td class="n">67–70%</td><td class="n">63–67%</td><td>no</td></tr>
</table></div>
<p class="mut">The general OCR engines read names well but garble the ½ in ratings ("3½" becomes "3%2"), which is most
credit codes.</p>

<h3>Held-out tasks against the collaborators' rows</h3>
<p>"Full row" means firm name, capital code and credit code all equal to the Opus row.</p>
<div class="scroll"><table>
<tr><th>Held-out task</th><th class="n">Rows</th><th class="n">GLM-OCR alone</th><th class="n">Two readers merged</th><th class="n">Capital / credit</th></tr>
<tr><td>1910 Iowa, images 299–300</td><td class="n">2,857</td><td class="n">97.3%</td><td class="n">98.0%</td><td class="n">99.4% / 99.5%</td></tr>
<tr><td>1905 Illinois, images 197–198</td><td class="n">3,019</td><td class="n">98.3%</td><td class="n">98.8%</td><td class="n">99.3% / 99.3%</td></tr>
</table></div>
<ul>
<li><b>Why two readers.</b> The two models differ on about 4% of rows, and those rows hold three quarters of all
disagreements with Opus. On the rows where both agree, disagreement with Opus is 0.4–0.6%. So the merge both fixes
errors and says where the remaining ones probably are.</li>
<li><b>How much Opus work is needed.</b> Trained on 6 finished tasks instead of 25, full rows fall to 94.9–95.9% and
rating errors rise two- to fivefold. Six tasks give a usable reader; 25 a good one.</li>
</ul>

<h2 id="check">Checking against the scans</h2>
<p>Agreement with Opus is not accuracy: Opus is wrong sometimes too. Three checks went back to the page images.</p>

<h3>1. Every disagreement on the two held-out tasks, judged blind</h3>
<p>Of 5,876 rows, 99 differed in name or rating. Eighteen were not reading differences (the same characters split
differently between name and trade). The other 81 were cut out as line images and given to four Claude Opus judges,
with the two readings in random order and no indication which was which. The rows the judges could not decide or
decided with low confidence, 18 of them, were then judged the same way by the project member running this test.</p>
<div class="scroll"><table>
<tr><th>Final count over the 81 rows</th><th class="n">Rows</th></tr>
<tr><td>Opus row matches the print</td><td class="n">44</td></tr>
<tr><td>Pipeline row matches the print</td><td class="n">32</td></tr>
<tr><td>Neither</td><td class="n">1</td></tr>
<tr><td>Cannot be told from the scan</td><td class="n">4</td></tr>
</table></div>
<p>This is 81 rows from two tasks: enough to show that a disagreement with Opus is often Opus's error, and what
kinds of error each side makes, but too few to put an error rate on either. Three examples:</p>

<figure><img src="/report/img/y1910_049.jpg" alt="Scan line: Mundt J. C., Implements, 4" loading="lazy">
<figcaption><b>Pipeline right.</b> "Mundt J. C. … Implements … 4". Opus wrote capital <b>M</b>, credit 4; the
pipeline wrote no capital letter and credit 4. Nothing is printed in the capital column; the M belongs to the lines
around it.</figcaption></figure>

<figure><img src="/report/img/y1905_040.jpg" alt="Scan line: Fury J. M. and Son, with the trade wrapping onto a second line" loading="lazy">
<figcaption><b>Opus right.</b> "Fury J. M. &amp; Son … D. G., Notions &amp; / B. &amp; S. H 3½". The pipeline stopped at
"Notions &amp;" and lost the ratings with the wrapped line. Three of the pipeline's seven rating errors among the 81 were this one fault.
</figcaption></figure>

<figure><img src="/report/img/y1910_043.jpg" alt="Scan line: Martens or Marteus J. H. and Co., Saloon, M" loading="lazy">
<figcaption><b>Worn type.</b> Opus read "Marteus", the pipeline "Martens". The four judges could not decide; the
human reader chose the pipeline's. Most name differences are one letter like this (u/n, c/e, O/C), and both sides
also "correct" odd spellings toward common ones.</figcaption></figure>

<h3>2. Random rows from pages with no reference</h3>
<p>On Kansas pages of 1910, a state absent from training, 40 rows drawn at random were each compared with the scan
line: ratings 40 of 40, trades 40 of 40, names 39 of 40. A second draw of 40 from another task: all 40 right.</p>

<h3>3. Towns, block by block</h3>
<p>On five tasks (14,628 rows) the pipeline's town and the collaborator's differ on 2,217 rows, in 120 blocks. Each
block of eight rows or more was checked against the page: the pipeline was right on 1,970 rows and wrong on 52.
That puts the pipeline's towns at 98.3–99.6% right and the existing rows' at about 85–86%. The existing errors are
whole city blocks filed under a neighbouring small town (Cedar Rapids, about 490 rows, under Center Point and two
others) and rows left as "continued from previous page". This check was not blind, and the town rule was written
while looking at these same pages.</p>

<h2 id="editions">New editions: Opus labels a sample, the readers learn from it</h2>
<p>The readers were trained on 1905 and 1910 only. For any other edition there is no finished work to learn from or
to score against, so the loop below makes some. It was run end to end for January 1920, and without the training
step for January 1913.</p>
<ol class="flow">
<li><b>Sample</b> eight tasks spread through the edition; mark two as held-out. Look at them first: a sampled task
can be a bank directory, which has no firm lines.</li>
<li><b>Label with Opus.</b> One Claude Opus subagent per scan image, at low effort, with the project's own worker
brief. Sixteen ran at once: 6 to 9 minutes and about 110,000 tokens each.</li>
<li><b>Score the current readers</b> against those labels. If they are already at the level of the trained editions,
stop here.</li>
<li><b>Fine-tune both readers</b> on the six training tasks, starting from the current weights, at half the learning
rate (1e-5, 3 passes over 360 strips). Fifteen minutes on a rented RTX 4090.</li>
<li><b>Re-score on held-out tasks of every edition</b>, and keep the new readers only if nothing got worse.</li>
</ol>
<div class="scroll"><table>
<tr><th>Held-out task (reference)</th><th class="n">Readers v1</th><th class="n">After six 1920 tasks</th></tr>
<tr><td>1920 Massachusetts, images 527–528 (Opus labels)</td><td class="n">95.6%</td><td class="n">97.9%</td></tr>
<tr><td>1920 Minnesota, images 611–612 (Opus labels)</td><td class="n">97.1%</td><td class="n">98.5%</td></tr>
<tr><td>1913 Mississippi, images 265–266 (Opus labels)</td><td class="n">98.9%</td><td class="n">98.9%</td></tr>
<tr><td>1913 New York, images 431–432 (Opus labels)</td><td class="n">97.6%</td><td class="n">98.1%</td></tr>
<tr><td>1910 Iowa, images 299–300 (collaborator)</td><td class="n">98.0%</td><td class="n">98.1%</td></tr>
<tr><td>1905 Illinois, images 197–198 (collaborator)</td><td class="n">98.8%</td><td class="n">99.0%</td></tr>
</table></div>
<ul>
<li>1913 needed no training. On 1920 the old readers got about 2% of rating codes wrong and read one-line entries
for very small places as firms; after fine-tuning, capital and credit codes agree on 99.5–99.7% of rows.</li>
<li>Training on 1920 cost nothing on the other editions, so one pair of models can serve all of them.</li>
<li>Cost of the loop for one edition: about 1.8 million Opus tokens for the labels (16 workers at about 110,000
each) for the 8 sample tasks, once: about $35 at the repository's figure of $4.30 per Opus task at API list prices,
or part of the plan on a Claude subscription; plus under $0.50 of rented GPU for training. Reading the edition's other
640 or so tasks is then about $1.50.</li>
<li>A sample of one task from each of 1901, 1908, 1916 and 1924 has been run without labels; three of the sampled
tasks were bank directories, where both readers correctly wrote no firm lines. Those editions are not validated.</li>
</ul>
__SYMBOLS__

<h2 id="coord">The coordinator and the workers</h2>
<p>This site is the coordinator: a small FastAPI service with one SQLite file. It hands out work to invited machines
and stores what they send back. It submits nothing anywhere.</p>
<ul>
<li><b>Chains and stretches.</b> Towns carry from one page to the next, so consecutive tasks of one state form a
chain that must be done in order. A worker is leased the next five tasks of a chain (a stretch) together with the
town in effect at its start; when the rows come back, the town at the end is stored for the next stretch. Different
chains run in parallel on different machines.</li>
<li><b>Leases.</b> A worker sends a heartbeat every minute. A stretch whose lease lapses goes back to the queue; one
that fails three times is parked for a person to look at.</li>
<li><b>Verification.</b> One stretch in twenty is handed out a second time to a different worker, and the share of
identical rows is recorded. On the three done so far: 93.9%, 96.7% and
98.1% of rows identical.</li>
<li><b>Results.</b> Each stretch comes back as one archive with the rows, the review list and the check report per
task. An admin page shows progress per edition and chain, and exports everything as one zip.</li>
</ul>

<h2 id="join">Joining as a worker</h2>
<p>A worker is a computer with a graphics card that asks this server for pages, reads them and sends the rows back.
It needs an invite token from the project member running this.</p>
<ul>
<li><b>Needs:</b> a graphics card with 8 GB of memory or more (NVIDIA, AMD or Intel) with a recent driver, and about
12 GB of free disk. No administrator rights, no Docker; everything goes into one folder in the home directory, and
deleting that folder removes it.</li>
<li><b>Linux, or WSL2 on Windows:</b>
<pre>curl -fsSL https://nd.tteles.dev/install.sh | sh -s -- YOUR-TOKEN</pre></li>
<li><b>Windows (PowerShell, not as administrator):</b>
<pre>&amp; ([scriptblock]::Create((irm https://nd.tteles.dev/install.ps1))) -Token YOUR-TOKEN</pre></li>
<li>The installer downloads the program and the three models (about 6 GB, checked against checksums) and prints the
command that starts the worker. Stopping it with Ctrl-C hands the unfinished pages back.</li>
<li><b>Backends:</b> llama.cpp by default (the CUDA build on NVIDIA cards, Vulkan on everything else). On Linux with
an NVIDIA card of 16 GB or more, <code>ND_BACKEND=vllm</code> before the install command sets up vLLM instead, which
is several times faster; it needs gcc, the Python headers and 25 GB of disk.</li>
<li><b>Tested on:</b> Ubuntu with NVIDIA cards from 10 to 24 GB (rented); WSL2 on Windows with an NVIDIA card; and
Windows 11 with an AMD Radeon RX 6800 XT (RDNA2) through Vulkan, which has done 142 full tasks of the run. Intel
cards and AMD cards on Linux are supported by the same Vulkan build but have not been tried.</li>
</ul>

<h2 id="gpus">Graphics cards tested</h2>
<p>Whole pipeline, full tasks of about 3,000 rows, three models loaded. One test per configuration on different pages
and hosts, so differences under about 20% are noise.</p>
<div class="scroll"><table>
<tr><th>Card</th><th>System, backend</th><th class="n">One task</th><th class="n">Rent</th><th class="n">Rent per task</th></tr>
<tr><td>RTX 5060 Ti 16 GB</td><td>Linux, vLLM</td><td class="n">1:33–1:44</td><td class="n">$0.08/h</td><td class="n">$0.002</td></tr>
<tr><td>RTX 4090</td><td>Linux, vLLM</td><td class="n">0:29–0:54</td><td class="n">$0.42/h</td><td class="n">$0.004–0.006</td></tr>
<tr><td>RTX 3090 (shared 128-thread host)</td><td>Linux, vLLM</td><td class="n">1:15–1:22</td><td class="n">$0.20/h</td><td class="n">$0.004</td></tr>
<tr><td>NVIDIA GB10 (DGX Spark class, ARM)</td><td>Linux, vLLM</td><td class="n">about 2:05</td><td class="n">owned</td><td class="n"></td></tr>
<tr><td>RTX 4090</td><td>Linux, llama.cpp patched</td><td class="n">1:23–1:25</td><td class="n">$0.42/h</td><td class="n">$0.010</td></tr>
<tr><td>RTX 5070 Ti 16 GB</td><td>Linux, llama.cpp stock</td><td class="n">2:12–2:17</td><td class="n">$0.17/h</td><td class="n">$0.006</td></tr>
<tr><td>RTX 4090</td><td>Linux, llama.cpp stock</td><td class="n">2:31–2:44</td><td class="n">$0.42/h</td><td class="n">$0.018</td></tr>
<tr><td>RTX 3080 10 GB (2014 Xeon host)</td><td>Linux, llama.cpp patched</td><td class="n">3:08</td><td class="n">$0.14/h</td><td class="n">$0.007</td></tr>
<tr><td>RTX 3080 10 GB (same host)</td><td>Linux, llama.cpp stock</td><td class="n">4:08</td><td class="n">$0.14/h</td><td class="n">$0.010</td></tr>
<tr><td>Radeon RX 6800 XT 16 GB</td><td>Windows 11, llama.cpp Vulkan, patched</td><td class="n">about 4:00 (142 tasks)</td><td class="n">owned</td><td class="n"></td></tr>
<tr><td>RTX 3060 12 GB</td><td>Linux, llama.cpp (early worker)</td><td class="n">about 10:00</td><td class="n"></td><td class="n"></td></tr>
</table></div>
<ul>
<li><b>Which card to rent:</b> the cheapest 16 GB card, with vLLM. An edition of about 650 tasks is about $1.50 and
18 hours on one RTX 5060 Ti. A 4090 is about three times faster for five times the rent.</li>
<li><b>Memory:</b> vLLM needs about 5 GB per model server. Three fit in 16 GB with the context limited to 4,096
tokens and an 8-bit cache; they do not fit in 10 or 12 GB, so those cards use llama.cpp. vLLM is NVIDIA and Linux
only.</li>
</ul>

<h3>Four things found and fixed along the way</h3>
<ul>
<li><b>llama.cpp was limited by the processor, not the card.</b> Our requests ask for token probabilities (the review
list is built from them). llama.cpp's server then, on its single main thread and for every generated token, copies the
whole vocabulary into an array, sorts it and calls <code>expf</code> once per entry. OvisOCR3 has 248,320 tokens,
so that is about 1.2 ms per token and the card sat at 19–28% busy. A patch that computes the same numbers in three
vectorised passes takes 0.18 ms (largest difference from stock 1e-5 over 16,512 checks). The Linux installer swaps
the patched library in.</li>
<li><b>Radeon RX 6000 on Windows.</b> llama.cpp's Vulkan attention ran a scalar shader on these cards. A patched
kernel raised attention from about 2.5 to 11 TFLOPS and cut a task from about 7 minutes to 5; a Windows build of the
probability patch then brought it to about 4. Output matches stock on 99.4–99.5% of firm lines (stock against
itself: 99.8%).</li>
<li><b>Many-core rented hosts.</b> The local OCR library started a thread per core for each of twelve networks:
1,028 threads on a 128-thread host that allows 1,536 processes, which hung the stretch. Thread counts are capped
now.</li>
<li><b>Letter-spaced city headings.</b> The 1920 edition sets "SALEM,  ESSEX  CO.,  MASS." with wide gaps, so the
overview step saw four short words instead of one heading and skipped it; about 580 rows of one test task took the
previous town's name. Words on one line are now judged together: town agreement with Opus on that task went from 73%
to 95%, and the known headings of 1905 and 1910 are still found. In worker 0.3.8.</li>
</ul>
<p>Other speed measures: cutting strips in two for GLM-OCR and using an 8-bit cache took the GB10 machine from about
165 to 90 seconds of reading per task with no loss of accuracy. Shrinking the images was faster still but doubled
rating errors at 80% size, so the strips stay full size.</p>

<h2 id="run">The run so far</h2>
<ul>
<li>January 1905: all 548 tasks done. January 1910: in progress, 629 tasks. Most were read by the GB10 machine
(vLLM) and the Radeon desktop (llama.cpp).</li>
<li>About 9% of rows are on the review list in the run, against 2–4% on the test tasks. The cause has not been looked
into; the run includes front matter, bank lists and tables that the test tasks did not.</li>
<li>The project's checks raise about 23 hard errors per task on average.</li>
</ul>

<h3>Cost</h3>
<div class="scroll"><table>
<tr><th></th><th class="n">One task</th><th class="n">All 16,476 open Dun tasks</th></tr>
<tr><td>Opus workers (the repository's figure, API list prices)</td><td class="n">about $4.30</td><td class="n">about $71,000</td></tr>
<tr><td>This pipeline on rented 16 GB cards</td><td class="n">$0.002</td><td class="n">about $40</td></tr>
</table></div>
<p>Per edition of about 650 tasks: about $1.50 of GPU rent to read all of it. An edition the readers have not been
trained on also needs, once, the 8 sample tasks labelled by Opus (about $35 at the same list prices, or part of a
Claude subscription) and about $0.50 of GPU for the fine-tune. Review of flagged lines is not counted.</p>

<h2 id="failed">What did not work</h2>
<ul>
<li><b>Released models without fine-tuning.</b> GLM-OCR as released with a rule parser narrowly fails the
calibration page and agrees with Opus on 83–93% of full rows on held-out pages; every other released model tried was
worse (OvisOCR3, Xiaomi-OCR-0, Unlimited-OCR-2, and the PP-OCR engines, which cannot read the ½ in ratings).</li>
<li><b>One model reading twice.</b> Reading each strip a second time enlarged, or with a second GLM-OCR trained on
less data, catches only a quarter to a third of the errors: a model makes most of its mistakes the same way both
times. A second model of a different family catches three quarters.</li>
<li><b>Towns from the reader, or from the project's town index.</b> A model that sees one strip cannot name a city
whose heading spans the page, and the index lost columns when a download failed: towns agreed on 66–96% of rows
depending on the task. The page-layout rule replaced both.</li>
<li><b>Smaller images for speed.</b> At 80% size reading is 1.5 times faster but rating errors double. Cutting strips
in three instead of two also cost accuracy (96.3% against 97.1%).</li>
<li><b>Cutting strips for the second reader.</b> On a half strip with a rule near its top OvisOCR3 sometimes stopped
after two lines, so it reads whole strips. Without an overlap between halves, GLM-OCR missed city blocks that began
just below a cut.</li>
<li><b>vLLM on small cards and llama.cpp at full speed.</b> Three vLLM servers do not fit in 12 GB. llama.cpp fits
anywhere but stays two to three times slower than vLLM on the same card, even patched.</li>
<li><b>AMD's own stack on Windows</b> (ROCm) did not start without a system-wide SDK install; Vulkan is used
instead.</li>
<li><b>A first version of the probability patch</b> that only avoided the sort was slower than stock: the
exponential is the cost. Asking for fewer alternatives per token made no difference either.</li>
<li><b>A third reader</b> (Xiaomi-OCR-0) was started twice and abandoned: five hours of training on a 24 GB card for
an uncertain gain.</li>
<li><b>Loops.</b> GLM-OCR occasionally repeats one line until the token limit, most often on a half strip. This is
not cured, only contained: replies are cut after six identical lines, the strip is read again whole, and if that
fails the other reader's text is used alone and flagged.</li>
</ul>

<h2 id="limits">Limits and open points</h2>
<ul>
<li>Validated on 1905, 1910, 1913 and 1920. Other editions need the sampling loop first.</li>
<li>The reference is Opus output, not hand-checked, apart from the 280-line gold page. Agreement with Opus is
measured on thousands of rows; who is right where they differ has only been checked on 81.</li>
<li>Rating codes differ from Opus's on about 5 rows per thousand on the trained editions.</li>
<li>The review list (lines where the readers differ, plus the project's hard errors) is written but nobody reads it
yet. Sending those lines to a frontier model or a person is the obvious next step.</li>
<li>The readers running under llama.cpp and under vLLM write the same line on about 95–96% of lines; accuracy against
the reference is the same for both, but the two are not interchangeable row for row.</li>
</ul>

<h2>Where the code is</h2>
<p>Branch <code>claude/small-model-pipeline</code>, not pushed. <code>scripts/smallmodel/</code>: the pipeline
(<code>dun_run.py</code>), training (<code>ft_train.py</code>), scoring (<code>dun_agree.py</code>) and the
new-edition loop (<code>dun_edition.py</code>). <code>nd/</code>: coordinator, worker, installers, llama.cpp patches
and <code>EDITIONS.md</code>. Full notes: <code>output/smallmodel_test/README.md</code>.</p>
"""


def render(done: int, rows: int, symbols: str = "") -> str:
    body = BODY.replace("__DONE__", f"{done:,}").replace("__ROWS__", f"{rows:,}").replace("__SYMBOLS__", symbols)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Dun Reference Books with small models: report</title><style>{CSS}</style></head><body><main>
{body}
</main></body></html>"""
