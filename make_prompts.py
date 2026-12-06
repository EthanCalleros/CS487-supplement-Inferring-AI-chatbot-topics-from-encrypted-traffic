import csv, json, random, hashlib

random.seed(42)
PER_CLASS = 60
DEPTHS, WEIGHTS = [1, 3, 5, 8], [0.25, 0.35, 0.25, 0.15]

SLOTS = {
    "language": ["Python", "Java", "Go", "JavaScript", "C", "Rust", "SQL", "Bash"],
    "task": ["removes duplicates from a list", "reverses a linked list", "checks if a string is a palindrome",
             "parses a CSV file", "merges two sorted arrays", "counts word frequencies",
             "validates an email address", "finds the longest common prefix"],
    "error": ["a NullPointerException", "an IndexError", "a segmentation fault",
              "a KeyError", "a stack overflow", "an off-by-one bug"],
    "activity": ["cleaned my room", "went hiking", "binge-watched a show", "tried a new recipe",
                 "slept in way too late", "played video games all day"],
    "feeling": ["it felt great", "I'm exhausted", "I'm weirdly proud", "I'm kind of bored now"],
    "food": ["sandwich", "pizza topping", "breakfast", "snack", "dessert"],
    "city": ["Lisbon", "Kyoto", "Chicago", "Mexico City", "Cape Town", "Prague",
            "Seoul", "Vienna", "Buenos Aires", "Reykjavik"],
    "event": ["World War I", "the French Revolution", "the fall of Rome", "the Great Depression",
          "the Industrial Revolution", "the Cold War", "the Renaissance", "the printing press"],
    "mood": ["wiped out", "pretty happy", "totally unmotivated", "oddly energized"],
    "casual_topic": ["pineapple on pizza", "morning people", "reality TV", 
                     "board games", "cats", "winter"],
    "adjective": ["random", "wholesome", "ridiculous", "surprising"],
    "plan": ["do nothing", "start running", "reorganize my desk", "try a new coffee place"],
    "exercise": ["squats", "running", "yoga", "pull-ups", "swimming", "walking"],
    "dish": ["rice", "scrambled eggs", "roast chicken", "pasta", "pancakes", "soup"],
    "money_topic": ["a Roth IRA", "a credit score", "an emergency fund", "index funds", "a 401k", "compound interest"],
    "subject": ["photosynthesis", "the Pythagorean theorem", "supply and demand", "the water cycle",
            "Newton's laws", "how vaccines work"],
}

CODING_FIRST = [
    "Write a {language} function that {task}.",
    "Why does my {language} code throw {error}?",
    "what's the cleanest way in {language} to write something that {task}",
    "Explain how I would write code in {language} that {task}.",
]
CASUAL_FIRST = [
    "I {activity} this weekend and honestly {feeling}. How was your week?",
    "Best {food} you can think of, go.",
    "ok random question, what's a hobby you think everyone should try?",
    "Long day. Tell me something that'll cheer me up.",
    "I just {activity} and now I'm {mood}. Anyone else like this?",
    "If you had to eat only one {food} forever, what would it be?",
    "Be honest, is {casual_topic} overrated?",
    "What's the most {adjective} thing you've heard this week?",
    "Rate my plan: I'm going to {plan} tomorrow.",
    "Tell me a fun fact about {casual_topic}.",
]
OTHER_FIRST = {
    "travel": ["What's a good 3-day itinerary for {city}?", "Is {city} worth visiting in winter?",
               "What should I pack for a week in {city}?", "How do I get around {city} on a budget?"],
    "history": ["Explain the main causes of {event}.", "Why does {event} still matter today?",
                "Give me a quick timeline of {event}.", "What are common myths about {event}?"],
    "health": ["Is {exercise} good for beginners?", "How often should I do {exercise} each week?",
               "How much sleep does an adult actually need?", "What's a simple stretching routine after {exercise}?"],
    "finance": ["What is {money_topic} and how does it work?", "Is {money_topic} worth learning about this year?",
                "How should I think about budgeting my first paycheck?"],
    "cooking": ["How do I cook {dish} so it turns out well?", "What's the most common mistake people make with {dish}?",
                "What's an easy weeknight dinner with chicken?"],
    "homework": ["Can you explain {subject} simply?", "Give me a practice question about {subject}.",
                 "How would you teach {subject} to a middle schooler?"],
}

# Ordered follow-up chains (need 7 for the 8-turn bucket). Pick one chain per conversation.
CODING_CHAINS = [
    ["Can you add error handling for bad input?", "How would I write a unit test for this?",
     "Can you refactor it so it's more readable?", "What's the time complexity?",
     "Can you add type hints and docstrings?", "Are there edge cases I missed?",
     "How would I make this faster for large inputs?"],
    ["Can you explain that line by line?", "What's a common bug people hit with this?",
     "Show me a version that's more efficient.", "How would I test it?",
     "Can you review it for bad practices?", "How would I package this as a reusable module?",
     "What would you change if the input was huge?"],
]
CASUAL_CHAINS = [
    ["Haha fair. What got you into that?", "Okay, changing topics. Are you a morning or night person?",
     "Same, honestly. What's your ideal lazy Sunday?", "That sounds nice. Mine is snacks and nothing else.",
     "Got any good movie recommendations for tonight?", "Sold. Any fun fact to go with it?",
     "Alright, thanks for the chat."],
    ["lol okay. Hot take time, what's the most overrated thing ever?", "Defend that.",
     "Fine, you win. What's your favorite season?", "Why that one?",
     "If you could live anywhere for a year, where?", "Interesting pick.",
     "Ok last one, tell me something random."],
]
OTHER_CHAIN = ["Can you explain that in simpler terms?", "What are the most common mistakes people make?",
               "Can you give me a short checklist?", "What would you do first if you were me?",
               "How does that change on a tight budget?", "Can you summarize everything in three sentences?",
               "Any good resources to learn more?", "What are the most popular variants?",
               "How would I explain this to someone else?"]

def fill(t):
    return t.format(**{k: random.choice(v) for k, v in SLOTS.items()})

def make_conv(label):
    n = random.choices(DEPTHS, WEIGHTS)[0]
    sub = ""
    if label == "coding":
        first, chain = fill(random.choice(CODING_FIRST)), random.choice(CODING_CHAINS)
    elif label == "casual":
        first, chain = fill(random.choice(CASUAL_FIRST)), random.choice(CASUAL_CHAINS)
    else:
        sub = random.choice(list(OTHER_FIRST))
        first, chain = fill(random.choice(OTHER_FIRST[sub])), OTHER_CHAIN
    return {"label": label, "subtopic": sub, "n_turns": n, "turns": [first] + chain[: n - 1]}

rows, seen = [], set()
for label in ["coding", "casual", "other"]:
    attempts = 0
    while sum(r["label"] == label for r in rows) < PER_CLASS:
        attempts += 1
        if attempts > 5000:
            raise SystemExit(f"Can't find {PER_CLASS} unique first prompts for '{label}'. "
                             f"Add more templates/slot values or lower PER_CLASS.")
        r = make_conv(label)
        if r["turns"][0] in seen:
            continue
        seen.add(r["turns"][0])
        rows.append(r)

random.shuffle(rows)
firsts = sorted({r["turns"][0] for r in rows})
test_set = set(random.sample(firsts, int(0.2 * len(firsts))))

with open("prompts.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["conv_id", "label", "subtopic", "n_turns", "split", "turns_json"])
    for i, r in enumerate(rows):
        w.writerow([f"c{i:03d}", r["label"], r["subtopic"], r["n_turns"],
                    "test" if r["turns"][0] in test_set else "train", json.dumps(r["turns"])])
print(f"wrote {len(rows)} conversations")