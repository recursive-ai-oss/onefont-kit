"""A fake adapter for the kit's own tests. A request's args say what to do (`fake`), so one
process can show every status, a hang, an exit and a garbled line."""
import json
import sys
import time

for line in sys.stdin:
    req = json.loads(line)
    if req["type"] == "hello":
        print(json.dumps({"type": "hello", "protocol": 2, "name": "fake", "version": "0", "language": "python",
                          "capabilities": ["bidi"]}), flush=True)
    elif req["type"] == "bye":
        break
    else:
        a = req["args"]
        how = a.get("fake", "answer")
        if how == "sleep":
            time.sleep(60)
        elif how == "exit":
            sys.exit(3)
        elif how == "garbage":
            print("not json", flush=True)
        elif how == "wrong-id":
            print(json.dumps({"id": "other", "status": "ok"}), flush=True)
        else:
            r = {"id": req["id"], "status": "ok" if how == "answer" else how}
            if how == "answer":
                r.update(a["answer"])
            elif how == "unsupported":
                r["reason"] = "fake declines"
            elif how == "crash":
                r["detail"] = "fake exception"
            elif how == "error":
                r["error"] = {"category": "limit", "message": "too deep"}
            print(json.dumps(r), flush=True)
