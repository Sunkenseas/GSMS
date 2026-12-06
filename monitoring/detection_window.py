"""Collect the union of labels for each configured logging interval."""


class DetectionWindow:
    def __init__(self):
        self.interval = None
        self.deadline = None
        self.labels = set()

    def configure(self, interval, now):
        if interval == self.interval:
            return
        self.interval = interval
        self.deadline = now + interval if interval is not None else None
        if interval is None:
            self.labels.clear()

    def add(self, labels):
        if self.interval is not None:
            self.labels.update(labels)

    def due(self, now):
        if self.deadline is None or now < self.deadline:
            return []
        self.deadline = now + self.interval
        labels = sorted(self.labels)
        self.labels.clear()
        return labels
