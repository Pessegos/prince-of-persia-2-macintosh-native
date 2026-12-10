"""Work written as a generator of steps: it yields between its parts and returns its
result, so that what the game readies in a frame's spare time can be done a part at
a time, and done at once where it is wanted now."""


def completed(steps):
    """What steps returns, all its steps taken at once."""
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def take_step(steps):
    """(finished, result): one step of steps taken; its result once it has finished."""
    try:
        next(steps)
    except StopIteration as done:
        return True, done.value
    return False, None
