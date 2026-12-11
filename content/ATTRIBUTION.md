# Attribution — word and lemma resources

This file records third-party word-list and NLP dependencies used by English Coach. It does not reproduce vocabulary rows from those sources.

## wordfreq

- **Use:** Zipf frequency estimates for English lemmas when CEFR-J band data has no row (analysis stage 8, T-090).
- **Licence:** Apache-2.0 (library code); frequency data CC BY-SA 4.0 (frozen circa 2021).
- **Project:** <https://github.com/rspeer/wordfreq>

## simplemma

- **Use:** English lemmatization in the analysis worker (stage 8, T-090).
- **Licence:** MIT.
- **Project:** <https://github.com/adbar/simplemma>

## CEFR-J Vocabulary Profile 1.5

- **Use:** CEFR bands (A1–B2) for headwords; fetched at bootstrap into the data dir, merged into `lemma_band.tsv`.
- **Source:** Tono Laboratory, Tokyo University of Foreign Studies (TUFS). Cite <https://www.cefr-j.org/>.
- **Raw file:** `cefrj-vocabulary-profile-1.5.csv` from the Open Language Profiles CEFR-J repository.

## Octanove Vocabulary Profile C1/C2 1.0

- **Use:** CEFR bands (C1–C2) for headwords; fetched at bootstrap into the data dir, merged into `lemma_band.tsv`.
- **Licence:** CC BY-SA 4.0.
- **Author:** Octanove Labs.
- **Raw file:** `octanove-vocabulary-profile-c1c2-1.0.csv` from the Open Language Profiles CEFR-J repository.