# Ten contributor issue drafts

These are suggested tasks for maintainers to review before opening issues.
Each change should include its verification command and use synthetic data.

1. **Explain Unicode offsets with combining marks.** Add a decomposed accent
   example to the data contract. Acceptance requires a Python slice, exact
   positions and a test showing why normalizing after annotation changes them.
2. **Document a zero-hit export.** Add a lexical query with no matching words
   to an isolated test. Acceptance requires an empty results array and a
   passing load with all IDs present, without changing the four-query demo.
3. **Test deterministic lexical ties.** Exercise two chunks sharing the same
   number of query terms. Assert document ID and offset tie breaks and
   contiguous ranks on two executions.
4. **Add a multi-line source example.** Show LF and CRLF offsets side by side
   in the contract. Verify the same evidence text is selected in both examples
   with the documented offsets.
5. **Test file ordering independence in JSON reports.** Reverse the candidate
   rows in a temporary fixture. Require byte-identical JSON output and
   unchanged exit status.
6. **Explain partial recovery in Markdown.** Add a worked summary for a
   query that both loses and regains evidence. Match a generated report
   and account for both interval differences.
7. **Expand malformed header diagnostics tests.** Cover a duplicate key
   within source_revisions. Assert exit 2, line 1, the filename on stderr
   and clean stdout.
8. **Write a troubleshooting note for exit 3.** Document how to distinguish
   dataset version drift from a document revision conflict. Include two
   minimal failing examples and a safe regeneration procedure.
9. **Check demo resource consistency.** Add a test that the three resource
   headers share the same manifest, dataset version and distinct roles.
   Demonstrate failure with a temporary modified header.
10. **Add a Markdown table alignment test.** Exercise identifiers with pipes,
    brackets and Unicode. Verify the generated table column count remains
    stable and original IDs round-trip in JSON.
