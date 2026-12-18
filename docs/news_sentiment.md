# Greek news sentiment: scoping (not built yet)

Goal: a daily index of economic sentiment and topic intensity from Greek news, available with
no lag, to help the nowcast between monthly releases. Status in the registry: `available =
planned`, `publishable = outputs only`.

## Sources

| Source | History | Access | Notes |
|---|---|---|---|
| RSS feeds of Greek outlets (economy sections: Kathimerini, Naftemporiki, ERT News, To Vima, Capital.gr and others) | none (only new items) | free, simple | Start collecting now: every day not collected is lost |
| GDELT 2.0 (DOC/GKG) | 2015 on, Greek-language sources included | free, open | Gives URLs, titles, dates and GDELT's own tone score; our backfill route |
| Athens-Macedonian News Agency (AMNA) | long | licensed | Cleanest single feed; only if IOBE has or buys access |

Article text is copyrighted. The repository keeps only URL, outlet, timestamp, a hash of the
headline and our scores; headlines and text stay in private storage (`data/external/`).

## Scoring

1. Collect headlines (+ lead paragraph when the feed has one) once a day; drop non-economic items
   with a cheap keyword filter.
2. Score each item with Claude through the Message Batches API (asynchronous, half the price of
   normal requests; results within 24 hours, usually much sooner, which is enough for a daily
   index). Use structured outputs (`output_config.format` with a JSON schema) so every answer
   parses: `{economic: bool, sentiment: -2..2, topics: [labour, tourism, energy, prices,
   credit, fiscal, trade, uncertainty], forward_looking: bool}`.
3. Model: `claude-opus-5-5` by default. A cheaper model (Claude Haiku 5.5) is the obvious
   thing to test for this simple classification; switch only if it scores a hand-labelled sample
   of ~300 headlines about as well. Record the model id with every score: a model change is a
   break in the series, so re-score the history when changing models.
4. Daily index = mean sentiment of economic items, and topic shares; monthly averages for the
   panel.

## Risks and checks

- Look-ahead: the model knows how 2015-2025 turned out. Ask only "how does this headline read",
  never "what happened next", and compare against a dictionary-based Greek sentiment score
  that has no such knowledge.
- Validate against the EC consumer and business confidence indices (monthly) and test in
  pseudo-real-time backtests; drop it if it adds nothing beyond the surveys.
- Needs an API key as a GitHub Actions secret, and a private bucket for the texts.

## Next steps (when we decide to build it)

1. Start the RSS collector now (cheap, protects history). 2. Backfill 2015+ from GDELT titles.
3. Hand-label ~300 headlines and compare models. 4. Batch-score history, build the index, test.
