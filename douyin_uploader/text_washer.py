import re
import unicodedata
from dataclasses import dataclass
from typing import List, Set, Tuple, Optional


try:
    import jieba
    import jieba.posseg as pseg
    JIEBA_AVAILABLE = True
except ImportError:
    JIEBA_AVAILABLE = False
    pseg = None


@dataclass
class OcrQualityResult:
    file: str
    original: str
    washed: str
    chinese_ratio: float
    chinese_count: int
    is_usable: bool
    reject_reason: str = ""


class OcrTextWasher:
    KEEP_CHARS: Set[str] = set("0123456789.%℃厘米毫米米cmkg克斤码")

    GARBLED_CHARS: Set[str] = {
        '缂', '鍐', '濮', '绗', '濂', '鏉', '鑴', '鐮', '鑿', '鑲',
        '镲', '饕', '餮', '鬃', '鬣', '鬟', '鬓',
        '谚', '讳', '讴', '讵', '讶', '讷', '诂', '诃', '诇', '诬',
        '诎', '诐', '诏', '诒', '诓', '诔', '诀', '讷', '诇',
    }

    GARBLED_RANGES = [
        (0x1800, 0x18AF),
        (0x2000, 0x200F),
        (0x2028, 0x202F),
        (0x205F, 0x206F),
        (0x2100, 0x214F),
        (0x2190, 0x21FF),
        (0x2200, 0x22FF),
        (0x2300, 0x23FF),
        (0x2500, 0x25FF),
        (0x2600, 0x26FF),
        (0x2700, 0x27BF),
        (0x2900, 0x297F),
        (0x2B00, 0x2BFF),
        (0xFE30, 0xFE4F),
    ]

    STOPWORDS: Set[str] = {
        'http', 'www', 'com', 'cn', 'net', 'org', 'html', 'htm',
        'sku', 'id', 'no', 'number', 'code', 'item', 'product',
        'tag', 'label', 'price', 'sale', 'new', 'hot', 'best',
        'click', 'scan', '二维码', '官网', '旗舰店', '正品保障',
        '七天无理由', '退货包运费', '今日特价', '限时优惠',
        '秒杀', '拼团', '满减', '优惠券', '领取', '关注',
        '分享', '收藏', '点赞', '评论', '联系客服',
        '正品', '保证', '保障', '承诺', '售后',
    }

    def __init__(
        self,
        remove_english: bool = True,
        remove_numbers: bool = False,
        use_jieba: bool = True,
        min_chinese_ratio: float = 0.3,
    ):
        self.remove_english = remove_english
        self.remove_numbers = remove_numbers
        self.use_jieba = use_jieba and JIEBA_AVAILABLE
        self.min_chinese_ratio = min_chinese_ratio

    def _is_garbled_char(self, char: str) -> bool:
        if char in self.GARBLED_CHARS:
            return True
        try:
            code = ord(char)
            for start, end in self.GARBLED_RANGES:
                if start <= code <= end:
                    return True
        except Exception:
            pass
        return False

    def _is_valid_chinese(self, char: str) -> bool:
        try:
            return '\u4e00' <= char <= '\u9fff' or '\u3400' <= char <= '\u4dbf'
        except Exception:
            return False

    def _is_meaningful_char(self, char: str) -> bool:
        if self._is_garbled_char(char):
            return False
        if self._is_valid_chinese(char):
            return True
        if char in self.KEEP_CHARS:
            return True
        if not self.remove_numbers and char.isdigit():
            return True
        if not self.remove_english and char.isalpha() and char.isascii():
            return True
        if char in '，。、；：？！""''【】《》～…—·':
            return True
        if char.isspace():
            return True
        return False

    def _is_noise_word(self, word: str) -> bool:
        word_lower = word.lower().strip()
        if not word_lower:
            return True
        if word_lower in self.STOPWORDS:
            return True
        if re.match(r'^[\d\.\-]+$', word):
            return True
        if self.remove_english and re.match(r'^[a-zA-Z]{1,4}$', word):
            return True
        return False

    def _count_chinese(self, text: str) -> int:
        return sum(1 for c in text if self._is_valid_chinese(c))

    def _count_chinese_ratio(self, text: str) -> float:
        if not text:
            return 0.0
        chinese = self._count_chinese(text)
        return chinese / len(text)

    def _clean_text_chars(self, text: str) -> str:
        result = []
        for char in text:
            if self._is_meaningful_char(char):
                result.append(char)
            elif char.isspace():
                if result and result[-1] != ' ':
                    result.append(' ')
        return ''.join(result).strip()

    def _normalize_punctuation(self, text: str) -> str:
        text = re.sub(r'[。]+', '。', text)
        text = re.sub(r'[,，]+', '，', text)
        text = re.sub(r'[!！]+', '！', text)
        text = re.sub(r'[?？]+', '？', text)
        text = re.sub(r'[：]+', '：', text)
        text = re.sub(r'[；]+', '；', text)
        text = re.sub(r'[、]+', '、', text)
        text = re.sub(r'[\s]+', ' ', text)
        return text.strip()

    def _merge_continuous_chinese(self, text: str) -> str:
        return re.sub(r'([\u4e00-\u9fff])\s+([\u4e00-\u9fff])', r'\1\2', text)

    def _split_words(self, text: str) -> List[str]:
        chinese_pattern = re.compile(r'[\u4e00-\u9fff\u3400-\u4dbf]+')
        words = []
        last_end = 0
        for match in chinese_pattern.finditer(text):
            if match.start() > last_end:
                gap = text[last_end:match.start()].strip()
                if gap:
                    gap_words = gap.split()
                    words.extend([w for w in gap_words if w])
            words.append(match.group())
            last_end = match.end()
        if last_end < len(text):
            gap = text[last_end:].strip()
            if gap:
                gap_words = gap.split()
                words.extend([w for w in gap_words if w])
        return words

    def _filter_noise(self, words: List[str]) -> List[str]:
        return [w for w in words if not self._is_noise_word(w)]

    def clean(self, text: str) -> str:
        if not text:
            return ""
        text = self._normalize_punctuation(text)
        text = self._clean_text_chars(text)
        text = self._merge_continuous_chinese(text)
        words = self._split_words(text)
        words = self._filter_noise(words)
        return ' '.join(words)

    def clean_batch(self, texts: List[str]) -> List[str]:
        result = []
        for t in texts:
            if t and t.strip():
                cleaned = self.clean(t)
                if cleaned:
                    result.append(cleaned)
        return result

    def get_clean_stats(self, original: str, cleaned: str) -> dict:
        original_len = len(original)
        cleaned_len = len(cleaned)
        removed = original_len - cleaned_len
        removed_ratio = (removed / original_len * 100) if original_len > 0 else 0
        return {
            "original_length": original_len,
            "cleaned_length": cleaned_len,
            "removed_chars": removed,
            "removed_ratio": round(removed_ratio, 2),
        }


class OcrQualityChecker:
    def __init__(
        self,
        min_chinese_ratio: float = 0.3,
        min_chinese_count: int = 5,
        min_text_length: int = 10,
    ):
        self.min_chinese_ratio = min_chinese_ratio
        self.min_chinese_count = min_chinese_count
        self.min_text_length = min_text_length
        self.washer = OcrTextWasher(min_chinese_ratio=min_chinese_ratio)

    def check_single(self, original: str, filename: str = "") -> OcrQualityResult:
        washed = self.washer.clean(original)
        chinese_ratio = self.washer._count_chinese_ratio(washed)
        chinese_count = self.washer._count_chinese(washed)
        text_length = len(washed)

        result = OcrQualityResult(
            file=filename,
            original=original[:100] if len(original) > 100 else original,
            washed=washed,
            chinese_ratio=chinese_ratio,
            chinese_count=chinese_count,
            is_usable=True,
        )

        if chinese_ratio < self.min_chinese_ratio:
            result.is_usable = False
            result.reject_reason = f"中文比例{chinese_ratio:.0%}<{self.min_chinese_ratio:.0%}"
        elif chinese_count < self.min_chinese_count:
            result.is_usable = False
            result.reject_reason = f"中文字数{chinese_count}<{self.min_chinese_count}"
        elif text_length < self.min_text_length:
            result.is_usable = False
            result.reject_reason = f"文本长度{text_length}<{self.min_text_length}"

        return result

    def check_batch(self, texts: List[dict]) -> dict:
        results = []
        usable_texts = []
        rejected_count = 0

        for item in texts:
            filename = item.get('file', '')
            original = item.get('original', '')
            result = self.check_single(original, filename)
            results.append({
                'file': result.file,
                'original': result.original,
                'washed': result.washed,
                'chinese_ratio': round(result.chinese_ratio, 2),
                'chinese_count': result.chinese_count,
                'is_usable': result.is_usable,
                'reject_reason': result.reject_reason,
            })
            if result.is_usable:
                usable_texts.append(result.washed)
            else:
                rejected_count += 1

        total = len(results)
        usable_count = len(usable_texts)
        combined_text = ' '.join(usable_texts) if usable_texts else ''

        return {
            'total_images': total,
            'usable_count': usable_count,
            'rejected_count': rejected_count,
            'usable_ratio': round(usable_count / total * 100, 1) if total > 0 else 0,
            'combined_text': combined_text,
            'combined_length': len(combined_text),
            'is_qualified': usable_count > 0 and len(combined_text) >= 30,
            'results': results,
        }


def wash_ocr_text(text: str, remove_english: bool = True, min_chinese_ratio: float = 0.3) -> str:
    washer = OcrTextWasher(remove_english=remove_english, min_chinese_ratio=min_chinese_ratio)
    return washer.clean(text)


def wash_ocr_texts(texts: List[str], remove_english: bool = True, min_chinese_ratio: float = 0.3) -> List[str]:
    washer = OcrTextWasher(remove_english=remove_english, min_chinese_ratio=min_chinese_ratio)
    return washer.clean_batch(texts)
