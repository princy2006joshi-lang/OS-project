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
        if background:
            process = subprocess.Popen(
                [cmd] + args,
                executable=exe,
                stdout=stdout_f,
                stderr=stderr_f
            )
            return process
        else:
            subprocess.run(
                [cmd] + args,
                executable=exe,
                stdout=stdout_f,
                stderr=stderr_f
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

def reap_background_jobs():
    """Check for completed background jobs and return their formatted Done lines."""
    global background_jobs
    
    output = []
    job_numbers = sorted(background_jobs.keys())
    jobs_to_remove = []
    
    # Calculate markers based on the snapshot BEFORE we remove completed jobs
    for job_num in job_numbers:
        job_num_val, process, command = background_jobs[job_num]
        
        # Check if the process has exited
        exit_code = process.poll()
        
        if exit_code is not None:
            # Determine markers relative to the initial snapshot
            if job_num == job_numbers[-1]:
                marker = "+"
            elif len(job_numbers) > 1 and job_num == job_numbers[-2]:
                marker = "-"
            else:
                marker = " "
            
            status_padded = "Done".ljust(24)
            # Clean up trailing '&' for Done message
            command_display = command.rstrip()
            if command_display.endswith("&"):
                command_display = command_display[:-1].rstrip()
                
            line = f"[{job_num_val}]{marker}  {status_padded}{command_display}"
            output.append(line + "\n")
            jobs_to_remove.append(job_num)
    
    # Remove completed jobs from the dictionary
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
        # 1. First, reap completed jobs and capture their 'Done' outputs
        done_output = reap_background_jobs()
        
        # 2. Now collect running jobs from what's left
        running_output = []
        job_numbers = sorted(background_jobs.keys())
        
        if job_numbers:
            most_recent = job_numbers[-1]
            second_most_recent = job_numbers[-2] if len(job_numbers) > 1 else None
            
            for job_num in job_numbers:
                job_num_val, process, command = background_jobs[job_num]
                
                if job_num == most_recent:
                    marker = "+"
                elif job_num == second_most_recent:
                    marker = "-"
                else:
                    marker = " "
                
                status_padded = "Running".ljust(24)
                line = f"[{job_num_val}]{marker}  {status_padded}{command}"
                running_output.append(line + "\n")
        
        # Combine both outputs: Done lines come first, followed immediately by Running lines
        return done_output + "".join(running_output)

    return ""
def main():
    global job_counter, background_jobs
    
    while True:
        # 1. Reap completed background jobs before showing the next prompt
        reaped_output = reap_background_jobs()
        if reaped_output:
            sys.stdout.write(reaped_output)
            sys.stdout.flush()
        
        sys.stdout.write("$ ")
        sys.stdout.flush()

        try:
            line = input()
        except EOFError:
            break

        parts = tokenize(line)
        if not parts:
            continue

        # Check for background jobs '&'
        background = False
        if parts[-1] == "&":
            background = True
            parts = parts[:-1]
            if not parts:
                continue

        parts, out_file, err_file, append_out, append_err = parse_redirection(parts)
        if not parts:
            continue
            
        cmd = parts[0]

        # Ensure files are created for redirections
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
                directory = os.getenv("HOME", "")
            try:
                os.chdir(directory)
            except FileNotFoundError:
                print(f"cd: {directory}: No such file or directory")
            continue

        # Check for builtins
        if cmd in BUILTINS:
            # If jobs command is run, we also want to reap right before executing it 
            if cmd == "jobs":
                reaped_inline = reap_background_jobs()
                if reaped_inline:
                    sys.stdout.write(reaped_inline)
            
            result = execute_builtin(parts)
            if result:
                sys.stdout.write(result)
                sys.stdout.flush()
            continue

        # External Command Execution
        if find_executable(cmd):
            try:
                # Reconstruct full clean text command format for tracking strings
                full_cmd_str = " ".join(parts) + (" &" if background else "")
                
                proc = run_external(cmd, parts[1:], out_file, err_file, append_out, append_err, background)
                
                if background and proc:
                    job_counter += 1
                    background_jobs[job_counter] = (job_counter, proc, full_cmd_str)
                    print(f"[{job_counter}] {proc.pid}")
            except Exception as e:
                print(f"{cmd}: {str(e)}")
        else:
            print(f"{cmd}: command not found")


if __name__ == "__main__":
    main()