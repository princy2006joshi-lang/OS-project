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

        # double quotes with escapes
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
    Returns:
    (command_parts, output_file_or_None)
    """
    if ">" in parts:
        idx = parts.index(">")
        return parts[:idx], parts[idx + 1]

    if "1>" in parts:
        idx = parts.index("1>")
        return parts[:idx], parts[idx + 1]

    return parts, None


def execute_command(parts):
    cmd = parts[0]

    if cmd == "exit":
        sys.exit(0)

    elif cmd == "echo":
        return " ".join(parts[1:]) + "\n"

    elif cmd == "pwd":
        return os.getcwd() + "\n"

    elif cmd == "cd":
        if len(parts) < 2:
            return ""

        directory = parts[1]

        if directory == "~":
            directory = os.getenv("HOME")

        try:
            os.chdir(directory)
        except FileNotFoundError:
            print(f"cd: {directory}: No such file or directory")
        return ""

    elif cmd == "type":
        if len(parts) < 2:
            return ""

        target = parts[1]

        if target in BUILTINS:
            return f"{target} is a shell builtin\n"
        else:
            executable = find_executable(target)
            if executable:
                return f"{target} is {executable}\n"
            else:
                return f"{target}: not found\n"

    else:
        executable = find_executable(cmd)
        if executable:
            subprocess.run([cmd] + parts[1:], executable=executable)
        else:
            print(f"{cmd}: command not found")

        return ""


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

        parts, out_file = parse_redirection(parts)

        if not parts:
            continue

        cmd = parts[0]

        if cmd not in BUILTINS and find_executable(cmd):
            # external command
            if out_file:
                with open(out_file, "w") as f:
                    subprocess.run([cmd] + parts[1:], executable=cmd, stdout=f)
            else:
                subprocess.run([cmd] + parts[1:], executable=cmd)

        else:
            output = execute_command(parts)

            if out_file:
                with open(out_file, "w") as f:
                    f.write(output)
            else:
                if output:
                    print(output, end="")


if __name__ == "__main__":
    main()