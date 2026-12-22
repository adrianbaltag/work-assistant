"""The three guards door.py runs before a tool call (redesign M4). Each returns "" = allowed, else one plain sentence
that says what to do instead.

    force_push(command)          a git push with --force, -f, --force-with-lease or +branch
    adds_all(command)            git add . / -A / --all / *, and git commit -a: every file at once
    secret_in_brain(event, brain)  a secret-shaped value a Write, an Edit or a shell command puts into the brain

Only real commands count: a git word inside quotes or a heredoc (`git commit -m "no git push -f"`) is text, and
`echo git push -f` runs echo. Moved from the old gate_git.py and gate_edit.py, same reading of a command.
Standard library only, plus second_brain.find_secret (door.py puts the Work Assistant folder on the path).
"""
import os
import posixpath
import re
import shlex
from pathlib import Path

FORCE_FLAGS = ("--force", "--force-with-lease", "--force-if-includes")
ADD_ALL = {".", "./", "./*", "-A", "--all", "*"}
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
COMMIT_VALUE_LETTERS = "mFcCt"  # a short commit flag whose value follows: -m <msg>, -F <file>, ...
COMMIT_VALUE_OPTIONS = {"--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author",
                        "--date", "--fixup", "--squash", "--trailer", "--cleanup"}
PREFIX_WORDS = {"sudo", "command", "exec", "time", "env", "nohup"}
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([\w-]+)\1")
ANY_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([\w-]+)\1")               # the plain reading: `<<<` counts too
ASSIGNMENT = re.compile(r"^\w+=")
PS_ASSIGNMENT = re.compile(r"^\s*(?:\[[^$=]*\]\s*)?\$[^\s=+]+\s*\+?=\s*")    # $out = , [string] $out = , $all +=
SHELL_MARKS = ("&&", "||", ";", "|", "&", "\n")  # where one command line splits into the commands it runs
SHELL_TOOLS = ("Bash", "PowerShell")    # on Windows, Claude can have either one, or both
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
HOME_WORDS = ("~", "$home", "${home}", "$env:userprofile", "${env:userprofile}",
              "%userprofile%")   # the home folder in a command, casefolded

FORCE_PUSH = ("A force push rewrites history, so it is refused: push without --force, -f or +branch, and if the "
              "history must change, ask the user to do it by hand.")
ADD_ALL_TEXT = ("Adding every file at once is refused, because a file with logins or data could slip in: name the "
                "files one by one instead, for example git add app.py tests/test_app.py.")
SECRET_TEXT = ("This puts {kind} into the second brain, so it is refused: write a placeholder such as <ask the lead> "
               "or $TOKEN instead, and keep the real value in an environment variable.")


# ---------- reading a command ----------

PS_TEXT_BLOCK = re.compile(r"@(['\"])[ \t]*\r?\n.*?\n\1@", re.S)    # @' ... '@ over several lines: text, not commands


def step_into(stack, char, after):
    """Keep `stack` true for one unescaped mark: the quotes and round brackets that are open here, the innermost
    last. Inside "..." only `$(` opens a bracket, and the quotes in it are quotes of their own."""
    inner = stack[-1] if stack else None
    if inner == "'":
        if char == "'":
            stack.pop()
    elif inner == '"':
        if char == '"':
            stack.pop()
        elif char == "$" and after == "(":
            stack.append("$")                                         # the `(` that comes next makes it a bracket
    elif inner == "$":
        stack[-1] = "("
    elif char in "'\"(":
        stack.append(char)
    elif char == ")" and inner == "(":
        stack.pop()


def starts_comment(command, i, stack, before=" \t\n;|&()", escape="\\"):
    """Is the `#` at i the start of a comment: outside quotes, at the start of a word (after one of `before`, and
    that one not escaped)?"""
    if command[i] != "#" or (stack and stack[-1] != "("):
        return False
    return i == 0 or (command[i - 1] in before and command[i - 2:i - 1] != escape)


def without_comments(command):
    """The Bash command without its `# comments`: an apostrophe or a bracket in one is text."""
    out, stack, i = [], [], 0
    while i < len(command):
        if starts_comment(command, i, stack):
            end = command.find("\n", i)
            i = len(command) if end < 0 else end
            continue
        size = 2 if command[i] == "\\" and stack[-1:] != ["'"] else 1      # an escaped mark is no mark
        if size == 1:
            step_into(stack, command[i], command[i + 1:i + 2])
        out.append(command[i:i + size])
        i += size
    return "".join(out)


def powershell_as_bash(command):
    """A PowerShell command line in the shape the code below reads. In PowerShell `\\` is a path mark and escapes
    nothing, a backtick escapes (at a line's end the command goes on), `""` inside "..." is a quote mark, `#` starts
    a comment, `<# ... #>` is one too, and `{ ... }` holds commands, but not in `${name}` or `@{0}`. It has no
    heredoc, so `<` is dropped."""
    command = PS_TEXT_BLOCK.sub("''", command.replace("\r\n", "\n"))
    out, stack, i = [], [], 0
    while i < len(command):
        char, after = command[i], command[i + 1:i + 2]
        quote = stack[-1] if stack and stack[-1] != "(" else None
        if char == "`" and quote != "'":
            out.append(" " if after == "\n" else "\\" + after if after in ("'", '"', ";", "|", "&", "`") else after)
            i += 2
            continue
        if quote == '"' and char == after == '"':
            out.append('\\"')
            i += 2
            continue
        if not quote and char in "$@" and after == "{":
            end = command.find("}", i)
            end = len(command) if end < 0 else end + 1
            out.append(command[i:end].replace("\\", "/"))
            i = end
            continue
        if not quote and char == "<" and after == "#":
            end = command.find("#>", i)
            out.append(" ")
            i = len(command) if end < 0 else end + 2
            continue
        if starts_comment(command, i, stack, " \t\n;|&(){}", "`"):
            end = command.find("\n", i)
            i = len(command) if end < 0 else end
            continue
        step_into(stack, char, after)
        if not quote and char in "{}":
            char = ";"
        out.append({"\\": "/", "<": ""}.get(char, char))
        i += 1
    return "".join(out)


def shell_command(event):
    """The command a shell tool is about to run, ready for force_push and adds_all. "" for another tool."""
    if event.get("tool_name") not in SHELL_TOOLS:
        return ""
    command = (event.get("tool_input") or {}).get("command") or ""
    return powershell_as_bash(command) if event["tool_name"] == "PowerShell" else command


def split_commands(command):
    """One command line split into the commands it runs, at SHELL_MARKS outside quotes only.
    A backslash outside single quotes escapes the next mark."""
    parts, current, quote, i = [], [], None, 0
    while i < len(command):
        char = command[i]
        if quote:
            if char == "\\" and quote == '"' and i + 1 < len(command):
                current.append(command[i:i + 2])
                i += 2
                continue
            if char == quote:
                quote = None
            current.append(char)
            i += 1
            continue
        if char in "'\"":
            quote = char
        elif char == "\\" and i + 1 < len(command):
            current.append(command[i:i + 2])
            i += 2
            continue
        mark = next((m for m in SHELL_MARKS if command.startswith(m, i)), None)
        if mark:
            parts.append("".join(current))
            current = []
            i += len(mark)
            continue
        current.append(char)
        i += 1
    parts.append("".join(current))
    return [part for part in parts if part.strip()]


def without_heredocs(command, mark=HEREDOC):
    """The command with each heredoc's body taken out: its lines are text, not commands."""
    kept, ending = [], None
    for line in command.split("\n"):
        if ending is not None:
            if line.strip() == ending:
                ending = None
            continue
        kept.append(line)
        found = mark.search(line)
        if found:
            ending = found.group(2)
    return "\n".join(kept)


def words_of(part):
    """The words of one command, quotes taken off. A quote left open: split at spaces."""
    try:
        return shlex.split(part)
    except ValueError:
        return part.split()


def command_words(part):
    """The words of one command, from the program it runs: `sudo`, `env`, `NAME=value` and PowerShell's `$out =` in
    front are dropped."""
    while PS_ASSIGNMENT.match(part):                                  # $a = $b = git ...
        part = PS_ASSIGNMENT.sub("", part)
    words = words_of(part)
    while words and (words[0] in PREFIX_WORDS or ASSIGNMENT.match(words[0])):
        words = words[1:]
    return words


def git_call(part):
    """(subcommand, its arguments) if this one command runs git, else None. `git -C x push` is a push."""
    words = command_words(part)
    if not words or Path(words[0].replace("\\", "/")).name.lower() not in ("git", "git.exe"):
        return None
    rest = words[1:]
    while rest and rest[0].startswith("-"):
        option = rest.pop(0)
        if option in GIT_VALUE_OPTIONS and rest:
            rest.pop(0)
    return (rest[0], rest[1:]) if rest else None


def take_groups(command):
    """(the command with every `( ... )` outside quotes emptied to `()`, [what was inside each one]): what is inside
    runs too, and the words after the bracket still belong to the command around it."""
    outer, groups, inside_group, depth, quote, i = [], [], [], 0, None, 0
    while i < len(command):
        char = command[i]
        size = 2 if char == "\\" and quote != "'" else 1             # an escaped mark is no mark
        if size == 1 and quote:
            quote = None if char == quote else quote
        elif size == 1 and char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
            if depth == 1:
                outer.append("()")
                i += 1
                continue
        elif char == ")" and depth:
            depth -= 1
            if not depth:
                groups.append("".join(inside_group))
                inside_group = []
                i += 1
                continue
        (inside_group if depth else outer).append(command[i:i + size])
        i += size
    if inside_group:
        groups.append("".join(inside_group))                          # never closed: judged all the same
    return "".join(outer), groups


def calls_in(command):
    """The git calls of a command whose heredoc bodies and comments are out already: read as it stands, and with
    its round brackets taken apart."""
    outer, groups = take_groups(command)
    texts = [command, outer] if groups else [command]
    calls = [call for text in texts for call in map(git_call, split_commands(text)) if call]
    for group in groups:
        calls += calls_in(group)
    return calls


def chain_calls(command):
    """Every git call in a command line, as (subcommand, arguments). The command is read two ways, and a call that
    either one finds counts, so one can come twice:
    - plain: split at SHELL_MARKS, comments kept. Simple, and the floor: what it finds is never lost.
    - close: comments out, round brackets taken apart. It finds more, but a comment is hard to tell from ` #` in
      `${line%% #*}`, so it is never trusted alone.
    Heredoc bodies are left out, once: a second time would take the commands after them."""
    plain = split_commands(without_heredocs(command, ANY_HEREDOC))
    return ([call for call in map(git_call, plain) if call]
            + calls_in(without_comments(without_heredocs(command))))


def is_short_flag(word):
    return word.startswith("-") and not word.startswith("--") and len(word) > 1


def is_force_push(args):
    for word in args:
        if word.split("=", 1)[0] in FORCE_FLAGS or (is_short_flag(word) and "f" in word[1:]):
            return True
        if word.startswith("+"):
            return True
    return False


def adds_every_file(args):
    """`git add` arguments that add every file: `.`, `-A`, `--all`, `*`."""
    return any(word in ADD_ALL or (is_short_flag(word) and "A" in word[1:]) for word in args)


def commits_all(args):
    """`git commit -a`, `--all` or `-am`. The value after -m (the message) is never read as a flag."""
    skip = False
    for word in args:
        if skip:
            skip = False
            continue
        if word == "--all":
            return True
        if word.split("=", 1)[0] in COMMIT_VALUE_OPTIONS:
            skip = "=" not in word
            continue
        if is_short_flag(word):
            for position, letter in enumerate(word[1:], start=1):
                if letter == "a":
                    return True
                if letter in COMMIT_VALUE_LETTERS:
                    skip = position == len(word) - 1
                    break
    return False


# ---------- the guards ----------

def force_push(command):
    for sub, args in chain_calls(command or ""):
        if sub == "push" and is_force_push(args):
            return FORCE_PUSH
    return ""


def adds_all(command):
    for sub, args in chain_calls(command or ""):
        if (sub == "add" and adds_every_file(args)) or (sub == "commit" and commits_all(args)):
            return ADD_ALL_TEXT
    return ""


def same_path(text):
    """A path in one spelling, so two ways to write it compare equal: / for \\, no capitals, no trailing /, ~ read."""
    text = os.path.expanduser(str(text)).replace("\\", "/")
    return posixpath.normpath(text).casefold().rstrip("/") if text else ""


def written_text(event):
    """(the file a write tool changes, the text it puts in), or (None, "") for another tool."""
    tool, given = event.get("tool_name"), event.get("tool_input") or {}
    if tool not in WRITE_TOOLS:
        return None, ""
    path = given.get("file_path") or given.get("notebook_path") or ""
    if tool == "MultiEdit":
        text = "\n".join(edit.get("new_string") or "" for edit in given.get("edits") or [])
    else:
        text = given.get("content") or given.get("new_string") or given.get("new_source") or ""
    return path, text


def inside(path, brain):
    """Is this path the brain folder or inside it? A relative path is not judged (Claude's tools give full paths)."""
    path, brain = same_path(path), same_path(brain)
    return bool(path and brain) and (path == brain or path.startswith(brain + "/"))


def names_folder(command, folder):
    """Does the command name this folder, or a path inside it? Written in full, or from the home folder as ~/...,
    $HOME/..., ${HOME}/..., $env:USERPROFILE\\... or %USERPROFILE%\\...; / or \\, any capitals.
    `.../_2nd_brain-old` is another folder."""
    text = command.replace("\\", "/").casefold()
    full = same_path(folder)
    spellings = {full}
    home = same_path(Path.home())
    if full.startswith(home + "/"):
        spellings |= {start + full[len(home):] for start in HOME_WORDS}
    return any(re.search(re.escape(name) + r"(?![^/\s'\"`;|&)])", text) for name in spellings if name)


def secret_in_brain(event, brain):
    """A secret-shaped value (second_brain.find_secret) going into the brain: by a write tool whose file is inside
    it, or by a shell command that names the brain folder or runs inside it (its cwd). brain None = no brain set up:
    nothing to guard."""
    if not brain:
        return ""
    import second_brain
    if event.get("tool_name") in SHELL_TOOLS:
        command = (event.get("tool_input") or {}).get("command") or ""
        judged = names_folder(command, brain) or inside(event.get("cwd") or "", brain)
        kind = second_brain.find_secret(command) if judged else ""
    else:
        path, text = written_text(event)
        kind = second_brain.find_secret(text) if path and inside(path, brain) else ""
    return SECRET_TEXT.format(kind=kind) if kind else ""
