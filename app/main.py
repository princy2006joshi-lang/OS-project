import os
import sys
import subprocess

BUILTINS = {"echo", "exit", "type"}

def find_executable(command):
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        path = os.path.join(directory, command)

        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path

    return None

def main():
    while True:
        sys.stdout.write("$ ")
        sys.stdout.flush()

        command = input()
        parts = command.split()

        if not parts:
            continue

        if parts[0] == "exit":
            break

        elif parts[0] == "echo":
            print(" ".join(parts[1:]))

        elif parts[0] == "type":
            if len(parts) < 2:
                continue

            cmd = parts[1]

            if cmd in BUILTINS:
                print(f"{cmd} is a shell builtin")
            else:
                executable = find_executable(cmd)

                if executable:
                    print(f"{cmd} is {executable}")
                else:
                    print(f"{cmd}: not found")

        else:
            executable = find_executable(parts[0])

            if executable:
                subprocess.run([executable] + parts[1:])
            else:
                print(f"{parts[0]}: command not found")

if __name__ == "__main__":
    main()