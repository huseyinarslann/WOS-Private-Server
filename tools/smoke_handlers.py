"""Smoke test: call every handled req protocol with an empty request and make
sure the server encodes a response without crashing the connection.

Usage: python tools/smoke_handlers.py [-v]
Exit code 0 when all handled protocols answered.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import test_client as tc  # noqa: E402
import features  # noqa: E402
import mock_server as ms  # noqa: E402


def handled_names(c2s) -> list[str]:
    names = set(features.HANDLERS)
    for attr in dir(ms.MockServer):
        if attr.startswith("on_req_"):
            names.add(attr[3:])
    return sorted(n for n in names if n in c2s.protocols)


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    verbose = "-v" in argv
    natural = "--natural" in argv
    srv = ms.MockServer(port=0, crypt_mode="mirror", verbose=False, init_pushes=False, init_delay=0.0,
                        natural_start=natural)
    srv.start()
    client = tc.WosClient(srv.c2s, srv.s2c, "127.0.0.1", srv.port).connect()
    r = client.request("loginauth", {"sdkToken": "t", "account": "a", "serverid": ms.MOCK_SERVER_ID,
                                     "version": "1.35.46", "device": "pc", "device_os": "Windows",
                                     "lan": "tr", "ts": int(time.time()), "sign": "x"})
    client.set_secret_key(r["data"]["secret_key"])
    client.request("req_loaddata", None)
    client.pushes.clear()

    names = handled_names(srv.c2s)
    import copy
    snap_before = copy.deepcopy(srv.state.data) if natural else None
    ok = 0
    failed: list[tuple[str, str]] = []
    for name in names:
        proto = srv.c2s.protocols[name]
        if proto.response is None:
            # one-way request: send and give the server a moment
            try:
                client.send_request(name, {}, timeout=2.0)
                ok += 1
            except Exception as e:  # noqa: BLE001
                failed.append((name, repr(e)[:120]))
            continue
        try:
            resp = client.request(name, {}, timeout=2.0)
            code = resp["data"].get("code", 0)
            # Business validation errors are legitimate answers for an empty
            # request (e.g. err_item_not_enough=51, err_condition_not_enough_level=3503,
            # err_cost_item_fail=4206, err_next_search_time_not_come=4403).
            if code != 0 and code not in (51, 52, 3503, 40946, 4206, 4403, 4405, 1535, 5101, 5102, 5105, 5106, 5111, 5112,
                                          16701, 16702, 16703,
                                          16871, 16872, 16873, 16874, 16875, 16876, 16877, 16878, 16879, 16880,
                                          16881, 16882, 16883, 16884, 16885, 16886, 16887, 16888,
                                          2501, 2504, 2511, 2520,
                                          12601, 12602, 12603, 12604, 12605, 12606, 12609, 12611, 12614, 12620,
                                          16000, 16001, 16002, 16003, 16004, 16005, 16006, 16007, 16008,
                                          15011, 15031, 15032, 15048, 15049,
                                          10051, 10052, 10053, 10054, 10055, 10151,
                                          9951, 9952, 9953, 9954, 9955, 9956,
                                          10201, 10202,
                                          901, 40171, 40172, 40173,
                                          16651, 16652, 16653, 16654, 16655, 16656, 16657,
                                          16658, 16659, 16660, 16661, 16662, 16663,
                                          12681, 12682, 12683, 12684, 12685, 12686, 12687, 12688, 12689,
                                          12690, 12691, 12692, 12693, 12694, 12695, 12696, 12697, 12698,
                                          12699, 12700, 12701, 12702, 12703, 12704, 12705, 12706, 12707, 12709,
                                          9027, 9032, 9128, 9133, 9134, 9135,
                                          8802, 8804, 8810, 8833, 8869, 8873,
                                          1501, 1502, 1503, 1504, 1505, 1506, 1507, 1508, 1509, 1510, 1511,
                                          1512, 1513, 1514, 1515, 1516, 1517, 1518, 1520, 1522, 1523, 1527,
                                          1530, 1537, 1538, 1541, 1551, 1552, 1575, 1578,
                                          6300, 6301, 6302, 6303, 6304, 6305, 6306, 6307, 6313,
                                          8401, 8402, 8403, 8404, 8405, 8406, 8407, 8408, 8409, 8410,
                                          8411, 8412, 8413, 8414, 8415, 8416, 8417, 8418, 8419, 8420,
                                          8421, 8422, 8423, 8424, 8425, 8426,
                                          40631, 40632, 40633, 40634, 40635, 40636, 40637, 40638, 40639, 40640,
                                          40641, 40642, 40643, 40644, 40645, 40646, 40647, 40648, 40649, 40650,
                                          40651, 40652, 40653, 40654, 40655, 40656, 40657, 40658, 40659, 40660,
                                          40661, 40662, 40663, 40664, 40665, 40666, 40667, 40668, 40669, 40670,
                                          40671, 40672, 40673, 40674, 40675, 40676, 40677, 40678, 40679, 40680,
                                          40681, 40682, 40683, 40684, 40685, 40686, 40687, 40688, 40689, 40690,
                                          40691, 40692, 40693, 40694, 40695, 40696, 40697, 40698, 40699,
                                          8667, 8669, 12326, 3403,
                                          8301, 8302, 8303, 8304, 8305, 8306, 8307, 8308, 8309,
                                          8310, 8312, 8313, 8315,
                                          7701, 7702, 7703, 7704, 7705, 7706, 7707, 7708, 7709, 7710, 7711,
                                          10711, 10727, 10715, 10717, 10718, 10719, 10720, 10721, 10725,
                                          10741, 10742, 10743, 10744, 10745, 10746, 10747, 10748,
                                          11001, 11004,
                                          8001, 8002, 8003, 8004,
                                          40541):
                failed.append((name, "code=%r" % code))
            else:
                ok += 1
                if verbose:
                    print("ok", name, "code=%r" % code)
        except Exception as e:  # noqa: BLE001
            failed.append((name, repr(e)[:160]))
            # reconnect if the server dropped the connection
            try:
                client = tc.WosClient(srv.c2s, srv.s2c, "127.0.0.1", srv.port).connect()
                r = client.request("loginauth", {"sdkToken": "t", "account": "a",
                                                 "serverid": ms.MOCK_SERVER_ID, "version": "1.35.46",
                                                 "device": "pc", "device_os": "Windows", "lan": "tr",
                                                 "ts": int(time.time()), "sign": "x"})
                client.set_secret_key(r["data"]["secret_key"])
                client.pushes.clear()
            except Exception:  # noqa: BLE001
                break
    try:
        client.close()
    except Exception:  # noqa: BLE001
        pass
    if natural:
        after = srv.state.data
        changed = [k for k in sorted(set(snap_before) | set(after))
                   if snap_before.get(k) != after.get(k)]
        print("natural smoke state changes: %s" % changed)
        for k in ("alliance", "resources", "backpack", "buildings", "heroes", "survivors", "research",
                  "soldiers", "vip", "world", "adventure", "produced_resources"):
            if snap_before.get(k) != after.get(k):
                print("  CHANGED %s: before=%s after=%s" % (
                    k, str(snap_before.get(k))[:160], str(after.get(k))[:160]))
    srv.stop()
    print("smoke: %d/%d handled protocols answered ok, %d failed" % (ok, len(names), len(failed)))
    for n, err in failed[:60]:
        print("  FAIL %-55s %s" % (n, err))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
