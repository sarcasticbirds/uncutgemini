import datetime, fnmatch, hashlib, json, os, random, re, socket, subprocess, sys, time, urllib.request, urllib.error

SEVERITY_RANK = {"HIGH": 0, "MEDIUM": 1, "NIT": 2}
SEVERITY_ICON = {"HIGH": "🔴", "MEDIUM": "🟡", "NIT": "🔵"}

DEFAULT_MODEL = "gemini-4-neon"

DEFAULT_EXCLUDE_PATHS = [
    "docs/*",
    "*.md",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "go.sum",
    "Cargo.lock",
    "poetry.lock",
    "Pipfile.lock",
    "uv.lock",
    "Gemfile.lock",
    "flake.lock",
    "manifest.lock",
    "*.min.js",
    "*.min.css",
    "*.snap",
]

# Above this many diff lines, Gemini 3.x/4.x models escalate thinkingLevel to "high".
THINKING_HIGH_DIFF_LINES = 1500
VALID_THINKING_LEVELS = {"minimal", "low", "medium", "high", "xhigh"}

# Thinking models on large diffs routinely need several minutes.
GEMINI_TIMEOUT_SECONDS = 300
RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}
RETRY_BACKOFF_SECONDS = (15, 45)

MAX_FILE_CONTEXT_CHARS = 60000
MAX_FULL_FILE_LINES = 300
FILE_CONTEXT_WINDOW_LINES = 60
MAX_PR_BODY_CHARS = 3000
MAX_CONVENTIONS_CHARS = 20000
MAX_PLATFORM_DOCS_CHARS = 15000
MAX_PRIOR_COMMENTS_CHARS = 8000

REVIEW_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["clean", "findings"]},
        "summary": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["HIGH", "MEDIUM", "NIT"]},
                    "title": {"type": "string"},
                    "file": {"type": "string"},
                    "line": {"type": "integer"},
                    "start_line": {"type": ["integer", "null"]},
                    "description": {"type": "string"},
                    "suggested_fix": {"type": ["string", "null"]},
                },
                "required": ["severity", "title", "file", "line", "description", "suggested_fix"],
            },
        },
    },
    "required": ["verdict", "summary", "findings"],
}

CLEAN_GIFS = [
    # Uncut Gems
    "https://media1.tenor.com/m/yuaLtvK1EzkAAAAd/adam-sandler-holy-shit.gif",
    "https://media1.tenor.com/m/JLMnQlvI7IgAAAAd/uncut-gems-adam-sandler.gif",
    "https://media1.tenor.com/m/qQSj3f9yA5EAAAAd/uncut-gems-adam-sandler.gif",
    "https://media1.tenor.com/m/OujKPDpopHAAAAAd/uncut-gems-disagree.gif",
    "https://media1.tenor.com/m/mNNB_l4YZXUAAAAd/adam-sandler-uncut-gems.gif",
    "https://media1.tenor.com/m/nz3H_V9w618AAAAd/uncut-gems-sports-betting.gif",
    "https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExOHpueHdkZnU0aWQ0NnIyend6OGY1NXlrazk4NGZqNGxkNjF6dm5iNyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/MbMKD1zec72gaKHRmL/giphy.gif",
    "https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExeHMzZjZ1a2txbGsxZzBpbnJlZDljZjB5YzMzeXZ3b3RyZGNtemJkeSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/d6R2ix5rqMzPmDugAn/giphy.gif",
    "https://media2.giphy.com/media/v1.Y2lkPTc5MGI3NjExYnI3YmllYzkyZ3diZm9rNms2ODBvd2l2aGw3YzVxMjRsMm04aWh1ZyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/Xbn4I3lPUqLP5ZepV1/giphy.gif",
    "https://media2.giphy.com/media/v1.Y2lkPTc5MGI3NjExZHZoNWZpc2QxOXQ3bDZrdTVnYzl4cHM4cWpmYmtqaW14d2JqZTV1MCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/Q7XhC0fWHaoA413kHG/giphy.gif",
    "https://media2.giphy.com/media/v1.Y2lkPTc5MGI3NjExczlsNG5yczR4em9zajV5anV0aWEwbG1xOW13aWhjbHE2dWZ3cjhpcyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/QU4ewgcmdcsObx9CG7/giphy.gif",
    # Happy Gilmore
    "https://media1.tenor.com/m/Eo79iCWoTMEAAAAd/happy-gilmore-adam-sandler.gif",
    "https://media1.tenor.com/m/Yfd-zivMy14AAAAd/happy-gilmore-adam-sandler.gif",
    "https://media1.tenor.com/m/WnDaDK6CKHoAAAAd/happy-gilmore-adam.gif",
    "https://media1.tenor.com/m/ZZFz0DZ_V-kAAAAd/adam-sandler-happy-gilmore.gif",
    "https://media1.tenor.com/m/wNDfmw4_DxkAAAAd/adam-sandler.gif",
    "https://media1.tenor.com/m/XDg3Fhmc1_4AAAAd/adam-sandler-im-sorry.gif",
    "https://media1.tenor.com/m/162NshPMNkEAAAAd/embarrassing-hahaha.gif",
    "https://media1.giphy.com/media/v1.Y2lkPTc5MGI3NjExOHBnN3B0MG00N3d3M3BmNDRqaXYwN2dvbTNvYmY1aHc1bWd4dGpqcCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/j0gPbtGBftZWDW8z7p/giphy.gif",
    "https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExejVuOW9paXk4MnhucGhqbXEyMmlqeWcxOXV3OGQzMjE4aG9oY2R4cCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/2Xflxzwcpn1eYI03dXq/giphy.gif",
    # Billy Madison
    "https://media1.tenor.com/m/LTOP6Kd5bGQAAAAd/adam-sandler-billy-madison.gif",
    "https://media1.tenor.com/m/K1ftfYVWQMcAAAAd/adam-sandler-billy-madison.gif",
    "https://media1.tenor.com/m/v9az3-qUgBEAAAAd/adam-sandler-billy-madison.gif",
    "https://media1.tenor.com/m/zRlPFqDjQh4AAAAd/billy-madison-adam-sandler.gif",
    "https://media1.tenor.com/m/o_5e1G8ZYKMAAAAd/billy-madison-adam-sandler.gif",
    "https://media1.tenor.com/m/g8VAj77aYdkAAAAd/billy-madison-adam-sandler.gif",
    "https://media0.giphy.com/media/v1.Y2lkPTc5MGI3NjExdW9rcnlsNnlnYm9vN29iMWJ3dmk5MTVsOGhhZWwzcjlxdGc1ZjhqNyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/26n6ISkgbxqUCZTji/giphy.gif",
    # Big Daddy
    "https://media1.tenor.com/m/wST_RBtLd58AAAAd/adam-sandler-shouting.gif",
    "https://media1.tenor.com/m/nHcs2Lc-U2kAAAAd/adam-sandler-alright.gif",
    "https://media1.tenor.com/m/MwAsmlf4U_MAAAAd/big-daddy-adam-sandler.gif",
    "https://media1.tenor.com/m/xAAip7O8gVcAAAAd/scuba-steve-adam-sandler.gif",
    # The Waterboy
    "https://media1.tenor.com/m/vZw7xZFAQzwAAAAd/thumbs-up-the-waterboy.gif",
    "https://media1.tenor.com/m/mJ29vbyDwBwAAAAd/you-can-do-it-rob-schneider.gif",
    "https://media1.tenor.com/m/r5IeprtIP2kAAAAd/waterboy-rob-schneider.gif",
    "https://media3.giphy.com/media/v1.Y2lkPTc5MGI3NjExMnV4Ym9jcGxzc200ZWx1bzh5OHIwaWo5c2UxZndoZmJkeGhwamJoaSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/KzVuyKpu96qqZWVw70/giphy.gif",
    # The Wedding Singer
    "https://media1.tenor.com/m/NpYrEMRoN6EAAAAd/the-wedding-singer-adam-sandler.gif",
    "https://media1.tenor.com/m/8uvUg_DhEcgAAAAd/wedding-singer.gif",
    # 50 First Dates
    "https://media1.tenor.com/m/SCtsfkyLQ9kAAAAd/50-first.gif",
    "https://media1.tenor.com/m/RJcbtKiwwD0AAAAd/adam-sandler-fifty-first-dates.gif",
    "https://media1.tenor.com/m/oGDuGRzv284AAAAd/50first-dates-adam-sandler.gif",
    "https://media1.tenor.com/m/avK27MyazicAAAAd/50first-dates-adam-sandler.gif",
    # Mr. Deeds
    "https://media1.tenor.com/m/vs6G3mTOKhMAAAAd/byob-adam-sandler.gif",
    # Grown Ups
    "https://media1.tenor.com/m/wZdnFo7hrREAAAAd/adam-sandler-grown-ups.gif",
    "https://media1.tenor.com/m/1Kjs56iN_ccAAAAd/grown-ups-adam-sandler.gif",
    "https://media1.tenor.com/m/oIq7d03t2KMAAAAd/grown-ups-yes.gif",
    "https://media1.tenor.com/m/wRGAkFkUFx8AAAAd/grown-ups-dave-spade.gif",
    "https://media1.tenor.com/m/eR7eoi88uOUAAAAd/grown-ups-adam-sandler.gif",
    # The Longest Yard
    "https://media1.tenor.com/m/Vw80qaiq2y4AAAAd/the-longest.gif",
    "https://media1.tenor.com/m/pAkp-MlHWK8AAAAd/longest-yard-adam-sandler.gif",
    "https://media1.tenor.com/m/vGsBaysFAsAAAAAd/longest-yard-football.gif",
    # Click
    "https://media1.tenor.com/m/yRALapPMOwAAAAAd/click-adam-sandler.gif",
    "https://media1.tenor.com/m/64EeAnS4pUMAAAAd/adam-sandler-click.gif",
    # Murder Mystery
    "https://media1.tenor.com/m/h91sUzU6zVEAAAAd/cheese-hold-this-cheese-has-a-hold-on-me.gif",
    "https://media1.giphy.com/media/v1.Y2lkPTc5MGI3NjExNGt5OHZjMXg5eWs0a2FmMXdzNmI5cWRyNjR0MmQwY2xkbGFweWNjbSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/hSLpnunLN855ICgRf3/giphy.gif",
    "https://media2.giphy.com/media/v1.Y2lkPTc5MGI3NjExeDNyNThhMjltd2t4aXVxYWdkcTVoMjdmc2MxejU5ZnJ5ZDh6a2FscSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/UVeTwpgaUZrj958bqR/giphy.gif",
    # Hotel Transylvania
    "https://media1.tenor.com/m/yrcCnO-qLn8AAAAd/hotel-transylvania-adam-sandler.gif",
    "https://media3.giphy.com/media/v1.Y2lkPTc5MGI3NjExOTZyMGZwbWwzazdva3o1empmcTZzanE0MW56dXUwaDRlbXI4eGpmNSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/Rus46dbY3YK0U/giphy.gif",
    "https://media3.giphy.com/media/v1.Y2lkPTc5MGI3NjExNGdqbWIyNW13bDI5cm54ZjBhcDlxZDFwdXA5ZHE1bDcxMm1wNWV2NyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/ZOB4mq6qck4b477mNB/giphy.gif",
    "https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExYnhnZjh0dXBoZnlkbGk4dDRqcHkxeTFidXkwbXRyc2txaDI1eDFyciZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/CEAMckbSd9lPrI5tDy/giphy.gif",
    # Anger Management
    "https://media1.tenor.com/m/UnSywpETjTwAAAAd/adam-sandler-anger-management.gif",
    # Hubie Halloween
    "https://media1.tenor.com/m/12u7Fkpc0joAAAAd/wink-hubie-dubois.gif",
    "https://media1.tenor.com/m/UIvpnSCxpXMAAAAd/on-it-hubie-dubois.gif",
    # Little Nicky
    "https://media1.tenor.com/m/NE_iJlrEK4UAAAAd/little-nicky-adam-sandler.gif",
    # Pixels
    "https://media1.tenor.com/m/f37aW-BekM8AAAAd/adam-sandler-pixels.gif",
    # General / SNL
    "https://media1.tenor.com/m/G9Ai9Ty_vmQAAAAd/adam-sandler-laughing-hysterically.gif",
    "https://media1.tenor.com/m/ADwdegnn87cAAAAd/adam-sandler-laughing-hysterically.gif",
    "https://media1.tenor.com/m/Exi3gJ7degMAAAAd/adam-sandler-laughing.gif",
    "https://media1.tenor.com/m/LLAEosAQG14AAAAd/money-dance-happy-dance.gif",
    "https://media1.tenor.com/m/g_5VNFbAcasAAAAd/adam-sandler-happy.gif",
    "https://media1.tenor.com/m/dLgTTv8nTqMAAAAd/adam-sandler-gangnam-style.gif",
    "https://media1.tenor.com/m/daYmFXR3WucAAAAd/david-spade-adam-sandler.gif",
    "https://media1.tenor.com/m/QuftLo2Sr4oAAAAd/adam-sandler-snl.gif",
    "https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExMmphZXB4cXg3eTl3ZGF2dmxqZDluM3F6ZDF2azQ4NGNiNXhwaXBlMSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/26ueZpF95CyH5sWY0/giphy.gif",
    "https://media1.giphy.com/media/v1.Y2lkPTc5MGI3NjExbW9jZDZ0eXU1OWo5N2l3eXI3NWl1amRhY3ozNnFpc2NvdWxyanhhNSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/vILMNs7bqbylbhDbTs/giphy.gif",
    "https://media1.giphy.com/media/v1.Y2lkPTc5MGI3NjExbHh4bnRxcjN2OXljbm91NGx5and4eWV2dWVlcGNraXhmcTM0aGhjYSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/kdQkf3DRUqAms6kS3K/giphy.gif",
    "https://media4.giphy.com/media/v1.Y2lkPTc5MGI3NjExbThzbnRwMmEzb2VlcmFhMWNwcHh0ZnF3NzFpNmxiZzhpMG02NDhpdCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/3oz8xCN6oqq4CUMs1i/giphy.gif",
]

FINDINGS_QUOTES = [
    # Uncut Gems
    "This is how I win.",
    "I'm so f**kin' far from worried, you have no idea.",
    "Everything I do is not as crazy as it seems.",
    "No, this is me. This is how I win.",
    "You wanna bet? You wanna f**kin' bet?",
    "I just made a really big bet and I need you to trust me.",
    "I'm not gonna f**k this up.",
    "I got it under control.",
    "I know what I'm doing!",
    "This is the kind of s**t I do, Arno.",
    "I got a system.",
    "It's all coming together.",
    "I'm the one with the touch. I'm the one who's magic.",
    "You think I don't know what I got here?",
    "When you do it right, it's not gambling.",
    "Trust the process.",
    "Hold on, hold on, hold on — just listen to me.",
    "I'm gonna win. I always win.",
    # Happy Gilmore
    "The price is wrong, b**ch.",
    "I eat pieces of s**t like you for breakfast.",
    "Just tap it in. Just tap it in. Give it a little tappy.",
    "It's all in the hips. It's all in the hips.",
    "You're gonna die, clown!",
    "You will not make this putt, you jackass!",
    "I'm stupid. You're smart. I was wrong. You were right. You're the best. I'm the worst.",
    "Go to your home! Are you too good for your home?!",
    "During high school, I played junior hockey and still hold two league records: most time spent in the penalty box, and I was the only guy to ever take off his skate and try to stab somebody.",
    # Billy Madison
    "Back to school. Back to school, to prove to Dad that I'm not a fool.",
    "It's too damn hot for a penguin to be just walkin' around here.",
    "That Veronica Vaughn is one piece of ace.",
    "Shampoo is better. I go on first and clean the hair.",
    "If peeing your pants is cool, consider me Miles Davis.",
    "Stop looking at me, swan!",
    "I am the smartest man alive!",
    "What you just said is one of the most insanely idiotic things I have ever heard. At no point in your rambling, incoherent response were you even close to anything that could be considered a rational thought.",
    # The Waterboy
    "You can do it!",
    "My mama says that alligators are ornery because they got all them teeth and no toothbrush.",
    "Now that's what I call high-quality H2O.",
    "I invented electricity. Ben Franklin is the devil!",
    "Mama said knock you out!",
    "Captain Insano shows no mercy.",
    "That's some high-quality H2O.",
    "No Colonel Sanders, you're wrong. Mama's right.",
    # Big Daddy
    "But I wipe my own a**! I wipe my own a**!",
    "Hip? Hip-hop? Hip-hop-anonymous?",
    "I'm a big kid now.",
    "If you want him to have a healthy attitude about food, just let him pick.",
    # Anger Management
    "Temper's the one thing you can't get rid of by losing it.",
    "In a world where you can be anything, be calm.",
    "I feel pretty. Oh so pretty.",
    "Sarcasm is anger's ugly cousin.",
    # The Wedding Singer
    "I have a microphone and you don't, so you will listen to every damn word I have to say!",
    "Once again, things that could have been brought to my attention YESTERDAY!",
    "Somebody kill me, please! ...I'm kidding, I'm fine. Let's review some code.",
    "They were cones!",
    "I'm a big fan of money. I like it. I use it. I have a little. I keep it in a jar on top of my refrigerator.",
    # Click
    "Family comes first. Always has, always will.",
    "This is my remote. It controls my universe.",
    "Will I ever learn? Of course not, but that's what makes me me.",
    "Fast-forward through the bad parts? Buddy, the bad parts are what make the good parts good.",
    # Hustle
    "I don't need you to believe in me. I need you to believe in yourself.",
    "Hard work beats talent when talent doesn't work hard.",
    "You got the fire, kid. Don't let anybody put it out.",
    "Everybody has a ceiling. I'm just trying to raise mine.",
    "I'm not asking you to be perfect. I'm asking you to be relentless.",
    # The Longest Yard
    "Winners always want the ball when the game is on the line.",
    # 50 First Dates
    "The best part about finding out you love someone is doing it all over again every day.",
    # You Don't Mess with the Zohan
    "Don't mess with the Zohan.",
    "I am the Zohan! I do not lose!",
    # Mr. Deeds
    "I'm gonna keep doin' what I think is right.",
    "Sneaky, sneaky, sir.",
]

FAILED_QUOTES = [
    # Uncut Gems
    "I gotta get the stone back.",
    "This is not how this was supposed to go.",
    "I'm in a lot of trouble here.",
    "Everything is falling apart and nobody gives a s**t.",
    "I need more time. Just a little more time.",
    "It's over. It's all f**kin' over.",
    "I'm f**ked, I'm totally f**ked.",
    "You don't understand, this was a sure thing.",
    "I had it, I had the whole thing, and it just...",
    "Arno, please. Please, Arno.",
    "I can fix this. I can fix all of this.",
    "Give me another shot.",
    "Don't do this to me. Don't f**kin' do this to me.",
    "Where's my ring? Where's my f**kin' ring?",
    "How did this happen? How did we get here?",
    "This is really, really bad.",
    "I'm drowning here. I'm f**kin' drowning.",
    # Happy Gilmore
    "You're in big trouble, pal. I eat pieces of s**t like you for breakfast.",
    "I blew it. I totally blew it.",
    "The gold jacket's mine. ...Actually no, it's not.",
    "This guy's driving me crazy. And not in the fun way.",
    # Billy Madison
    "Mr. Madison, what you've just said is one of the most insanely idiotic things I have ever heard. Everyone in this room is now dumber for having listened to it.",
    "No I will not make out with you! ...I mean, I'm failing here.",
    "I don't know. I really don't know.",
    "I'm not gonna pass. I'm not gonna pass. Oh my God, I'm not gonna pass.",
    "That is correct.",
    # The Waterboy
    "Mama, somethin' bad happened today.",
    "Something is wrong with his medulla oblongata!",
    "You don't have what they call 'the social skills.'",
    "Gatorade not only quenches your thirst better, it tastes better too. ...Wait, that's not right.",
    "Everything is the devil to you, Mama!",
    # Big Daddy
    "I was not aware of that rule.",
    "I got a feeling we're not gonna be able to fix this one with a Happy Meal.",
    "I don't even know what day it is.",
    "I'm 32 years old and I have nothing to show for it.",
    # Click
    "I just wanna rewind. Can I please just rewind?",
    "I fast-forwarded through everything that mattered.",
    "You can't skip the hard parts. That's where all the good stuff is.",
    "I missed it. I missed the whole damn thing.",
    "Where did the time go?",
    # Anger Management
    "I think... I have a problem.",
    "I'm calm. I'm totally calm. DOES THIS LOOK CALM TO YOU?!",
    # The Wedding Singer
    "He's losing his mind... and I'm reaping all the benefits.",
    "Love stinks. Yeah yeah.",
    # 50 First Dates
    "I don't remember any of this.",
    # Grown Ups
    "I don't even know what I'm doing anymore.",
    "I think we all just collectively gave up.",
    # The Longest Yard
    "We're gettin' killed out there and I don't know how to stop it.",
]

FRAGMENT_FILES = [
    "/tmp/trivy-fragment.md",
    "/tmp/size-fragment.md",
    "/tmp/deps-fragment.md",
]


def get_sign_off(outcome, diff):
    seed = int.from_bytes(hashlib.md5(diff.encode()).digest(), "big")
    rng = random.Random(seed)
    if outcome == "clean":
        gif = rng.choice(CLEAN_GIFS)
        return f"\n---\n\n![Uncut Gems]({gif})"
    pool = FAILED_QUOTES if outcome == "failed" else FINDINGS_QUOTES
    quote = rng.choice(pool)
    return f'\n---\n\n> *"{quote}"* — Adam Sandler'


def read_fragments():
    sections = []
    for path in FRAGMENT_FILES:
        try:
            with open(path) as f:
                content = f.read().strip()
                if content:
                    sections.append(content)
        except FileNotFoundError:
            continue
    return sections


def read_pr_meta(path="/tmp/pr-meta.json"):
    try:
        with open(path) as f:
            meta = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return "", ""
    title = (meta.get("title") or "").strip()
    body = (meta.get("body") or "").strip()
    if len(body) > MAX_PR_BODY_CHARS:
        body = body[:MAX_PR_BODY_CHARS].rstrip() + "\n... (truncated)"
    return title, body


def read_prior_comments(path="/tmp/pr-prior-comments.json", max_chars=MAX_PRIOR_COMMENTS_CHARS):
    """Format prior Uncut Gemini inline comments and author replies for incremental reviews."""
    try:
        with open(path) as f:
            comments = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return ""
    if not isinstance(comments, list) or not comments:
        return ""

    lines = []
    used = 0
    for c in comments:
        file_path = c.get("path") or ""
        line_num = c.get("line") or c.get("original_line") or "?"
        user = (c.get("user") or {}).get("login") or "unknown"
        body = (c.get("body") or "").strip()
        if not body:
            continue
        if len(body) > 400:
            body = body[:400].rstrip() + "..."
        entry = f"- [{file_path}:{line_num}] @{user}: {body}"
        if used + len(entry) > max_chars:
            lines.append("... (remaining prior comments omitted)")
            break
        lines.append(entry)
        used += len(entry) + 1
    return "\n".join(lines)


PLATFORM_DOC_KEYWORDS = ("arch", "auth", "rbac", "security", "flag", "rollout", "permission")
PLATFORM_DOC_PRIORITY = (
    "ARCHITECTURE.md",
    "AUTH.md",
    "SECURITY.md",
    "RBAC.md",
    "FEATURE_FLAGS.md",
    "docs/ARCHITECTURE.md",
    "docs/AUTH.md",
    "docs/SECURITY.md",
    "docs/RBAC.md",
    "docs/FEATURE_FLAGS.md",
)


def _git_list_files(root_dir, base_ref):
    try:
        proc = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", base_ref],
            cwd=root_dir,
            capture_output=True,
            text=True,
            check=True,
        )
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    except (subprocess.SubprocessError, OSError):
        return None


def _git_read_file(root_dir, base_ref, rel_path):
    try:
        proc = subprocess.run(
            ["git", "show", f"{base_ref}:{rel_path}"],
            cwd=root_dir,
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout
    except (subprocess.SubprocessError, OSError, UnicodeDecodeError):
        return None


def _read_capped_files(root_dir, rel_paths, max_chars, base_ref=None):
    sections = []
    used = 0
    seen = set()
    for rel in rel_paths:
        norm = os.path.normpath(rel).replace(os.sep, "/")
        if norm in seen:
            continue
        seen.add(norm)
        if base_ref:
            raw = _git_read_file(root_dir, base_ref, norm)
            if raw is None:
                continue
            content = raw.strip()
        else:
            full = _safe_resolve_file(root_dir, rel)
            if not full:
                continue
            try:
                with open(full, encoding="utf-8") as f:
                    content = f.read().strip()
            except (OSError, UnicodeDecodeError):
                continue
        if not content:
            continue
        block = f"### {norm}\n{content}"
        if used + len(block) > max_chars:
            remaining = max_chars - used
            if remaining > 200:
                sections.append(block[:remaining].rstrip() + "\n... (truncated)")
            break
        sections.append(block)
        used += len(block) + 2
    return "\n\n".join(sections)


def load_conventions(
    root_dir=".",
    guidelines_file=".github/review-guidelines.md",
    extra_guidelines="",
    max_chars=MAX_CONVENTIONS_CHARS,
    base_ref=None,
):
    """Auto-discover repo conventions from trusted base_ref (or root_dir if unset)."""
    parts = []
    used = 0
    if extra_guidelines and extra_guidelines.strip():
        text = extra_guidelines.strip()
        parts.append(text)
        used += len(text) + 2

    candidates = []
    if guidelines_file and not (extra_guidelines and extra_guidelines.strip()):
        candidates.append(guidelines_file)
    candidates.extend(["AGENTS.md", "CLAUDE.md", "GEMINI.md"])

    if base_ref:
        repo_files = _git_list_files(root_dir, base_ref) or []
        for rel in sorted(repo_files):
            if not rel.endswith(".md"):
                continue
            if rel.startswith(".agents/rules/") and rel.count("/") == 2:
                candidates.append(rel)
            elif "conventions" in rel.split("/")[:-1]:
                candidates.append(rel)
    else:
        root_abs = os.path.abspath(root_dir)
        rules_dir = os.path.join(root_abs, ".agents", "rules")
        if os.path.isdir(rules_dir):
            for name in sorted(os.listdir(rules_dir)):
                if name.endswith(".md"):
                    candidates.append(os.path.join(".agents", "rules", name))

        for dirpath, dirnames, filenames in os.walk(root_abs):
            dirnames[:] = [
                d for d in sorted(dirnames)
                if d not in {".git", "node_modules", ".venv", "vendor", "dist", "build", "__pycache__", ".flox"}
            ]
            rel_dir = os.path.relpath(dirpath, root_abs)
            if "conventions" in rel_dir.split(os.sep):
                for name in sorted(filenames):
                    if name.endswith(".md"):
                        candidates.append(os.path.join(rel_dir, name))

    remaining = max_chars - used
    if remaining > 200:
        discovered = _read_capped_files(root_dir, candidates, remaining, base_ref=base_ref)
        if discovered:
            parts.append(discovered)
    return "\n\n".join(parts)


def _is_platform_doc_path(rel_path):
    norm = rel_path.replace(os.sep, "/")
    if not norm.lower().endswith(".md"):
        return False
    parts = norm.split("/")
    # Root-level docs or files under docs/
    if len(parts) > 1 and parts[0].lower() != "docs":
        return False
    name = parts[-1].lower()
    return any(kw in name for kw in PLATFORM_DOC_KEYWORDS)


def load_platform_primitives(root_dir=".", max_chars=MAX_PLATFORM_DOCS_CHARS, base_ref=None):
    """Discover architecture, auth, security, and rollout docs from trusted base_ref (or root_dir)."""
    discovered = []
    if base_ref:
        repo_files = _git_list_files(root_dir, base_ref) or []
        for rel in sorted(repo_files):
            if _is_platform_doc_path(rel):
                discovered.append(rel)
    else:
        root_abs = os.path.abspath(root_dir)
        try:
            for name in sorted(os.listdir(root_abs)):
                if _is_platform_doc_path(name) and os.path.isfile(os.path.join(root_abs, name)):
                    discovered.append(name)
        except OSError:
            pass
        docs_dir = os.path.join(root_abs, "docs")
        if os.path.isdir(docs_dir):
            for dirpath, dirnames, filenames in os.walk(docs_dir):
                dirnames[:] = sorted(dirnames)
                for name in sorted(filenames):
                    rel = os.path.relpath(os.path.join(dirpath, name), root_abs).replace(os.sep, "/")
                    if _is_platform_doc_path(rel):
                        discovered.append(rel)

    # Order well-known priority docs first, then remaining keyword matches
    priority_lower = {p.lower(): i for i, p in enumerate(PLATFORM_DOC_PRIORITY)}
    discovered.sort(key=lambda p: (priority_lower.get(p.lower(), len(PLATFORM_DOC_PRIORITY)), p.lower()))
    return _read_capped_files(root_dir, discovered, max_chars, base_ref=base_ref)


def _extract_b_path(header_line):
    line = header_line.rstrip("\r\n")
    # Handle quoted paths (e.g. diff --git "a/foo bar.py" "b/foo bar.py")
    quoted = re.search(r'"b/(.+)"$', line)
    if quoted:
        return quoted.group(1)
    match = re.search(r" b/(.+)$", line)
    return match.group(1) if match else ""


def filter_diff(diff_text, exclude_patterns):
    if not exclude_patterns:
        return diff_text
    kept = []
    keep = True
    for line in diff_text.splitlines(keepends=True):
        if line.startswith("diff --git"):
            path = _extract_b_path(line)
            base = path.rsplit("/", 1)[-1]
            keep = not any(
                fnmatch.fnmatch(path, pat) or fnmatch.fnmatch(base, pat)
                for pat in exclude_patterns
            )
        if keep:
            kept.append(line)
    return "".join(kept)


def parse_diff_ranges(diff_text):
    ranges = {}
    current_file = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git"):
            path = _extract_b_path(line)
            if path:
                current_file = path
                ranges.setdefault(current_file, [])
        elif line.startswith("+++ b/"):
            current_file = line[6:].strip().strip('"')
            ranges.setdefault(current_file, [])
        elif line.startswith("@@") and current_file:
            hunk = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if hunk:
                start = int(hunk.group(1))
                count = int(hunk.group(2)) if hunk.group(2) else 1
                if count > 0:
                    ranges[current_file].append((start, start + count - 1))
    return ranges


def annotate_diff(diff_text):
    """Prefix each new-file diff line with its exact 1-based line number."""
    out = []
    new_line = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git"):
            new_line = None
            out.append(line)
        elif line.startswith("@@"):
            hunk = re.search(r"\+(\d+)(?:,(\d+))?", line)
            new_line = int(hunk.group(1)) if hunk else None
            out.append(line)
        elif new_line is None:
            out.append(line)
        elif line.startswith("-"):
            out.append(f"      | {line}")
        elif line.startswith("\\"):
            out.append(line)
        else:
            out.append(f"{new_line:5d} | {line}")
            new_line += 1
    return "\n".join(out)


def _safe_resolve_file(root_dir, rel_path):
    root_real = os.path.realpath(root_dir)
    target = os.path.realpath(os.path.join(root_real, rel_path))
    if not (target == root_real or target.startswith(root_real + os.sep)):
        return None
    if not os.path.isfile(target):
        return None
    return target


def collect_file_context(
    valid_ranges,
    root_dir=".",
    max_total_chars=MAX_FILE_CONTEXT_CHARS,
    max_full_file_lines=MAX_FULL_FILE_LINES,
    window_lines=FILE_CONTEXT_WINDOW_LINES,
):
    """Read surrounding code from checked-out files so Gemini can verify symbols and guards."""
    if not root_dir or not valid_ranges:
        return ""

    blocks = []
    used_chars = 0

    for rel_path, ranges in valid_ranges.items():
        if not ranges:
            continue
        full_path = _safe_resolve_file(root_dir, rel_path)
        if not full_path:
            continue
        try:
            with open(full_path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError):
            continue

        total_lines = len(lines)
        if total_lines == 0:
            continue

        if total_lines <= max_full_file_lines:
            windows = [(1, total_lines)]
        else:
            raw_windows = [
                (max(1, s - window_lines), min(total_lines, e + window_lines))
                for s, e in sorted(ranges)
            ]
            windows = []
            for s, e in raw_windows:
                if windows and s <= windows[-1][1] + 1:
                    windows[-1] = (windows[-1][0], max(windows[-1][1], e))
                else:
                    windows.append((s, e))

        rendered = [f"=== {rel_path} ({total_lines} lines) ==="]
        for idx, (ws, we) in enumerate(windows):
            if idx > 0:
                rendered.append("      | ... (omitted lines) ...")
            for ln in range(ws, we + 1):
                rendered.append(f"{ln:5d} | {lines[ln - 1]}")

        block = "\n".join(rendered)
        if used_chars + len(block) > max_total_chars:
            if not blocks:
                blocks.append(block[:max_total_chars].rstrip() + "\n... (truncated)")
            else:
                blocks.append("... (remaining files omitted for context budget)")
            break
        blocks.append(block)
        used_chars += len(block) + 2

    return "\n\n".join(blocks)


def _normalize_fix(fix):
    text = fix.strip("\r\n")
    fence_match = re.match(r"^[ \t]*```[^\r\n]*\r?\n(.*)\r?\n[ \t]*```[ \t]*$", text, re.DOTALL)
    if fence_match:
        return fence_match.group(1)
    inline_match = re.match(r"^[ \t]*```[^\r\n]*\r?\n?([^\r\n]*?)\r?\n?```[ \t]*$", text)
    if inline_match:
        return inline_match.group(1)
    return text


def _is_noop_fix(root_dir, rel_path, start_line, line, fix):
    if not root_dir or not fix:
        return False
    full_path = _safe_resolve_file(root_dir, rel_path)
    if not full_path:
        return False
    try:
        with open(full_path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    s = start_line if isinstance(start_line, int) and start_line < line else line
    if s < 1 or line > len(lines):
        return False
    existing = "\n".join(lines[s - 1:line])
    return _normalize_fix(fix) == existing


def validate_findings(findings, valid_ranges, root_dir=None):
    validated = []
    seen_by_loc = {}

    for raw in findings:
        f = dict(raw)
        path = f.get("file", "")
        line = f.get("line")
        if not path or not isinstance(line, int):
            print(f"::warning::Dropping finding with missing file/line: {f.get('description', '')[:80]}")
            continue
        file_ranges = valid_ranges.get(path)
        if not file_ranges:
            print(f"::warning::Dropping finding for file not in diff: {path}")
            continue
        in_range = any(start <= line <= end for start, end in file_ranges)
        if not in_range:
            print(f"::warning::Dropping finding with line {line} outside diff ranges for {path}")
            continue

        start_line = f.get("start_line")
        if isinstance(start_line, int):
            if start_line == line:
                f["start_line"] = None
            elif start_line > line or not any(s <= start_line <= e and s <= line <= e for s, e in file_ranges):
                # Clearing start_line invalidates any multi-line suggested_fix
                f["start_line"] = None
                f["suggested_fix"] = None

        if f.get("suggested_fix") and _is_noop_fix(root_dir, path, f.get("start_line"), line, f["suggested_fix"]):
            f["suggested_fix"] = None

        loc = (path, line)
        rank = SEVERITY_RANK.get(f.get("severity", "NIT"), 3)
        if loc in seen_by_loc:
            prev_idx, prev_rank = seen_by_loc[loc]
            if rank < prev_rank:
                validated[prev_idx] = f
                seen_by_loc[loc] = (prev_idx, rank)
            continue

        seen_by_loc[loc] = (len(validated), rank)
        validated.append(f)

    return validated


def format_comment_body(finding):
    sev = finding.get("severity", "NIT")
    icon = SEVERITY_ICON.get(sev, "⚪")
    title = (finding.get("title") or "").strip()
    header = f"### {icon} {sev}: {title}" if title else f"**{icon} {sev}**"
    body = f"{header}\n\n{finding['description']}"
    fix = finding.get("suggested_fix")
    if fix:
        fix = _normalize_fix(fix)
        if fix:
            body += f"\n\n```suggestion\n{fix}\n```"
    return body


def build_failure_payload(reason, is_incremental, sha, fragments, diff="", commit_id=""):
    body_parts = ["## Uncut Gemini", ""]

    if is_incremental:
        body_parts.append(f"*Incremental review — commits since `{sha[:7]}`*")
        body_parts.append("")

    for fragment in fragments:
        body_parts.append(fragment)
        body_parts.append("")

    body_parts.append("### 🔍 Code Review — failed")
    body_parts.append("")
    body_parts.append(f"Gemini review did not complete: {reason}")
    body_parts.append("")
    body_parts.append("See the workflow logs for details. Trivy and PR-stats results above are unaffected.")
    body_parts.append(get_sign_off("failed", diff))

    payload = {
        "event": "COMMENT",
        "body": "\n".join(body_parts),
        "comments": [],
    }
    if commit_id:
        payload["commit_id"] = commit_id
    return payload


def write_payload(payload):
    with open("/tmp/review-payload.json", "w") as f:
        json.dump(payload, f, indent=2)
    with open("/tmp/review-summary.md", "w") as f:
        f.write(payload["body"])


def fail_with_payload(reason, is_incremental, sha, fragments, diff="", commit_id=""):
    print(f"::warning::{reason}")
    write_payload(build_failure_payload(reason, is_incremental, sha, fragments, diff, commit_id))
    sys.exit(0)


def build_review_payload(findings, summary, is_incremental, sha, fragments, diff="", commit_id=""):
    body_parts = ["## Uncut Gemini", ""]

    if is_incremental:
        body_parts.append(f"*Incremental review — commits since `{sha[:7]}`*")
        body_parts.append("")

    for fragment in fragments:
        body_parts.append(fragment)
        body_parts.append("")

    if not findings:
        body_parts.append("### 🔍 Code Review — clean")
        body_parts.append("")
        body_parts.append(summary)
        body_parts.append(get_sign_off("clean", diff))
        payload = {
            "event": "COMMENT",
            "body": "\n".join(body_parts),
            "comments": [],
        }
        if commit_id:
            payload["commit_id"] = commit_id
        return payload

    high = sum(1 for f in findings if f.get("severity") == "HIGH")
    med = sum(1 for f in findings if f.get("severity") == "MEDIUM")
    nit = sum(1 for f in findings if f.get("severity") == "NIT")
    counts = ", ".join(p for p in [
        f"{high} high" if high else "",
        f"{med} medium" if med else "",
        f"{nit} nit" if nit else "",
    ] if p)

    noun = "finding" if len(findings) == 1 else "findings"
    body_parts.append(f"### 🔍 Code Review — {len(findings)} {noun} ({counts})")
    body_parts.append("")
    body_parts.append(summary)
    body_parts.append("")
    body_parts.append("See inline comments below for details.")
    body_parts.append(get_sign_off("findings", diff))

    comments = []
    for f in sorted(findings, key=lambda x: SEVERITY_RANK.get(x.get("severity", "NIT"), 3)):
        comment = {
            "path": f["file"],
            "line": f["line"],
            "side": "RIGHT",
            "body": format_comment_body(f),
        }
        start_line = f.get("start_line")
        if isinstance(start_line, int) and start_line < f["line"]:
            comment["start_line"] = start_line
            comment["start_side"] = "RIGHT"
        comments.append(comment)

    payload = {
        "event": "COMMENT",
        "body": "\n".join(body_parts),
        "comments": comments,
    }
    if commit_id:
        payload["commit_id"] = commit_id
    return payload


SCHEMA_INSTRUCTIONS = """Response schema:
{
  "verdict": "clean | findings",
  "summary": "one sentence overall assessment",
  "findings": [
    {
      "severity": "HIGH | MEDIUM | NIT",
      "title": "short 3-8 word title",
      "file": "relative/path",
      "line": 42,
      "start_line": 38,
      "description": "concrete explanation citing the exact code path or failure mode",
      "suggested_fix": "the corrected replacement code or null"
    }
  ]
}

Line number rules:
- "line" is REQUIRED — the exact 1-based line number in the NEW version of the file
- Each new-file line in <diff> is prefixed with its line number (e.g. "   42 | +code"); use that number directly
- Deleted lines have no line number ("      | -old") — do not target them
- For multi-line findings, set "start_line" to the first line and "line" to the last line (both in the same hunk)
- Omit "start_line" (or set to null) for single-line findings

Suggested fix rules:
- "suggested_fix" is the corrected code that REPLACES lines from start_line to line (inclusive)
- Provide raw code only — no markdown fences, no line number prefixes, no surrounding context lines
- Must be syntactically complete for the replaced range and actually differ from the current code
- Set to null if no concrete fix exists or if the fix spans multiple locations"""


def _has_sql_migrations(changed_files):
    for path in changed_files:
        lower = path.lower()
        if lower.endswith(".sql") or "migrations/" in lower:
            return True
    return False


def _detect_dbmate(diff_text, root_dir=None, base_ref=None):
    """Detect whether the repo or diff uses dbmate (-- migrate:up markers)."""
    if "-- migrate:up" in diff_text:
        return True
    if base_ref and root_dir:
        repo_files = _git_list_files(root_dir, base_ref) or []
        for rel in repo_files:
            if rel.startswith("db/migrations/") and rel.endswith(".sql"):
                content = _git_read_file(root_dir, base_ref, rel)
                if content and "-- migrate:up" in content:
                    return True
                break
    elif root_dir:
        mig_dir = os.path.join(os.path.realpath(root_dir), "db", "migrations")
        if os.path.isdir(mig_dir):
            for name in sorted(os.listdir(mig_dir)):
                if name.endswith(".sql"):
                    full = _safe_resolve_file(root_dir, os.path.join("db", "migrations", name))
                    if full:
                        try:
                            with open(full, encoding="utf-8") as f:
                                if "-- migrate:up" in f.read(4096):
                                    return True
                        except (OSError, UnicodeDecodeError):
                            pass
                    break
    return False


def build_lenses_section(include_migrations=False, uses_dbmate=False, has_conventions=True):
    items = [
        "Security: command/shell/SQL/template injection, secrets/tokens in code or config, "
        "missing validation at trust boundaries, overly permissive CORS/IAM/permissions, weak crypto, "
        "missing authentication/authorization/tenant isolation.",
        "Stability & Correctness: real bugs or logic errors, swallowed errors or silent fallbacks, "
        "race conditions or shared mutable state, breaking API/schema/wire contracts, resource leaks, "
        "missing rollback or deployment safety.",
    ]
    if include_migrations:
        mig = (
            "Database Migrations: flag TRUNCATE (HIGH), DROP TABLE/COLUMN without a backup step or explicit data-loss comment (HIGH), "
            "locking ALTER TABLE ADD COLUMN NOT NULL without DEFAULT (HIGH), CREATE INDEX without CONCURRENTLY (MEDIUM), "
            "foreign keys without NOT VALID (MEDIUM), missing IF [NOT] EXISTS where idempotency matters (MEDIUM), "
            "column/table renames without matching application updates in the PR (MEDIUM), mixed schema+data migrations (MEDIUM), "
            "and string-concatenated SQL in data migrations (HIGH)."
        )
        if uses_dbmate:
            mig += (
                " Because this repo uses dbmate, also verify -- migrate:up and -- migrate:down both exist and match (HIGH) "
                "and filenames follow YYYYMMDDHHMMSS_description.sql (MEDIUM)."
            )
        items.append(mig)
    if has_conventions:
        items.append("Convention Compliance: explicit violations of rules in <conventions>.")
    items.append(
        "Pattern Divergence & Platform Circumvention: flag bypassing or re-implementing shared helpers, "
        "auth/validation guards, feature-flag/rollout mechanisms (e.g., ad-hoc NODE_ENV, env-var, or workflow toggles), "
        "or domain workflows evidenced in <platform-primitives>, <conventions>, or <file-context> (HIGH), "
        "and duplicated sources of truth such as enums, constants, or lockfile/config lists (MEDIUM)."
    )
    items.append(
        "Assertive Comments: comments asserting system invariants to justify bypassing safety checks are claims, "
        "not evidence — verify them against <file-context>, <conventions>, and <platform-primitives>."
    )
    return "\n".join(f"{i}. {text}" for i, text in enumerate(items, start=1))


def _severity_guide(min_severity, has_conventions=True):
    conv_ref = "explicit violation of <conventions>, " if has_conventions else ""
    lines = [
        "- HIGH: Concrete bug producing wrong results or crashes, reachable security vulnerability, data loss/corruption risk, unintended breaking contract change, or circumvention of shared platform infrastructure (feature flags, RBAC/auth middleware, core domain workflows)",
    ]
    if min_severity in ("MEDIUM", "NIT"):
        lines.append(
            f"- MEDIUM: Credible stability defect or race condition, reachable unhandled error/edge case, missing safety check, {conv_ref}duplicated source of truth, or unverified assertive comment justifying a bypass"
        )
    if min_severity == "NIT":
        lines.append("- NIT: Sparse, concrete improvement — skip purely stylistic preferences")
    lines.append(
        f"Minimum severity to report: {min_severity}. Do not emit findings below {min_severity}, and do not inflate minor issues to meet the threshold."
    )
    return "\n".join(lines)


def build_prompt(
    diff,
    guidelines,
    extra_instructions="",
    incremental=False,
    last_reviewed_sha="",
    full_diff="",
    file_context="",
    pr_title="",
    pr_body="",
    min_severity="MEDIUM",
    platform_primitives="",
    prior_comments="",
    changed_files=(),
    uses_dbmate=False,
):
    today = datetime.datetime.now(tz=datetime.timezone.utc).date().isoformat()
    has_conventions = bool(guidelines and guidelines.strip())
    has_platform_docs = bool(platform_primitives and platform_primitives.strip())

    preamble = (
        f"You are a senior engineer performing a high-signal code review. Today's date is {today}. "
        "Evaluate only changed lines in <diff> against the review lenses below."
    )
    if incremental:
        preamble += (
            f"\n\nThis is an incremental review of commits since {last_reviewed_sha[:7]}. "
            "Focus exclusively on new and modified code in <diff>."
        )
        if prior_comments:
            preamble += (
                " Do not re-flag unchanged code or items already resolved/answered in <prior-comments>. "
                "In your JSON summary, briefly note whether prior findings from <prior-comments> were addressed or remain outstanding alongside your assessment of the new commits."
            )

    lenses_text = build_lenses_section(
        include_migrations=_has_sql_migrations(changed_files),
        uses_dbmate=uses_dbmate,
        has_conventions=has_conventions,
    )

    evidence_sources = ["<diff>", "<file-context>"]
    if has_conventions:
        evidence_sources.append("<conventions>")
    if has_platform_docs:
        evidence_sources.append("<platform-primitives>")
    sources_str = ", ".join(evidence_sources)

    prompt = f"""{preamble}

REVIEW LENSES:
{lenses_text}

PRECISION RULES (evidence over speculation):
- Every HIGH or MEDIUM finding MUST cite a concrete code path, failure mode, or source-of-truth mismatch verified directly from {sources_str}
- Do not invent platform primitives or conventions that are not visible in the provided context, and if a concern depends on an assumption about unseen files (callers, middleware, auth layers, schemas, config, or external libraries), DO NOT report it
- Conversely, do not mark a PR clean just because its new code is internally consistent if it circumvents a shared helper, guard, feature-flag/rollout mechanism, or workflow that IS visible in {sources_str}
- Only review changed lines (+ prefixed in <diff>) — do not flag pre-existing issues unless the PR makes them worse
- No praise-only findings; emit findings only for actionable issues
- Do not flag speculative edge cases that are already guarded or impossible given the surrounding types and control flow
- Do not flag style preferences, naming nits, or refactoring ideas unless they violate an explicit rule in <conventions> or cause a real bug
- Respect the PR's stated intent in <pr-context> — do not flag intentional changes as bugs or breaking changes
- Never claim an import, definition, or symbol is missing unless verified in <file-context>; diff hunks alone omit unchanged lines
- Do not suggest version upgrades, package migrations, or specific version numbers for ANY dependency (GitHub Actions, npm, pip, Docker images, etc.)
- Never claim a specific version fixes a vulnerability unless the fix version is explicitly stated in the diff itself
- Prefer returning verdict "clean" with an empty findings list over padding with weak or uncertain findings
- Examine every changed file and report every genuine issue that meets the severity bar
- Return ONLY a JSON object — no markdown fences, no explanation
- If no issues found, return: {{"verdict": "clean", "summary": "one sentence", "findings": []}}

{SCHEMA_INSTRUCTIONS}

Severity guide:
{_severity_guide(min_severity, has_conventions=has_conventions)}
"""

    if pr_title or pr_body:
        pr_parts = []
        if pr_title:
            pr_parts.append(f"Title: {pr_title}")
        if pr_body:
            pr_parts.append(f"Description:\n{pr_body}")
        prompt += "\n<pr-context>\n" + "\n".join(pr_parts) + "\n</pr-context>\n"

    if has_conventions:
        prompt += f"""
<conventions>
{guidelines}
</conventions>
"""
    if has_platform_docs:
        prompt += f"""
<platform-primitives>
{platform_primitives}
</platform-primitives>
"""
    if extra_instructions:
        prompt += f"""
<extra-instructions>
{extra_instructions}
</extra-instructions>
"""
    if incremental and prior_comments:
        prompt += f"""
<prior-comments>
{prior_comments}
</prior-comments>
"""
    prompt += f"""
<diff>
{diff}
</diff>"""
    if file_context:
        prompt += f"""

The <file-context> below provides read-only surrounding code from the checked-out PR head (with line numbers) so you can verify imports, types, guards, helpers, and callers. Report findings ONLY for changed lines in <diff>.
<file-context>
{file_context}
</file-context>"""
    if incremental and full_diff:
        prompt += f"""

The <diff> above contains only the commits being reviewed. The full PR diff is provided below as read-only context for related changes in this PR. Report findings ONLY for lines in <diff>.
<full-pr-diff>
{full_diff}
</full-pr-diff>"""
    return prompt


def _uses_thinking_level(model):
    # Gemini 3.x, 4.x, and elemental models (e.g. gemini-helium) use thinkingLevel
    # and degrade when temperature is lowered below 1.0. Legacy 1.x/2.x models do not.
    return not model.startswith(("gemini-1", "gemini-2"))


def build_generation_config(model, diff_line_count, thinking_level="auto", structured_output=False):
    if _uses_thinking_level(model):
        requested = (thinking_level or "auto").strip().lower()
        if requested in VALID_THINKING_LEVELS:
            level = requested
        else:
            level = "high" if diff_line_count > THINKING_HIGH_DIFF_LINES else "medium"
        config = {"thinkingConfig": {"thinkingLevel": level}}
    else:
        config = {"temperature": 0.1}

    if structured_output:
        config["responseMimeType"] = "application/json"
        if structured_output == "schema":
            config["responseJsonSchema"] = REVIEW_RESPONSE_SCHEMA
    return config


def main():
    api_key = os.environ["GOOGLE_API_KEY"]
    trusted_base_ref = os.environ.get("TRUSTED_BASE_REF", "").strip() or None
    skip_auto_discovery = os.environ.get("SKIP_UNTRUSTED_AUTO_DISCOVERY", "false") == "true"
    guidelines_file = os.environ.get("GUIDELINES_FILE", ".github/review-guidelines.md")
    if skip_auto_discovery:
        guidelines = os.environ.get("REVIEW_GUIDELINES", "").strip()
        platform_primitives = ""
    else:
        guidelines = load_conventions(
            root_dir=".",
            guidelines_file=guidelines_file,
            extra_guidelines=os.environ.get("REVIEW_GUIDELINES", ""),
            base_ref=trusted_base_ref,
        )
        platform_primitives = load_platform_primitives(root_dir=".", base_ref=trusted_base_ref)
    model = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    min_severity = os.environ.get("MIN_SEVERITY", "MEDIUM").upper()
    thinking_level = os.environ.get("THINKING_LEVEL", "auto").strip().lower()
    custom_prompt = os.environ.get("CUSTOM_PROMPT", "").strip()
    extra_instructions = os.environ.get("EXTRA_INSTRUCTIONS", "").strip()
    incremental = os.environ.get("INCREMENTAL", "false") == "true"
    last_reviewed_sha = os.environ.get("LAST_REVIEWED_SHA", "")
    commit_id = os.environ.get("UG_HEAD_SHA", "").strip()
    min_rank = SEVERITY_RANK.get(min_severity, 1)

    with open("/tmp/pr.diff") as f:
        diff = f.read()

    if not diff.strip():
        print("Empty diff — nothing to review")
        sys.exit(0)

    fragments = read_fragments()
    pr_title, pr_body = read_pr_meta()
    prior_comments = read_prior_comments() if incremental else ""

    exclude_env = os.environ.get("EXCLUDE_PATHS", "").strip()
    if exclude_env.lower() == "none":
        exclude_paths = []
    elif exclude_env:
        exclude_paths = [p.strip() for p in exclude_env.split(",") if p.strip()]
    else:
        exclude_paths = DEFAULT_EXCLUDE_PATHS

    raw_diff = diff
    diff = filter_diff(diff, exclude_paths)
    if not diff.strip():
        print("No reviewable code changes after path exclusions")
        write_payload(build_review_payload(
            [], "Only excluded paths (docs, lockfiles, generated files) changed — no code to review.",
            incremental, last_reviewed_sha, fragments, raw_diff, commit_id=commit_id,
        ))
        sys.exit(0)

    full_diff = ""
    if incremental:
        try:
            with open("/tmp/pr-full.diff") as f:
                full_diff = f.read().strip()
            if not full_diff.startswith("diff --git"):
                full_diff = ""
        except FileNotFoundError:
            pass
        if not full_diff:
            print("::warning::Could not read full PR diff; falling back to incremental diff for validation")

    valid_ranges = parse_diff_ranges(diff)
    if incremental and full_diff:
        pr_ranges = parse_diff_ranges(full_diff)
        for path in list(valid_ranges):
            if path not in pr_ranges:
                del valid_ranges[path]
                continue
            pr_set = set()
            for s, e in pr_ranges[path]:
                pr_set.update(range(s, e + 1))
            inc_set = set()
            for s, e in valid_ranges[path]:
                inc_set.update(range(s, e + 1))
            merged = sorted(inc_set & pr_set)
            if not merged:
                del valid_ranges[path]
                continue
            new_ranges = []
            for ln in merged:
                if new_ranges and ln == new_ranges[-1][1] + 1:
                    new_ranges[-1] = (new_ranges[-1][0], ln)
                else:
                    new_ranges.append((ln, ln))
            valid_ranges[path] = new_ranges

    annotated_diff = annotate_diff(diff)
    file_context = collect_file_context(valid_ranges, root_dir=".")

    if custom_prompt:
        prompt = custom_prompt.replace("{diff}", annotated_diff).replace("{guidelines}", guidelines)
        prompt = prompt.replace("{schema}", SCHEMA_INSTRUCTIONS)
        structured_mode = True
    else:
        filtered_full_diff = filter_diff(full_diff, exclude_paths)
        uses_dbmate = _detect_dbmate(diff + "\n" + full_diff, root_dir=".", base_ref=trusted_base_ref)
        prompt = build_prompt(
            annotated_diff,
            guidelines,
            extra_instructions,
            incremental,
            last_reviewed_sha,
            annotate_diff(filtered_full_diff) if filtered_full_diff else "",
            file_context=file_context,
            pr_title=pr_title,
            pr_body=pr_body,
            min_severity=min_severity,
            platform_primitives=platform_primitives,
            prior_comments=prior_comments,
            changed_files=list(valid_ranges.keys()),
            uses_dbmate=uses_dbmate,
        )
        structured_mode = "schema"

    generation_config = build_generation_config(
        model,
        len(diff.splitlines()),
        thinking_level=thinking_level,
        structured_output=structured_mode,
    )

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    })

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    data = None
    last_error = None
    max_attempts = len(RETRY_BACKOFF_SECONDS) + 1
    for attempt in range(max_attempts):
        req = urllib.request.Request(url, data=payload.encode(), headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        })
        try:
            with urllib.request.urlopen(req, timeout=GEMINI_TIMEOUT_SECONDS) as resp:
                data = json.loads(resp.read())
            break
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            if e.code in RETRYABLE_HTTP_CODES and attempt < len(RETRY_BACKOFF_SECONDS):
                delay = RETRY_BACKOFF_SECONDS[attempt]
                print(f"Gemini returned {e.code}, retrying in {delay}s...")
                time.sleep(delay)
                continue
            last_error = f"Gemini API error {e.code}: {body[:200]}"
            break
        except (socket.timeout, TimeoutError) as e:
            if attempt < len(RETRY_BACKOFF_SECONDS):
                delay = RETRY_BACKOFF_SECONDS[attempt]
                print(f"Gemini request timed out, retrying in {delay}s...")
                time.sleep(delay)
                continue
            last_error = f"Gemini request timed out: {e}"
            break
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)) and attempt < len(RETRY_BACKOFF_SECONDS):
                delay = RETRY_BACKOFF_SECONDS[attempt]
                print(f"Gemini request timed out, retrying in {delay}s...")
                time.sleep(delay)
                continue
            last_error = f"Gemini request failed: {e}"
            break
        except Exception as e:
            last_error = f"Gemini request failed: {e}"
            break

    if data is None:
        fail_with_payload(last_error or "Gemini request failed", incremental, last_reviewed_sha, fragments, diff, commit_id=commit_id)

    if "error" in data:
        fail_with_payload(
            f"Gemini error: {data['error'].get('message', 'unknown')}",
            incremental, last_reviewed_sha, fragments, diff, commit_id=commit_id,
        )

    candidates = data.get("candidates", [])
    if not candidates:
        reason = data.get("promptFeedback", {}).get("blockReason", "no candidates")
        fail_with_payload(f"Gemini blocked: {reason}", incremental, last_reviewed_sha, fragments, diff, commit_id=commit_id)

    finish_reason = candidates[0].get("finishReason", "")
    if finish_reason and finish_reason not in ("STOP", "FINISH_REASON_UNSPECIFIED"):
        fail_with_payload(
            f"Gemini stopped early (finishReason={finish_reason})",
            incremental, last_reviewed_sha, fragments, diff, commit_id=commit_id,
        )

    try:
        parts = candidates[0]["content"]["parts"]
        text = next(
            (p["text"] for p in parts if "text" in p and not p.get("thought")),
            parts[-1].get("text", "")
        )
        text = text.strip()
    except (KeyError, IndexError, StopIteration, TypeError):
        fail_with_payload("Gemini response had unexpected structure", incremental, last_reviewed_sha, fragments, diff, commit_id=commit_id)

    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        if custom_prompt:
            reason = "Custom prompt did not produce valid JSON. Ensure your prompt requests the expected response schema."
        else:
            reason = f"Gemini returned non-JSON: {text[:200]}"
        fail_with_payload(reason, incremental, last_reviewed_sha, fragments, diff, commit_id=commit_id)

    findings = [f for f in result.get("findings", [])
                if SEVERITY_RANK.get(f.get("severity", "NIT"), 2) <= min_rank]

    findings = validate_findings(findings, valid_ranges, root_dir=".")

    summary = result.get("summary", "No issues found.")

    review_payload = build_review_payload(
        findings, summary, incremental, last_reviewed_sha, fragments, diff, commit_id=commit_id
    )

    write_payload(review_payload)

    if findings:
        print(f"Found {len(findings)} finding(s)")
    else:
        print(f"Clean: {summary}")


if __name__ == "__main__":
    main()
