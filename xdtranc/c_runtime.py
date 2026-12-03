"""C runtime boundary policy for C++ -> Cangjie migration.

This module does not pretend that libc has a one-to-one Cangjie equivalent.
It classifies C runtime usage so the converter can either use a safe standard
library mapping, declare an explicit FFI boundary, or report the symbol as
unsupported instead of hallucinating an implementation.
"""
from __future__ import annotations

import re

# symbol -> (category, strategy, guidance)
BOUNDARIES = {
    'va_list': ('variadic', 'unsupported', 'C 可变参数状态无法直接映射；只能通过 FFI 包装或标记 unsupported。'),
    'va_start': ('variadic', 'unsupported', '可变参数遍历属于 ABI 边界；不要生成仓颉伪实现。'),
    'va_end': ('variadic', 'unsupported', '可变参数遍历属于 ABI 边界；不要生成仓颉伪实现。'),
    'va_arg': ('variadic', 'unsupported', '可变参数遍历属于 ABI 边界；不要生成仓颉伪实现。'),
    'vsnprintf': ('format', 'ffi', '保持格式串和可变参数语义，必须 FFI 包装或改写为类型安全格式化；否则 unsupported。'),
    'snprintf': ('format', 'ffi', '保持格式串和可变参数语义，必须 FFI 包装或改写为类型安全格式化；否则 unsupported。'),
    'sprintf': ('format', 'ffi', '缓冲区格式化需要 FFI 或安全的仓颉格式化替代，禁止直接翻译。'),
    'printf': ('stdio', 'direct', '输出到标准输出时可映射为 println；格式串必须显式翻译。'),
    'fprintf': ('stdio', 'ffi', 'FILE* 和格式串同时存在，优先 FFI 包装。'),
    'sscanf': ('format', 'ffi', '输入解析格式串需要 FFI 或显式解析器，不能假装等价。'),
    'FILE': ('file_io', 'ffi', 'C FILE* 句柄必须由 FFI 包装或替换为仓颉文件 API。'),
    'fopen': ('file_io', 'ffi', '优先映射到仓颉文件 API；无法保持模式/错误语义时使用 FFI。'),
    'fclose': ('file_io', 'ffi', '与 fopen 成对处理；优先仓颉文件 API，否则 FFI。'),
    'fread': ('file_io', 'ffi', '二进制读取涉及缓冲区所有权，必须显式包装。'),
    'fwrite': ('file_io', 'ffi', '二进制写入涉及缓冲区所有权，必须显式包装。'),
    'fseek': ('file_io', 'ffi', '文件定位语义需与仓颉 API 对齐，无法对齐时 FFI。'),
    'ftell': ('file_io', 'ffi', '文件定位语义需与仓颉 API 对齐，无法对齐时 FFI。'),
    'malloc': ('memory', 'ffi', '优先改为对象/数组；裸内存所有权无法证明时使用 FFI。'),
    'calloc': ('memory', 'ffi', '优先改为对象/数组；裸内存所有权无法证明时使用 FFI。'),
    'realloc': ('memory', 'ffi', '优先改为可变数组；裸内存所有权无法证明时使用 FFI。'),
    'free': ('memory', 'ffi', '必须与分配来源配对；无法证明所有权时标记 unsupported，不能生成伪释放。'),
    'memcpy': ('memory', 'direct', '长度和重叠语义可证明时映射为数组复制；否则 FFI。'),
    'memmove': ('memory', 'direct', '重叠语义可证明时映射为数组复制；否则 FFI。'),
    'memset': ('memory', 'direct', '可证明时映射为数组初始化；否则 FFI。'),
    'memcmp': ('memory', 'direct', '可证明时映射为数组比较；否则 FFI。'),
    'strlen': ('string', 'direct', '映射为 String/字节序列长度。'),
    'strcmp': ('string', 'direct', '映射为字符串比较，注意 NUL 语义。'),
    'strncmp': ('string', 'direct', '映射为有界字符串比较，注意 NUL 语义。'),
    'strcpy': ('string', 'ffi', '缓冲区复制涉及目标容量，禁止直接翻译；使用安全字符串 API 或 FFI。'),
    'strncpy': ('string', 'ffi', '固定长度和 NUL 填充语义必须显式保持。'),
    'strstr': ('string', 'direct', '映射为字符串查找。'),
    'strchr': ('string', 'direct', '映射为字符查找。'),
    'strrchr': ('string', 'direct', '映射为反向字符查找。'),
    'isspace': ('ctype', 'direct', '映射为字符分类函数，注意字节与 Unicode 差异。'),
    'isalpha': ('ctype', 'direct', '映射为字符分类函数，注意字节与 Unicode 差异。'),
    'isdigit': ('ctype', 'direct', '映射为字符分类函数，注意字节与 Unicode 差异。'),
    'isalnum': ('ctype', 'direct', '映射为字符分类函数，注意字节与 Unicode 差异。'),
    'tolower': ('ctype', 'direct', '映射为字符转换，注意只对 ASCII 字节成立。'),
    'toupper': ('ctype', 'direct', '映射为字符转换，注意只对 ASCII 字节成立。'),
    'errno': ('error', 'ffi', 'C errno 是线程局部全局状态，必须通过 FFI 或显式错误值替代。'),
    'strerror': ('error', 'ffi', '错误码转字符串需与仓颉错误模型对齐；否则 FFI。'),
    'exit': ('process', 'ffi', '进程退出需映射到仓颉运行时退出 API；否则 FFI。'),
    'abort': ('process', 'ffi', '异常终止需映射到仓颉运行时 API；否则 FFI。'),
    'stderr': ('stdio', 'ffi', '标准错误流需要显式 FFI 或仓颉运行时替代。'),
    'stdout': ('stdio', 'direct', '标准输出可映射为 println。'),
    'stdin': ('stdio', 'ffi', '标准输入需要显式读取 API 或 FFI。'),
}

_SYMBOL_RE = re.compile(r'\b(?:' + '|'.join(sorted((re.escape(s) for s in BOUNDARIES), key=len, reverse=True)) + r')\b')

def _strip_comments_and_strings(text: str) -> str:
    out = []
    i, n = 0, len(text)
    while i < n:
        if text.startswith('//', i):
            j = text.find('\n', i)
            if j < 0:
                break
            out.append('\n')
            i = j + 1
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            if j < 0:
                break
            out.append('\n' * text.count('\n', i, j + 2))
            i = j + 2
        elif text[i] in ('"', "'"):
            quote = text[i]
            out.append(' ')
            i += 1
            while i < n:
                if text[i] == '\\':
                    i += 2
                elif text[i] == quote:
                    i += 1
                    break
                else:
                    i += 1
        else:
            out.append(text[i])
            i += 1
    return ''.join(out)

def detect(text: str):
    """Return unique C runtime symbols with first-line evidence."""
    clean = _strip_comments_and_strings(text)
    found = {}
    for number, line in enumerate(clean.splitlines(), 1):
        for match in _SYMBOL_RE.finditer(line):
            symbol = match.group(0)
            if symbol not in found:
                category, strategy, guidance = BOUNDARIES[symbol]
                found[symbol] = {
                    'symbol': symbol,
                    'category': category,
                    'strategy': strategy,
                    'guidance': guidance,
                    'line': number,
                }
    return list(found.values())

def summarize(detections):
    groups = {}
    for item in detections:
        key = (item['category'], item['strategy'])
        group = groups.setdefault(key, {'category': item['category'], 'strategy': item['strategy'], 'symbols': [], 'lines': []})
        group['symbols'].append(item['symbol'])
        group['lines'].append(item['line'])
    return list(groups.values())

def prompt_block(detections):
    if not detections:
        return ''
    rows = '\n'.join(
        f"- {item['symbol']} ({item['category']}/{item['strategy']}): {item['guidance']}"
        for item in detections
    )
    return (
        'C 运行时 FFI 边界策略（必须遵守）：\n'
        '- `direct`：可证明等价时使用仓颉标准库映射。\n'
        '- `ffi`：必须显式声明/包装 C 运行时调用，保持参数、所有权和错误语义。\n'
        '- `unsupported`：不要生成伪实现；写入 unsupported 并说明 ABI/可变参数/所有权原因。\n'
        '本片段检测到：\n' + rows + '\n'
    )
