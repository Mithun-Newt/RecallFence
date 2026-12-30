# Regression policy v1

Without `--policy`, RecallFence uses the following defaults. It never searches
the working directory for a policy. Supply `--policy policy.yaml` explicitly.

```yaml
version: 1
max_recall_drop: 0.02
max_mrr_drop: 0.03
max_critical_regressions: 0
```

Only version 1 is supported. Version is mandatory in a file, and omitted
limits retain their defaults. Recall and MRR limits are absolute drops in
[0, 1]. A limit of 0.02 permits two percentage points of decline. The
critical limit is a nonnegative integer.

## Decision rules

All limits are inclusive. The policy fails if any of these conditions holds.

- Baseline mean recall minus candidate mean recall exceeds max_recall_drop.
- Baseline MRR minus candidate MRR exceeds max_mrr_drop.
- The count of critical queries that were fully satisfied at K in the
  baseline and are no longer fully satisfied at K exceeds max_critical_regressions.

A critical query uses `"critical": true` in the golden record. The default
is false. A critical query that already lacked evidence in the baseline
cannot contribute to the critical failure count. Neither can a slower
completion that still finishes by K. These changes may affect other checks.

The gate compares exact fractions from coverage counts and reciprocal ranks
against the decimal limits. For instance, completion at rank 20 changing to
rank 50 loses exactly 0.03 MRR on a single query and passes the default MRR
limit. No rounding tolerance is applied. Displayed decimals can round to the
same value on opposite sides of a boundary.

[Evidence regressions](metrics.md) remain visible when the policy passes.
For example, increasing the critical limit to 1 permits the synthetic demo's
single critical failure when comparing its files with that policy.

## Accepted YAML subset

Use a UTF-8 flat mapping, one unindented field per line, with spaces after
the colon. Blank lines and comments beginning with # are allowed. Separate
trailing comments from values with a space. Write plain decimal integers
for version and count. Drop limits also accept decimals and scientific
notation. Numeric tokens are limited to 1000 characters and an adjusted
decimal exponent of magnitude at most 1000.

The parser accepts only this numeric subset. Unknown or repeated keys,
quoted numbers, booleans, non-finite values, collections, nested mappings,
anchors, aliases, tags and document separators produce exit 2.
