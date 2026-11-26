"""A byte-exact snapshot of a directory tree, to prove a refusal wrote nothing (no file, no directory, no lock)."""
import hashlib
import os


def tree(root):
    out = {}
    for dp, dns, fns in os.walk(root):
        for d in dns:
            out[os.path.relpath(os.path.join(dp, d), root) + "/"] = None
        for f in fns:
            if f.startswith(".client-"):                    # the test client's own scratch inputs, made before the call
                continue
            p = os.path.join(dp, f)
            out[os.path.relpath(p, root)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out
