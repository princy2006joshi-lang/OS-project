import os
import sys
import subprocess

BUILTINS = {"echo", "exit", "type", "pwd", "cd", "jobs"}

# Background job tracking
background_jobs = {}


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

        if command[i] == "'":
            i += 1
            start = i
            while i < n and command[i] != "'":
                i += 1
            current.append(command[start:i])
            i += 1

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
    result = []
    out_file = None
    err_file = None
    append_out = False
    append_err = False

    i = 0
    while i < len(parts):
        if parts[i] in (">", "1>"):
            out_file = parts[i + 1]
            append_out = False
            i += 2

        elif parts[i] in (">>", "1>>"):
            out_file = parts[i + 1]
            append_out = True
            i += 2

        elif parts[i] == "2>":
            err_file = parts[i + 1]
            append_err = False
            i += 2

        elif parts[i] == "2>>":
            err_file = parts[i + 1]
            append_err = True
            i += 2

        else:
            result.append(parts[i])
            i += 1

    return result, out_file, err_file, append_out, append_err


def run_external(
    cmd, args, out_file, err_file, append_out, append_err, background=False
):
    exe = find_executable(cmd)

    stdout_f = open(out_file, "a" if append_out else "w") if out_file else None
    stderr_f = open(err_file, "a" if append_err else "w") if err_file else None

    try:
        if background:
            process = subprocess.Popen(
                [cmd] + args, executable=exe, stdout=stdout_f, stderr=stderr_f
            )
            return process
        else:
            subprocess.run(
                [cmd] + args, executable=exe, stdout=stdout_f, stderr=stderr_f
            )
            if stdout_f:
                stdout_f.close()
            if stderr_f:
                stderr_f.close()
            return None
    except:
        if stdout_f:
            stdout_f.close()
        if stderr_f:
            stderr_f.close()
        raise


def check_and_reap_jobs():
    global background_jobs
    output = []
    job_numbers = sorted(background_jobs.keys())
    jobs_to_remove = []

    if not job_numbers:
        return ""

    most_recent = job_numbers[-1]
    second_most_recent = job_numbers[-2] if len(job_numbers) > 1 else None

    for job_num in job_numbers:
        job_num_val, process, command = background_jobs[job_num]
        exit_code = process.poll()

        if exit_code is not None:
            if job_num == most_recent:
                marker = "+"
            elif job_num == second_most_recent:
                marker = "-"
            else:
                marker = " "

            status_padded = "Done".ljust(24)
            command_display = command.rstrip()
            if command_display.endswith("&"):
                command_display = command_display[:-1].rstrip()

            line = f"[{job_num_val}]{marker}  {status_padded}{command_display}"
            output.append(line + "\n")
            jobs_to_remove.append(job_num)

    for job_num in jobs_to_remove:
        del background_jobs[job_num]

    return "".join(output)


def execute_builtin(parts):
    global background_jobs
    cmd = parts[0]

    if cmd == "echo":
        return " ".join(parts[1:]) + "\n"

    if cmd == "pwd":
        return os.getcwd() + "\n"

    if cmd == "type":
        if len(parts) < 2:
            return ""
        target = parts[1]
        if target in BUILTINS:
            return f"{target} is a shell builtin\n"
        path = find_executable(target)
        if path:
            return f"{target} is {path}\n"
        return f"{target}: not found\n"

    if cmd == "jobs":
        output = []
        job_numbers = sorted(background_jobs.keys())
        jobs_to_remove = []

        if not job_numbers:
            return ""

        most_recent = job_numbers[-1]
        second_most_recent = job_numbers[-2] if len(job_numbers) > 1 else None

        for job_num in job_numbers:
            job_num_val, process, command = background_jobs[job_num]
            exit_code = process.poll()

            if job_num == most_recent:
                marker = "+"
            elif job_num == second_most_recent:
                marker = "-"
            else:
                marker = " "

            if exit_code is not None:
                status_padded = "Done".ljust(24)
                command_display = command.rstrip()
                if command_display.endswith("&"):
                    command_display = command_display[:-1].rstrip()
                line = f"[{job_num_val}]{marker}  {status_padded}{command_display}"
                output.append(line + "\n")
                jobs_to_remove.append(job_num)
            else:
                status_padded = "Running".ljust(24)
                line = f"[{job_num_val}]{marker}  {status_padded}{command}"
                output.append(line + "\n")

        for job_num in jobs_to_remove:
            del background_jobs[job_num]

        return "".join(output)

    return ""


def run_pipeline_command_in_child(parts, stdin_fd, stdout_fd):
    if stdin_fd is not None:
        os.dup2(stdin_fd, 0)
        os.close(stdin_fd)
    if stdout_fd is not None:
        os.dup2(stdout_fd, 1)
        os.close(stdout_fd)

    parts, out_file, err_file, append_out, append_err = parse_redirection(parts)
    if not parts:
        sys.exit(0)

    cmd = parts[0]

    if out_file:
        fd = os.open(out_file, os.O_CREAT | os.O_WRONLY | (os.O_APPEND if append_out else os.O_TRUNC), 0o666)
        os.dup2(fd, 1)
        os.close(fd)
    if err_file:
        fd = os.open(err_file, os.O_CREAT | os.O_WRONLY | (os.O_APPEND if append_err else os.O_TRUNC), 0o666)
        os.dup2(fd, 2)
        os.close(fd)

    if cmd in BUILTINS:
        output = execute_builtin(parts)
        if output:
            sys.stdout.write(output)
            sys.stdout.flush()
        sys.exit(0)

    exe = find_executable(cmd)
    if exe:
        try:
            os.execv(exe, [cmd] + parts[1:])
        except Exception:
            sys.exit(1)
    else:
        sys.stderr.write(f"{cmd}: command not found\n")
        sys.exit(127)


def run_multi_pipeline(commands_list):
    """Executes an N-stage pipeline using an arbitrary number of interconnected pipes."""
    num_commands = len(commands_list)
    pids = []
    
    # Store references to all file descriptors we open to close them in the parent
    pipes = []
    
    # Create num_commands - 1 pipes
    for _ in range(num_commands - 1):
        pipes.append(os.pipe())

    for i in range(num_commands):
        pid = os.fork()
        if pid == 0:
            # Determine appropriate input stream for this step
            stdin_fd = pipes[i - 1][0] if i > 0 else None
            # Determine appropriate output stream for this step
            stdout_fd = pipes[i][1] if i < num_commands - 1 else None

            # Close all pipeline pipe endpoints inside the child to prevent hangs
            for pr, pw in pipes:
                if pr != stdin_fd:
                    os.close(pr)
                if pw != stdout_fd:
                    os.close(pw)

            run_pipeline_command_in_child(commands_list[i], stdin_fd, stdout_fd)

        pids.append(pid)

    # Parent must close all its pipe copies so EOF streams bubble correctly
    for pr, pw in pipes:
        os.close(pr)
        os.close(pw)

    # Wait cleanly for all children to complete
    for pid in pids:
        os.waitpid(pid, 0)


def main():
    global background_jobs

    while True:
        reaped_output = check_and_reap_jobs()
        if reaped_output:
            print(reaped_output, end="")

        sys.stdout.write("$ ")
        sys.stdout.flush()

        try:
            line = input()
        except EOFError:
            break

        parts = tokenize(line)
        if not parts:
            continue

        # Check for & token (background job)
        background = False
        if parts and parts[-1] == "&":
            background = True
            parts = parts[:-1]
            if not parts:
                continue

        # Multi-stage pipeline detection logic
        if "|" in parts:
            commands_list = []
            current_command = []
            for token in parts:
                if token == "|":
                    if current_command:
                        commands_list.append(current_command)
                        current_command = []
                else:
                    current_command.append(token)
            if current_command:
                commands_list.append(current_command)

            if commands_list:
                run_multi_pipeline(commands_list)
            continue

        parts, out_file, err_file, append_out, append_err = parse_redirection(parts)
        if not parts:
            continue
        cmd = parts[0]

        if out_file:
            open(out_file, "a" if append_out else "w").close()
        if err_file:
            open(err_file, "a" if append_err else "w").close()

        if cmd == "exit":
            break

        if cmd == "cd":
            if len(parts) < 2:
                continue
            directory = parts[1]
            if directory == "~":
                directory = os.getenv("HOME")
            try:
                os.chdir(directory)
            except FileNotFoundError:
                print(f"cd: {directory}: No such file or directory")
            continue

        if cmd in BUILTINS:
            output = execute_builtin(parts)
            if out_file:
                with open(out_file, "a" if append_out else "w") as f:
                    f.write(output)
            else:
                if output:
                    print(output, end="")
            continue

        if find_executable(cmd):
            if background:
                assigned_id = 1
                while assigned_id in background_jobs:
                    assigned_id += 1

                process = run_external(
                    cmd, parts[1:], out_file, err_file, append_out, append_err, background=True
                )
                background_jobs[assigned_id] = (assigned_id, process, line)
                print(f"[{assigned_id}] {process.pid}")
            else:
                run_external(cmd, parts[1:], out_file, err_file, append_out, append_err)
        else:
            print(f"{cmd}: command not found")


if __name__ == "__main__":
    main()