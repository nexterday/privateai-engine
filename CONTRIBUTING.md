# Contributing

Bug reports and ideas are welcome. Please open an issue before you write code: code from outside can only be merged after its author has
made a contributor agreement with [Nexterday](https://github.com/Nexterday).

- **Only own code.** The engine is not under the GPL. Never copy code from Moodle, from the plugins of Private AI or from any other GPL
  project into it.
- **Only the standard library** of Python 3.9 or later.
- **No calls to a model.** A task returns an `Ask`, and the caller puts it to the model.
- **No Moodle in the interface:** no ids, class names, language strings or HTML from Moodle.
- **No texts in the log**, also not in messages of errors.
- Every file begins with the note about the licence. A test checks that.

A new task is a class in `engine/tasks/` with `start()` and `resume()`, see `demo.py`. Add it to `TASKS` and describe its input and result
in `docs/INTERFACE.md`. Run `python3 -m unittest` before you send a change. The
[test plan](docs/TEST_PLAN.md) lists what to try by hand.
