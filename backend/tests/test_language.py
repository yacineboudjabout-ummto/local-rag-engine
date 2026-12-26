"""Language detection and what depends on it."""

import pytest

from app.core.language import detect_language


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("How long are deleted objects kept?", "en"),
        ("Combien de temps les données supprimées sont-elles conservées ?", "fr"),
        ("Quel est le délai de conservation", "fr"),
        ("كم مدة الاحتفاظ بالبيانات المحذوفة؟", "ar"),
        ("ما معنى GW-504 في البوابة؟", "ar"),
        ("Wie lange werden die gelöschten Daten aufbewahrt?", "other"),
        ("¿Cuánto tiempo se guardan los datos?", "other"),
        ("Как долго хранятся данные?", "other"),
        ("GW-504", None),  # a code belongs to no language
        ("rotation policy", None),
        ("", None),
    ],
)
def test_detects_the_language_of_a_question(text: str, expected: str | None) -> None:
    assert detect_language(text) == expected
