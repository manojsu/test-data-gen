"""
A stand-in for a payments API, to show the runner end to end.

    testdatagen run --demo --country IN --country DE
    testdatagen run --executor examples/fake_platform.py:execute --adapter config/adapters/example_payment_api.yaml --country IN

The code lives in testdatagen/demo.py so that --demo also works after a pip install. To write your own
executor, copy that file and replace the body of execute() with a call to your system.
"""
from testdatagen.demo import execute      # noqa: F401
