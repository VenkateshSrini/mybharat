# Indicators deferred to Phase 2 (agent/LLM-assisted fetch)

## Deferred indicators

| Indicator | Reason deferred |
|-----------|----------------|
| Press Freedom Index (RSF) | No clean JSON/CSV API; data behind HTML report extraction |
| Global Peace Index (Vision of Humanity) | No public REST/CSV endpoint; requires PDF/HTML scraping |
| Environmental Performance Index (Yale EPI) | Released as spreadsheet download, no query API |
| Ease of Doing Business | World Bank discontinued this index in 2021 |
| QS / THE University Rankings | Behind paywalled HTML; no public API |
| PISA Scores (OECD) | Complex SDMX API, multi-file Excel reports |
| IMF Fiscal Monitor indicators | Complex SDMX dataflow; time-pressured for Phase 1 |
| Rule of Law Index (World Justice Project) | PDF report only; no machine-readable endpoint |
| Global Innovation Index (WIPO) | Excel download; no query API |
| Startup Ecosystem Rank (StartupBlink) | Proprietary API with auth |

## Notes for Phase 2 agent

Each deferred indicator should be fetched via restricted web search against
the `trusted_web_domains` list defined in `config/sources.hocon`.
The agent should verify the number against the source before persisting it.
