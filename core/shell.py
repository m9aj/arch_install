# core/shell.py

import os
import subprocess
import threading
import shlex
from core.logger import logger, get_stderr_log_path


# -----------------------------------------------------------------------------
# Exception & Result Data Structures
# -----------------------------------------------------------------------------
class CommandError(RuntimeError):
    def __init__(self, cmd, returncode, stdout="", stderr=""):
        super().__init__(f"[FAIL] {cmd} (exit code: {returncode})")
        self.cmd = cmd
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class Result:
    def __init__(self, stdout, stderr, returncode):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


# -----------------------------------------------------------------------------
# User Interaction Helpers
# -----------------------------------------------------------------------------
_DRY_RUN = False
_MOCK_RUN_HANDLER = None


def set_mock_runner(handler):
    """Enable or disable dry-run execution with an optional mock handler."""
    global _DRY_RUN, _MOCK_RUN_HANDLER
    _DRY_RUN = handler is not None
    _MOCK_RUN_HANDLER = handler


def confirm(msg):
    if _DRY_RUN:
        return
    print(f"[WARNING] {msg}")
    try:
        ans = input("Type 'YES' to proceed: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n[ABORTED] Operation cancelled by user.")
        raise RuntimeError("Aborted")
    if ans != "YES":
        raise RuntimeError("Aborted")


# -----------------------------------------------------------------------------
# Main Subprocess Runner
# -----------------------------------------------------------------------------
def run(cmd, check=True, env=None, cwd=None, timeout=None, log_cmd=True, input_data=None, interactive=False):
    if log_cmd:
        logger.info(f"[CMD] {cmd}")
    else:
        logger.info("[CMD] <sensitive command redacted>")

    if _DRY_RUN:
        if _MOCK_RUN_HANDLER:
            return _MOCK_RUN_HANDLER(cmd, check=check, env=env, cwd=cwd, timeout=timeout, log_cmd=log_cmd, input_data=input_data)
        return Result("", "", 0)

    actual_env = None
    if env:
        actual_env = os.environ.copy()
        actual_env.update({k: str(v) for k, v in env.items()})

    if interactive:
        proc = subprocess.run(
            cmd,
            shell=True,
            executable="/bin/bash",
            env=actual_env,
            cwd=cwd,
            timeout=timeout,
        )
        if check and proc.returncode != 0:
            raise CommandError(cmd, proc.returncode)
        return Result("", "", proc.returncode)

    process = subprocess.Popen(
        cmd,
        shell=True,
        executable="/bin/bash",
        stdin=subprocess.PIPE if input_data is not None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        env=actual_env,
        cwd=cwd,
    )

    if input_data is not None:
        try:
            process.stdin.write(input_data)
            process.stdin.close()
        except BrokenPipeError:
            pass

    full_stdout = []
    full_stderr = []

    def _drain_stdout():
        for line in iter(process.stdout.readline, ""):
            line_clean = line.rstrip("\r\n")
            if line_clean.strip():
                logger.info(line_clean)
            full_stdout.append(line_clean)
        process.stdout.close()

    def _drain_stderr():
        for line in iter(process.stderr.readline, ""):
            line_clean = line.rstrip("\r\n")
            full_stderr.append(line_clean)
        process.stderr.close()

    t_out = threading.Thread(target=_drain_stdout, daemon=True)
    t_err = threading.Thread(target=_drain_stderr, daemon=True)
    t_out.start()
    t_err.start()

    try:
        return_code = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        t_out.join(timeout=1)
        t_err.join(timeout=1)
        logger.error(f"[TIMEOUT] Command timed out after {timeout}s: {cmd}")
        raise CommandError(cmd, -1, "\n".join(full_stdout), f"Timed out after {timeout}s")

    t_out.join()
    t_err.join()

    stdout_str = "\n".join(full_stdout)
    stderr_str = "\n".join(full_stderr)

    if full_stderr:
        stderr_log = get_stderr_log_path()
        if stderr_log:
            with open(stderr_log, "a", encoding="utf-8") as f:
                f.write(f"\n[CMD] {cmd}\n")
                f.write(stderr_str + "\n")
        else:
            for line in full_stderr:
                if line.strip():
                    logger.warning(f"[STDERR] {line}")

    if check and return_code != 0:
        logger.error(f"[FAIL] {cmd} (exit code: {return_code})")
        if full_stderr:
            for line in full_stderr:
                if line.strip():
                    logger.error(f"[STDERR] {line}")
        raise CommandError(cmd, return_code, stdout_str, stderr_str)

    return Result(stdout_str, stderr_str, return_code)


# -----------------------------------------------------------------------------
# Arch Chroot Wrapper
# -----------------------------------------------------------------------------

def chroot(cmd):
    if not _DRY_RUN and not os.path.ismount("/mnt"):
        raise RuntimeError("Cannot execute chroot: '/mnt' is not a mountpoint.")
    run(f"""arch-chroot /mnt /bin/bash -e <<'__CHROOT_EOF__'
{cmd}
__CHROOT_EOF__
""")


# -----------------------------------------------------------------------------
# Kernel & UKI Helpers (Delegated to core.kernel for backward compatibility)
# -----------------------------------------------------------------------------

def rebuild_uki(config):
    from core.kernel import rebuild_uki as _rebuild_uki
    return _rebuild_uki(config)


def apply_kernel_parameter(config, param, rebuild=True):
    from core.kernel import apply_kernel_parameter as _apply_kernel_parameter
    return _apply_kernel_parameter(config, param, rebuild=rebuild)

