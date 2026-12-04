"""Apply basic docstring suggestions from the local refactor plan."""

import ast
import json
from collections import defaultdict
from pathlib import Path

from ._files import project_file, replace_file


def apply_docstring_suggestions(plan: dict) -> int:
    root = Path.cwd().resolve()
    files = defaultdict(set)
    failed = False
    for item in plan.get("python", []):
        if not isinstance(item, dict):
            failed = True
            continue
        if item.get("type") != "missing_docstring":
            continue
        try:
            path = project_file(item["file"], root)
            name, line = item["function"], item["lines"][0]
            if path.suffix != ".py" or not isinstance(name, str) or type(line) is not int:
                raise ValueError("Invalid Python suggestion")
            files[path].add((name, line))
        except (KeyError, IndexError, TypeError, OSError, RuntimeError, ValueError) as error:
            print(f"⚠️ Refactor suggestion rejected: {error}")
            failed = True

    for path, suggestions in files.items():
        try:
            original = path.read_bytes()
            source = original.decode("utf-8")
            lines = source.splitlines(keepends=True)
            insertions = []
            for node in ast.walk(ast.parse(source)):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if (node.name, node.lineno) not in suggestions or ast.get_docstring(node) is not None:
                    continue
                first = node.body[0]
                decorators = getattr(first, "decorator_list", [])
                index = min([first.lineno, *(item.lineno for item in decorators)]) - 1
                indentation = lines[index][:len(lines[index]) - len(lines[index].lstrip(" \t"))]
                inline_body = index + 1 == first.lineno and first.col_offset != len(indentation)
                if inline_body or not indentation or index == node.lineno - 1:
                    print(f"ℹ️ Skipped one-line function {node.name} in {path.name}.")
                    continue
                newline = "\r\n" if lines[index].endswith("\r\n") else "\n"
                docstring = f"TODO: add docstring. ({path.stem}.{node.name})"
                insertions.append((index, indentation + repr(docstring) + newline))

            for index, content in sorted(insertions, reverse=True):
                lines.insert(index, content)
            if insertions:
                updated = "".join(lines)
                compile(updated, str(path), "exec")
                replace_file(path, original, updated.encode("utf-8"))
                print(f"✨ Added {len(insertions)} docstring template(s) to {path.name}.")
        except (SyntaxError, UnicodeError, OSError, ValueError) as error:
            print(f"⚠️ Could not refactor {path.name}: {error}")
            failed = True
    return int(failed)


def main() -> int:
    try:
        plan = json.loads(Path("refactor_plan.json").read_text(encoding="utf-8"))
        if not isinstance(plan, dict) or not isinstance(plan.get("python", []), list):
            raise ValueError("Invalid refactor plan")
    except (OSError, UnicodeError, ValueError) as error:
        print(f"❌ Could not load refactor_plan.json: {error}")
        return 1
    return apply_docstring_suggestions(plan)


if __name__ == "__main__":
    raise SystemExit(main())
