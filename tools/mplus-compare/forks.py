"""Jobs in forked processes, one process a job: a job begins with everything its parent has read by then, which a pool, whose processes
are forked at its first job, cannot give. At most `limit` run at once, those with the highest weight first."""
import gc
import heapq
import itertools
import multiprocessing
import os
import pickle
import sys
from multiprocessing.connection import wait


class Job:
    """What `submit` returns. `wait()` and `result()`, which raises the job's error, start and collect the others meanwhile."""

    def __init__(self, forks, call, then):
        self.forks, self.call, self.then, self.answer = forks, call, then, None

    def wait(self):
        while self.answer is None:
            self.forks.step()

    def result(self):
        self.wait()
        ok, value = self.answer
        if ok:
            return value
        raise value


class Forks:
    """`begin` runs in each new process before its job."""

    def __init__(self, limit, begin=None):
        self.limit, self.begin, self.running, self.queue, self.order = limit, begin, {}, [], itertools.count()
        self.context = multiprocessing.get_context("fork")

    def __enter__(self):
        """The parent collects the results, long lists of small objects, with Python's collector off: it would walk them again and again. The
        processes inherit that, and their garbage ends with them."""
        self.collects = gc.isenabled()
        gc.disable()
        return self

    def __exit__(self, kind, *_):
        if self.collects:
            gc.enable()
        if kind is None:
            while self.queue or self.running:
                self.step()
        for process, _ in self.running.values():
            process.terminate()
        for process, _ in self.running.values():
            process.join()

    def submit(self, call, *args, weight=0, then=None):
        """`then(result)` runs in the parent when the job has ended without an error, before any job that starts after it."""
        job = Job(self, (call, args), then)
        heapq.heappush(self.queue, (-weight, next(self.order), job))
        self.start()
        return job

    def start(self):
        while self.queue and len(self.running) < self.limit:
            job = heapq.heappop(self.queue)[2]
            ours, theirs = self.context.Pipe(duplex=False)
            process = self.context.Process(target=self.run, args=(theirs, *job.call))
            process.start()
            theirs.close()
            self.running[ours] = process, job

    def run(self, pipe, call, args):
        try:
            if self.begin:
                self.begin()
            answer = True, call(*args)
        except Exception as e:
            answer = False, e
        try:
            data = pickle.dumps(answer, pickle.HIGHEST_PROTOCOL)
        except Exception as e:      # a result or an error that has no pickle
            data = pickle.dumps((False, RuntimeError(f"{call.__name__}: {answer[1]!r:.300} cannot be sent: {e}")))
        pipe.send_bytes(data)
        pipe.close()

    def step(self, timeout=None):
        """Waits for a job to end, at most `timeout` seconds, keeps its answer and starts the next. A parent at work calls it with 0 now and then."""
        for pipe in wait(list(self.running), timeout):
            process, job = self.running.pop(pipe)
            try:
                job.answer = pickle.loads(pipe.recv_bytes())
            except EOFError:
                job.answer = False, RuntimeError(f"the process of {job.call[0].__name__} ended without an answer")
            pipe.close()
            process.join()
            if job.then and job.answer[0]:
                job.then(job.answer[1])
        self.start()


def leave(main):
    """Ends the program with what `main()` ends it with, without freeing the gigabytes a report has read object by object, which takes seconds."""
    code = 0
    try:
        main()
    except SystemExit as e:
        code = e.code
    if not isinstance(code, int | None):
        sys.exit(code)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit((code or 0) & 0xFF)


def limit(most):
    return min(most, len(os.sched_getaffinity(0)))
