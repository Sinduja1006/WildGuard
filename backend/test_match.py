import numpy as np
from match import decide
v = lambda *x: np.array(x, np.float32)
known = [(1, v(1, 0))]
assert decide(v(1, 0), known)[:2] == ("matched", 1)
assert decide(v(0, 1), known)[0] == "new"
assert decide(v(.6, .8), known)[0] == "review"
assert decide(v(1, 0), known, poor=True)[0] == "review"
assert decide(v(1, 0), known, used={1})[0] == "new"
print("All matching tests passed")
