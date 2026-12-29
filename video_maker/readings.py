"""pypinyin with the readings it gets wrong in these lessons put right. Import pinyin and lazy_pinyin from here.

子 is zǐ as a word of its own ("女加子", "子是...") and in words like 母子, but zi as an ending (孩子, 椅子).
pypinyin reads it zi whenever it doesn't know the word. 脊 is jǐ; pypinyin says jí.
"""
import re

import pypinyin
from pypinyin import Style, load_phrases_dict, load_single_dict

load_single_dict({ord("脊"): "jǐ"})
_WORDS = ("男子 nán zǐ, 母子 mǔ zǐ, 子宫 zǐ gōng, 原子 yuán zǐ, 电子 diàn zǐ, 离子 lí zǐ, 精子 jīng zǐ, 卵子 luǎn zǐ, "
          "独生子 dú shēng zǐ, 长子 zhǎng zǐ, 亲子 qīn zǐ, 种子 zhǒng zǐ, 妻子 qī zi, "
          # 子 as a word of its own inside a sentence, as in "女加子" or "这个字是子"
          "加子 jiā zǐ, 和子 hé zǐ, 是子 shì zǐ, 有子 yǒu zǐ")
load_phrases_dict({word: [[s] for s in reading.split()]
                   for word, reading in (entry.strip().split(" ", 1) for entry in _WORDS.split(","))})
_FIRST_ZI = re.compile(r"((?<![\u4e00-\u9fff])子)")  # 子 with no hanzi before it can't be an ending


def _read(convert, fixed, text, **options):
    out = []
    for part in _FIRST_ZI.split(text):
        if part == "子":
            out.append(fixed)
        elif part:
            out += convert(part, **options)
    return out


def lazy_pinyin(text, **options):
    """Like pypinyin.lazy_pinyin, with tone marks."""
    return _read(pypinyin.lazy_pinyin, "zǐ", text, **{"style": Style.TONE, **options})


def pinyin(text, **options):
    """Like pypinyin.pinyin, with tone marks."""
    return _read(pypinyin.pinyin, ["zǐ"], text, **{"style": Style.TONE, **options})
