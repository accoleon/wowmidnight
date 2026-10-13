#!/usr/bin/env python3
"""item 454: loopback TCP relay for a cross-slice observer client (promoted from
trinitycore docs/evidence/sky454/fwd.py; the full recipe is that set's NOTES.md, item 460 wraps it).

Run inside the OBSERVER slice's db network namespace (e.g. in its client container) after the observer
db container joined the TARGET slice's docker network and the observer's own bnet/worldserver were
stopped. It listens on 127.0.0.1:<port> for each port and forwards to <target-ip>:<port>, so the
client's portal 127.0.0.1 and the target's realmlist/REST address 127.0.0.1 both resolve to the target.
usage: observer-relay.py <target-ip> [ports...]   (default 1119 8181 8185)
"""
import asyncio, sys

TARGET = sys.argv[1]
PORTS = [int(p) for p in sys.argv[2:]] or [1119, 8181, 8185]

async def pipe(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except Exception:
        pass
    finally:
        try:
            w.close()
        except Exception:
            pass

def handler(port):
    async def handle(cr, cw):
        try:
            sr, sw = await asyncio.open_connection(TARGET, port)
        except Exception as e:
            print(f"connect {TARGET}:{port} failed: {e}", flush=True)
            cw.close()
            return
        print(f"relay 127.0.0.1:{port} -> {TARGET}:{port}", flush=True)
        await asyncio.gather(pipe(cr, sw), pipe(sr, cw))
    return handle

async def main():
    servers = [await asyncio.start_server(handler(p), "127.0.0.1", p) for p in PORTS]
    print(f"listening {PORTS} -> {TARGET}", flush=True)
    await asyncio.gather(*(s.serve_forever() for s in servers))

asyncio.run(main())

# Sidecar form (a relay inside the client container dies on each `launch` restart):
#   docker run -d --name wow-<obs>-fwd --network container:wow-<obs>-db --entrypoint python3 \
#     -v <repo>/tools/client/observer-relay.py:/relay.py:ro trinitycore/wowclient:local -u /relay.py <target-ip>
