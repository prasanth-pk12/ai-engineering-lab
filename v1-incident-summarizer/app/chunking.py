import re


def chunk_words(text: str, size: int, overlap: int) -> list[str]:
    """Split text into windows of `size` words that share `overlap` words.

    Slices the original text, so newlines and markdown inside a chunk survive.
    """
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError("need size > 0 and 0 <= overlap < size")
    spans = [m.span() for m in re.finditer(r"\S+", text)]
    if not spans:
        return []
    step = size - overlap
    chunks = []
    for start in range(0, len(spans), step):
        window = spans[start : start + size]
        chunks.append(text[window[0][0] : window[-1][1]])
        if start + size >= len(spans):
            break
    return chunks
