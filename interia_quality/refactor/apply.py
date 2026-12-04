"""Insert docstring templates using original AST coordinates, then compile."""
import ast
import io
import json
from pathlib import Path
from .safe_files import project_file, replace_file, validate_content


def apply_docstring_suggestions(plan: dict):
    grouped = {}
    for item in plan.get('python', []):
        if item.get('type') == 'missing_docstring':
            grouped.setdefault(project_file(item['file']), []).append(item)
    prepared = []
    for path, items in grouped.items():
        original = path.read_bytes().decode('utf-8')
        tree = ast.parse(original)
        # Match Python's physical source lines, preserving their exact terminators.
        lines = io.StringIO(original, newline='').readlines()
        requested = {(item['lines'][0], item['function']) for item in items}
        insertions = []
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if (node.lineno, node.name) not in requested or ast.get_docstring(node) is not None:
                continue
            first = node.body[0]
            # Decorators belong to the first body statement.
            if isinstance(first, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and first.decorator_list:
                lineno = first.decorator_list[0].lineno
                column = first.col_offset
            else:
                lineno, column = first.lineno, first.col_offset
            line = lines[lineno - 1]
            prefix = line.encode('utf-8')[:column].decode('utf-8')
            offset = sum(map(len, lines[:lineno - 1])) + len(prefix)
            doc = '"""TODO: add docstring."""'
            # Inline suites stay inline; multiline bodies retain their indentation.
            preceding = lines[lineno - 2] if lineno > 1 else ''
            newline = line[len(line.rstrip('\r\n')):] or preceding[len(preceding.rstrip('\r\n')):] or '\n'
            addition = doc + ('; ' if prefix.strip() else newline + prefix)
            insertions.append((offset, addition))
        text = original
        for offset, addition in sorted(set(insertions), reverse=True):
            text = text[:offset] + addition + text[offset:]
        validate_content(path, text)
        if text != original:
            prepared.append((path, original, text))
    for path, original, text in prepared:
        replace_file(path, original, text, '.interia-refactor-backup')
        print(f'Added docstring templates in {path}')


def main():
    try:
        plan = json.loads(Path('refactor_plan.json').read_text(encoding='utf-8'))
        apply_docstring_suggestions(plan)
    except (OSError, ValueError, SyntaxError, KeyError, TypeError) as exc:
        print(f'Refactor failed: {exc}')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
