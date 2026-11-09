# 02 — Market & Competitor Research

> **Status:** Draft v0.1 · **Researched:** 2026-11-08 (web; sources below) · **Evidence labels:** `[S]` = source-backed this session, `[V]` = vendor marketing claim, `[A]` = my assessment.
> **Summary:** Many AI speaking apps exist; several already offer "memory" and post-chat feedback, so *memory alone is not a differentiator*. None combine fully-local operation, a transparent evidence-based learner model, and mastery verified through spontaneous transfer. Pronunciation scoring in market leaders is segmental and recognition-confidence-based, with documented limits.

## 1. Landscape

| Product | Core idea | Strengths | Weaknesses / gaps | Price (US, Oct–Nov 2026) |
|---|---|---|---|---|
| **Speak** | Structured speaking course + AI tutor/roleplay | Speaking-first, guided lessons `[S]` | Content thins at advanced levels; uneven speech recognition `[V]`; mobile only | $17.99/mo, $83.99/yr; trial needs card `[S]` |
| **ELSA Speak** | Pronunciation scoring per phoneme + AI conversation | Sound-by-sound feedback; exam tools `[S]` | Scores = recognition confidence; misses stress/vowel reduction; can feel lenient; "native model" framing critiqued as native-speakerism `[S]` | $19.99/mo; $71–$100/yr `[S]` |
| **Praktika** | AI avatar tutors with personality & memory | Real conversation from day one; native-language explanations `[V]` | Mobile only; avatar-centric; subscription | from $49.99/yr `[S]` |
| **Loora** | Work-English voice coach | Natural flow; grammar/pronunciation/fluency feedback `[V]` | Short trial; some lessons basic `[V]` | $59.99–$119.99/yr `[S]` |
| **TalkPal** | GPT chat/voice in 130+ languages | Many modes, 10 min/day free `[S]` | Uneven quality; not for beginners `[V]` | $19.99/mo `[S]` |
| **Langua** | Natural-voice calls, chat reviews | Realistic voices, detailed reviews `[V]` | Speech-capture bugs; ~3 min/day free `[V]` | $150–$200/yr `[S]` |
| **Duolingo Max** | Gamified course + AI roleplay/video call | Habit loop; huge content `[V]` | AI features limited; recognition-heavy `[V]` | Max price shown in-app only `[S]` |
| **Gliglish** | Browser voice roleplay | No signup; 10 min/day `[S]` | Peak-hour limits `[S]` | $8–29/mo `[S]` |
| **ChatGPT / Gemini voice** | General voice assistants | Best raw conversation & explanations | No structured error tracking, curriculum or mastery `[A]`; cloud; daily caps | Free tiers w/ limits `[S]` |
| **Fluvia, Stimuler, YoFluent** | Correction-while-speaking / IELTS / scored calls | Repeated mistakes resurface (Fluvia) `[V]` | Cloud, subscription | ~$5/mo+ `[S]` |
| **Open-source hobby projects** | Local voice agents (Pipecat, voiceloop…), OpenPronounce (wav2vec2 phoneme scoring), BKT+FSRS text learner (`english-learn`) | Prove each component works locally `[S]` | Fragments; no integrated learner model + voice + curriculum | Free |

Sources: fluvia.chat price guide; learnenglish.life comparison; yofluent.com 13-app comparison; praktika.ai blog (vendor); witspeak.ai (vendor); GitHub repos above.

## 2. How the market works (patterns worth copying or avoiding)

| Pattern | Used by | Verdict |
|---|---|---|
| Role-play scenarios with a persona | Speak, Praktika, TalkPal | **Copy** (Conversation scenarios, P4). |
| Phoneme-level scoring from ASR/phone-recognition confidence | ELSA, Loora | **Copy with honesty**: show uncertainty; research shows segmental-only, tolerant/lenient variance `[S]`. |
| Inline correction during talk | Fluvia, TalkPal, many | **Avoid in Conversation Mode** (owner requirement; also breaks fluency). Offer opt-in implicit recast only. |
| Gamification/streak leagues | Duolingo | **Mostly skip**; keep a light streak + weekly summary. |
| Avatars / video | Praktika, Duolingo | **Skip** (cost, no learning evidence). |
| Fixed linear course | Speak, Duolingo | **Replace** with planner over a concept graph driven by the Learner Model. |
| "Native speaker" accuracy target | ELSA | **Reject**; intelligibility target (see doc 05 §8). |

## 3. Research evidence relevant to design `[S]`
- **ELSA vs human raters**: moderate correlation; AI tracks progress on segmentals consistently but misses suprasegmentals (stress, vowel reduction); human raters themselves inconsistent (IGI Global longitudinal study; Zenodo CAPT 2022 review). → *Pronunciation = practice signal, never a verdict.*
- **Oral corrective feedback** (Lyster & Saito 2010 meta-analysis; Brown 2016): recasts, prompts, explicit correction all work; **prompts (elicitation, metalinguistic clues) outperform recasts**; grammar errors receive most feedback; effects strongest on free constructed responses. → *Feedback ladder: prompt first, explicit if needed.*
- **Spaced practice** (Kim 2022 meta-analysis, 48 experiments): medium–large effect; longer gaps better for delayed retention; expanding ≈ equal spacing. → *Delayed mastery checks; FSRS-style scheduling for vocabulary.*
- **Whisper-class ASR normalises learner errors**: Whisper modified 98.9% of erroneous noun forms and 86.2% of verb forms in L2 spontaneous speech; CTC-based/fine-tuned models preserve errors better. → *Biggest technical risk; dual-pass transcript design (doc 08).*
- **Grammar error correction (GEC)**: GECToR-class edit taggers (~120 MB int8 ONNX, ~6 ms/sentence) beat LanguageTool by ~3× F0.5 on CoNLL-2014 (0.52 vs 0.17); zero-shot LLMs over-correct (precision problem); small decoder-only LMs lag and hallucinate. → *GEC model as detector; LLM only to classify/explain.*
- **Learner modelling**: Elo, BKT, FSRS combos exist (`english-learn`), but all need data; a single-user app has sparse data. → *Transparent rule + Beta-posterior mastery first; fancier models only when data justify.*

## 4. Opportunity statement
1. **Zero-cost, private, offline** speaking coach with real learner memory — absent from the market `[A]`.
2. **Closed-loop mastery** (conversation → targeted practice → covert transfer probe → mastery) — competitors give feedback; none, to our knowledge, certify mastery by *unprompted later use* `[A]`.
3. **Transparency**: every recommendation and mastery state cites the owner's own sentences and counts — apps rarely expose this.
4. **User-owned data** enabling long-term analytics (time-capsule, error curves) impossible on rental platforms.

## 5. Where we will be worse (be honest)
Response latency (seconds vs sub-second), conversational brilliance of 4B-class local models vs frontier cloud models, voice naturalness, content breadth, polish, mobile availability. Mitigations in doc 03/08; owner should expect "thoughtful partner", not "phone call".

## 6. Not verified / open
Exact current features of each app change monthly; vendor claims `[V]` unverified. Re-research before any public positioning. Evidence for own-voice (cloned) playback improving learning is thin `[A]` — see doc 03 §5.
