# Gold GEC set — owner spot-check (30 rows)

> **Why:** `evals/gold_gec.jsonl` was written by agents. Before the S3 grammar-checker numbers count, a human should check a sample. **Time:** ~15 min.
> **How:** for each row write `OK`, `WRONG: <your fix>`, or `?` (not sure — that is fine; `?` rows stay as they are) in the last column. You do not need grammar terms; judge "would a careful speaker say it this way?".
> **Context:** a second agent review on 2026-11-09 already fixed 8 clear errors (section A). Section B are borderline rows. Section C is a random check of the rest.
> **Provenance (2026-11-11):** verdicts below are **owner-approved, AI-assisted (external chatbot)** — not an independent owner review.

## A. Rows the agent corrected (please confirm the fix)
| id | Sentence (as the learner said it) | Gold correction | Your verdict |
|---|---|---|---|
| gec_032 | We had great time at wedding last Saturday evening. | We had **a** great time at **the** wedding last Saturday evening. | WRONG: We had a great time at a wedding last Saturday evening. |
| gec_036 | She is afraid of the dark when she walks alone. | No error ("afraid of the dark" is normal English) | OK |
| gec_038 | I enjoy reading the books about history in free time. | I enjoy reading books about history in **my** free time. | OK |
| gec_055 | I am looking forward for the holiday next month. | I am looking forward **to** the holiday next month. | OK |
| gec_058 | We discussed about the plan for nearly an hour. | We discussed the plan for nearly an hour. | OK |
| gec_064 | They entered into the room without knocking on the door. | They entered the room without knocking on the door. | ~~WRONG: no error~~ → **OK** (owner recheck 2026-11-11: keep the correction) |
| gec_070 | There were many furnitures in the empty old rented flat. | There **was a lot of furniture** in the empty old rented flat. | OK |
| gec_071 | She gave me two useful informations for the job interview. | She gave me two useful **pieces of information** for the job interview. | OK |

## B. Borderline rows (is the gold answer right, or is the original also fine?)
| id | Sentence | Gold correction | Question | Your verdict |
|---|---|---|---|---|
| gec_006 | We never meet him before that party last month. | We never **met** him … | Should it be "had never met"? | OK |
| gec_009 | They already ate when we arrive at the café. | … when we **arrived** … | Should it also be "had already eaten"? | OK |
| gec_033 | She plays piano every evening after she finishes work. | plays **the** piano | Americans often say "plays piano". Error or acceptable? | WRONG: no error; "plays piano" acceptable (no-edit) |
| gec_041 | We talked about the life in the city centre. | about life in … | Is "the life in the city centre" also OK? | OK |
| gec_054 | I am afraid from dogs since I was bitten once. | afraid **of** dogs | Should "am" also become "have been"? | WRONG: I have been afraid of dogs since I was bitten once. |
| gec_063 | She explained me the rules before the game started. | explained **to me** the rules | Better: "explained the rules to me"? | WRONG: She explained the rules to me before the game started. |
| gec_075 | He has many experience in customer service roles already. | **much** experience | Better: "a lot of experience"? | WRONG: He has a lot of experience in customer service roles already. |
| gec_008 | I was think about your idea all morning today. | was **thinking** | Fine (only the label type is debatable). | OK |
| gec_084 | What you think about this new English learning mobile app? | What **do** you think … | Fine (label type debatable). | OK |
| gec_a16 | Could you favour me with an answer by the end of today? | No error (formal) | Would you call this acceptable English, or odd? | OK |

## C. Random check
| id | Sentence | Gold correction | Your verdict |
|---|---|---|---|
| gec_003 | I live in this flat since two thousand nineteen. | I **have lived** in this flat since … | OK |
| gec_015 | My friend and me was late for the grammar class. | My friend and **I were** late … | OK |
| gec_023 | I bought new phone because my old one broke. | I bought **a** new phone … | OK |
| gec_047 | I need an uniform for the new job starting Monday. | **a** uniform | OK |
| gec_053 | He is good in maths but weak in speaking English. | good **at** maths | OK |
| gec_065 | I graduated university last year and found work quickly. | graduated **from** university | WRONG: no error; "graduated university" acceptable in American English (no-edit) |
| gec_073 | The teacher gave us many homework for the long weekend. | **a lot of** homework | OK |
| gec_088 | Can you borrow me ten pounds until my salary arrives tomorrow? | Can you **lend** me … | OK |
| gec_096 | I am agree with you about the new office location proposal. | I **agree** with you … | OK |
| gec_c13 | The shop closes at eight on weekdays and at six on Sundays. | No error | OK |
| gec_a03 | I prefer colour over gray when I paint the bedroom walls. | No error (British/American spelling mix) | OK |
| gec_a19 | I already ate so I'm not hungry right now, thanks. | No error (American informal) | OK |

**Applied 2026-11-11:** agent updated `evals/gold_gec.jsonl` (4 row label fixes: gec_032/033/064/065; 054/063/075 unchanged from prior pass), offline S3 recompute, 30-row `source: owner_reviewed_v1`.
**Owner recheck 2026-11-11:** gec_064 restored to the correction ("They entered the room…"). S3 numbers in the P0 report were computed with the no-edit label and are not re-run.
