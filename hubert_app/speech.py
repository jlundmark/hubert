"""Text for the read-aloud voice, and matching what is spoken to what is shown."""
import re


# ---------------------------------------------------------------- speech ---
def speakable(text):
    """Strip markdown so the voice reads words, not symbols."""
    text = re.sub(r"```.*?```", " (code omitted) ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", lambda m: m.group(1), text)
    text = re.sub(r"[*_`#>|]+", "", text)
    return re.sub(r"[ 	]+", " ", text).strip()


WORD = re.compile(r"[^\W_]+")


def spoken_start(shown, plain, click):
    """Where reading should begin for a click at character `click` of the shown message.
    Returns (offset in the plain spoken text, offset in the shown text) of the start of
    that sentence, or None. Matched by words, because the two texts differ in formatting."""
    sw = [(m.group().lower(), m.start(), m.end()) for m in WORD.finditer(shown)]
    pw = [(m.group().lower(), m.start(), m.end()) for m in WORD.finditer(plain)]
    if not sw or not pw:
        return None
    first = next((i for i, w in enumerate(sw) if w[2] > click), len(sw) - 1)
    for i in range(first, min(first + 60, len(sw))):      # a click in code moves on to the next words read
        k = min(3, len(sw) - i)
        want = [w[0] for w in sw[i:i + k]]
        near = i * len(pw) / float(len(sw))
        hits = [j for j in range(len(pw) - k + 1) if [w[0] for w in pw[j:j + k]] == want]
        if not hits:
            continue
        j = min(hits, key=lambda h: abs(h - near))
        back = 0                                          # walk back to the start of the sentence
        while j - back > 0 and i - back > 0:
            gap = plain[pw[j - back - 1][2]:pw[j - back][1]]
            if re.search(r"[.!?:;]\s|\n", gap) or sw[i - back - 1][0] != pw[j - back - 1][0]:
                break
            back += 1
        return pw[j - back][1], sw[i - back][1]
    return None


def sentence_span(body, marks, idx, start=0):
    """Character range in the message box of spoken sentence number idx (or None).
    Matched by words, walking forward sentence by sentence, because the box shows
    formatted text and the voice was given plain text. `start` is where reading began."""
    text = body.get("1.0", "end-1c")
    words = [(m.group().lower(), m.start(), m.end()) for m in WORD.finditer(text)]
    ptr, span = next((i for i, w in enumerate(words) if w[1] >= start), len(words)), None
    for i in range(idx + 1):
        want = [w.lower() for w in re.findall(r"[^\W_]+", marks[i][1])]
        span = None
        if not want:
            continue
        k = min(3, len(want))
        for j in range(ptr, len(words) - k + 1):
            if [w[0] for w in words[j:j + k]] == want[:k]:
                end = min(j + len(want), len(words)) - 1
                span = (words[j][1], words[end][2])
                ptr = end + 1
                break
    return span
