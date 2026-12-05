"""Bounded, data-only document exchange, independent of local file identities."""

import copy
import json
import unicodedata

from app_version import DRAFT_SCHEMA_VERSION, __version__

FORMAT = 'pboc-draft'
VERSION = 1
MAX_BYTES = 8 * 1024 * 1024
MAX_CELLS = 100_000
MAX_LINES = 10_000


def _text(value, limit, label, empty=True, allow_tab=False):
    if (not isinstance(value, str) or len(value) > limit
            or (not value and not empty)
            or any(unicodedata.category(ch) in ('Cc', 'Cf')
                   and not (allow_tab and ch == '\t') for ch in value)):
        raise ValueError(f'{label}格式无效或过长')
    return value


def normalize_author(value):
    return _text(value, 80, '署名').strip()


def _document(data):
    if not isinstance(data, dict):
        raise ValueError('文稿内容格式无效')
    version = data.get('schema_version', DRAFT_SCHEMA_VERSION)
    if type(version) is not int or not 1 <= version <= DRAFT_SCHEMA_VERSION:
        raise ValueError('文稿格式版本不受支持，请更新软件')
    name = _text(data.get('name', '未命名文稿'), 160, '文稿名称', False).strip() or '未命名文稿'
    buffer, infos = data.get('buffer'), data.get('cell_info')
    if (not isinstance(buffer, list) or not 1 <= len(buffer) <= MAX_LINES
            or not isinstance(infos, list) or len(infos) != len(buffer)):
        raise ValueError('正文与音标数据不匹配')
    clean_buffer, clean_infos, count = [], [], 0
    for chars, row in zip(buffer, infos):
        if not isinstance(chars, list) or not isinstance(row, list) or len(chars) != len(row):
            raise ValueError('正文与音标位置不匹配')
        count += len(chars)
        if count > MAX_CELLS:
            raise ValueError('文稿过长，单份最多 100000 字符')
        clean_row = []
        for char, info in zip(chars, row):
            if (not isinstance(char, str) or len(char) != 1 or char in '\r\n\x00'
                    or not isinstance(info, dict)):
                raise ValueError('文稿字符或读音数据无效')
            selected = info.get('selected', 'none')
            if selected not in ('none', 'manual', 'global', 'global_recent'):
                raise ValueError('读音选择状态无效')
            manual = _text(info.get('manual_phonetic', ''), 128, '手动音标')
            if any(ch.isspace() for ch in manual):
                raise ValueError('手动音标不能包含空格或换行')
            revision = info.get('data_revision')
            if revision is not None:
                revision = _text(revision, 64, '数据版本')
            clean_row.append({
                'phonetic': _text(info.get('phonetic', char), 512, '音标', allow_tab=char == '\t'),
                'manual_phonetic': manual,
                'is_poly': bool(info.get('is_poly')),
                'selected': selected,
                'manual_hl': bool(info.get('manual_hl')),
                'data_revision': revision,
                'update_reviews': {},
            })
        clean_buffer.append(list(chars))
        clean_infos.append(clean_row)
    options = data.get('dialect_options')
    if options is not None:
        if not isinstance(options, dict) or len(options) > 1000:
            raise ValueError('文稿音变设置无效')
        options = copy.deepcopy(options)
        for key, value in options.items():
            _text(key, 128, '音变选项名', False)
            if type(value) is not bool:
                _text(value, 128, '音变选项值')
    mode = data.get('dialect_options_mode', 'scheme')
    if mode not in ('scheme', 'masters', 'all'):
        raise ValueError('文稿音变模式无效')
    return {
        'schema_version': DRAFT_SCHEMA_VERSION, 'app_version': __version__,
        'name': name, 'buffer': clean_buffer, 'cell_info': clean_infos,
        'preview': ''.join(ch for row in clean_buffer for ch in row)[:30],
        'manually_completed': bool(data.get('manually_completed')),
        'dialect_options': options, 'dialect_options_mode': mode,
        'editor_state': {'cursor': [0, 0], 'selection': None, 'scroll_top': 0},
    }


def make_exchange(data, author):
    package = {'format': FORMAT, 'version': VERSION, 'author': normalize_author(author),
               'app_version': __version__, 'document': _document(data)}
    text = json.dumps(package, ensure_ascii=False, indent=1, allow_nan=False) + '\n'
    if len(text.encode('utf-8')) > MAX_BYTES:
        raise ValueError('文稿文件超过 8 MB，请分篇导出')
    return text


def parse_exchange(text):
    if not isinstance(text, str) or len(text) > MAX_BYTES or len(text.encode('utf-8')) > MAX_BYTES:
        raise ValueError('文稿文件超过 8 MB 或格式无效')
    try:
        package = json.loads(text.lstrip('\ufeff'))
    except (ValueError, RecursionError) as exc:
        raise ValueError('无法读取文稿文件，请选择导出的 PBOC 文稿文件') from exc
    if not isinstance(package, dict) or package.get('format') != FORMAT:
        raise ValueError('不是 PBOC 文稿文件，不能作为文稿导入')
    if type(package.get('version')) is not int or package['version'] != VERSION:
        raise ValueError('文稿交换格式版本不受支持，请更新软件')
    data = _document(package.get('document'))
    data['source_author'] = normalize_author(package.get('author', ''))
    return data
