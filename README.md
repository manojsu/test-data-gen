# Payments test data generator

Ready-made test data for global payments: valid and deliberately broken cases for 242 countries and four ways of
paying (wire, bank account, card, wallet). Every case says in plain English what it tests, shows exactly which
field was changed from a valid one, and states the answer your system should give.

> ### [Open the Test Explorer](https://manojsu.github.io/test-data-gen/)
> Browse, filter, and copy test cases in your browser. Nothing to install.
>
> **New to payments or ISO 20022?** Read the [5-minute primer](docs/PAYMENTS_101.md). It explains the jargon
> using two real cases from this data.

Everything here is synthetic and for test environments only.

## Three ways to use it

### 1. Browse in your browser (no setup)

Open the [Test Explorer](https://manojsu.github.io/test-data-gen/).

- Filter by country, payment type, and pass or fail.
- Open a case to see what it tests, with the changed field next to its valid value.
- Copy the values as form fields for manual entry, or as JSON for an API call.

The page holds the most-used cases: every kind of test at least once, plus every case for 20 priority
destinations. The full set comes from running the tool yourself.

### 2. Grab a pack for today's task (two commands)

Install once (needs Python 3.10 or later):

    pip install git+https://github.com/manojsu/test-data-gen

Then ask for the cases by the job you are doing:

    testdatagen pack new-corridor --country PH      # everything to sign off one destination
    testdatagen pack ui-payee-form --country BR     # payee cases as plain form fields
    testdatagen pack regression-fast                # the quick check for every code change

Each pack is written to `packs/` with the data, a browsable `explorer.html`, and for a new corridor a checklist
of what is covered. Swap `PH` and `BR` for any two-letter country code. To read any single case in plain
language:

    testdatagen explain IN-wire-IFSC_FIFTH_CHAR_NOT_ZERO

Working from a copy of this repository instead? `pip install -r requirements.txt`, then use
`python3 -m testdatagen` in place of `testdatagen`.

### 3. Export to your own API, Postman, or a manual test sheet

The data uses standard payment field names; your system has its own. A small mapping file (an "adapter") says
which of your fields takes which value. Start from the example:

    testdatagen --tier standard                     # write the data to output/ once
    testdatagen export --adapter config/adapters/example_payment_api.yaml --in output --out export

That writes three files to `export/`:

- `*.payloads.json`: request bodies in your API's shape, each with its expected result.
- `*.postman_collection.json`: a Postman collection with one request and one check per case.
- `*.manual_tests.csv`: one row per case with numbered steps and the expected result, for a test-management
  tool or a manual run.

The example adapters ship with the tool, so the command above works from any folder. To make your own, run
`testdatagen init` to copy them into `./config/adapters/`, rename the fields on the left to match your API, and
export again.
[More on adapters](docs/ADVANCED.md#using-the-cases-with-your-own-api).

## What you get at a glance

- **Breadth.** 242 destinations and four rails; about 38,000 payee cases and 9,700 full payment cases from
  Canada (CAD and USD), in three sizes: a few hundred for every code change, a few thousand for priority
  countries, everything for a nightly run.
- **Plain-English cases.** A one-line summary, the exact field that was changed and its valid value, and what to
  check, on every case.
- **A stated reason for every failure.** Each broken case names why it should be refused and the standard
  reason code to expect.
- **Repeatable and synthetic.** The same settings always produce the same data, byte for byte. Names and
  account numbers are invented; bank names are real where a reference exists.
- **Backed by the standard.** Cases follow ISO 20022, and the payment messages are checked against the
  official schemas.

## Going further

- [docs/PAYMENTS_101.md](docs/PAYMENTS_101.md): plain-English payments primer.
- [docs/ADVANCED.md](docs/ADVANCED.md): running the cases against your system and scoring the result, CI tiers
  and release gates, fresh dates and IDs for live runs (`materialize`), policy sign-off, XML and schemas, custom
  bank directories, every command and option, and the full data reference, including
  [caveats](docs/ADVANCED.md#caveats) and [attribution](docs/ADVANCED.md#attribution).
- [ROADMAP.md](ROADMAP.md): what is done and what could come next.
