"""Synthetic held-out sentences, frozen before the first run. Do not edit after results exist.

Each has the emotions a reader would accept. 'unsure' means the app should not answer confidently.
They have the same author as the rules, so they are not a benchmark.
"""

HELD_OUT: dict[str, list[tuple[str, set[str]]]] = {
    "stretched": [
        ("im sooooo happyyyyy right now", {"joy"}), ("that was amaaaazing", {"joy", "surprise"}), ("I'm so angryyyy with him", {"anger"}),
        ("i feel terribleeee", {"sadness"}), ("this is scaryyyy", {"fear"}), ("missss youuuu", {"sadness", "love"}),
        ("feeling so lonelyyyy tonight", {"sadness"}), ("I'm exciteddddd", {"joy"}), ("so annoyeddddd", {"anger"}),
        ("i was shockeddddd", {"surprise"}), ("im furiousssss", {"anger"}), ("so nervousssss about the exam", {"fear"}),
        ("my sweeeeet boy", {"love", "joy"}), ("heartbrokennnn", {"sadness"}), ("totally surpriseddd", {"surprise"}), ("I feel saddddd", {"sadness"})],
    "stretched, one extra letter": [
        ("im angryy", {"anger"}), ("so happpy today", {"joy"}), ("feeling saad", {"sadness"}), ("very scaredd", {"fear"}),
        ("so excitedd", {"joy"}), ("im lonelyy", {"sadness"})],
    "stretched control": [
        ("hmmmm let me check", {"unsure"}), ("yesss see you at 5", {"unsure", "joy"}), ("okkkk", {"unsure"}), ("brrrr", {"unsure"}),
        ("zzzz", {"unsure"}), ("www.example.com/ooops", {"unsure"}), ("room 1000 floor 3", {"unsure"}), ("aaaa battery please", {"unsure"})],
    "slang": [
        ("luv u so much", {"love"}), ("had a gr8 time 2nite", {"joy"}), ("omg cant believe it", {"surprise"}), ("sry im l8 again", {"sadness"}),
        ("feelin so down", {"sadness"}), ("soooo hyped 4 the concert", {"joy"}), ("thx 4 everything ur the best", {"joy", "love"}),
        ("absolutely gutted we lost", {"sadness"}), ("im knackered", {"sadness"}), ("wtf is wrong with u", {"anger"}),
        ("congrats on the baby", {"joy"}), ("bein ignored is annoyin", {"anger"}), ("freakin out rn", {"fear"}),
        ("ily more than anything", {"love"}), ("stoked abt the trip", {"joy"}), ("cryin all nite", {"sadness"})],
    "slang control": [
        ("c u at 5", {"unsure"}), ("txt me the address pls", {"unsure"}), ("thin crust or thick", {"unsure"}), ("wat time is the bus", {"unsure"}),
        ("msg me b4 u leave", {"unsure"}), ("k", {"unsure"}), ("kin meeting 2day", {"unsure"}), ("im sick with the flu", {"sadness", "unsure"})],
    "emoji": [
        ("😢", {"sadness"}), ("😡😡", {"anger"}), ("❤️", {"love"}), ("😱", {"fear", "surprise"}), ("Exam results are out 😄", {"joy"}),
        ("They cancelled it 😞", {"sadness"}), ("He read my message and said nothing 😠", {"anger"}), ("Goodnight 😘", {"love"}),
        ("Walking home alone 😰", {"fear"}), ("Look who is here 😲", {"surprise"})],
    "emoji control": [
        ("Great, my flight is cancelled 😊", {"unsure", "anger", "sadness"}), ("I failed again 😂", {"unsure", "sadness"}),
        ("I'm so sad you're leaving ❤️", {"sadness", "love", "unsure"}), ("Best day ever 😡", {"unsure", "anger"}),
        ("I hate you 😘", {"unsure", "love"}), ("see you at 5 👍", {"unsure"}), ("🍕?", {"unsure"}), ("😭", {"unsure"})],
}
TARGET = {"ST0": "stretched", "ST1": "stretched", "ST2": "stretched", "SL1": "slang", "SL2": "slang",
          "EM1": "emoji", "EM2": "emoji", "EM3": "emoji"}
CONTROLS = tuple(g for g in HELD_OUT if "control" in g)
