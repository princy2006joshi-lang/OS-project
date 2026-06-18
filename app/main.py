import os
import sys
import subprocess

BUILTINS = {"echo", "exit", "type", "pwd", "cd"}


def find_executable(command):
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        path = os.path.join(directory, command)

        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path

    return None


def tokenize(command):
    tokens = []
    current = []
    i = 0
    n = len(command)

    while i < n:
        if command[i] == " ":
            i += 1
            continue

        # single quotes
        if command[i] == "'":
            i += 1
            start = i
            while i < n and command[i] != "'":
                i += 1
            current.append(command[start:i])
            i += 1

        # double quotes (with escapes)
        elif command[i] == '"':
            i += 1
            buf = []
            while i < n and command[i] != '"':
                if command[i] == "\\":
                    i += 1
                    if i < n:
                        ch = command[i]
                        if ch in ['"', "\\"]:
                            buf.append(ch)
                        else:
                            buf.append("\\" + ch)
                        i += 1
                else:
                    buf.append(command[i])
                    i += 1
            current.append("".join(buf))
            i += 1

        # backslash outside quotes
        elif command[i] == "\\":
            i += 1
            if i < n:
                current.append(command[i])
                i += 1

        else:
            start = i
            while i < n and command[i] not in " '\"\\":
                i += 1
            current.append(command[start:i])

        if i >= n or command[i] == " ":
            if current:
                tokens.append("".join(current))
                current = []

    if current:
        tokens.append("".join(current))

    return tokens


def parse_redirection(parts):
    """
    Supports:
    >, 1>, 2>
    """
    stdout_file = None
    stderr_file = None

    i = 0
    result = []

    while i < len(parts):
        if parts[i] in (">", "1>"):
            stdout_file = parts[i + 1]
            i += 2

        elif parts[i] == "2>":
            stderr_file = parts[i + 1]
            i += 2

        else:
            result.append(parts[i])
            i += 1

    return result, stdout_file, stderr_file


def main():
    while True:
        sys.stdout.write("$ ")
        sys.stdout.flush()

        try:
            command = input()
        except EOFError:
            break

        parts = tokenize(command)
        if not parts:
            continue

        parts, out_file, err_file = parse_redirection(parts)

        if not parts:
            continue

        cmd = parts[0]

        # ---------------- BUILTINS ----------------
        if cmd in BUILTINS or cmd == "type":

            stdout_data = ""

            if cmd == "exit":
                sys.exit(0)

            elif cmd == "echo":
                stdout_data = " ".join(parts[1:]) + "\n"

            elif cmd == "pwd":
                stdout_data = os.getcwd() + "\n"

            elif cmd == "cd":
                if len(parts) < 2:
                    stdout_data = ""
                else:
                    directory = parts[1]
                    if directory == "~":
                        directory = os.getenv("HOME")
                    try:
                        os.chdir(directory)
                    except FileNotFoundError:
                        print(f"cd: {directory}: No such file or directory")
                    stdout_data = ""

            elif cmd == "type":
                target = parts[1] if len(parts) > 1 else ""
                if target in BUILTINS:
                    stdout_data = f"{target} is a shell builtin\n"
                else:
                    executable = find_executable(target)
                    if executable:
                        stdout_data = f"{target} is {executable}\n"
                    else:
                        stdout_data = f"{target}: not found\n"

            # write stdout if needed
            if out_file:
                with open(out_file, "w") as f:
                    f.write(stdout_data)
            else:
                if stdout_data:
                    print(stdout_data, end="")

        # ---------------- EXTERNAL COMMANDS ----------------
        else:
            executable = find_executable(cmd)

            if executable:
                stdout_target = subprocess.PIPE if out_file else None
                stderr_target = subprocess.PIPE if err_file else None

                result = subprocess.run(
                    [cmd] + parts[1:],
                    executable=executable,
                    stdout=stdout_target,
                    stderr=stderr_target,
                    text=True
                )

                if out_file:
                    with open(out_file, "w") as f:
                        f.write(result.stdout or "")

                if err_file:
                    with open(err_file, "w") as f:
                        f.write(result.stderr or "")

            else:
                print(f"{cmd}: command not found")


if __name__ == "__main__":
    main()