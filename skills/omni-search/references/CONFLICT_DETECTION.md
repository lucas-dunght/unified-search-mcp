# Conflict Detection Mechanism (`Conflict Detection`)

When executing multi-source search (especially in `balanced` and `deep` profiles), web sources may report conflicting figures, dates, or claims.

## Conflict Handling Flow

1. **Numeric & Currency Extraction:** Scan returned snippets with regex for currency values, percentages, and quantitative metrics.
2. **Variance Detection:** If more than 3 distinct monetary/numeric values appear across retrieved snippets for the query, record a notice in the `conflicts` array of the evidence pack.
3. **Agent Reporting:** When `conflicts` is non-empty, present the divergent values alongside their respective source URLs instead of arbitrarily picking one figure.
