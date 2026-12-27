"""The Ostermill sandbox: a running agent with a test door, beside the published example.

It imports the agent in `ostermill/` and changes nothing there. It is a separate package on purpose: the
evaluation harness hashes every file in `ostermill/`, so a new module there would change the demo's hash.
"""
