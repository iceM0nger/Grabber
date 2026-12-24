"""Follow a scrolling text view after GTK has measured the new lines."""


class FollowText:
    def __init__(self, adjustment, latest):
        self.adjustment = adjustment
        self.latest = latest
        self.following = True
        self.bounds = self.size()
        latest.set_visible(False)
        latest.connect("clicked", self.resume)
        adjustment.connect_after("changed", self.layout)
        adjustment.connect("value-changed", self.moved)

    def size(self):
        adj = self.adjustment
        return adj.get_upper(), adj.get_page_size()

    def bottom(self):
        upper, page = self.size()
        return max(self.adjustment.get_lower(), upper - page)

    def resume(self, *_):
        self.following = True
        self.latest.set_visible(False)
        self.adjustment.set_value(self.bottom())

    def layout(self, *_):
        self.bounds = self.size()
        if self.following or self.bottom() <= self.adjustment.get_lower():
            self.resume()

    def moved(self, *_):
        # A reflow can clamp the value before the changed signal arrives.
        if self.size() != self.bounds:
            return
        self.following = self.bottom() - self.adjustment.get_value() <= 3
        self.latest.set_visible(not self.following)
