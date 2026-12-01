# Search Intent Matrix (`Intent Matrix`)

Weighted keyword rules and priority routing for the 10 search intents in `unified_search.omni`.
Queries are lowercased and scored with multi-signal weights (supporting both Vietnamese and English).

## Weight Table

- **Legal (`legal_compliance` · Base 25.0):** Highest priority when regulatory/tax/statutory terms appear, preventing misrouting into company profiles.
- **Code & Tech (`code_tech` · Base 22.0):** Prioritizes GitHub repositories, SDKs, and official engineering documentation via Exa.
- **Academic (`academic` · Base 22.0):** Prioritizes arXiv papers, whitepapers, and peer-reviewed publications via Exa.
- **Realtime News (`news_realtime` · Base 20.0):** Activates real-time news / market price mode via Tavily.
- **Market & Competitors (`market_competitor` · Base 20.0):** Analyzes company profiles, startups, funding rounds, and competitors.
- **Tutorial / How-To (`tutorial_howto` · Base 20.0):** Step-by-step instructions and implementation guides.
- **Deep Synthesis (`deep_synthesis` · Base 20.0):** Routes to Linkup sourced answers for multi-source synthesis.
- **Comparison (`comparison` · Base 18.0):** Activates `hybrid` mode running top-2 providers in parallel with URL deduplication.
- **Factual (`factual` · Base 15.0):** Default general-knowledge lookup.
- **URL Extract (`url_extract` · Confidence 99.0):** Triggered when the query is a direct `http://` or `https://` URL.
