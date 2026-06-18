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

        # -------------------------
        # SINGLE QUOTES (literal)
        # -------------------------
        if command[i] == "'":
            i += 1
            start = i
            while i < n and command[i] != "'":
                i += 1
            current.append(command[start:i])
            i += 1

        # -------------------------
        # DOUBLE QUOTES (escape rules here)
        # -------------------------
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
            i += 1  # skip closing quote

        # -------------------------
        # BACKSLASH OUTSIDE QUOTES
        # -------------------------
        elif command[i] == "\\":
            i += 1
            if i < n:
                current.append(command[i])
                i += 1

        # -------------------------
        # NORMAL TEXT
        # -------------------------
        else:
            start = i
            while i < n and command[i] not in " '\"\\":
                i += 1
            current.append(command[start:i])

        # finalize token
        if i >= n or command[i] == " ":
            if current:
                tokens.append("".join(current))
                current = []

    if current:
        tokens.append("".join(current))

    return tokens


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

        cmd = parts[0]

        if cmd == "exit":
            break

        elif cmd == "echo":
            print(" ".join(parts[1:]))

        elif cmd == "pwd":
            print(os.getcwd())

        elif cmd == "cd":
            if len(parts) < 2:
                continue

            directory = parts[1]

            if directory == "~":
                directory = os.getenv("HOME")

            try:
                os.chdir(directory)
            except FileNotFoundError:
                print(f"cd: {directory}: No such file or directory")

        elif cmd == "type":
            if len(parts) < 2:
                continue

            target = parts[1]

            if target in BUILTINS:
                print(f"{target} is a shell builtin")
            else:
                executable = find_executable(target)

                if executable:
                    print(f"{target} is {executable}")
                else:
                    print(f"{target}: not found")

        else:
            executable = find_executable(cmd)

            if executable:
                subprocess.run([cmd] + parts[1:], executable=executable)
            else:
                print(f"{cmd}: command not found")


if __name__ == "__main__":
    main()