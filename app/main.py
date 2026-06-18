import os
import sys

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

        if command == "exit":
            break

        elif command.startswith("echo "):
            print(command[5:])

        elif command.startswith("type "):
            cmd = command[5:]

            if cmd in BUILTINS:
                print(f"{cmd} is a shell builtin")
            else:
                executable = find_executable(cmd)

                if executable:
                    print(f"{cmd} is {executable}")
                else:
                    print(f"{cmd}: not found")

        else:
            print(f"{command}: command not found")

if __name__ == "__main__":
    main()