import pytest

from video_maker import deck, frames
from video_maker.readings import lazy_pinyin, pinyin


@pytest.mark.parametrize("text, reading", [
    ("子", "zǐ"), ("子是孩子的意思。", "zǐ shì hái zi de yì si 。"), ("女加子，就是好！", "nǚ jiā zǐ ， jiù shì hǎo ！"),
    ("男和子，子和女。", "nán hé zǐ ， zǐ hé nǚ 。"), ("母子", "mǔ zǐ"), ("电子病历", "diàn zǐ bìng lì"),
    ("妻子和儿子", "qī zi hé ér zi"), ("椅子是新的", "yǐ zi shì xīn de"), ("肚子疼", "dǔ zi téng"),
    ("王子和孩子", "wáng zǐ hé hái zi"), ("他和子女", "tā hé zǐ nǚ"),
    ("病人的脊髓", "bìng rén de jǐ suǐ"), ("脊柱", "jǐ zhù"),
])
def test_readings(text, reading):
    assert " ".join(lazy_pinyin(text)) == reading
    assert " ".join(p[0] for p in pinyin(text)) == reading


def test_slides_and_captions_use_these_readings():
    assert deck.pinyin_line("女加子。") == frames.pinyin_line("女加子。") == "nǚ jiā zǐ."
    assert deck._syllables("子，脊髓") == ["zǐ", "", "jǐ", "suǐ"]
