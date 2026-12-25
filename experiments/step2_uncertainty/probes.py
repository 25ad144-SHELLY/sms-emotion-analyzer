"""Made-up messages for Step 2. NOT a benchmark, and not labelled data: each only says whether a warning is wanted.

HELD_OUT was written together with the rules' protocol, before any rule was scored, and must not be edited afterwards.
"""

WARN, TRUST = "warn", "trust"

# group -> (wanted, messages)
DESIGN = {
    "negated": (WARN, [
        "I'm not happy about this.", "I don't love this.", "I am not angry.", "I never expected this.", "I can't be happy",
        "aint happy", "hardly happy", "I am not at all really very happy", "I can't say I'm satisfied with the service",
        "I'm not scared anymore, I feel great",
    ]),
    "negation word, meaning kept": (TRUST, [
        "No, I am happy", "I can't wait, I'm so excited", "not only happy but thrilled", "I'm so happy, not sad at all",
    ]),
    "neutral": (WARN, [
        "Okay.", "I will reach at 5 PM.", "Meeting postponed to tomorrow.", "Thank you.", "Noted.", "ok", "sure", "hi", "fine",
    ]),
    "mixed": (WARN, ["I feel nervous but excited about tomorrow", "Happy for you but sad you are leaving"]),
    "unknown words": (WARN, ["asdfgh qwerty", "brb gtg"]),
    "clear emotion": (TRUST, [
        "I'm happy", "I am so angry!", "I'm scared", "I feel so lonely tonight", "HAPPY!!!", "I was amazed by the news",
    ]),
}

HELD_OUT = {
    "negated": (WARN, [
        "I'm not excited about the trip", "She is not angry with us", "I am no longer scared", "There is no joy in this job",
        "I never feel lonely here", "I cannot feel happy today", "I don't feel sad about it", "I didn't feel nervous at all",
        "This isn't funny or amazing", "I can't be angry with him", "I couldn't feel proud of that", "I won't be sad when it ends",
        "He was not really all that thrilled", "We were never jealous of them", "I wasn't surprised", "nobody is happy with the plan",
        "I barely feel excited", "Not feeling very loved today", "I haven't been happy lately", "I do not feel hopeful, honestly",
    ]),
    "negation word, meaning kept": (TRUST, [
        "No way, I'm so happy", "I couldn't be happier", "I have never been so angry", "I can't stop crying, I feel so sad",
        "I did not sleep but I am so excited", "Not just sad, I feel heartbroken", "No doubt I am terrified",
        "I don't know why but I feel so lonely", "Isn't this delightful", "Why not, I feel adventurous and happy",
    ]),
    "neutral": (WARN, [
        "Received, will check.", "The bus is at gate 4.", "See you at the station.", "Please call me back.", "Yes", "No", "K",
        "On my way", "The class starts at nine", "Send me the file", "Dinner is at seven", "I am in the office", "Got it",
        "Which platform?", "Please bring your ID card", "Alright", "I have parked the car", "Your order has been shipped",
        "Let me know when you are free", "Done",
    ]),
    "mixed": (WARN, [
        "I'm thrilled about the job but terrified of moving", "I love him but he makes me so angry",
        "Feeling proud and heartbroken at the same time", "I was scared and then so relieved", "Sad to go, excited for what is next",
        "I am grateful but also exhausted and miserable",
    ]),
    "unknown words": (WARN, ["zxcv poiu", "xyzzy plugh", "wru l8r", "tmrw 730 lib"]),
    "clear emotion": (TRUST, [
        "I am thrilled with my results", "I'm so excited for tonight", "I feel miserable", "I feel so heartbroken", "I'm furious with you",
        "I am really annoyed right now", "I'm terrified of the exam", "I feel anxious about the interview", "I was shocked by the ending",
        "I feel so loved", "I am proud of you", "I feel hopeless today", "I'm so jealous", "I feel amazed", "I am grateful for you",
        "I am nervous", "I feel devastated", "I'm delighted", "I feel lonely", "I am frustrated with this phone",
    ]),
}

FEELINGS = ["happy", "excited", "loved", "angry", "scared", "sad", "amazed"]
# Every requested negation word, with a matching plain sentence. All forms are tried with ' and with a curly apostrophe.
FRAMES = {
    "not": ("I am not {w} about it", "I am {w} about it"),
    "no": ("I am no longer {w}", "I am {w}"),
    "never": ("I never feel {w}", "I always feel {w}"),
    "cannot": ("I cannot feel {w}", "I can feel {w}"),
    "don't": ("I don't feel {w}", "I do feel {w}"),
    "didn't": ("I didn't feel {w}", "I did feel {w}"),
    "isn't": ("She isn't {w}", "She is {w}"),
    "can't": ("I can't feel {w}", "I can feel {w}"),
    "couldn't": ("I couldn't feel {w}", "I could feel {w}"),
    "won't": ("I won't feel {w}", "I will feel {w}"),
}
