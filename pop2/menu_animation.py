"""Time-based menu motion, independent of the original game's actor clock."""

from dataclasses import dataclass
import math


def spring_step(position, velocity, target, seconds, *, frequency=24, damping=1):
    seconds = max(0, seconds)
    offset = position - target
    if damping == 1:
        coefficient = velocity + frequency * offset
        decay = math.exp(-frequency * seconds)
        return (target + (offset + coefficient * seconds) * decay,
                (velocity - frequency * coefficient * seconds) * decay)
    decay_rate = damping * frequency
    angular = frequency * math.sqrt(1 - damping * damping)
    coefficient = (velocity + decay_rate * offset) / angular
    cosine, sine = math.cos(angular * seconds), math.sin(angular * seconds)
    decay = math.exp(-decay_rate * seconds)
    return (target + decay * (offset * cosine + coefficient * sine),
            decay * (velocity * cosine - (decay_rate * coefficient + angular * offset) * sine))


SCROLL_BOUNCE_LIMIT = 40


def edge_impulse(position, velocity, target, steps):
    """React on the first frame if the wheel is already at an end."""
    direction = 1 if steps > 0 else -1
    if abs(position - target) < .5:
        velocity = direction * max(110, direction * velocity)
    return direction * min(28, abs(steps) * 24), velocity


def drag_resistance(excess, limit=SCROLL_BOUNCE_LIMIT):
    return excess * .4 / (1 + abs(excess) / (2.5 * limit))


def scroll_step(position, velocity, target, edge_target, seconds, *, maximum, limit=SCROLL_BOUNCE_LIMIT):
    """Carry one velocity through the edge and back, in native pixels."""
    frequency = 14 if edge_target else 10 if position < 0 or position > maximum else 24
    position, velocity = spring_step(position, velocity, target + edge_target, seconds, frequency=frequency)
    if edge_target and (position - target) / edge_target >= .6:
        edge_target = 0
    bounded = max(-limit, min(maximum + limit, position))
    if bounded != position:
        velocity = 0
    if not edge_target and abs(bounded - target) < .02 and abs(velocity) < .5:
        bounded, velocity = target, 0
    return bounded, velocity, edge_target


@dataclass
class MenuFrameClock:
    """Follow the window's display rate, leaving headroom for slower rendering."""

    deadline: float
    refresh_hz: float = 60
    cost: float = 0

    def delay(self, now, rendered_seconds=0):
        self.cost = self.cost * .85 + max(0, rendered_seconds) * .15
        period = max(1 / self.refresh_hz, self.cost * 1.25)
        self.deadline += period
        if self.deadline <= now:
            self.deadline += (math.floor((now - self.deadline) / period) + 1) * period
        return max(1, math.ceil((self.deadline - now) * 1000))
