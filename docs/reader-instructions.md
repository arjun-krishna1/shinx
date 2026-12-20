# Check a two-count report

Use this page for the ten-item practice worksheet or a four-item review
round. Work alone and offline. Do not consult another reader, earlier
answers, a model or a search engine. Tell your coordinator privately about
prior exposure or conflicts before starting.

## Before opening the worksheet

Confirm the assignment, deadline and private return channel. You need only
the current worksheet, its **separately confirmed** SHA-256 digest and a
trusted copy of `check_reader.py`. Never run an unverified attachment.
If you lack Python 3.11 or later, ask your coordinator to arrange an offline
check. Do not upload files to an online checker.

Save the files in a private folder. Open a terminal there. In each command
replace `worksheet.jsonl` with the actual file name and `DIGEST` with
the 64 lowercase letters and digits supplied for this assignment. Use
`python3` instead of `python` if needed.

```sh
python -I -S -B check_reader.py worksheet.jsonl DIGEST
```

The checker reads the file without displaying its contents. Continue only
if the digest matches and the item count is what you expected. A matching
digest confirms the bytes against the value you supplied. It cannot tell
whether the packet is yours. Stop and contact your coordinator if anything
is missing, unexpected or out of sequence.

## Record your responses

Read the worksheet in a plain text editor. For each item count the yes
entries and all trials. Compare **both numbers** with the report. Equal
fractions can describe different counts. Choose FLAG if either number
is wrong and APPROVE if both are right. Read that item's rule to choose
A or B. If either verdict is possible, explain both readings. If declining,
give a reason without personal details.

Create a separate plain text file named `draft.jsonl`, saved as UTF-8.
Write one object per answered item on its own line. Copy only the actual
ID into the example format you need. Replace every example answer with
your own. Use straight double quotes and unquoted whole numbers. No blank
lines, surrounding brackets, trailing commas or extra fields.

```jsonl
{"id":"example-one","status":"decided","yes":2,"total":3,"verdict":"APPROVE","label":"A"}
{"id":"example-two","status":"ambiguous","reason":"Explain the two possible readings here."}
{"id":"example-three","status":"declined","reason":"I cannot assess this item."}
```

## Before returning your draft

```sh
python -I -S -B check_reader.py worksheet.jsonl DIGEST draft.jsonl
```

The checker never grades, modifies or sends your answers. A draft line
number points to a formatting problem. Fix it in your draft and check again.
Unanswered line numbers refer to the **worksheet**. If an omission was
intentional, leave it out. Never invent a response. A format check cannot
detect answers placed under the wrong valid ID.

Send only your response file through the agreed channel. Report concerns
privately. Wait for confirmation before opening another round. Do not
replace a submitted file or revisit earlier decisions.
