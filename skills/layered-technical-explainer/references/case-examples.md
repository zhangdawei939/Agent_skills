# Layered Explainer: Case Reference

## Example 1: Distributed Systems — Distributed Lock with Lease Watchdog

### 1. Everyday Metaphor (Intuition)
A shared office restroom has a passcode lock that automatically resets after 30 seconds.
- **The Failure**: If a person stays inside for 40 seconds, the lock springs open at 30 seconds, allowing another person to walk in on them.
- **The Solution (Watchdog Renewal)**: The occupant posts an assistant outside. Every 10 seconds while the room is occupied, the assistant feeds coins into the lock to extend the timer by 30 seconds. When the occupant leaves and flushes, the assistant stops renewing.

### 2. Microsecond-level Pseudocode (Structural Logic)
```python
# Naive approach: Fixed expiration risks premature unlock
def naive_lock(lock_key, expire_time=30):
    acquired = redis.set_if_not_exists(lock_key, client_id, expire=expire_time)
    if acquired:
        do_work()  # Long execution leaks critical section
        redis.delete(lock_key)

# Idiomatic approach: Active heartbeat lease renewal
def robust_lock(lock_key):
    acquired = try_acquire(lock_key, ttl=30)
    if not acquired: return False
    
    stop_event = Event()
    start_thread(watchdog_loop(lock_key, stop_event, interval=10))
    try:
        do_work()
    finally:
        stop_event.set()
        eval_atomic_release_lua(lock_key, client_id)
```

### 3. Production Code (Engineering Landing)
```python
import threading
import uuid
import redis

class DistributedLock:
    RELEASE_LUA = """
    if redis.call("get", KEYS[1]) == ARGV[1] then
        return redis.call("del", KEYS[1])
    else
        return 0
    end
    """
    def __init__(self, r: redis.Redis, name: str, timeout: int = 30):
        self.r = r
        self.key = f"lock:{name}"
        self.timeout = timeout
        self.token = str(uuid.uuid4())
        self._stop_watchdog = threading.Event()

    def acquire(self) -> bool:
        ok = self.r.set(self.key, self.token, nx=True, ex=self.timeout)
        if ok:
            self._start_watchdog()
            return True
        return False

    def _start_watchdog(self):
        def _renew():
            while not self._stop_watchdog.wait(timeout=self.timeout / 3):
                self.r.expire(self.key, self.timeout)
        threading.Thread(target=_renew, daemon=True).start()

    def release(self):
        self._stop_watchdog.set()
        self.r.eval(self.RELEASE_LUA, 1, self.key, self.token)
```

---

## Example 2: Frontend / OS Runtime — Cooperative Scheduling (React Fiber / Time Slicing)

### 1. Everyday Metaphor (Intuition)
You have a 100-item to-do list:
- **Stack Recursion (Old)**: You work with your head down. Even if a fire starts (urgent user clicks), you refuse to look up until all 100 items finish, freezing the interface.
- **Time-Sliced Scheduling (Fiber)**: You finish an item and check your watch. If time remains within the 16ms frame budget, you continue. If time runs out, you place a bookmark, yield control to handle incoming user events, and resume from the bookmark on the next idle cycle.

### 2. Microsecond-level Pseudocode (Structural Logic)
```python
# Naive approach: Deep recursive traversal blocks main loop
def render_all(node):
    render_dom(node)
    for child in node.children:
        render_all(child)

# Idiomatic approach: Singly-linked fiber work loop with deadline checks
def work_loop():
    current_unit = root_fiber
    while current_unit is not None:
        if has_urgent_user_input() or frame_time_exhausted():
            break  # Yield to main loop, bookmarking current_unit
        current_unit = perform_unit_of_work(current_unit)
    request_idle_callback(work_loop)
```

### 3. Production Code (Engineering Landing)
```javascript
let nextUnitOfWork = null;

function workLoop(deadline) {
  let shouldYield = false;
  while (nextUnitOfWork && !shouldYield) {
    nextUnitOfWork = performUnitOfWork(nextUnitOfWork);
    shouldYield = deadline.timeRemaining() < 1.0;
  }
  if (nextUnitOfWork) {
    requestIdleCallback(workLoop);
  }
}

function performUnitOfWork(fiber) {
  if (!fiber.dom) {
    fiber.dom = createDomNode(fiber);
  }
  if (fiber.child) return fiber.child;
  let nextFiber = fiber;
  while (nextFiber) {
    if (nextFiber.sibling) return nextFiber.sibling;
    nextFiber = nextFiber.parent;
  }
  return null;
}
```
