"""One-off generator for evals/s2_read_aloud.jsonl and evals/s5_minimal_pairs.jsonl."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRACKET = re.compile(r"\[([^\]]+)\]")

S2_PLANTED: list[tuple[str, str, str, str]] = [
    ("s2_01", "Yesterday I [present] my project to the whole team.", "presented", "R:VERB:TENSE"),
    ("s2_02", "She [go] to the office by bus every morning.", "goes", "R:VERB:SVA"),
    ("s2_03", "He [don't] like long meetings on Monday.", "doesn't", "R:VERB:SVA"),
    ("s2_04", "I [have seen] him at the conference last week.", "saw", "R:VERB:TENSE"),
    ("s2_05", "I [am living] in this city since my childhood.", "have lived", "R:VERB:TENSE"),
    ("s2_06", "We discussed [about] the budget in the meeting.", "", "U:PREP"),
    ("s2_07", "Please [explain me] the main idea again.", "explain to me", "M:PREP"),
    ("s2_08", "I [am knowing] the answer to this question.", "know", "R:VERB:FORM"),
    ("s2_09", "Can you tell me where [is the meeting room]?", "the meeting room is", "R:WO"),
    ("s2_10", "Why [you are] late for the presentation today?", "are you", "R:WO"),
    ("s2_11", "She gave me some useful [advices] about public speaking.", "advice", "R:NOUN:NUM"),
    ("s2_12", "I need to buy [new laptop] for my work.", "a new laptop", "M:DET"),
    ("s2_13", "He is [best speaker] in our company.", "the best speaker", "M:DET"),
    ("s2_14", "My manager and I [was] very happy with the results.", "were", "R:VERB:SVA"),
    ("s2_15", "If I [will get] the job, I will move to a new city.", "get", "R:VERB:TENSE"),
    ("s2_16", "I need more [informations] about the project.", "information", "R:NOUN:NUM"),
    ("s2_17", "She is married [with] a software engineer.", "to", "R:PREP"),
    ("s2_18", "We reached [to] the hotel late at night.", "", "U:PREP"),
    ("s2_19", "He has [went] to the bank to deposit the money.", "gone", "R:VERB:FORM"),
    ("s2_20", "They [was] waiting for us outside the hall.", "were", "R:VERB:SVA"),
    ("s2_21", "I didn't [went] to the office yesterday.", "go", "R:VERB:FORM"),
    ("s2_22", "There [is] many people in the audience today.", "are", "R:VERB:SVA"),
    ("s2_23", "She [speak] English very fluently at work.", "speaks", "R:VERB:SVA"),
    ("s2_24", "I [am agree] with your point about the deadline.", "agree", "R:VERB:FORM"),
    ("s2_25", "Every member of the team [have] a laptop.", "has", "R:VERB:SVA"),
    ("s2_26", "I look forward to [meet] you next week.", "meeting", "R:VERB:FORM"),
    ("s2_27", "Let's discuss [on] this topic after lunch.", "", "U:PREP"),
    ("s2_28", "The meeting will start [after] ten minutes.", "in", "R:PREP"),
    ("s2_29", "I have two [years experience] in sales.", "years of experience", "M:PREP"),
    ("s2_30", "She [did] a mistake on the first slide.", "made", "R:OTHER"),
    ("s2_31", "He [works] here since last year.", "has worked", "R:VERB:TENSE"),
    ("s2_32", "I went to [the] Karachi last summer with my family.", "", "U:DET"),
]

S2_CONTROLS: list[tuple[str, str]] = [
    ("s2_c1", "I presented the results to the whole team yesterday."),
    ("s2_c2", "She has been working on this project for two years."),
    ("s2_c3", "Could you tell me where the meeting room is?"),
    ("s2_c4", "We arrived at the hotel late at night."),
    ("s2_c5", "He doesn't usually speak during long meetings."),
    ("s2_c6", "I'm looking forward to meeting you next week."),
    ("s2_c7", "There are many people in the audience today."),
    ("s2_c8", "If I get the job, I will move to a new city."),
]

S5_ITEMS: list[dict[str, str]] = [
    {
        "id": "s5_01",
        "word": "vest",
        "contrast": "v/w",
        "expected_phone": "v",
        "substitute": "w",
        "planted_reading": "west",
        "word_ipa": "vɛst",
    },
    {
        "id": "s5_02",
        "word": "vine",
        "contrast": "v/w",
        "expected_phone": "v",
        "substitute": "w",
        "planted_reading": "wine",
        "word_ipa": "vaɪn",
    },
    {
        "id": "s5_03",
        "word": "wine",
        "contrast": "v/w",
        "expected_phone": "w",
        "substitute": "v",
        "planted_reading": "vine",
        "word_ipa": "waɪn",
    },
    {
        "id": "s5_04",
        "word": "thin",
        "contrast": "θ/t",
        "expected_phone": "θ",
        "substitute": "t",
        "planted_reading": "tin",
        "word_ipa": "θɪn",
    },
    {
        "id": "s5_05",
        "word": "three",
        "contrast": "θ/t",
        "expected_phone": "θ",
        "substitute": "t",
        "planted_reading": "tree",
        "word_ipa": "θɹiː",
    },
    {
        "id": "s5_06",
        "word": "thank",
        "contrast": "θ/t",
        "expected_phone": "θ",
        "substitute": "t",
        "planted_reading": "tank",
        "word_ipa": "θæŋk",
    },
    {
        "id": "s5_07",
        "word": "then",
        "contrast": "ð/d",
        "expected_phone": "ð",
        "substitute": "d",
        "planted_reading": "den",
        "word_ipa": "ðɛn",
    },
    {
        "id": "s5_08",
        "word": "they",
        "contrast": "ð/d",
        "expected_phone": "ð",
        "substitute": "d",
        "planted_reading": "day",
        "word_ipa": "ðeɪ",
    },
    {
        "id": "s5_09",
        "word": "those",
        "contrast": "ð/d",
        "expected_phone": "ð",
        "substitute": "d",
        "planted_reading": "doze",
        "word_ipa": "ðoʊz",
    },
    {
        "id": "s5_10",
        "word": "zoo",
        "contrast": "z/dʒ",
        "expected_phone": "z",
        "substitute": "dʒ",
        "planted_reading": "joo",
        "word_ipa": "zuː",
    },
    {
        "id": "s5_11",
        "word": "zero",
        "contrast": "z/dʒ",
        "expected_phone": "z",
        "substitute": "dʒ",
        "planted_reading": "jero",
        "word_ipa": "zɪɹoʊ",
    },
    {
        "id": "s5_12",
        "word": "zest",
        "contrast": "z/dʒ",
        "expected_phone": "z",
        "substitute": "dʒ",
        "planted_reading": "jest",
        "word_ipa": "zɛst",
    },
    {
        "id": "s5_13",
        "word": "school",
        "contrast": "s-cluster epenthesis",
        "expected_phone": "s",
        "substitute": "insert:ɪ",
        "planted_reading": "iskool",
        "word_ipa": "skuːl",
    },
    {
        "id": "s5_14",
        "word": "speak",
        "contrast": "s-cluster epenthesis",
        "expected_phone": "s",
        "substitute": "insert:ɪ",
        "planted_reading": "ispeak",
        "word_ipa": "spiːk",
    },
    {
        "id": "s5_15",
        "word": "street",
        "contrast": "s-cluster epenthesis",
        "expected_phone": "s",
        "substitute": "insert:ɪ",
        "planted_reading": "istreet",
        "word_ipa": "stɹiːt",
    },
    {
        "id": "s5_16",
        "word": "ship",
        "contrast": "ɪ/iː",
        "expected_phone": "ɪ",
        "substitute": "iː",
        "planted_reading": "sheep",
        "word_ipa": "ʃɪp",
    },
    {
        "id": "s5_17",
        "word": "live",
        "contrast": "ɪ/iː",
        "expected_phone": "ɪ",
        "substitute": "iː",
        "planted_reading": "leave",
        "word_ipa": "lɪv",
    },
    {
        "id": "s5_18",
        "word": "sheep",
        "contrast": "ɪ/iː",
        "expected_phone": "iː",
        "substitute": "ɪ",
        "planted_reading": "ship",
        "word_ipa": "ʃiːp",
    },
    {
        "id": "s5_19",
        "word": "bad",
        "contrast": "æ/ɛ",
        "expected_phone": "æ",
        "substitute": "ɛ",
        "planted_reading": "bed",
        "word_ipa": "bæd",
    },
    {
        "id": "s5_20",
        "word": "man",
        "contrast": "æ/ɛ",
        "expected_phone": "æ",
        "substitute": "ɛ",
        "planted_reading": "men",
        "word_ipa": "mæn",
    },
    {
        "id": "s5_21",
        "word": "sat",
        "contrast": "æ/ɛ",
        "expected_phone": "æ",
        "substitute": "ɛ",
        "planted_reading": "set",
        "word_ipa": "sæt",
    },
    {
        "id": "s5_22",
        "word": "measure",
        "contrast": "ʒ/dʒ",
        "expected_phone": "ʒ",
        "substitute": "dʒ",
        "planted_reading": "mejer",
        "word_ipa": "mɛʒɚ",
    },
    {
        "id": "s5_23",
        "word": "vision",
        "contrast": "ʒ/dʒ",
        "expected_phone": "ʒ",
        "substitute": "dʒ",
        "planted_reading": "vijon",
        "word_ipa": "vɪʒən",
    },
    {
        "id": "s5_24",
        "word": "usual",
        "contrast": "ʒ/dʒ",
        "expected_phone": "ʒ",
        "substitute": "dʒ",
        "planted_reading": "yoojual",
        "word_ipa": "juːʒuəl",
    },
    {
        "id": "s5_25",
        "word": "asked",
        "contrast": "final cluster",
        "expected_phone": "t",
        "substitute": "delete:t",
        "planted_reading": "ask",
        "word_ipa": "æskt",
    },
    {
        "id": "s5_26",
        "word": "world",
        "contrast": "final cluster",
        "expected_phone": "d",
        "substitute": "delete:d",
        "planted_reading": "worl",
        "word_ipa": "wɝld",
    },
    {
        "id": "s5_27",
        "word": "texts",
        "contrast": "final cluster",
        "expected_phone": "s",
        "substitute": "delete:s",
        "planted_reading": "text",
        "word_ipa": "tɛksts",
    },
    {
        "id": "s5_28",
        "word": "singer",
        "contrast": "ŋ/ŋg",
        "expected_phone": "ŋ",
        "substitute": "insert:ɡ",
        "planted_reading": "sing-ger",
        "word_ipa": "sɪŋɚ",
    },
    {
        "id": "s5_29",
        "word": "ringing",
        "contrast": "ŋ/ŋg",
        "expected_phone": "ŋ",
        "substitute": "insert:ɡ",
        "planted_reading": "ring-ging",
        "word_ipa": "ɹɪŋɪŋ",
    },
    {
        "id": "s5_30",
        "word": "hanger",
        "contrast": "ŋ/ŋg",
        "expected_phone": "ŋ",
        "substitute": "insert:ɡ",
        "planted_reading": "hang-ger",
        "word_ipa": "hæŋɚ",
    },
]


def _parse_bracketed(template: str) -> tuple[str, str, int, int]:
    match = BRACKET.search(template)
    if not match:
        msg = f"expected one [bracketed] span in {template!r}"
        raise ValueError(msg)
    original = match.group(1)
    start = match.start()
    text = template[: start] + original + template[match.end() :]
    end = start + len(original)
    if text[start:end] != original:
        msg = f"offset mismatch for {template!r}"
        raise ValueError(msg)
    return text, original, start, end


def main() -> None:
    s2_rows: list[dict[str, object]] = []
    for item_id, template, replacement, category in S2_PLANTED:
        text, original, start, end = _parse_bracketed(template)
        s2_rows.append(
            {
                "id": item_id,
                "text": text,
                "label": "planted",
                "error": {
                    "original": original,
                    "replacement": replacement,
                    "category": category,
                    "start": start,
                    "end": end,
                },
            }
        )
    for item_id, text in S2_CONTROLS:
        s2_rows.append({"id": item_id, "text": text, "label": "control", "error": None})

    s5_rows: list[dict[str, object]] = []
    for raw in S5_ITEMS:
        word = raw["word"]
        s5_rows.append(
            {
                **raw,
                "carrier": f"I say {word} again.",
            }
        )

    s2_path = ROOT / "evals" / "s2_read_aloud.jsonl"
    s5_path = ROOT / "evals" / "s5_minimal_pairs.jsonl"
    s2_path.parent.mkdir(parents=True, exist_ok=True)
    with s2_path.open("w", encoding="utf-8") as f:
        for row in s2_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with s5_path.open("w", encoding="utf-8") as f:
        for row in s5_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(s2_rows)} s2 rows -> {s2_path}")
    print(f"wrote {len(s5_rows)} s5 rows -> {s5_path}")


if __name__ == "__main__":
    main()
