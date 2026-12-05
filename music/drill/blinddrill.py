import json, random, sys, os
KEY = ["C","Dm","Em","F","G","Am","G7","Em7","Am7","Dm7","Cmaj7","Fmaj7"]
def new(seed):
    rnd = random.Random(seed)
    pairs = []
    while len(pairs) < 8:
        a, b = rnd.choice(KEY), rnd.choice(KEY)
        if a == b: continue
        pairs.append([a, b])
    state = {"seed": seed, "pairs": pairs, "answers": None}
    json.dump(state, open("/workspace/music/drill/round.json","w"), indent=1)
    print("C major. allowed answers:", ", ".join(KEY))
    for i,(a,_) in enumerate(pairs,1):
        print(f"{i}. {a} -> ?")
if __name__ == "__main__":
    if sys.argv[1] == "new": new(int(sys.argv[2]))
