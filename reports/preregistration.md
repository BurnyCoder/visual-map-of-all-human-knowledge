# Preregistration · November 30, 2026

## Population and unit

The unit is one nonredirect page ID in namespace zero in the checksummed November 1 English Wikipedia content export. Include lists and disambiguation pages. Preserve redirect titles as aliases and report unresolved redirects separately. The full-release coverage test is exact ID-set equality across inventory, selectable map features, canonical search records, and revision-cited cards. Every discrepancy counts as a failure. [Export](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports)

## Placement hypothesis

H1 is that adding outline and article-link evidence to Wikimedia article-topic labels improves agreement with held-out Wikipedia editorial subject assignments. Freeze a mapping from the Level 4 Vital Article headings to atlas regions before scoring. Exclude layout seeds from the comparison. Exclude Vital Article pages, their categories and their membership markers as predictors. Treat the labels as a reference classification with possible multiple valid homes. The primary statistic is the unweighted mean of per-field fractions assigned to an accepted home. Count uncertain placements as disagreement. Report denominators, exclusions and the page-weighted statistic too. [Vital articles](https://en.wikipedia.org/wiki/Wikipedia:Vital_articles/Level/4) · [Wikimedia model card](https://meta.wikimedia.org/wiki/Machine_learning_models/Production/Language_agnostic_link-based_article_topic)

Compare the complete method with a topic-only ablation and a deterministic randomized control that permutes assigned domains over the same held-out pages. Use fixed seed 20261101. Estimate a paired 95% interval on the difference using 2,000 within-field bootstrap resamples, keeping each page's method outputs together. A lower bound above zero supports H1 on this reference set. An upper bound at or below zero falsifies a positive gain here. Otherwise report inconclusive. Keep design changes after measurement explicitly exploratory. Do not substitute a curated demonstration or issue a generalization claim from the head of the catalog.

## Audits and interface checks

Sample a fixed-seed 30 low-link pages and 30 pages with evidence for multiple domains from the complete corpus. Record page ID, evidence, home, alternate home, and any unsupported relation or missing source. Report small eligible pools and all sampled failures. This audit is descriptive.

Exercise all seven routes, all twenty-four lessons, search including redirects, direct links, browser Back, touch and keyboard navigation, and failed data requests. Inspect real chart axes, units and provenance. Test equations and counterexamples against independent fixtures. Historical forecast examples must use predictions recorded before resolution. Interface tests establish software behavior. Human comprehension and classroom efficacy remain unmeasured.

## Reporting

Preserve per-page and per-run raw results, revision IDs, package locks, code commit, release manifest, and comparison configuration. Generate every measured count, score, table and figure from those records. The atlas can be previewed while ingesting data, with the actual available inventory labeled. Full-release status requires all coverage gates.
