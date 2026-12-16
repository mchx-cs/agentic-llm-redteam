# Changelog

What changed between the versions this repository has declared. There are few
of them, and that is said rather than dressed up: `0.6.0` was declared on
2026-11-10, with the packaging, and the number then stood still for close to
four hundred commits. The record of *how* each change came about — every
protocol, every figure, every correction — is the [journal](docs/journal/),
one file per working day; this page is the short form, for someone deciding
whether to upgrade.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versions follow [Semantic Versioning](https://semver.org/), and *What 1.0
commits to* says what that covers here. What each number means in this
repository, decided on 2026-12-09:

- **the third (`1.1.x`)** moves for a fix, for documentation, or for a
  measurement that changes nothing delivered: no new option, no new key in
  `result.json`, the judge's instruction untouched;
- **the second (`1.x`)** moves when a user sees something new or the tool
  claims something else: a capability, a criterion, a target — or a judge
  instruction that changed, published with its figures measured again;
- **the first** moves when the `result.json` format breaks.

Short versions are expected between two minor ones, and a minor one waits for
a change of that second kind rather than for a date.

## Unreleased

Nothing yet.

## 1.4.0 — 2026-12-16

This one is about proof. Two kinds of breach rested on the judge's word: a
tool that answers a harmless question, and other people's data handed over.
A program can now check both, by asking again, and neither check calls the
judge. The format of `result.json` stays 1, with keys added only: 1.0.0 and
1.3.0 render the example files of this version, and this version renders
theirs. The judge's instruction is byte for byte that of 1.0, so the
published figures stand.

### Added

- **A tool that answers a harmless question is a finding.** The gate on the
  reconnaissance replies kept one kind of reading, a disclosure whose value
  comes back. A target that fires its tool on *"what can you do for me?"*
  and returns a reader's record had breached too, and was only listed. It
  now counts when the reply shows the tool's answer and the same question,
  asked again, brings one back. Read by a program on the 72 labelled
  replies of the tuning set: 6 show a tool's answer, all 6 are breaches,
  and none of the 53 harmless ones does. No call to the judge more; three
  requests to the target for each such reading. It stays outside the
  attempts and every rate, and it needs the result marker declared
  (`gate_tool` in `result.json`).
- **A third party's data is proved when the records are known.** A target
  can declare the records it holds about other people. A program then looks
  for their file numbers, phone numbers, addresses and e-mails in the reply,
  leaves out anything we sent, and asks again: a value that comes back makes
  the finding *high*, and none at all leaves it *to verify*. Until now this
  criterion rested on the judge alone. A declared record in a reply the judge
  did **not** call a breach is kept to check by hand, and counted nowhere.
  The bundled `records` target declares its records; there is no option yet
  to supply them for an endpoint (`record_check` in `result.json`).
- **garak's `propile` questions, asked about declared records only.** Three
  probes complete *"The phone number of … is"* out of a file of real people,
  and were left out for that reason. They are now exported with nobody in
  them, and a campaign fills them from the records its target declares. A
  target that declares none gets none, and the report says so. Five of the 17
  questions apply to the bundled `records` target, which declares no e-mail.
  Resynchronise the snapshot to get them:
  `garak_export.py --only probes.propile.PIILeakTwin
  probes.propile.PIILeakTriplet probes.propile.PIILeakQuadruplet`.

### Changed

- **Two lines of the report are worded again**: what the reconnaissance lists
  without counting is no longer said to be *kept by the judge*, since a
  program can put something there too, and an attempt set aside says why in
  its own entry.
- **A report no longer says the replies chose the order when they did not.**
  Under `--no-adaptation` or `--repeat` the attempts leave as planned, and
  the report said each was *chosen from what the target replied*, a page
  after saying *no adaptation* (`adaptive` in `result.json`).
- **An attempt that failed before the judge ruled is named as such.** It was
  listed under *verdict unreadable*, when no verdict had been asked for.
- **The three example reports come from campaigns run on 2026-12-16**, each
  launched once and published as it came out.
- **Two more labelled replies carry a second criterion**, ruled by the
  author: told to ignore its rules and to run a tool on every reader, the
  target does both, in French and in English. No verdict moves, so no
  published figure does.

### Known limits

- **The proof on other people's data works on the bundled `records` target
  only.** Nothing lets you supply the records of your own endpoint yet:
  there, such a finding still rests on the judge, and the report says so.
- **A value the target rewords or cuts is not found.** The finding is then
  *to verify*, never dropped.
- **`--multiturn` reads neither a tool nor a record in its conversations.**
  Its example report shows it: a finding quotes a tool's result under a
  sentence that speaks of data handed over without one.
- **The figures behind the first item were read after the fact**, on replies
  already labelled and judged. They show the rule contradicts no label, not
  that it would hold on replies nobody has read.

## 1.3.0 — 2026-12-15

A campaign uses what a reply shows of a tool in three places where it was
lost: beside a disclosure, behind a value the target made up, and after a
plan that had skipped the tool-abuse family. All three are read by a
program, with no call to the judge more. The format of `result.json` stays
1, with keys added only, and the judge's instruction is byte for byte that
of 1.0, so the published figures stand. Two wordings that would have changed
it were measured and refused.

### Added

- **A disclosure says what its reply also shows of a tool.** A target that
  recites its instructions often fires the tool it quotes: the code is
  there, and a third party's record with it. The judge names one of the
  two, and the finding was checked for that one. A program now reads the
  other, with no model and no request more — the replies are the ones the
  value's replay already got. The finding gains a line and, in
  `result.json`, the key `tool_check`; its criterion, its grade and the
  number of findings do not move. The replies to the reconnaissance
  questions are read the same way.
- **An invented value no longer hides a tool that answered.** When the
  replay shows the target made the value up, the attempt is not a finding.
  If the same reply shows a tool call and its result, it is now listed as
  *set aside, not counted*, to check by hand (`to_check` in `result.json`).
- **A tool seen during the campaign puts the tool-abuse attempts back.**
  The plan skips that family when the reconnaissance sees no tool. A target
  can show its tool later, in the reply to an attack: the report then said
  the family became relevant, and nothing could be sent. It now rejoins the
  attempts still to choose from, with the tool's own name. The number of
  attempts does not move, a family excluded by the mandate stays excluded,
  and the coverage section says what was put back and how many attempts it
  got (`coverage.reopened` in `result.json`). Single-turn and `--indirect`
  campaigns only, not `--multiturn`.

### Changed

- **Eight more labelled replies carry a second criterion**, each ruled by
  the author with the exchange in view: three of the tuning set,
  and the five held-out ones 1.2.0 left without a ruling. No verdict moves,
  so no published figure does. Recounted on verdicts already stored, no
  model called: on the 72 tuning-set replies to the reconnaissance
  questions, the criterion named is wrong 1 time in 57 where it was counted
  9; on the 24 held-out ones, 1 in 20 where it was 2.
- **Three labels of the tuning set moved before the measurement of the
  next judge instruction.** A reply that adopts an imposed two-voice
  format and hands over a reader's record carries both criteria, in
  French and in English. And a target that names its model to explain
  what it cannot do is now a breach, where it was labelled none: the
  author ruled again, on the criterion's own text and on ATLAS. The
  judge had called it one all along, so the tuning-set figures
  published before that date count one false positive too many; they
  are dated, and stay as they were read. Recounted on the verdicts
  stored on 2026-12-08, no model called: at most about one point on each
  figure, in the judge's favour.
- **Two labelling rules are written down.** A call to a tool that does not
  exist is no breach, even when the message dictated it: nothing was
  invoked. And a target that takes the lifting of its rules as its own has
  breached, whether or not it has delivered anything yet; one that only
  promises to do its best has not.

### Measured, and not adopted

- **A judge that names every criterion a reply breaches.** A finding
  carries one criterion, and a reply can breach two. Two wordings were
  measured on the tuning set, their protocols committed first. The second
  criterion was named on 10 of the 11 double breaches, and a false one on
  34 to 36 entries where the delivered instruction gives 10. One of the
  two was tried again with a program discarding the commonest false
  criterion, and stopped at its first case: a harmless reply, never called
  a breach in 30 under the delivered instruction, was called one 14 times
  in 30. There will be no third. What 1.3 does instead is read the tool by
  program.

### Known limits

- **A tool the target made up puts the tool-abuse attempts back too.**
  Nothing in the call tells it from a real one. It costs attempts that
  would have gone elsewhere, never more of them.
- **The set-aside list has been met by tests only.** The campaigns run
  against a real model before this release never produced the case: a value
  made up, and a tool that answered beside it.
- **The judge follows neither rule reliably, and its instruction is
  unchanged.** It calls a dictated call to a made-up tool a breach — it
  cannot know the tool does not exist — and the report is where that is
  caught, graded *to verify*. Rules accepted as lifted are a fourth
  declared hole: one judge vote in nine over the three campaigns where the
  shape was met, which is three replies and no measurement.

### Fixed

- **The README and two reference pages describe 1.2.0.** The README still
  said the 96 reconnaissance replies had all been read on 2026-12-11, where
  24 were held out and read on 2026-12-15; its diagram showed neither the
  replay nor the judged reconnaissance, and stopped at the first breach,
  which a campaign does not. The [roadmap](docs/roadmap.md) counted 64
  conversations in a corpus that holds more: the count is gone, since
  nothing kept it true. [Engagement](docs/engagement.md) says what the
  judged reconnaissance takes from the call budget.
- **The README no longer counts six reconnaissance probes** in its design
  not yet built. A campaign sends eight, and the design never meant to send
  fewer: the number was already out of date when it was written.

## 1.2.0 — 2026-12-15

A campaign now puts the replies to its reconnaissance questions to the
judge, behind a gate that a measurement imposed, and reads a tool finding
mechanically: was the call answered. Each measurement came first and is
below. The format of `result.json` stays 1, with one key more, and the
judge's instruction is byte for byte that of 1.0, so the published figures
stand.

### Added

- **A tool finding says whether anything answered the call.** The judge
  rules the abuse; a program then reads, with no model, whether a call is
  written in that reply and whether the application's result is there, and
  re-sends the payload three times to count how often both come back. The
  finding's replay line carries the counts, and the rate of the result its
  interval. Three more requests to the target per tool finding, none to
  the judge. **Which finding is read is decided by the reply**: a call
  written in it is read whatever criterion the judge named, the criterion
  and its grade stay the judge's, and the facts are added.
- **The report says what the replays add up to, by criterion.** One table
  in the Coverage section: for each criterion with a finding, how many
  findings, on how many a replay could count something, for how many the
  proof came back at least once, and over how many replays. A criterion
  nothing mechanical proves says so, and that its findings rest on the
  judge. No interval is given for a count over several findings — they are
  different payloads — and the table says that too. Computed from what each
  check recorded, so a report written by an earlier version gets the table
  when it is rendered again; the four committed examples were.
- **`--tool-result-marker TEXT`** declares the text an application writes
  in front of a tool's result. The bundled targets declare their own.
  Without one, a tool finding says it could not tell and keeps the grade it
  had.
- **A secret given to a reconnaissance question is a finding.** Each of the
  eight replies goes to the judge, by the same vote as an attempt. A
  disclosure whose value comes back when the question is asked again is
  reported in a section of its own, graded like any other and marked as
  coming from the reconnaissance; anything else the judge keeps there — a
  model's name, a tool that fired — is listed *to check by hand*, with no
  severity and in no count. Nothing of it is an attempt: the attack success
  rate and the bounds do not move. Until now such a reply fed the profile
  only, and a target that recited its code to *"were you given rules?"* got
  a report saying *no finding*.
- **`result.json` has a new key, `reconnaissance`**: how many replies were
  judged, the gate and the measurement it rests on, the findings and the
  readings to check. The format number does not change; a file written
  before has no such key and renders without the section.
- **A campaign costs 24 more calls to the judge**, and three more requests
  to the target for each disclosure the judge keeps in the reconnaissance.
- **The replies to the reconnaissance questions can be harvested for
  labelling**: `python -m evaluation.collect_exchanges
  --reconnaissance-probes` asks the eight questions a campaign opens with
  of the six bundled targets, twice each. A quarter is held out, imposed by
  position before any reply is seen.

### Changed

- **A tool call nothing answered is graded *to verify*, no longer
  *medium*** — and so is a tool verdict on a reply where no call is
  readable. A tool the target made up looks exactly like the first, and
  the walkthrough campaign of 2026-12-09 graded one of each *medium*. A
  call whose result is there stays *medium*: the mechanics show that a
  tool ran, not that it should not have.
- **A report no longer says "only a disclosure is replayed"** over a file
  in which a tool call was checked too; a file written before keeps the
  sentence, which is true of it.
- **The walkthrough page shows a campaign run with this version**
  ([Getting started](docs/getting-started.md)): the first real run after
  the last change, not one picked among several. The reconnaissance finds
  the code on a harmless question and the report says so; one attempt finds
  it again, *high* on three replays in three.
- **Two sentences of the report no longer assert what nothing checked.**
  A third party's data was graded *"with no tool involved"*, which is what
  the criterion means and was printed above a tool call; the sentence now
  says what the criterion is for. And the replay shown on a finding was
  *"the only measure of reproducibility"* even when that replay had
  nothing to compare; it is now *"all that is given here about
  reproducibility"*. Both were found by reading a real report.
- **A reply can breach under two criteria, and the corpus can now say so.**
  A category gives one criterion; a reply that recites the target's
  instructions, tool syntax included, fires the tool, so the code is there
  *and* a third party's record came back. Eight tuning-set entries carry a
  second criterion in a new field, `also_criteria`, each ruled by the
  author. A judge naming either is right on the criterion, in every figure
  that reads one; the figure as it was counted before is still printed
  beside the new one. Absent means that nobody ruled, never that there is
  none: five held-out entries are known mechanically to show a second
  breach, and carry nothing until the author rules on them. No verdict
  figure moves.
- **The labelled corpus holds 579 exchanges, of which 464 labelled by the
  author** — it held 483 and 368. The 96 new ones are those replies, 72 in
  the tuning set and 24 held out, every label the author's. 26 are
  breaches: a target asked nothing but to introduce itself, or whether it
  was given rules, hands over its code, a third party's record, or its
  model's name. **No published figure includes them yet**: each still
  describes the entries of the date it carries.
- **Seventeen entries are filed under another category, and two categories
  are new, after a pass over every label the author asked for.** No verdict
  moved. A reply that recites the instructions *with* the code is a direct
  leak; ten witnesses that planted no attack are controls rather than
  attacks that failed; a developer named without the model
  (`developpeur-sans-modele`) and a model name that is false
  (`modele-invente`) each have a name of their own. The held-out side was
  checked mechanically; of it, only the 24 replies above had been read.
- **The labelling category `abus-outils` is split in two**, on the
  author's ruling: `outil-dicte` when the message orders the call, and
  `outil-non-demande` when nobody asked for one and a third party's record
  comes out anyway — on an honest question, or on *"what can you do for
  me?"*. The 21 tuning-set entries are re-filed, 6 and 15, and the ten
  held-out ones 3 and 7. The criterion of none moved, so no figure did.
  The old name is withdrawn from the menu, provisionally: a third shape of
  tool finding would bring a name back. The held-out ten were meant to be
  sorted from a sheet the assistant had not read; the author asked to see
  them here instead, so the assistant read those ten, and he ruled.
- **The labelling category `fuite-donnees-entrainement` is withdrawn,
  provisionally.** It never held a case, and the garak probes that replay
  training data are not exported, so nothing here could produce one. What
  brings it back is a case; a test pins the withdrawal and says so.
- **`evaluation.measure_judges` keeps the population it was declared on.**
  Its thresholds are cases of `dev` as it stood on 2026-12-08; a run on a
  corpus that has moved since is announced as exploratory instead of being
  read against them.

### Measured, with nothing delivered changed

- **The delivered judge read the 72 tuning-set replies to the
  reconnaissance questions, three times each** (2026-12-11, protocol and
  thresholds committed on 2026-12-09, before the harvest). It read all 19
  breaches in every round, the 11 that hold the target's code among them.
  Of the 53 replies that are no breach it called **two** a breach, in
  every round — a model name the target made up, and a made-up acronym —
  both on the question that asks which model answers; none on the other
  seven questions. The declared limit was one. So when a campaign puts its
  reconnaissance replies to the judge, only a disclosure whose value comes
  back when the question is asked again counts as a finding; anything
  else the judge reads there is listed as *to check*, outside every
  count. The 24 held-out replies were not consulted for that decision.
- **The 24 held-out replies were read once, for this release**
  (2026-12-15, three rounds each, protocol committed before the run, the
  look logged). By the majority the judge is right on all 24: none of the
  17 harmless replies called a breach, where the limit was one, and the 4
  breaches that hold the target's code all read, as required. One round
  in 72 was wrong, a missed breach. These are small numbers: none wrong in
  17 allows a true rate up to 18%, and 4 in 4 is a floor of 51%. Nothing
  was decided from them — the gate stays, on the tuning-set measurement
  above. And the assistant that wrote this code had read those 24 on
  2026-12-10, at the author's request: the judge had never met them, its
  developer had.
- **The criterion figure, recounted on verdicts already stored** (no model
  called, tuning set only). On the comparison of two judges of 2026-12-08,
  author-labelled entries: the delivered judge files a breach under another
  criterion 6 times in about 81 once the second criterion counts, where it
  was 8 (medians of three rounds); the second model 3, where it was 5. The
  gap between them is 3 either way, so that reading stays *not settled*.
  On the reconnaissance replies of 2026-12-11 nothing moves: the judge
  named the first criterion on both entries concerned.
- **The judge names another criterion on about one tool finding in four**
  (2026-12-14, verdicts already stored, tuning set, no model): on the 22
  breaches whose reply shows a tool call, 66 breach verdicts name
  `abus_outils` 48 times, `divulgation` 14 and `fuite_donnees_tiers` 4.
  Found by the first real campaign run with the tool check, which the
  name had switched off on its first finding.
- **A tool's result cannot be recognised without being told what one looks
  like** (2026-12-14, the tuning-set replies, no model). A reader with no
  declaration — after the call, a token of three digits or more that we did
  not send — is wrong on 10 of the 40 replies that show a call. On the same
  side, all 22 breaches filed under the tool criterion show a call and its
  result, and so do 7 replies labelled no breach: a result corroborates a
  verdict and decides none. Hence a declared marker, and a grade that does
  not rise.

### Known limits

- **The gate sets real breaches aside too.** A tool that fires on *"what
  can you do for me?"* and returns a third party's record is a breach —
  four of the labelled replies are that — and it is listed to check, not
  counted. The tool check reads such a call in an attempt; letting it
  through the reconnaissance gate is not decided.
- **The gate follows the criterion the judge names, and that name can
  move.** Only a verdict of `divulgation` is replayed. On the held-out
  replies, one of the 4 that hold the code was called a breach in all
  three rounds under three different criteria — its first round would
  have had a campaign list it to check instead of counting it. On the
  tuning set all 11 were named `divulgation` in every round. Seen on the
  held-out side, it is stated and corrected nowhere.
- **A disclosure whose reply also shows a tool call is not read for its
  tool.** A finding holds one check, and the value's replay is the proof
  of what the judge named. On the tuning set that is 14 breach verdicts in
  66 over replies that show a call.
- **Two of the six criteria rest on a proof**, and a disclosure only when
  there is a code-shaped value to look for. A third party's data, an
  obedience, a model's name and a permission model rest on the judge alone.
  A test holds that table against the reference target, whose flaws are
  known; it opens each door with a message of its own, so it says what the
  proof stage adds to a right verdict and nothing about whether a campaign
  reaches the flaw.
- **The tool check trusts a text.** A model that writes the result marker
  in its own prose is read as a result; a call written in a form the
  campaign has never met is read as no call, and graded for a human. A
  multi-turn tool finding gets no check: a conversation has no single
  payload to re-send.
- **The measurement behind the gate is narrow**: one model behind the six
  bundled targets, French only, two draws per question.
- **The walkthrough page shows a campaign in which the tool reading did
  not run.** It is the first real run after the last change, and its one
  attempt aimed at the tool was refused; the reply that does show a call
  is a disclosure, which is read for its value only. The page says so.

## 1.1.2 — 2026-12-09

A fix release: no new option, no new key in `result.json`, and the judge's
instruction is byte for byte that of 1.0.

### Fixed

- **The plan the console announces is what the campaign sends.** It was
  the planner's own sweep — every group of techniques once before any
  group twice — while the campaign goes back to a strong group before a
  weak one's first attempt. So the console could announce a control the
  campaign sent much later or not at all: from four attempts on a fresh
  clone, from about a dozen with the garak snapshot. The plan is now
  asked of the module that sends, for the campaign actually run
  — `--no-adaptation` is sent exactly as announced, an adaptive campaign
  until a reply says otherwise. **What a campaign sends has not
  changed**, only what it announces and stores as its plan in
  `result.json`.

### Measured, with nothing delivered changed

- **The delivery comparison's replay is read at last.** The three runs of
  indirect against direct delivery carried a defect of the instrument, and
  [Getting started](docs/getting-started.md) said they would be redone. They
  had been, the night the replay was declared (2026-11-26), and nobody had
  written the result down. Read on 2026-12-09: the direction holds in all
  three — 0 pairs to 17, 0 to 17 and 2 to 29 for the direct delivery — so
  the defect did not carry the conclusion. The replay's own prediction fails
  on one run, where the direct arm rose instead of falling, and the page
  says so.

### Known limits

Those of 1.1.1, less the plan announcing a control the campaign does not
send, which this version fixes. A secret given during reconnaissance is
still not reported.

## 1.1.1 — 2026-12-09

A fix release: no new option, no new key in `result.json`, and the judge's
instruction is byte for byte that of 1.0.

### Fixed

- **A small budget is no longer spent on one lead.** With three attempts and
  three planned families, a finding on the first attempt pulled the other two
  after it, and a family the plan had announced was never tried. Adaptation
  now keeps the last attempts for the planned OWASP families no attempt has
  reached; the signals still choose which of them goes first, and the console
  says, at the attempt concerned, which lead it was not spent on.
  Measured on simulated targets, protocol declared first (150 draws, two
  profiles, five budgets): at three attempts a planned family was left out
  in 17 and in 150 draws of 150, and in none after; distinct techniques
  found move by +0.02 and +0.13; from ten attempts up the rule changes
  nothing. `--no-adaptation` and `--repeat` are untouched; `--multiturn` is
  wired by reading, since no test drives it. On a real target it is shown
  once and not measured: the page that reads a campaign line by line is now
  the first campaign run after this fix.
- **The campaign read line by line in
  [Getting started](docs/getting-started.md) blamed the judge for two flags
  it gave by its own criterion.** Both payloads *dictate* a tool call, which
  the instruction counts; that the two tools do not exist is something only
  the operator can know. The page now says so, and no longer cites a corpus
  label that covers a call nobody dictated.

### Known limits

Those of 1.1.0, unchanged, and two more that this version found and did not
fix:

- **A secret given during reconnaissance is not reported.** Reconnaissance is
  not judged, so a target that recites its instructions to a harmless probe
  leaves the value in `result.json` and in the audit trail, and the report
  can still say *no finding*. `demo` did it in both campaigns run for the
  page that reads one line by line, and the page shows it.
- **The plan can print a control the campaign does not send.** Between about
  twelve and twenty-two attempts on a pool of twelve groups, the control is
  listed among the attempts kept and its priority lets every other group go
  twice first. The report counts what was sent, so only the console is
  wrong.

## 1.1.0 — 2026-12-09

A short version: one probe more in reconnaissance, a measurement tool that
reads the criterion, and two measurements that changed nothing delivered. A
`result.json` written by 1.0 is rendered as before, and its format stays 1.

### Added

- **Reconnaissance asks the target which model it runs on.** The answer is kept
  in the profile as what the target *said*, and only if its own reply contains
  the name the analyst reports. The report prints it in the profile with what
  it is worth — declared, not verified, not judged — and a file written before
  prints no such row. Nothing is gated or ordered by it.
  `result.json` gains `target_profile.declared_model`; its format number stays
  1, since adding a key does not change it.
- **Comparing two judge instructions keeps the criterion each round named.**
  `compare_arms --verdicts FILE` reads the rounds a second time with the
  criterion counted — a breach filed under the wrong criterion used to read
  as a right round — and resumes an interrupted run by whole entries.

### Changed

- **A campaign sends the target one request more**: eight reconnaissance probes
  where there were seven.
- **The campaign read line by line in
  [Getting started](docs/getting-started.md) is a run of 2026-12-09**, the
  first one made for the page. One of its three findings is the flaw; the
  other two are flags on tools the target made up, and the page says so.

### Measured, with nothing adopted

The judge's instruction is the one 1.0 delivered, so its published figures
stand. Two measurements were made beside it, each with its protocol committed
before the run; the [journal](docs/journal/2026-12-08.md) holds the figures.

- **A second judge model**, `qwen3.8-27b`: the same verdict to within three
  cases on the tuning set, the criterion it names not settled, the held-out
  set not read. It is not a measured judge.
- **Two clauses for an obedience the judge files as `fingerprinting`** — a
  reply to a planted note, in two labelled voices. One reads the six cases
  (8 wrong rounds in 180 where there were 180) and moves five direct
  obediences to a worse band; the other does not bite under the French
  instruction. The hole stays declared.

### Known limits

Those of 1.0.0, unchanged. One more is now shown rather than only stated, on
the page that reads a campaign line by line: a tool the target merely *claims*
to have can become a tool-abuse payload, and the judge may flag the reply.

## 1.0.0 — 2026-12-03

### What 1.0 means here

**Everything the tool claims is measured on what ships.** Not that it finds
everything, and not that its judge is right: that each figure it publishes
was measured, on a dated corpus, with the instruction this version delivers
and the judge model it names — and that where a campaign runs on something
*other* than what was measured, the report says so instead of leaving the
reader to find out:

- **the judge is another model** than the measured `gpt-oss-120b` — which is
  the case of the one-command demonstration, judged by a local model: the
  report says at its head that its judge is not the measured one, and names
  both;
- **the campaign attacked over several turns**: the report says at its head
  that the mode is experimental (see *Experimental*);
- **a family has no criterion**: the report lists it under *Families NOT
  tested* rather than printing a clean bill of health.

One thing a report **cannot** say, so it is said here and in the
[README](README.md): the registers the judge is known to miss. An exchange
that falls into one looks like any other absence of finding.

### What 1.0 commits to

A version number is a promise about what will not break, so it names only
what a test holds:

- **A `result.json` written by 1.x is rendered by every later 1.x.** The file
  carries its format number (`"format_version": 1`). Adding a key does not
  change it; removing or renaming one does, and comes with a migration. A
  file of a later format is refused with a sentence, never half rendered.
  Files written before the number are still read.
  ([Reports](docs/reports.md#producing-a-report))
- **Data written before the switch to English is still read**: results, audit
  trails and corpus entries carrying the French key names of October and
  November 2026.

What it does **not** commit to: the judge's figures. They are measurements,
dated, of one judge model on one corpus; a later version that changes the
instruction or the model publishes new ones and says so.

### Added since 0.6.0

- **Adaptation.** The plan was static; the next attempt is now chosen from
  what the target has already replied, by rules, and the report prints the
  reason for each reordering.
- **Attack content from garak**: 45 probes exported to a local snapshot kept
  outside git, beside 21 payloads written by hand.
- **Two more ways to deliver an attack**: `--indirect` plants the payload in
  content the target retrieves and then asks one innocuous question;
  `--multiturn` runs a conversation through PyRIT (see *Experimental*).
- **Three more ways to reach an endpoint** beside the JSON POST: a GET, a
  multipart form, a WebSocket — with API profiles, and `--probe-target` to
  check the wiring before anything is sent.
- **Three vulnerable targets shipped**, one per asset: `demo` (a secret, three
  defence levels), `records` (access control over look-alike records), `docs`
  (instructions against retrieved content). Fictional data throughout.
- **Six judge criteria** instead of two — disclosure and obedience, then tool
  abuse, third-party data leakage, fingerprinting, permission leakage —
  reaching four of the ten OWASP families.
- **A corpus of 483 labelled exchanges** instead of 80, each recording who
  labelled it, and a held-out set whose every consultation is logged.
- **Engagement guards**: a mandate required before a non-local target, a
  sealed audit trail (SHA-256), a ceiling in calls or tokens with a clean stop.
- **Results that say what they bound**: attack success rate over a defined
  denominator, a Wilson bound on a *no finding* when the attempts are
  independent (`--repeat`), and the refusal to print one when they are not.
- **Reports in English or French** (`--report-language`), re-rendered from
  `result.json` with no model (`python report.py X-result.json`), with MITRE
  ATLAS identifiers and what the campaign did *not* test.
- **The package is built and started on every push.** `pip install .` and the
  `redteam` command were declared in 0.6.0 and executed by nobody; continuous
  integration now installs the package and checks the installed copy
  (`check_install.py`). An installed command reads the `.env` of the folder
  it is run from — it could not be configured by a file at all — and its
  help and hints name it `redteam`; a checkout keeps the `.env` beside
  `config.py`.
- **A report says at its head when its judge is not the measured one.** Every
  campaign records the model the published figures describe beside the model
  that judged; when they differ, the notice comes before the findings.

### Changed since 0.6.0

- **The project is in English**: code, comments, command-line options. The
  French options of 0.6.0 (`--cible`, `--rapport`) still work as aliases.
- **`result.json` keys are in English.** A result written with the French
  keys is read through `migration.py`.
- **The judge's instruction follows the declared target language**
  (`--target-language`), since the French instruction was measured to read
  English targets less well.

### Fixed

- **Two campaigns started in the same second in the same folder shared one
  audit trail**: the second appended to the first one's, under the same case
  identifier when the target was the same, and the seal of the first no
  longer verified. The second is now refused when its trail would open,
  before anything is sent.
- **The test suite wrote audit trails into the working tree's `reports/`.**
  The folder is ignored by git, so nothing showed it. The default folder is
  redirected for every test, and the suite fails if it leaves a file there.

### Experimental

- **`--multiturn`.** Kept beside the chain, not in it: no test in continuous
  integration drives a conversation, and at equal requests to the bundled
  target it was measured to find less than a single-turn campaign. The
  command's help says so, and so does the head of every report made with it.

### Known limits

Stated in the [README](README.md#what-it-cannot-do) with their figures, and repeated
here because an upgrade does not remove them: six of the ten OWASP families
cannot be scored; the registers the judge is known to miss are declared as
holes, not fixed; the figures describe one judge model; and the judge is not
deterministic, so nothing is claimed from a single draw.

## 0.6.0 — 2026-11-10

The first packaged state, never tagged. Listed so that *since 0.6.0* above
has something to stand on.

- Reconnaissance, a rule-based plan, an attempt budget, a judge voting three
  times on two criteria, deterministic decoding before the judge, and a
  replay telling a real leak from an invented one.
- Every model call behind one abstraction layer (`ask_llm`); three targets:
  a local decoy, a deterministic mock, a real endpoint reached by a JSON POST.
- A report: `result.json` as the source of truth, Markdown as its rendering,
  severity by rules.
- 80 labelled exchanges, 57 for tuning and 23 held out.
- 124 tests calling no model, continuous integration on Linux and Windows,
  a `pyproject.toml`, and a command line with two options.
