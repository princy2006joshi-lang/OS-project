import os
import sys
import subprocess

BUILTINS = {"echo", "exit", "type", "pwd", "cd", "jobs"} 

# Background job tracking
job_counter = 0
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


def run_external(cmd, args, out_file, err_file, append_out, append_err, background=False):
    exe = find_executable(cmd)

    stdout_f = open(out_file, "a" if append_out else "w") if out_file else None
    stderr_f = open(err_file, "a" if append_err else "w") if err_file else None

    try:
        kwargs = {"executable": exe}
        if stdout_f is not None:
            kwargs["stdout"] = stdout_f
        if stderr_f is not None:
            kwargs["stderr"] = stderr_f

        if background:
            return subprocess.Popen([cmd] + args, **kwargs)

        subprocess.run([cmd] + args, **kwargs)
        return None
    finally:
        if stdout_f:
            stdout_f.close()
        if stderr_f:
            stderr_f.close()


def reap_background_jobs(show_done=False):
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
        if process.poll() is None:
            continue

        jobs_to_remove.append(job_num)

        if show_done:
            marker = "+" if job_num == most_recent else "-" if job_num == second_most_recent else " "
            command_display = command.rstrip()
            if command_display.endswith("&"):
                command_display = command_display[:-1].rstrip()
            output.append(f"[{job_num_val}]{marker}  {'Done'.ljust(24)}{command_display}\n")

    for job_num in jobs_to_remove:
        del background_jobs[job_num]

    return "".join(output)


def list_running_jobs():
    output = []
    job_numbers = sorted(background_jobs.keys())

    if not job_numbers:
        return ""

    most_recent = job_numbers[-1]
    second_most_recent = job_numbers[-2] if len(job_numbers) > 1 else None

    for job_num in job_numbers:
        job_num_val, process, command = background_jobs[job_num]
        if process.poll() is not None:
            continue

        marker = "+" if job_num == most_recent else "-" if job_num == second_most_recent else " "
        output.append(f"[{job_num_val}]{marker}  {'Running'.ljust(24)}{command}\n")

    return "".join(output)


def execute_builtin(parts):
    cmd = parts[0]

    if cmd == "echo":
        return " ".join(parts[1:]) + "\n"

    if cmd == "pwd":
        return os.getcwd() + "\n"

    if cmd == "type":
        target = parts[1]
        if target in BUILTINS:
            return f"{target} is a shell builtin\n"
        path = find_executable(target)
        if path:
            return f"{target} is {path}\n"
        return f"{target}: not found\n"

    if cmd == "jobs":
        reap_background_jobs(show_done=False)
        return list_running_jobs()

    return ""


def main():
    global job_counter, background_jobs

    while True:
        sys.stdout.write("$ ")
        sys.stdout.flush()

        try:
            line = input()
        except EOFError:
            break

        parts = tokenize(line)
        if not parts:
            reaped_output = reap_background_jobs(show_done=True)
            if reaped_output:
                print(reaped_output, end="")
            continue

        background = False
        if parts[-1] == "&":
            background = True
            parts = parts[:-1]
            if not parts:
                reaped_output = reap_background_jobs(show_done=True)
                if reaped_output:
                    print(reaped_output, end="")
                continue

        parts, out_file, err_file, append_out, append_err = parse_redirection(parts)
        cmd = parts[0]

        if out_file:
            open(out_file, "a" if append_out else "w").close()
        if err_file:
            open(err_file, "a" if append_err else "w").close()

        if cmd == "exit":
            break

        if cmd == "cd":
            if len(parts) >= 2:
                directory = parts[1]
                if directory == "~":
                    directory = os.getenv("HOME")
                try:
                    os.chdir(directory)
                except FileNotFoundError:
                    print(f"cd: {directory}: No such file or directory")

        elif cmd in BUILTINS:
            output = execute_builtin(parts)
            if out_file:
                with open(out_file, "a" if append_out else "w") as file_handle:
                    file_handle.write(output)
            elif output:
                print(output, end="")

        elif find_executable(cmd):
            if background:
                job_counter += 1
                process = run_external(cmd, parts[1:], out_file, err_file, append_out, append_err, background=True)
                background_jobs[job_counter] = (job_counter, process, line)
                print(f"[{job_counter}] {process.pid}")
            else:
                run_external(cmd, parts[1:], out_file, err_file, append_out, append_err)
        else:
            print(f"{cmd}: command not found")

        reaped_output = reap_background_jobs(show_done=True)
        if reaped_output:
            print(reaped_output, end="")
    except:
        if stdout_f:
            stdout_f.close()
        if stderr_f:
            stderr_f.close()
        raise


def reap_background_jobs():
    """Check for completed background jobs and display them as Done, then remove them."""
    global background_jobs
    
    output = []
    job_numbers = sorted(background_jobs.keys())
    jobs_to_remove = []
    
    for job_num in job_numbers:
        job_num_val, process, command = background_jobs[job_num]
        
        # Check if the process has exited
        exit_code = process.poll()
        
        if exit_code is not None:
            # Process has exited - determine marker based on current jobs
            remaining_jobs = [jn for jn in job_numbers if jn not in jobs_to_remove]
            
            # Determine marker: + for current, - for previous, space for others
            if remaining_jobs:
                most_recent = remaining_jobs[-1]
                second_most_recent = remaining_jobs[-2] if len(remaining_jobs) > 1 else None
                
                if job_num == most_recent:
                    marker = "+"
                elif job_num == second_most_recent:
                    marker = "-"
                else:
                    marker = " "
            else:
                marker = " "
            
            status = "Done"
            status_padded = status.ljust(24)
            # Remove trailing & for Done entries
            command_display = command.rstrip()
            if command_display.endswith("&"):
                command_display = command_display[:-1].rstrip()
            line = f"[{job_num_val}]{marker}  {status_padded}{command_display}"
            output.append(line + "\n")
            jobs_to_remove.append(job_num)
    
    # Remove completed jobs from the background_jobs dict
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
        target = parts[1]
        if target in BUILTINS:
            return f"{target} is a shell builtin\n"
        path = find_executable(target)
        if path:
            return f"{target} is {path}\n"
        return f"{target}: not found\n"

    if cmd == "jobs":
        # Reap completed jobs first (silently, no output)
        reap_background_jobs()
        
        output = []
        job_numbers = sorted(background_jobs.keys())
        
        if not job_numbers:
            return ""
        
        # Most recent job has the highest job number
        most_recent = job_numbers[-1]
        # Second most recent job (if it exists)
        second_most_recent = job_numbers[-2] if len(job_numbers) > 1 else None
        
        for job_num in job_numbers:
            job_num_val, process, command = background_jobs[job_num]
            
            # Determine marker: + for current, - for previous, space for others
            if job_num == most_recent:
                marker = "+"
            elif job_num == second_most_recent:
                marker = "-"
            else:
                marker = " "
            
            status = "Running"
            status_padded = status.ljust(24)
            line = f"[{job_num_val}]{marker}  {status_padded}{command}"
            output.append(line + "\n")
        
        return "".join(output)

    return ""


def main():
    global job_counter, background_jobs
    
    while True:
        # Reap completed background jobs before showing prompt
        reaped_output = reap_background_jobs()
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

        parts, out_file, err_file, append_out, append_err = parse_redirection(parts)
        cmd = parts[0]

        # ALWAYS CREATE FILES (critical for tester expectations)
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

        if cmd == "jobs":
            output = []
            job_numbers = sorted(background_jobs.keys())
        
            if not job_numbers:
                return ""
        
            # Most recent job has the highest job number
            most_recent = job_numbers[-1]
            # Second most recent job (if it exists)
            second_most_recent = job_numbers[-2] if len(job_numbers) > 1 else None
        
            for job_num in job_numbers:
                job_num_val, process, command = background_jobs[job_num]
            
                # Check if the process is still running
                exit_code = process.poll()
                if exit_code is not None:
                    # Job is done, skip it (it will be reaped before the next prompt)
                    continue
            
                # Determine marker: + for current, - for previous, space for others
                if job_num == most_recent:
                    marker = "+"
                elif job_num == second_most_recent:
                    marker = "-"
                else:
                    marker = " "
            
                status = "Running"
                status_padded = status.ljust(24)
                line = f"[{job_num_val}]{marker}  {status_padded}{command}"
                output.append(line + "\n")
        
            return "".join(output)