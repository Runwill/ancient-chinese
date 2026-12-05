"""Parse occurrence-specific 字(音标) input without modifying draft text."""

import re
import unicodedata

from constants import find_bracket_ranges, in_bracket


MAX_IMPORT_CHARS = 250_000
MAX_IMPORT_ITEMS = 10_000


def is_han(char):
    code = ord(char)
    return (char == '〇' or 0x3400 <= code <= 0x4DBF
            or 0x4E00 <= code <= 0x9FFF or 0xF900 <= code <= 0xFAFF
            or 0x20000 <= code <= 0x323AF)


def validate_phonetic(value, allow_empty=False):
    if not isinstance(value, str):
        raise ValueError('请输入音标文本')
    value = value.strip()
    if ((not value and not allow_empty) or len(value) > 128
            or any(ch.isspace() or unicodedata.category(ch) in ('Cc', 'Cf')
                   for ch in value)):
        raise ValueError('请输入单个字的音标，不含空格或换行，最多 128 个字符')
    return value


def parse_annotated_phonetics(text):
    """Require annotations for every Han character; tolerate prose punctuation.

    Backslash, slash and whitespace inside parentheses separate alternatives.
    Square-bracket control text outside annotations is ignored. No traditional /
    simplified normalization is performed: a mismatch must be reviewed.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError('请粘贴“字(音标)”格式的文本')
    if len(text) > MAX_IMPORT_CHARS:
        raise ValueError('输入过长，请分次处理（最多 250000 个字符）')
    result = []
    index = 0
    depth = 0
    while index < len(text):
        char = text[index]
        if char == '[':
            depth += 1
            index += 1
            continue
        if depth:
            if char == ']':
                depth -= 1
            index += 1
            continue
        if is_han(char):
            start = index
            index += 1
            while index < len(text) and text[index].isspace():
                index += 1
            if index >= len(text) or text[index] not in '(（':
                raise ValueError(f'第 {len(result) + 1} 字“{char}”后缺少括号音标')
            closing = ')' if text[index] == '(' else '）'
            end = text.find(closing, index + 1)
            if end < 0:
                raise ValueError(f'“{char}”的音标括号未闭合')
            content = text[index + 1:end]
            candidates = []
            for part in re.split(r'[\\/\s]+', content.strip()):
                if not part:
                    continue
                value = validate_phonetic(part)
                if any(is_han(ch) or ch in '(（)）' for ch in value):
                    raise ValueError(f'“{char}”的括号内包含非音标内容')
                if value not in candidates:
                    candidates.append(value)
            if not candidates:
                raise ValueError(f'“{char}”的音标为空')
            result.append({'char': char, 'candidates': candidates,
                           'source_offset': start})
            if len(result) > MAX_IMPORT_ITEMS:
                raise ValueError('单次最多替换 10000 个字')
            index = end + 1
            continue
        if (not char.isspace() and char != '\\'
                and not unicodedata.category(char).startswith('P')):
            raise ValueError(f'第 {index + 1} 个字符“{char}”不符合“字(音标)”格式')
        index += 1
    if depth:
        raise ValueError('方括号控制内容未闭合')
    if not result:
        raise ValueError('没有找到“字(音标)”条目')
    return result


def match_draft_phonetics(text, buffer):
    """Match the full non-bracket Han sequence, not a character-to-reading dict."""
    entries = parse_annotated_phonetics(text)
    positions = []
    for li, chars in enumerate(buffer):
        brackets = find_bracket_ranges(chars)
        positions.extend((li, ci, char) for ci, char in enumerate(chars)
                         if is_han(char) and not in_bracket(ci, brackets))
    for index, (entry, (li, ci, char)) in enumerate(zip(entries, positions)):
        if entry['char'] != char:
            raise ValueError(f'第 {index + 1} 字不匹配：输入为“{entry["char"]}”，'
                             f'文稿第 {li + 1} 行第 {ci + 1} 字为“{char}”。'
                             '请核对文字（含繁简、异体字），正文不会自动替换')
    if len(entries) != len(positions):
        raise ValueError(f'字数不匹配：输入 {len(entries)} 字，文稿 {len(positions)} 字。'
                         '请粘贴整篇文稿对应的标音文本；标点、换行和方括号内容不计入')
    return [dict(entry, line=li, column=ci)
            for entry, (li, ci, _char) in zip(entries, positions)]
