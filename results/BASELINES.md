# Baseline status

## What the field study established about HTTP-only tools

In E5 the application answered **401 to all 12** cross-tenant requests, and the
database exposed no foreign row. Both layers held, so there was no exposure for
any tool to find --- ours included. The field study therefore does **not**
distinguish our instrument from an HTTP-only one, and we do not claim it does.

Where the distinction is measured is the seeded fault set. There the database
permits what the application refuses, which is the `LATENT` cell; a tool whose
only signal is the HTTP response receives a refusal and reports nothing.
`tests/test_e4_e6.py::test_p2_latent_is_unreachable_without_the_database_layer`
shows the oracle cannot emit that verdict without a database verdict to pair.

## BACScan — not run

Needs its artifact, Elasticsearch, Playwright Chromium and its own 20 subject
applications. It also carries **no licence**, so it may be cloned, run and
cited but never modified or redistributed; `repro/bacscan/run.sh` clones it
read-only and asserts in a test that it contains no patching command.

Running it against our deployed subject would not produce the comparison
either: the subject's application denies every cross-tenant request, so any
black-box scanner correctly reports nothing, and the result would say nothing
about the tool.

## Burp Suite + Autorize — not run

Burp Suite Professional is commercial, licensed software with a graphical
interface. We do not have a licence, and we are not going to report a figure
for a tool we did not run.

## What this costs the paper

The claim that our instrument reaches a class no baseline reaches is supported
by the oracle's construction and by the seeded fault set, and is **not**
supported by a head-to-head field comparison. §VI and §VII say so in those
words.
