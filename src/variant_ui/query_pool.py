"""Runs long queries in processes of their own.

In threads they would take turns at every single row: four large sorts at once take over ten times longer than in four
processes, and all other requests wait for them.
"""

import multiprocessing
import os
import signal
import sqlite3
import threading
from array import array
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from contextlib import closing
from pathlib import Path
from typing import Optional

from variant_ui.store import Identity, OpenIndex, connect_to
from variant_ui.views import BusyError, View, find_ids

# indexes up to this many rows are searched in a fraction of a second, so they need no other process
SMALL_ROW_COUNT = 50000


class IndexReplacedError(Exception):
    """The index was replaced after it had been opened. Opening it again gives the new one."""


def _exit_with_server() -> None:
    multiprocessing.parent_process().join()
    os._exit(1)


def _start_worker() -> None:
    # Ctrl+C reaches all processes, but it is the server that decides when the workers stop
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    # if the server is killed, its workers would otherwise stay behind
    threading.Thread(target=_exit_with_server, daemon=True).start()


def _find_in_file(path: Path, identity: Identity, view: View) -> array:
    connection = connect_to(path, identity)
    if connection is None:
        message = f"{path.name} was replaced"
        raise IndexReplacedError(message)
    with closing(connection):
        return find_ids(connection, view)


class QueryPool:
    """The worker processes start when they are first needed."""

    def __init__(self, max_queries: int, small_row_count: int = SMALL_ROW_COUNT) -> None:
        self.max_queries = max_queries
        self.small_row_count = small_row_count
        self._lock = threading.Lock()
        self._executor: Optional[ProcessPoolExecutor] = None

    def _get_executor(self) -> ProcessPoolExecutor:
        with self._lock:
            if self._executor is None:
                # forking is not safe in a program with threads
                context = multiprocessing.get_context("spawn")
                self._executor = ProcessPoolExecutor(self.max_queries, context, _start_worker)
            return self._executor

    def _discard(self, executor: ProcessPoolExecutor) -> None:
        with self._lock:
            if self._executor is executor:
                self._executor = None
        executor.shutdown(wait=False)

    def find_ids(self, index: OpenIndex, view: View) -> array:
        """The ids of a view. Raise IndexReplacedError if the index has to be opened again."""
        if index.info.row_count <= self.small_row_count:
            return find_ids(index.connection, view)
        executor = self._get_executor()
        try:
            return executor.submit(_find_in_file, index.path, index.identity, view).result()
        except BrokenProcessPool as error:
            # a worker was killed, for example for lack of memory; the next query starts new ones
            self._discard(executor)
            message = "The search was interrupted. Try again in a moment."
            raise BusyError(message) from error

    def close(self) -> None:
        with self._lock:
            executor, self._executor = self._executor, None
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)
