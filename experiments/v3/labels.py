"""Fixed label IDs for the EMOTIS V3 seven-class dataset."""

from types import MappingProxyType

LABELS: tuple[tuple[int, str], ...] = (
    (0, "sadness"),
    (1, "joy"),
    (2, "love"),
    (3, "anger"),
    (4, "fear"),
    (5, "surprise"),
    (6, "neutral"),
)

ID_TO_LABEL = MappingProxyType(dict(LABELS))
LABEL_TO_ID = MappingProxyType({label: label_id for label_id, label in LABELS})
EMOTION_ORDER: tuple[str, ...] = tuple(label for _, label in LABELS)
MODEL_LABELS = frozenset(EMOTION_ORDER)

# Annotation dispositions only. These are not model classes and have no IDs.
NON_CLASS_LABELS = frozenset({"unclear"})
