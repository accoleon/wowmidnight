"""Work that leaves the processors to the game servers: it takes every core nothing else wants and gives it back at once."""
import os

NICE = 19       # as the compile service


def yield_cpu():
    """Puts this process behind every other. Niceness is a thread's own: those that run already are lowered one by one, a later one starts with that of the thread that starts it."""
    for thread in os.listdir("/proc/self/task"):
        try:
            os.setpriority(os.PRIO_PROCESS, int(thread), NICE)
        except ProcessLookupError:      # it has ended
            pass
