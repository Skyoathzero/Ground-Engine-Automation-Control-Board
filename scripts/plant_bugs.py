#!/usr/bin/env python3
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

COMPILER = ["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-fsyntax-only"]
LAW_IN_ASSERT = re.compile(r'"law \w+ (\w+)"')
MISSING_COMPILER_EXIT = 3


def read_mutations(path):
    mutations = []
    for block in path.read_text().split("\n\n"):
        lines = [line for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        fields = {"name": None, "detects": None, "old": None, "new": None}
        for line in lines:
            if line.startswith("mutation "):
                fields["name"] = line[len("mutation "):].strip()
            elif line.startswith("detects "):
                fields["detects"] = line[len("detects "):].strip()
            elif line.startswith("- "):
                fields["old"] = line[2:].strip()
            elif line.startswith("+ "):
                fields["new"] = line[2:].strip()
        missing = [key for key, value in fields.items() if value is None]
        if missing:
            sys.exit("%s: a mutation lacks %s" % (path, ", ".join(missing)))
        mutations.append(fields)
    return mutations


def compile_errors(sources, target):
    result = subprocess.run(COMPILER + [str(sources / target)], capture_output=True, text=True)
    return result.returncode, result.stderr


def plant(sources, mutation):
    holders = []
    for source in sorted(sources.iterdir()):
        lines = source.read_text().splitlines(keepends=True)
        places = [index for index, line in enumerate(lines) if line.strip() == mutation["old"]]
        holders.extend((source, lines, index) for index in places)
    if len(holders) != 1:
        return "the line to change occurs %d times, expected once" % len(holders)
    source, lines, index = holders[0]
    indent = lines[index][:len(lines[index]) - len(lines[index].lstrip())]
    lines[index] = indent + mutation["new"] + "\n"
    source.write_text("".join(lines))
    return None


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: plant_bugs.py <file.mutations> <source dir> <file that holds the laws>")
    if shutil.which(COMPILER[0]) is None:
        print("UNAVAILABLE %s is not installed" % COMPILER[0])
        sys.exit(MISSING_COMPILER_EXIT)
    mutations_path = pathlib.Path(sys.argv[1])
    sources = pathlib.Path(sys.argv[2])
    target = sys.argv[3]
    laws = set(LAW_IN_ASSERT.findall((sources / target).read_text()))
    code, errors = compile_errors(sources, target)
    if code != 0:
        print("FAIL the unchanged code does not compile")
        print(errors)
        sys.exit(1)
    mutations = read_mutations(mutations_path)
    detected = 0
    for mutation in mutations:
        with tempfile.TemporaryDirectory() as scratch:
            copy = pathlib.Path(scratch) / "src"
            shutil.copytree(sources, copy)
            problem = plant(copy, mutation)
            if problem is None:
                code, errors = compile_errors(copy, target)
                caught = code != 0 and mutation["detects"] in errors
                problem = None if caught else "the compiler did not report law %s" % mutation["detects"]
        if problem is None:
            detected += 1
            print("DETECTED %s (%s)" % (mutation["name"], mutation["detects"]))
        else:
            print("MISSED %s: %s" % (mutation["name"], problem))
    uncovered = sorted(laws - {mutation["detects"] for mutation in mutations})
    for law in uncovered:
        print("UNCOVERED %s has no planted bug" % law)
    print("SUMMARY %d of %d planted bugs detected, %d of %d laws covered" % (
        detected, len(mutations), len(laws) - len(uncovered), len(laws)))
    sys.exit(0 if detected == len(mutations) and not uncovered else 1)


main()
