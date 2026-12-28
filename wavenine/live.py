"""Reads Riot's Live Client Data API: https://127.0.0.1:2999/liveclientdata

This is the app's only contact with League. It sends GET requests and nothing else.
"""

import http.client
import json
import ssl

from .tracker import Snapshot

HOST, PORT = "127.0.0.1", 2999


class NotReady(Exception):
    """No game is running, or it is still loading."""


def parse(data):
    me, game = data["activePlayer"], data["gameData"]
    if "currentGold" not in me:
        raise NotReady("no active player")      # spectating or still loading
    players = data.get("allPlayers") or []
    row = {}
    for key in ("riotId", "summonerName"):
        row = next((p for p in players if me.get(key) and p.get(key) == me[key]), None) or {}
        if row:
            break
    if not row:
        humans = [p for p in players if not p.get("isBot")]
        row = humans[0] if len(humans) == 1 else {}
    stats, scores = me.get("championStats") or {}, row.get("scores") or {}
    abilities = me.get("abilities") or {}
    items = []
    for item in row.get("items") or []:
        items += [item["itemID"]] * max(1, item.get("count", 1))
    return Snapshot(
        t=float(game["gameTime"]), mode=game["gameMode"],
        champion=row.get("championName") or "Unknown", gold=float(me["currentGold"]),
        level=int(me["level"]),
        points=sum(int((abilities.get(k) or {}).get("abilityLevel", 0)) for k in "QWER"),
        resource=float(stats.get("resourceValue", 0)), resource_max=float(stats.get("resourceMax", 0)),
        resource_type=str(stats.get("resourceType", "NONE")), hp=float(stats.get("currentHealth", 1)),
        cs=int(scores.get("creepScore", 0)),
        takedowns=int(scores.get("kills", 0)) + int(scores.get("assists", 0)),
        items=tuple(sorted(items)),
        runes=tuple(r["id"] for r in (me.get("fullRunes") or {}).get("generalRunes") or [] if "id" in r))


class LiveClient:
    def __init__(self, host=HOST, port=PORT):
        # League serves this page with a self-signed certificate, and Riot's docs
        # say to ignore that error. The address never leaves this computer.
        self.context = ssl.create_default_context()
        self.context.check_hostname = False
        self.context.verify_mode = ssl.CERT_NONE
        self.host, self.port, self.conn = host, port, None

    def read(self):
        try:
            if self.conn is None:
                self.conn = http.client.HTTPSConnection(self.host, self.port, timeout=2, context=self.context)
            self.conn.request("GET", "/liveclientdata/allgamedata")
            reply = self.conn.getresponse()
            body = reply.read()
            if reply.status != 200:
                raise NotReady(f"HTTP {reply.status}")
            return parse(json.loads(body))
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as err:
            self.close()
            raise NotReady(str(err)) from err

    def close(self):
        if self.conn:
            self.conn.close()
        self.conn = None
