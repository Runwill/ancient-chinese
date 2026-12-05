"""PBOC syllable parsing utilities."""

from dataclasses import dataclass
import unicodedata
from typing import Dict, Iterable, List, Mapping, Tuple


DEFAULT_TONE_ORDER = ['ps', 'ts', 'ks', 'ʔs', 'ʔ', 's', 'p', 't', 'k', 'h']
DEFAULT_CODA_ORDER = ['w', 'm', 'j', 'r', 'n', 'ŋ']
DEFAULT_NUCLEUS_ORDER = ['a', 'A', 'e', 'o', 'ə', 'i', 'u']
DEFAULT_ONSET_ORDER = [
    'tsh', 'ts', 'dz', 'st', 's', 'th', 't', 'd', 'ph', 'p', 'b',
    'kh', 'k', 'g', 'm̥', 'm', 'n̥', 'n', 'r̥', 'r', 'C.r', 'l̥',
    'l', 'ŋ̊', 'ŋ', 'ʔ', 'h', 'ẘ', 'w',
]
DEFAULT_GLIDE_ORDER = ['r', 'ˤr', 'lˤ', 'l', 'wˤ', 'w', 'j̊', 'j', 'ˤ']


@dataclass(frozen=True)
class NocmSyllable:
    """Parsed PBOC syllable components."""

    original: str
    onset: str = ''
    glide: str = ''
    residual: str = ''
    nucleus: str = ''
    coda: str = ''
    tone: str = ''
    tone_contour: str = ''


def apply_replacements(text: str, replacements: Iterable[Tuple[str, str]]) -> str:
    """Apply ordered literal replacement pairs."""
    for old, new in replacements:
        text = text.replace(old, new)
    return text


def resolve_rule_lookup(lookup, scheme: Dict = None) -> str:
    """Resolve a rule lookup string or map-concatenation expression."""
    if lookup is None:
        return ''
    if isinstance(lookup, dict) and lookup.get('type') == 'map_concat':
        maps = (scheme or {}).get('maps', {})
        field = lookup.get('field', 'target')
        parts = lookup.get('parts', [])
        resolved = []
        for part in parts:
            section = key = ''
            if isinstance(part, dict):
                section = str(part.get('section', ''))
                key = str(part.get('key', ''))
            elif isinstance(part, (list, tuple)) and len(part) >= 2:
                section = str(part[0])
                key = str(part[1])
            if not section or not key:
                continue
            if field == 'source':
                resolved.append(key)
            else:
                resolved.append(str(maps.get(section, {}).get(key, key)))
        return ''.join(resolved)
    return str(lookup)


def replacement_pairs(
        replacements: Iterable, scheme: Dict = None) -> List[Tuple[str, str]]:
    """Normalize legacy and structured replacement rules into literal pairs."""
    pairs = []
    for item in replacements or []:
        if isinstance(item, dict):
            old = item.get('find', item.get('old', ''))
            new = item.get('replace', item.get('new', ''))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            old, new = item[0], item[1]
        else:
            continue
        old = resolve_rule_lookup(old, scheme)
        if old == '':
            continue
        pairs.append((old, '' if new is None else str(new)))
    return pairs


def _ordered_keys(source: Mapping[str, str], order: Iterable[str] = None) -> List[str]:
    if order:
        keys = [key for key in order if key in source]
        keys.extend(key for key in source if key not in keys)
        return keys
    return list(source.keys())


def mapping_pairs(source: Mapping[str, str], order: Iterable[str] = None):
    """Return mapping pairs in the same explicit or table order shown by the editor."""
    return [(key, source[key]) for key in _ordered_keys(source, order)]


def consume_suffix(text: str, source: Mapping[str, str], order: Iterable[str] = None):
    """Consume a suffix according to the explicit or mapping-table order."""
    for key in _ordered_keys(source, order):
        if key and text.endswith(key):
            return text[:-len(key)], key
    return text, ''


def consume_prefix(text: str, source: Mapping[str, str], order: Iterable[str] = None):
    """Consume a prefix according to the explicit or mapping-table order."""
    for key in _ordered_keys(source, order):
        if key and text.startswith(key):
            return text[len(key):], key
    return text, ''


def consume_tone_mark(text: str, maps: Dict, order: Iterable[str] = None):
    """Read a configured combining tone even when a coda follows the vowel.

    Unconfigured marks and ambiguous multiple marks are left untouched. Only
    accented nuclei are decomposed, never consonants such as ẘ or č.
    """
    marks = [key for key in _ordered_keys(maps.get('tone', {}), order)
             if len(key) == 1 and unicodedata.combining(key)]
    if not marks:
        return text, ''
    nuclei = maps.get('nucleus', {})
    normalized = []
    for char in text:
        decomposed = unicodedata.normalize('NFD', char)
        if (len(decomposed) == 2 and decomposed[0] in nuclei
                and decomposed[1] in marks):
            normalized.append(decomposed)
        else:
            normalized.append(char)
    normalized = ''.join(normalized)
    found = [(index, char) for index, char in enumerate(normalized)
             if char in marks]
    if len(found) != 1:
        return text, ''
    index, tone = found[0]
    return normalized[:index] + normalized[index + 1:], tone


def parse_syllable(token: str, scheme: Dict = None) -> NocmSyllable:
    """Parse one PBOC token into phonological components."""
    scheme = scheme or {}
    maps = scheme.get('maps', {})
    parse_order = scheme.get('parse_order', {})
    rules = scheme.get('rules', {})

    text = apply_replacements(token, replacement_pairs(
        rules.get('pre_normalize', []), scheme))

    text, tone = consume_tone_mark(text, maps, parse_order.get('tone'))
    if not tone:
        text, tone = consume_suffix(
            text, maps.get('tone', {}), parse_order.get('tone'))
    # IPA pitch letters follow the complete syllable, including a stop ending.
    # Keep them separate so lɑk˦ still parses/maps the legacy k tone slot.
    # Full combined keys (e.g. k˦) still win if placed first by the user.
    tone_contour = ''
    if tone and all(char in '˥˦˧˨˩' for char in tone):
        tone_contour = tone
        segmental_tones = {key: value for key, value in maps.get('tone', {}).items()
                           if not all(char in '˥˦˧˨˩' for char in key)}
        text, tone = consume_suffix(text, segmental_tones, parse_order.get('tone'))
    text, coda = consume_suffix(
        text, maps.get('coda', {}), parse_order.get('coda'))
    text, onset = consume_prefix(
        text, maps.get('onset', {}), parse_order.get('onset'))
    text, glide = consume_prefix(
        text, maps.get('glide', {}), parse_order.get('glide'))

    text = apply_replacements(text, replacement_pairs(
        rules.get('residual_preprocess', []), scheme))
    # IPA can place pharyngealization after the nucleus (kiˤŋ). Represent it
    # in the existing modifier/glide slot without treating it as a vowel.
    if (not glide and 'ˤ' in maps.get('glide', {})
            and text.endswith('ˤ')
            and text[:-1] in maps.get('nucleus', {})):
        text, glide = text[:-1], 'ˤ'
    text, nucleus = consume_suffix(
        text, maps.get('nucleus', {}), parse_order.get('nucleus'))

    return NocmSyllable(
        original=token,
        onset=onset,
        glide=glide,
        residual=text,
        nucleus=nucleus,
        coda=coda,
        tone=tone,
        tone_contour=tone_contour,
    )
