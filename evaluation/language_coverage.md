# Param 2 language coverage probe

One claim ("The government is giving free laptops to all students") written in each of the 22 scheduled languages and three Roman-script forms, compared with the English and Hindi versions and with an unrelated English claim. Script: `evaluation/language_probe.py` (one API call).

**Disclosure:** Claude (an AI coding assistant) wrote these sentences. They are test inputs, not product output. The Bodo, Kashmiri, Manipuri, Santali and Sindhi sentences may be less natural than a native speaker would write.

| Language | vs English | vs Hindi | vs unrelated English |
|---|---:|---:|---:|
| English (`en`) | 1.000 | 0.970 | 0.436 |
| Assamese (`as`) | 0.967 | 0.972 | 0.444 |
| Bengali (`bn`) | 0.963 | 0.982 | 0.438 |
| Bodo (`brx`) | 0.914 | 0.936 | 0.432 |
| Dogri (`doi`) | 0.966 | 0.991 | 0.440 |
| Gujarati (`gu`) | 0.960 | 0.981 | 0.435 |
| Hindi (`hi`) | 0.970 | 1.000 | 0.454 |
| Kannada (`kn`) | 0.957 | 0.982 | 0.445 |
| Kashmiri (`ks`) | 0.888 | 0.926 | 0.445 |
| Konkani (`kok`) | 0.953 | 0.983 | 0.442 |
| Maithili (`mai`) | 0.952 | 0.979 | 0.432 |
| Malayalam (`ml`) | 0.954 | 0.973 | 0.423 |
| Manipuri (Bengali script) (`mni`) | 0.858 | 0.878 | 0.476 |
| Marathi (`mr`) | 0.955 | 0.980 | 0.437 |
| Nepali (`ne`) | 0.961 | 0.984 | 0.445 |
| Odia (`or`) | 0.957 | 0.977 | 0.419 |
| Punjabi (`pa`) | 0.961 | 0.986 | 0.437 |
| Sanskrit (`sa`) | 0.926 | 0.946 | 0.444 |
| Santali (Ol Chiki) (`sat`) | 0.823 | 0.852 | 0.458 |
| Sindhi (`sd`) | 0.836 | 0.863 | 0.472 |
| Tamil (`ta`) | 0.943 | 0.965 | 0.431 |
| Telugu (`te`) | 0.949 | 0.967 | 0.431 |
| Urdu (`ur`) | 0.945 | 0.970 | 0.435 |
| Tamil in Roman script (`tanglish`) | 0.711 | 0.725 | 0.483 |
| Bengali in Roman script (`banglish`) | 0.883 | 0.894 | 0.458 |
| Telugu in Roman script (`tenglish`) | 0.777 | 0.802 | 0.471 |

**What it shows:** every native-script version scores 0.82 to 0.99 against the same claim in English or Hindi, and about 0.42 to 0.48 against an unrelated claim. So a forward in any scheduled language can find a fact-check written in another language. The weakest are Santali (0.82), Sindhi (0.84) and Manipuri (0.86), still far above unrelated claims.

**Roman script:** Hindi in Roman script works well (0.93 to 0.97 in earlier tests), Bengali fair (0.88), but Tamil (0.71) and Telugu (0.78) in Roman script score lower and can fall below the "Possibly related" cutoff (0.765).

**Rule-based transliteration does not fix it.** We tried converting Roman text to the native script with the `indic-transliteration` library (ITRANS rules, no model). It helped Telugu (0.78 → 0.84) but hurt Tamil (0.71 → 0.62), Hindi (0.97 → 0.58) and Bengali (0.88 → 0.60), because informal WhatsApp spelling does not follow ITRANS. So PolyFact embeds Roman-script text as written.
