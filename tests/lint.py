"""Find names a module uses but never defines or imports.   python tests/lint.py

A small stand-in for a linter, with no dependencies. It reads every .py file in the
project and reports
  * each global name that is neither built in, imported nor assigned in that module;
  * each local variable or parameter that hides a module imported at the top of the file
    (inside that function the module would no longer be reachable).
  * each module imported at the top of a file and never used.
Prints "ALL OK" when there are none.
"""
import ast
import builtins
import glob
import os
import symtable
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def module_names(tree):
    names = set(dir(builtins)) | {"__file__", "__name__", "__doc__"}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add((alias.asname or alias.name).split(".")[0])
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        for target in ast.walk(node) if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.For,
                                                           ast.With, ast.If, ast.Try)) else ():
            if isinstance(target, ast.Name) and isinstance(target.ctx, ast.Store):
                names.add(target.id)
    return names


def undefined(path):
    with open(path, encoding="utf-8") as f:
        source = f.read()
    tree = ast.parse(source)
    known = module_names(tree)
    # names that theme.apply_theme() creates at run time
    if os.path.basename(path) == "theme.py":
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg and node.arg.isupper():
                known.add(node.arg)
    missing = set()
    modules = set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules.update((alias.asname or alias.name).split(".")[0] for alias in node.names)

    def walk(table):
        for symbol in table.get_symbols():
            if table.get_type() == "function" and symbol.get_name() in modules and                     (symbol.is_parameter() or (symbol.is_local() and symbol.is_assigned())):
                missing.add("%s (hidden by a local in %s)" % (symbol.get_name(), table.get_name()))
            if symbol.is_referenced() and symbol.get_name() not in known:
                top = table.get_type() == "module"
                if (top and not symbol.is_assigned()) or (not top and symbol.is_global()):
                    missing.add(symbol.get_name())
        for child in table.get_children():
            walk(child)

    walk(symtable.symtable(source, path, "exec"))
    used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    if os.path.basename(path) != "__init__.py":
        missing.update("%s (imported but never used)" % name for name in modules - used)
    return sorted(missing)


def main():
    bad = 0
    files = glob.glob(os.path.join(REPO, "*.py")) + glob.glob(os.path.join(REPO, "*", "*.py"))
    for path in sorted(files):
        for name in undefined(path):
            print("%s: %s" % (os.path.relpath(path, REPO), name if "(" in name else name + " is not defined"))
            bad += 1
    print("ALL OK" if not bad else "%d problem(s)" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
