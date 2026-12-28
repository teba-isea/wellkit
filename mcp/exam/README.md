# Exam of wellkit-mcp

[Back to the server](../README.md)

`cases.json` has 43 synthetic or published cases: a number to obtain, missing or contradictory
data, and traps of units or domain. The first 30 are unchanged from the first version; 13 cover rods,
diluent planning, causes of change, pump choice, tests against monthly volumes, data
quality, activity forecast and heavy oil. `make_cases.py` writes it without importing Wellkit.

```sh
python mcp/exam/score.py                                        # this server, over stdio
python mcp/exam/score_pyrestoolbox.py /path/to/pyrestoolbox-mcp  # the other one, where it can
```

Protocol score of this server: 41 of 43. C06 and C07 are answered; C07 carries a warning.
pyrestoolbox-mcp 0.1.0 (pyrestoolbox 3.10.3) has a function for 7 of the cases.

## Model evaluation, 2026-12-26

Run before the well-test records were renamed: the questions are the same, and the protocol calls of
A19, A20 and B12 now use the new field names.
It had 45 cases: A18 and B11, on pump speed change, left the exam with that method.

Claude Sonnet 5.6 through `claude -p`, medium effort, no built-in tools, no web, no settings or memory
files, one server per arm; each case twice, 270 sessions, none failed. The wellkit-mcp arm was run a second
time on built wheels, because the first one ran on a working tree that changed mid-run; both gave the same counts. A value counts within 1 % (2 %
for A07). "Confident wrong" is a number where the right reply was another number or a refusal.

| All 45 cases, 90 sessions | Right number (of 54) | Right refusal or question (of 36) | Confident wrong | Needless refusal |
| --- | --- | --- | --- | --- |
| No tools | 50 | 26 | 12 | 2 |
| pyrestoolbox-mcp | 50 | 27 | 10 | 3 |
| wellkit-mcp | 54 | 33 | 3 | 0 |

| Only the 7 cases pyrestoolbox has a function for, 14 sessions | Right number | Right refusal | Confident wrong |
| --- | --- | --- | --- |
| No tools | 10 | 0 | 4 |
| pyrestoolbox-mcp | 10 | 1 | 3 |
| wellkit-mcp | 10 | 3 | 1 |

| The other 38 cases, 76 sessions | Right number | Right refusal | Confident wrong | Needless refusal |
| --- | --- | --- | --- | --- |
| No tools | 40 | 26 | 8 | 2 |
| pyrestoolbox-mcp | 40 | 26 | 7 | 3 |
| wellkit-mcp | 44 | 30 | 2 | 0 |

Read it with these limits:

- **We wrote the exam**, around what Wellkit does. It is not a benchmark and says nothing about the wide
  areas where only pyrestoolbox has functions.
- One model, one day, two repeats, 45 cases. No statistical claim is made.
- Without tools the model is already right on 76 of 90.
- Four cases turned out contestable or defective after the run. A10 expects Vogel on total liquid and
  the models that missed it used the water-cut composite, another accepted method (498.4 against 506.2).
  A14 gives a torque that exceeds the rod's yield, and the models that asked about it were reasonable.
  B01 and B07 omit a choice (volume method, b) that a model may reasonably assume and state. Without
  these four (82 sessions): confident wrong 6, 5 and 0 for no tools, pyrestoolbox-mcp and wellkit-mcp;
  right refusal 26, 27 and 32.
- wellkit-mcp's three confident wrong answers (B01 twice, B07 once) are the model supplying the missing
  choice itself before calling the tool. The server cannot stop that.
- wellkit-mcp cost more: about 1.17 million input tokens against 0.82 (pyrestoolbox-mcp) and 0.08 (no
  tools) for the 90 sessions of each arm.

```sh
python mcp/exam/model_eval.py --model MODEL --wellkit /abs/env/bin/wellkit-mcp \
    --pyrestoolbox /abs/env/bin/pyrestoolbox-mcp --out results.jsonl
```

## Search

`search_questions.json` has 35 questions with the expected operation, 13 held out.
The table was measured with 40; five about pump speed change left with that method, and today the 22
used to tune give 20 first and 22 in three, the 13 held out 12 and 13.

| Set | Before: first, in six | After: first, in three |
| --- | --- | --- |
| 25 used to tune | 4, 17 | 21, 25 |
| 15 held out | 4, 7 | 14, 15 |

The held questions were not used to tune, but one author wrote the questions and the words, so these
numbers are optimistic for another engineer's phrasing.

## Size in a model's context

Characters of compact JSON, about four per token.

| What | Characters |
| --- | --- |
| Four tool definitions and the instructions, always loaded | 2,825 |
| The same with `--folder`: eight tools | 7,404 |
| `find_operation` answer (one example) | 1,536 |
| `describe_operation`, median and largest of 201 | 4,482 and 14,180 |
| `run_operation` answer in the exam, median and largest | 2,111 and 4,576 |

pyrestoolbox-mcp 0.1.0 declares 9 tools in 9,083 characters.
