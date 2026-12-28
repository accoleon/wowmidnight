"""The guide of a test dungeon: its `phase` lines and the spawns they mark, the same for our route and the logs'."""


def write_guide(folder, stem, gathers, logs=(), radius=None):
    """Writes `folder/stem.guide` and its spawns table; returns the guide. `gathers` [(chain, name, {spawn: (entry, x, y)}, the tank's point)]
    of the route without a name; each log of `logs` has the same ones on its route `log-RUN`, its chains 1000 higher a route. `radius`: how near its point the tank is at it."""
    lines = ["dungeon Test Halls", "map 77", "floor 1 101", "kill 900 0 0 101 | Boss"]
    routes = [("", 0)] + [(f"log-{run}", 1000 * n) for n, run in enumerate(logs, 1)]
    lines += [f"named_route {n} {name} given | {name}" for n, (name, _) in enumerate(routes[1:], 1)]
    for name, offset in routes:
        route = "keystone" + (f"/{name}" if name else "")
        for pull, (chain, place, spawns, (x, y)) in enumerate(gathers, 1):
            ids = ",".join(map(str, spawns))
            lines += [f"route {route} {pull} spawn {ids}", f"pull {chain + offset}{f' of {name}' if name else ''} spawn {ids} | {place}",
                      f'phase {route} gather {chain + offset} "{place}" tank {x} {y} 0' + (f" radius {radius}" if radius else "")]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{stem}.guide"
    path.write_text("\n".join(lines) + "\n")
    path.with_suffix(".spawns.tsv").write_text("".join(f"{spawn}\t{e}\t{x}\t{y}\t0\n" for _, _, spawns, _ in gathers for spawn, (e, x, y) in spawns.items()))
    return path
