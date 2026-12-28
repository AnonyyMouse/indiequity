# Where to contribute

Check the [open issues](https://github.com/AnonyyMouse/indiequity/issues) and [active pull requests](https://github.com/AnonyyMouse/indiequity/pulls) before starting. Tell us which part you want to work on so we can avoid duplication.

## Start small with a test for the cash conversion cycle

[Issue #4](https://github.com/AnonyyMouse/indiequity/issues/4) proposes this metric. A useful first contribution is a synthetic two-year example and the expected arithmetic. Agree on the denominator for payables with the maintainer before implementing the metric.

- Use consecutive annual statements ending on 31 March. Keep every amount in the same unit.
- Try opening and closing inventories of 8 and 12, receivables of 18 and 22, and payables of 4 and 6. Use annual sales of 365 and cost of goods sold of 182.5.
- For a 365-day example using cost of goods sold as a clearly labeled proxy for purchases, average inventory represents 20 days, receivables 20 days and payables 10 days. The example cycle is 30 days.
- Include an unavailable-input case. Missing prior balances or zero denominators should not produce a plausible number of days. Keep the example offline and document the source for any formula you propose.

## Other open work

- [SME ticker support, #3](https://github.com/AnonyyMouse/indiequity/issues/3) needs examples checked against an exchange listing and tests for existing suffixes.
- [Manufacturing risk score, #2](https://github.com/AnonyyMouse/indiequity/issues/2) needs an agreed model variant and a worked example before code.
- [Piotroski scoring, #1](https://github.com/AnonyyMouse/indiequity/issues/1) already has [PR #6](https://github.com/AnonyyMouse/indiequity/pull/6). Please coordinate with the author.

See [the contributor guide](../CONTRIBUTING.md) for setup and tests. For a calculation bug, include a small table of dates and numbers that anyone can share.
