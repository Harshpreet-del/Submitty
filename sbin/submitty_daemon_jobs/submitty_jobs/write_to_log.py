#!/usr/bin/env python3

"""Logging module for bulk uploads."""

import fcntl
import json
import os
import tempfile


def write_to_log(log_file_path, msg, newline=True):
    """Lock and write to a given file, creates the file if it doesn't exist."""
    # create log file descriptor if it doesn't exist, if it does continue as normal
    log_fd = ""
    try:
        # create the log file descriptor and lock it
        log_fd = os.open(log_file_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        fcntl.flock(log_fd, fcntl.LOCK_EX)

        # write to to the file, this will unlock when we're done with it
        with os.fdopen(log_fd, "w") as file:
            file.write(msg)
    except Exception:
        # log file exists, open it in append mode and lock it
        log_fd = os.open(log_file_path, os.O_APPEND | os.O_WRONLY)
        fcntl.flock(log_fd, fcntl.LOCK_EX)

        with os.fdopen(log_fd, "a") as file:
            if newline:
                msg = "\n" + msg
            file.write(msg)


def write_to_json(json_path, json_data):
    """Lock and atomically update a json file, creating it if it doesn't exist."""
    json_dir = os.path.dirname(os.path.abspath(json_path))
    lock_path = f"{json_path}.lock"
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)

        prev_data = {}
        try:
            with open(json_path, "r", encoding="utf-8") as existing_file:
                prev_data = json.load(existing_file)
            prev_mode = os.stat(json_path).st_mode & 0o777
        except FileNotFoundError:
            prev_mode = None

        prev_data.update(json_data)

        tmp_fd, tmp_path = tempfile.mkstemp(
            dir=json_dir,
            prefix=f".{os.path.basename(json_path)}.",
            suffix=".tmp",
        )
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as tmp_file:
                json.dump(prev_data, tmp_file, sort_keys=True, indent=4)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())

            if prev_mode is not None:
                os.chmod(tmp_path, prev_mode)
            else:
                umask = os.umask(0)
                os.umask(umask)
                os.chmod(tmp_path, 0o666 & ~umask)

            os.replace(tmp_path, json_path)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise
    finally:
        os.close(lock_fd)
