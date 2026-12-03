"""Stored corpus vectors into section_text.embedding (DESIGN 5.33)."""
from .seed import LoadError

LANG = "en"


def load_embeddings(conn, vectors: dict[str, list[float]], lang: str = LANG) -> int:
    """Write each vector to its provision's row; LoadError when a section ID has no text row."""
    for section_id, vector in sorted(vectors.items()):
        literal = "[" + ",".join(repr(float(x)) for x in vector) + "]"
        cur = conn.execute("UPDATE section_text SET embedding = %s::vector WHERE section_id = %s AND lang = %s",
                           (literal, section_id, lang))
        if cur.rowcount != 1:
            raise LoadError(f"no loaded provision for vector {section_id}")
    return len(vectors)
