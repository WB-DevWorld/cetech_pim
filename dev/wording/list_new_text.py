"""List the on-screen text added between two commits, one line per string, for a wording review.

    python dev/wording/list_new_text.py v0.12.0 HEAD

Run from the repository root before a release and read every line against the wording rules in
CLAUDE.md (rule 12). It finds text; it does not judge it.
"""

import re
import subprocess
import sys

BASE, HEAD = sys.argv[1], sys.argv[2]
diff = subprocess.run(
	["git", "diff", BASE, HEAD, "--", "cetech_pim", ":(exclude)cetech_pim/tests"],
	capture_output=True,
	text=True,
	encoding="utf-8",
).stdout

LITERAL = re.compile(r'"((?:[^"\\]|\\.)*)"')
current, seen, found = None, set(), []
pending_file, pending = None, ""


def flush():
	global pending, pending_file
	text = pending.strip()
	if (
		text
		and text not in seen
		and len(text) >= 18
		and text.count(" ") >= 2
		and not text.startswith(("select ", "insert ", "update "))
	):
		seen.add(text)
		found.append((pending_file, text))
	pending, pending_file = "", None


for line in diff.splitlines():
	if line.startswith("+++ b/"):
		flush()
		current = line[6:].split("/")[-1]
		continue
	if not line.startswith("+") or line.startswith("+++"):
		flush()
		continue
	body = line[1:].strip()
	if (
		not current
		or not current.endswith((".py", ".js", ".json"))
		or body.startswith(("#", "//", "*", '"""'))
	):
		flush()
		continue
	literals = LITERAL.findall(body)
	# A line that is only a string (with + or ,) continues the string above it.
	only_string = bool(literals) and re.fullmatch(r'[\s+(]*"(?:[^"\\]|\\.)*"[\s+,)]*', body) is not None
	if literals and only_string and pending:
		pending += literals[0]
		continue
	flush()
	if literals:
		pending, pending_file = max(literals, key=len), current

flush()
print(len(found), "strings")
for name, text in found:
	print(f"[{name}] {text}")
