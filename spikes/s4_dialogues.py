"""Scripted learner dialogues for S4 conversation blind test."""

# ruff: noqa: E501

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

MIN_TURN_WORDS = 6
MAX_TURN_WORDS = 35
DIALOGUE_COUNT = 10
TURNS_PER_DIALOGUE = 4


class S4Dialogue(BaseModel):
    id: str
    topic: str
    turns: list[str] = Field(min_length=TURNS_PER_DIALOGUE, max_length=TURNS_PER_DIALOGUE)

    @field_validator("turns")
    @classmethod
    def validate_turn_lengths(cls, turns: list[str]) -> list[str]:
        for i, text in enumerate(turns):
            n = word_count(text)
            if not MIN_TURN_WORDS <= n <= MAX_TURN_WORDS:
                msg = f"turn {i}: {n} words (need {MIN_TURN_WORDS}-{MAX_TURN_WORDS})"
                raise ValueError(msg)
        return turns


def word_count(text: str) -> int:
    return len(text.split())


DIALOGUES: list[S4Dialogue] = [
    S4Dialogue(
        id="d01_work_intro",
        topic="Introducing yourself at a work event",
        turns=[
            "Hi, I am Ahmed and I work in the software team. This is my first time at this kind of event.",
            "Mostly I do backend work and sometimes I help with testing also. I am still learning to speak in meetings.",
            "In Pakistan I was working from home already so it feels pretty normal. Here I want to meet people face to face more.",
            "Sorry if my English is not perfect today. I hope I can practise small talk with you here.",
        ],
    ),
    S4Dialogue(
        id="d02_presentation_nerves",
        topic="Nervous about a presentation tomorrow",
        turns=[
            "Tomorrow I have to give a presentation and honestly I feel very nervous about it.",
            "My manager asked me explain our project timeline to the whole department. I did not sleep well last night.",
            "I wrote slides but I am afraid I will forget words when people look at me.",
            "Do you have any simple trick to sound more confident even when you are shaky inside?",
        ],
    ),
    S4Dialogue(
        id="d03_weekend",
        topic="Your weekend",
        turns=[
            "This weekend was quiet because I stayed home and did laundry and some cooking.",
            "On Saturday evening my friend called and we walked in the park near my flat for one hour.",
            "I tried make biryani but I put too much salt so we ordered pizza at the end.",
            "Still it was nice break from work emails. What do you usually do on a lazy Sunday?",
        ],
    ),
    S4Dialogue(
        id="d04_interview_strengths",
        topic="Job interview: your strengths",
        turns=[
            "Next week I have job interview for a senior developer role and I need prepare better answers.",
            "They will ask about my strengths. I am good at solving bugs but I am bad at talking about myself.",
            "I work hard and I learn fast, but sometimes I say too much detail and people look confused.",
            "How can I describe my skills in short clear sentences without sounding like I am bragging?",
        ],
    ),
    S4Dialogue(
        id="d05_wfh_opinion",
        topic="Opinion on working from home",
        turns=[
            "In my opinion working from home is comfortable but sometimes I miss the office energy.",
            "At home I save travel time and I can focus, but my kids noise makes meetings difficult.",
            "I think hybrid is best if the company trust people to finish work on time.",
            "What is your view—should teams meet in person every week or only when needed?",
        ],
    ),
    S4Dialogue(
        id="d06_recent_trip",
        topic="A recent trip",
        turns=[
            "Last month I took short trip to northern areas with my cousins. The mountains were amazing.",
            "We drove many hours and the road was scary in some places but the views were worth it.",
            "I took lot of photos but my phone battery died on the second day which was annoying.",
            "I want travel more and practise English with tourists there. Have you been to the hills recently?",
        ],
    ),
    S4Dialogue(
        id="d07_colleague_problem",
        topic="Explaining a problem to a colleague",
        turns=[
            "I need explain to my colleague that our API is slow but I do not want sound blaming.",
            "The database query takes thirty seconds and users are complaining on the support channel since Monday.",
            "I already tried simple fix but it did not help much. Maybe we need review the indexes together.",
            "How would you start that conversation politely so they do not get defensive?",
        ],
    ),
    S4Dialogue(
        id="d08_small_talk",
        topic="Small talk about food or cricket",
        turns=[
            "I do not know much about cricket but everyone in office talks about the match yesterday.",
            "They asked who I support and I just smiled because I did not understand the joke.",
            "I am more comfortable talking about food—like which biryani place is best in this city.",
            "Do you follow cricket seriously or is football easier small talk for you at work events?",
        ],
    ),
    S4Dialogue(
        id="d09_mistake_story",
        topic="A story about a mistake you made",
        turns=[
            "Let me tell you about big mistake I made last year on a client demo day.",
            "I deployed wrong branch to staging and the login page showed test data to everyone watching.",
            "My team fixed it in ten minutes but my face was red and I could not speak properly after.",
            "Since then I double check the branch name aloud. Did you ever embarrass yourself in a meeting?",
        ],
    ),
    S4Dialogue(
        id="d10_team_dinner",
        topic="Persuading the team to plan a team dinner",
        turns=[
            "Our team finished a hard release and I want convince everyone to go for dinner together Friday.",
            "Some people say they are tired and want go home, but I think one meal helps bonding.",
            "I can suggest a place that is not too expensive and has vegetarian options for two colleagues.",
            "How can I phrase the invite so it sounds fun and not like extra work for them?",
        ],
    ),
]


def load_dialogues() -> list[S4Dialogue]:
    if len(DIALOGUES) != DIALOGUE_COUNT:
        msg = f"expected {DIALOGUE_COUNT} dialogues, got {len(DIALOGUES)}"
        raise ValueError(msg)
    return list(DIALOGUES)


def validate_dialogues(dialogues: list[S4Dialogue] | None = None) -> list[str]:
    items = dialogues if dialogues is not None else DIALOGUES
    errors: list[str] = []
    if len(items) != DIALOGUE_COUNT:
        errors.append(f"dialogue count {len(items)} != {DIALOGUE_COUNT}")
    for d in items:
        if len(d.turns) != TURNS_PER_DIALOGUE:
            errors.append(f"{d.id}: turn count {len(d.turns)}")
            continue
        for i, text in enumerate(d.turns):
            n = word_count(text)
            if not MIN_TURN_WORDS <= n <= MAX_TURN_WORDS:
                errors.append(f"{d.id} turn {i}: {n} words")
    return errors
